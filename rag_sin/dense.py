import re
from collections.abc import Callable, Iterable
from functools import partial

from qdrant_client import QdrantClient, models

from .observabilidad import anotar_span, resumen_filtro, trazar

MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
RERANK_MODEL = "BAAI/bge-reranker-v2-m3-int8"
LAYOUT = "minilm_multilingue_v1"
RRF_K = 60
FILTER_FIELDS = (
    "norma_referencia", "norma_anio", "norma_version_hasta", "entidades",
    "clausulas", "conclusion", "document_id", "kind", "article",
)


class DenseUnavailable(RuntimeError):
    pass


def _embedding_text(payload: dict) -> str:
    text = payload["text"]
    # The existing sparse index handles exact figures. Do not encode table amounts.
    if payload["kind"] != "articulo" or "|" in text or "sin cotejo" in text.casefold():
        text = re.sub(r"\d+(?:[.,]\d+)*", " ", text)
    article = f"Artículo {payload['article']}" if payload["article"] else ""
    return f"{payload['title']}\n{article}\n{text}"


class DenseIndex:
    def __init__(self, client: QdrantClient,
                 embed: Callable[[Iterable[str]], Iterable[Iterable[float]]], size: int = 384,
                 *, allow_sparse_fallback: bool = False):
        self.client = client
        self.embed = embed
        self.size = size
        self.allow_sparse_fallback = allow_sparse_fallback

    @classmethod
    def local(cls, client: QdrantClient, *, allow_sparse_fallback: bool = False) -> "DenseIndex":
        from fastembed import TextEmbedding

        model = TextEmbedding(MODEL, cache_dir=".data/fastembed", threads=4)
        return cls(client, partial(model.embed, batch_size=16), allow_sparse_fallback=allow_sparse_fallback)

    @staticmethod
    def is_prepared(client: QdrantClient, source: str) -> bool:
        return client.collection_exists(f"{source}_{LAYOUT}_listo")

    def prepare(self, alias: str) -> dict:
        aliases = {item.alias_name: item.collection_name for item in self.client.get_aliases().aliases}
        source = aliases.get(alias, alias)
        if not self.client.collection_exists(source):
            raise DenseUnavailable(f"No existe una revisión publicada en {alias}")
        collection = f"{source}_{LAYOUT}"
        ready = f"{collection}_listo"
        if aliases.get(ready) == collection:
            return {"origen": source, "coleccion": collection, "reutilizada": True,
                    "pasajes": self.client.count(collection, exact=True).count}
        only_passages = models.Filter(must_not=[
            models.FieldCondition(key="tipo_registro", match=models.MatchValue(value="documento")),
        ])
        expected = self.client.count(source, count_filter=only_passages, exact=True).count
        if not expected:
            raise DenseUnavailable("La revisión publicada no tiene pasajes")
        if not self.client.collection_exists(collection):
            self.client.create_collection(
                collection, vectors_config=models.VectorParams(size=self.size, distance=models.Distance.COSINE),
            )
        offset = None
        while True:
            points, offset = self.client.scroll(source, scroll_filter=only_passages, offset=offset,
                                                limit=64, with_payload=True, with_vectors=False)
            existing = self.client.retrieve(collection, [point.id for point in points],
                                            with_payload=False, with_vectors=False) if points else []
            completed = {point.id for point in existing}
            missing = [(point, point.payload) for point in points
                       if point.id not in completed and point.payload is not None]
            if missing:
                vectors = self.embed(_embedding_text(payload) for _, payload in missing)
                batch = [models.PointStruct(
                    id=point.id, vector=list(map(float, vector)),
                    payload={key: payload[key] for key in FILTER_FIELDS if key in payload},
                ) for (point, payload), vector in zip(missing, vectors, strict=True)]
                self.client.upsert(collection, batch, wait=True)
            if offset is None:
                break
        if self.client.count(collection, exact=True).count != expected:
            raise DenseUnavailable("La colección densa no coincide con los pasajes de la revisión publicada")
        self.client.update_collection_aliases(change_aliases_operations=[
            models.CreateAliasOperation(create_alias=models.CreateAlias(collection_name=collection, alias_name=ready)),
        ])
        return {"origen": source, "coleccion": collection, "reutilizada": False, "pasajes": expected}

    def query_vector(self, question: str) -> list[float]:
        return list(map(float, next(iter(self.embed([question])))))

    def fuse(self, source: str, vector: list[float], sparse: list, filters, limit: int) -> list:
        """Rank the union of both shortlists for downstream reranking."""
        ready = f"{source}_{LAYOUT}_listo"
        if not self.is_prepared(self.client, source):
            if self.allow_sparse_fallback:
                return sparse
            raise DenseUnavailable("La revisión publicada requiere preparar su colección densa")
        filtros_resumen = resumen_filtro(filters)
        with trazar("rag_sin.retrieval.dense", {
            "rag_sin.retrieval.limite": limit,
            "rag_sin.retrieval.filtros": filtros_resumen,
        }) as span_denso:
            hits = self.client.query_points(ready, query=vector, query_filter=filters, limit=limit,
                                            with_payload=False).points
            anotar_span(span_denso, {"rag_sin.retrieval.resultados": len(hits)})
        with trazar("rag_sin.retrieval.fusion", {
            "rag_sin.retrieval.estrategia": "rrf",
            "rag_sin.retrieval.rrf_k": RRF_K,
            "rag_sin.retrieval.candidatos_lexicos": len(sparse),
            "rag_sin.retrieval.candidatos_densos": len(hits),
            "rag_sin.retrieval.filtros": filtros_resumen,
        }) as span_fusion:
            scores: dict[str, float] = {}
            for ranking in (sparse, hits):
                for rank, point in enumerate(ranking, 1):
                    point_id = str(point.id)
                    scores[point_id] = scores.get(point_id, 0.0) + 1 / (RRF_K + rank)
            ranked = [point_id for point_id, _ in sorted(scores.items(), key=lambda item: item[1], reverse=True)]
            points = {str(point.id): point for point in sparse}
            missing = [point_id for point_id in ranked if point_id not in points]
            if missing:
                points.update({str(point.id): point for point in self.client.retrieve(source, missing, with_payload=True)})
            if not all(point_id in points for point_id in ranked):
                raise DenseUnavailable("La colección densa contiene pasajes ajenos a la revisión publicada")
            anotar_span(span_fusion, {"rag_sin.retrieval.resultados": len(ranked)})
            return [points[point_id] for point_id in ranked]


def local_semantic_ranker():
    from fastembed.rerank.cross_encoder import TextCrossEncoder

    model = TextCrossEncoder(RERANK_MODEL, cache_dir=".data/fastembed", threads=4, lazy_load=True)
    return partial(model.rerank, batch_size=8)
