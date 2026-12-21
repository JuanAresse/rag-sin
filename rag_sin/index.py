from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Callable, Iterable
from hashlib import sha256
from time import monotonic
from typing import Any, cast
from urllib.parse import urldefrag
from uuid import NAMESPACE_URL, uuid5

from qdrant_client import QdrantClient, models

from .config import (
    ALIAS,
    CANDIDATE_LIMIT,
    LAYOUT,
    VECTOR_FIELDS,
)
from .config import DEMO_ALIAS as DEMO_ALIAS
from .config import SEMANTIC_RERANK_LIMIT as SEMANTIC_RERANK_LIMIT
from .corpus import ARTICLE, IndexedDocument, Passage
from .dense import DenseIndex
from .domain_rules import (
    AMOUNT_QUERY,
    ARTICLE_LABEL,
    BALANCE_COMPARISON,
    CLAUSE_HEADING,
    CLAUSE_QUERY,
    CODE_QUERY,
    CONCLUSION,
    DECISIVE_QUESTION,
    EXPLICIT_SOURCE,
    FISCAL_TITLE,
    FISCAL_YEAR,
    NORM_NUMBER,
    NORM_YEAR,
    PERSONNEL_TABLE,
    PROVINCIAL_BALANCE,
    TABLE_QUERY,
)
from .domain_rules import ARTICLE_NUMBER as ARTICLE_NUMBER
from .observabilidad import anotar_span, resumen_filtro, trazar
from .query_analysis import (
    _article_references,
    _entity_labels,
    _fiscal_table_query,
    _listed_references,
    _plain_text,
    _rank_terms,
    _reference,
    _reference_year,
    _sparse,
    _thematic_query,
    _version_reference,
    _version_scope,
    _words,
    main_reference,
    norm_references,
    search_vectors,
)
from .ranking import rank_fiscal_tables as _rank_fiscal_tables
from .ranking import rerank as _rerank
from .ranking import thematic_rerank


def _must_filter(conditions: Any) -> models.Filter:
    return models.Filter(must=conditions)


def _merge_filters(*filtros: models.Filter | None) -> models.Filter | None:
    activos: list[Any] = [filtro for filtro in filtros if filtro is not None]
    if not activos:
        return None
    if len(activos) == 1:
        return cast(models.Filter, activos[0])
    return models.Filter(must=activos)


class IndexUnavailable(RuntimeError):
    """The index cannot serve the requested operation."""


class IndexEmpty(IndexUnavailable):
    """The selected corpus has not been published."""


def sparse_candidates(client: QdrantClient, collection: str, vectors: dict,
                      count: int, filters=None, *, timeout: int | None = None) -> list:
    fields = [models.Prefetch(query=vector, using=name, filter=filters, limit=count * 4)
              for name, vector in vectors.items() if vector.indices]
    if not fields:
        return []
    if len(fields) == 1:
        return client.query_points(collection, query=fields[0].query, using=fields[0].using,
                                   query_filter=filters, limit=count, with_payload=True, timeout=timeout).points
    return client.query_points(collection, prefetch=fields, query=models.FusionQuery(fusion=models.Fusion.RRF),
                               limit=count, with_payload=True, timeout=timeout).points


def _year_condition(question: str, reference: str) -> models.FieldCondition | None:
    year = _reference_year(question, reference)
    if year is None:
        return None
    match = models.MatchAny(any=[1900 + year, 2000 + year]) if year < 100 else models.MatchValue(value=year)
    return models.FieldCondition(key="norma_anio", match=match)


def _norm_conditions(question: str, reference: str) -> list[models.FieldCondition]:
    conditions = [models.FieldCondition(key="norma_referencia", match=models.MatchValue(value=reference))]
    if year := _year_condition(question, reference):
        conditions.append(year)
    return conditions


def _search_text(passage: Passage) -> str:
    article = f"Artículo {passage.article}" if passage.article else ""
    return f"{passage.title}\n{article}\n{passage.text}"


def _documents_from_passages(passages: list[Passage]) -> list[IndexedDocument]:
    groups: dict[tuple[str, str], list[Passage]] = {}
    for passage in passages:
        groups.setdefault((passage.document_id, passage.revision), []).append(passage)
    catalog = []
    for chunks in groups.values():
        first = chunks[0]
        pages = sorted({item.page for item in chunks})
        catalog.append(IndexedDocument(
            first.document_id, first.title, first.revision, urldefrag(first.url).url,
            None, pages, [], pages,
        ))
    return catalog


def published_collection(client: QdrantClient, alias: str) -> str:
    return next((entry.collection_name for entry in client.get_aliases().aliases if entry.alias_name == alias), alias)


class Index:
    def __init__(self, client: QdrantClient, alias: str = ALIAS, dense: DenseIndex | None = None,
                 semantic_ranker: Callable[[str, list[str]], Iterable[float]] | None = None,
                 balance_thematic: bool = True, contextual_expansion: bool = True,
                 expand_terms: bool = True):
        self.client = client
        self.alias = alias
        self.dense = dense
        self.semantic_ranker = semantic_ranker
        self.balance_thematic = balance_thematic
        self.contextual_expansion = contextual_expansion
        self.expand_terms = expand_terms

    def publish(self, passages: list[Passage], documents: list[IndexedDocument] | None = None) -> dict:
        catalog = _documents_from_passages(passages) if documents is None else documents
        if not catalog:
            raise ValueError("El lote no contiene documentos publicables")
        catalog_payloads = [dict(doc.payload(), tipo_registro="documento") for doc in catalog]
        catalog_records = {json.dumps(value, ensure_ascii=False, sort_keys=True): value for value in catalog_payloads}
        records = [json.dumps(p.payload(), ensure_ascii=False, sort_keys=True) for p in passages]
        unique = dict(zip(records, passages, strict=True))
        digest = sha256(f"{LAYOUT}\n".encode())
        for value in sorted([*unique, *catalog_records]):
            digest.update(value.encode())
            digest.update(b"\n")
        version = digest.hexdigest()[:24]
        collection = f"sin_judicial_{version}"
        if not self.client.collection_exists(collection):
            self.client.create_collection(
                collection,
                sparse_vectors_config={
                    name: models.SparseVectorParams(modifier=models.Modifier.IDF) for name in VECTOR_FIELDS
                },
            )
        active = next(
            (a.collection_name for a in self.client.get_aliases().aliases if a.alias_name == self.alias),
            None,
        )
        if active == collection:
            return {"revision": version, "pasajes": len(unique), "reutilizada": True}
        if self.client.count(collection, exact=True).count != len(unique) + len(catalog_records):
            items = list(unique.items())
            for i in range(0, len(items), 32):
                batch = items[i:i + 32]
                points = [
                    models.PointStruct(
                        id=str(uuid5(NAMESPACE_URL, serialized)),
                        vector=search_vectors(_search_text(passage)),  # type: ignore[arg-type]
                        payload=passage.payload() | {
                            "norma_referencia": main_reference(passage.title),
                            "norma_anio": _reference_year(passage.title, main_reference(passage.title) or ""),
                            "norma_version_hasta": _version_reference(passage.title),
                            "entidades": sorted(_entity_labels(passage.text)),
                            "clausulas": sorted(set(CLAUSE_HEADING.findall(passage.text))),
                            "conclusion": bool(CONCLUSION.search(passage.text)),
                        },
                    )
                    for serialized, passage in batch
                ]
                self.client.upsert(collection, points, wait=True)
            entries = list(catalog_records.items())
            for i in range(0, len(entries), 100):
                self.client.upsert(collection, [
                    models.PointStruct(
                        id=str(uuid5(NAMESPACE_URL, serialized)), vector={}, payload=payload,
                    )
                    for serialized, payload in entries[i:i + 100]
                ], wait=True)
        operations: list[Any] = []
        if active is not None:
            operations.append(models.DeleteAliasOperation(delete_alias=models.DeleteAlias(alias_name=self.alias)))
        operations.append(models.CreateAliasOperation(create_alias=models.CreateAlias(
            collection_name=collection, alias_name=self.alias,
        )))
        self.client.update_collection_aliases(change_aliases_operations=operations)
        return {"revision": version, "pasajes": len(unique), "reutilizada": False}

    def documents(self) -> list[dict]:
        if not self.client.collection_exists(self.alias):
            return []
        document_filter = _must_filter([
            models.FieldCondition(key="tipo_registro", match=models.MatchValue(value="documento")),
        ])
        offset = None
        entries: list[dict] = []
        while True:
            points, offset = self.client.scroll(
                self.alias, scroll_filter=document_filter, limit=100, offset=offset,
                with_payload=True, with_vectors=False,
            )
            entries.extend(dict(point.payload or {}) for point in points)
            if offset is None:
                break
        if not entries:
            raise IndexUnavailable("El índice necesita reconstruirse para consultar su inventario")
        return sorted(entries, key=lambda entry: (entry["titulo"].casefold(), entry["documento"]))

    def get_passage(self, passage_id: str) -> dict | None:
        collection = published_collection(self.client, self.alias)
        if not self.client.collection_exists(collection):
            raise IndexEmpty("Todavía no hay un índice judicial publicado")
        try:
            points = self.client.retrieve(collection, ids=[passage_id], with_payload=True, with_vectors=False)
        except (TypeError, ValueError):
            return None
        for point in points:
            payload = dict(point.payload or {})
            if payload.get("tipo_registro") == "documento" or "text" not in payload:
                return None
            return payload | {"id": str(point.id)}
        return None

    def search(self, question: str, limit: int = 5, *, rerank: bool = True, expand: bool = True,
               filtro: models.Filter | None = None) -> list[dict]:
        collection = published_collection(self.client, self.alias)
        if not self.client.collection_exists(collection):
            raise IndexEmpty("Todavía no hay un índice judicial publicado")
        params = self.client.get_collection(collection).config.params
        if not set(VECTOR_FIELDS) <= (params.sparse_vectors or {}).keys():
            raise IndexUnavailable("El índice necesita reconstruirse desde las extracciones guardadas")
        vectors = {name: vector for name, vector in search_vectors(question).items() if vector.indices}
        if not vectors:
            return []
        primary = []
        refs = norm_references(question)
        version, version_base = _version_scope(question)
        norms = refs - {version, version_base}
        listed = _listed_references(question)
        articles = _article_references(question)
        exact_refs = norms if len(norms) == 1 else listed
        shared_article = next(iter(articles)) if len(articles) == 1 else None
        article_groups = []
        if len(norms) == 1 and len(articles) > 1 and not version:
            scope = _norm_conditions(question, next(iter(norms)))
            for article in sorted(articles)[:limit]:
                condition = models.FieldCondition(key="article", match=models.MatchValue(value=article))
                hits = self.client.query_points(
                    collection, query=vectors["lexica"], using="lexica",
                    query_filter=_merge_filters(filtro, _must_filter([*scope, condition])),
                    limit=2, with_payload=True,
                ).points
                if hits:
                    article_groups.append(hits)
                    primary.extend(hits)
        if shared_article:
            for reference in sorted(exact_refs)[:limit]:
                exact_conditions = [
                    models.FieldCondition(key="norma_referencia", match=models.MatchValue(value=reference)),
                    models.FieldCondition(key="article", match=models.MatchValue(value=shared_article)),
                ]
                if year_condition := _year_condition(question, reference):
                    exact_conditions.append(year_condition)
                exact = _merge_filters(filtro, _must_filter(exact_conditions))
                primary.extend(self.client.query_points(
                    collection, query=vectors["lexica"], using="lexica", query_filter=exact,
                    limit=min(2, limit) if len(exact_refs) == 1 else 1, with_payload=True,
                ).points)
        candidate_limit = max(CANDIDATE_LIMIT, limit)
        source = EXPLICIT_SOURCE.search(question)
        explicit_norm = len(refs) == 1 and source and NORM_NUMBER.match(question, source.end())
        clauses = sorted(set(CLAUSE_QUERY.findall(question)))
        codes = set(CODE_QUERY.findall(question))
        years = set(FISCAL_YEAR.findall(question))
        explicit_table = bool(TABLE_QUERY.search(question))
        if explicit_table and re.search(r"\bactividades?\b", question, re.I):
            codes.update(re.findall(r"\bn[uú]mero\s+(\d{4,})\b", question, re.I))
        personnel_table = bool(PERSONNEL_TABLE.search(question))
        fiscal_query, fiscal_phrases = _fiscal_table_query(question)
        budget = "presupuesto" in fiscal_query.split()
        budget_amount = bool(AMOUNT_QUERY.search(fiscal_query) and budget)
        # The dense rank can displace exact references or table rows before reranking.
        structured = bool(
            refs or version or articles or clauses or codes or explicit_table or personnel_table or (budget and years)
        )
        dense_vector = self.dense.query_vector(question) if self.dense and not structured else None
        rank_question = question
        if dense_vector is not None and expand and self.expand_terms:
            rank_question = _thematic_query(question)
            vectors = {name: vector for name, vector in search_vectors(rank_question).items() if vector.indices}

        def retrieve(filter_=None, count=candidate_limit, query_vectors=None):
            selected_vectors = vectors if query_vectors is None else query_vectors
            effective = _merge_filters(filtro, filter_)
            filtros_resumen = resumen_filtro(effective)
            with trazar("rag_sin.retrieval.lexical", {
                "rag_sin.retrieval.limite": count,
                "rag_sin.retrieval.filtros": filtros_resumen,
            }) as span_lexical:
                found = sparse_candidates(self.client, collection, selected_vectors, count, effective)
                anotar_span(span_lexical, {"rag_sin.retrieval.candidatos": len(found)})
            if dense_vector is not None and query_vectors is None:
                return self.dense.fuse(collection, dense_vector, found, effective, count)
            return found

        sources = []
        version_conditions = []
        if version:
            version_conditions.append(models.FieldCondition(key="norma_version_hasta", match=models.MatchValue(value=version)))
            if version_base:
                version_conditions.append(models.FieldCondition(key="norma_referencia", match=models.MatchValue(value=version_base)))
            sources.append(version_conditions)
            if entities := _entity_labels(question):
                entity_filter = models.FieldCondition(key="entidades", match=models.MatchAny(any=sorted(entities)))
                primary.extend(retrieve(_must_filter([*version_conditions, entity_filter]), min(limit, 3)))
        if len(norms) == 1:
            reference = next(iter(norms))
            if version or not reference.startswith("ley:"):
                sources.append(_norm_conditions(question, reference))
        if clauses:
            condition = models.FieldCondition(key="clausulas", match=models.MatchAny(any=clauses))
            scope = version_conditions
            if not scope and len(norms) == 1:
                scope = _norm_conditions(question, next(iter(norms)))
            primary.extend(retrieve(_must_filter([*scope, condition]), min(limit, 2)))
        if DECISIVE_QUESTION.search(" ".join(_words(question))):
            for reference in sorted(ref for ref in norms if ref.startswith("dictamen:"))[:limit]:
                scope = _norm_conditions(question, reference)
                condition = models.FieldCondition(key="conclusion", match=models.MatchValue(value=True))
                conclusions = retrieve(_must_filter([*scope, condition]), 1)
                if not conclusions:
                    found = retrieve(_must_filter(scope))
                    conclusions = [point for point in found if CONCLUSION.search(point.payload["text"])][:1]
                primary.extend(conclusions)
        groups = [retrieve(_must_filter(source), candidate_limit // len(sources)) for source in sources]
        groups = [group for group in groups if group]
        scoped = [point for group in groups for point in group]
        results = scoped if len(groups) == len(sources) == 1 and not (version and norms) else [*scoped, *retrieve()]
        preferred = []
        explicit_scope = version_conditions or (_norm_conditions(question, next(iter(norms))) if len(norms) == 1 else [])
        if (1 < len(norms) <= limit and len(years) > 1 and all(ref.startswith("ley:") for ref in norms)
                and BALANCE_COMPARISON.search(" ".join(_words(question)))):
            for reference in sorted(norms):
                balance_scope = _must_filter(_norm_conditions(question, reference))
                matching = retrieve(balance_scope, min(candidate_limit, 10))
                aggregate = next((point for point in matching
                                  if PROVINCIAL_BALANCE.search(" ".join(_words(point.payload["text"])))), None)
                if aggregate:
                    preferred.append(aggregate)
        if codes:
            for code in sorted(codes)[:limit]:
                hits = self.client.query_points(
                    collection, query=_sparse([code]), using="lexica",
                    query_filter=_merge_filters(filtro, _must_filter(explicit_scope) if explicit_scope else None),
                    limit=limit, with_payload=True,
                ).points
                matches = [point for point in hits if code in _words((point.payload or {})["text"])]
                if matches:
                    preferred.append(matches[0])
        fiscal_scope = []
        fiscal_documents = set()
        budget_table = explicit_table and bool(re.search(r"\bpresupuesto\b", question, re.I))
        if not refs and len(years) == 1 and (budget_table or budget_amount or personnel_table):
            try:
                catalog = self.documents()
            except IndexUnavailable:
                catalog = []
            fiscal_documents = {
                document["documento"] for document in catalog
                if (fiscal_title := FISCAL_TITLE.search(document["titulo"])) and fiscal_title[1] in years
            }
            if fiscal_documents:
                fiscal_scope = [
                    models.FieldCondition(key="document_id", match=models.MatchAny(any=sorted(fiscal_documents))),
                ]
        if explicit_table or (fiscal_scope and not budget_amount):
            kind = models.FieldCondition(key="kind", match=models.MatchValue(value="tabla"))
            preferred.extend(self.client.query_points(
                collection, query=vectors["lexica"], using="lexica",
                query_filter=_merge_filters(filtro, _must_filter([*explicit_scope, *fiscal_scope, kind])),
                limit=1, with_payload=True,
            ).points)
        if AMOUNT_QUERY.search(fiscal_query) and (
            fiscal_scope or (len(norms) == 1 and explicit_scope and (fiscal_phrases or budget_amount))
        ):
            kind = models.FieldCondition(key="kind", match=models.MatchValue(value="tabla"))
            expanded = " ".join([question, *fiscal_phrases])
            filters = [*explicit_scope, *fiscal_scope, kind]
            table_results = retrieve(_must_filter(filters), max(candidate_limit, 36),
                                     query_vectors=search_vectors(expanded))
            if fiscal_phrases:
                phrase = models.FieldCondition(key="text", match=models.MatchText(
                    text=max(fiscal_phrases, key=len),
                ))
                exact_matches, _ = self.client.scroll(
                    collection, scroll_filter=_merge_filters(filtro, _must_filter([*filters, phrase])),
                    limit=candidate_limit, with_vectors=False,
                )
                table_results = list({point.id: point for point in [*table_results, *exact_matches]}.values())
            tables = _rank_fiscal_tables(fiscal_query, fiscal_phrases, table_results)
            represented = set()
            for point in tables:
                page_id = (point.payload["document_id"], point.payload["page"])
                if page_id not in represented:
                    preferred.append(point)
                    represented.add(page_id)
                if len(represented) >= min(2, limit):
                    break
        rerank_limit = candidate_limit * 2 if dense_vector is not None else candidate_limit
        candidates = list({
            point.id: dict(point.payload or {}, id=str(point.id)) for point in [*preferred, *primary, *results]
        }.values())[:rerank_limit]
        if explicit_norm:
            scoped = [row for row in candidates if row.get("norma_referencia") in refs]
            candidates = scoped or candidates
        if budget_amount and fiscal_documents:
            scoped = [row for row in candidates if row["document_id"] in fiscal_documents]
            candidates = scoped or candidates
        if rerank:
            with trazar("rag_sin.retrieval.rerank", {
                "rag_sin.retrieval.candidatos": len(candidates),
                "rag_sin.retrieval.tematico": dense_vector is not None,
            }) as span_rerank:
                ranked = _rerank(rank_question, candidates)
                if dense_vector is not None:
                    ranked = self._rank_thematic(question, candidates, ranked)
                anotar_span(span_rerank, {"rag_sin.retrieval.resultados": len(ranked)})
        else:
            ranked = candidates
        required = []
        evidence_groups = [[point] for point in preferred] + article_groups
        if len(groups) > 1:
            evidence_groups.extend(groups)
        if evidence_groups:
            grouped_ids = [{str(point.id) for point in group} for group in evidence_groups]
            chosen = {next((row["id"] for row in ranked if row["id"] in ids), None) for ids in grouped_ids}
            required = [row for row in ranked if row["id"] in chosen]
            ranked = required + [row for row in ranked if row["id"] not in chosen]
        if listed and shared_article:
            represented_laws: set[str] = set()
            for row in ranked:
                row_reference = row.get("norma_referencia")
                if row_reference in listed - represented_laws and row["article"] == shared_article:
                    required.append(row)
                    represented_laws.add(str(row_reference))
            required_ids = {row["id"] for row in required}
            ranked = required + [row for row in ranked if row["id"] not in required_ids]
        selected = ranked[:limit]
        if expand and selected and limit > 1:
            anchor = next((
                i for i, row in enumerate(selected[:2])
                if row.get("continuation") and (i == 0 or row.get("norma_referencia") in refs)
            ), None)
            if anchor is None and len(refs) <= 1:
                anchor = 0
            if anchor is not None:
                neighbor = self._article_neighbor(collection, selected[anchor], filtro)
                if neighbor and len(required) < limit and all(row["id"] != neighbor["id"] for row in selected):
                    position = min(max(anchor + 1, len(required)), limit - 1)
                    selected.insert(position, neighbor)
        if expand and self.contextual_expansion and dense_vector is not None and limit >= 3 and selected:
            selected = selected[:limit]
            if complement := self._nearby_context(collection, vectors, selected, filtro):
                selected = selected[:limit - 1] + [complement]
        return selected[:limit]

    def search_multistage(self, question: str, limit: int = 5, *, decompose: bool = True,
                          relations: bool = True, followup: bool = True,
                          max_searches: int = 4, time_budget: float = 2.0,
                          trace: list[dict] | None = None,
                          filtro: models.Filter | None = None) -> list[dict]:
        """Retrieve complementary original passages with bounded additional searches."""
        if limit <= 0:
            return []
        started = monotonic()
        collection = published_collection(self.client, self.alias)
        # Pin the physical collection for every branch, even if the public alias changes.
        index = Index(self.client, collection, self.dense, self.semantic_ranker,
                      balance_thematic=self.balance_thematic,
                      contextual_expansion=self.contextual_expansion, expand_terms=self.expand_terms)
        selected = index.search(question, limit, filtro=filtro)
        remaining = max(0, max_searches - 1)
        protected = set()
        attempted = set()
        refs = norm_references(question)
        version, base = _version_scope(question)
        normal = _plain_text(question)
        comparison = bool(re.search(r"\b(?:compar\w*|contrast\w*|entre|cambi\w*|convirti\w*|modific\w*|"
                                    r"diferenc\w*|ambos|ambas|comun|cada)\b", normal))

        def extra(stage, query, conditions, source=None):
            nonlocal remaining
            seconds = int(time_budget - (monotonic() - started))
            filters = _merge_filters(filtro, _must_filter(conditions) if conditions else None)
            filter_json = filters.model_dump(mode="json", exclude_none=True) if filters else None
            key = (query, json.dumps(filter_json, sort_keys=True))
            if remaining <= 0 or seconds < 1 or key in attempted:
                return []
            remaining -= 1
            attempted.add(key)
            with trazar("rag_sin.retrieval.lexical", {
                "rag_sin.retrieval.etapa": stage,
                "rag_sin.retrieval.limite": CANDIDATE_LIMIT,
                "rag_sin.retrieval.filtros": resumen_filtro(filters),
                "rag_sin.retrieval.busqueda_adicional": True,
            }) as span_lexical:
                points = sparse_candidates(self.client, collection, search_vectors(query), CANDIDATE_LIMIT,
                                           filters, timeout=seconds)
                anotar_span(span_lexical, {"rag_sin.retrieval.candidatos": len(points)})
            with trazar("rag_sin.retrieval.rerank", {
                "rag_sin.retrieval.etapa": stage,
                "rag_sin.retrieval.candidatos": len(points),
                "rag_sin.retrieval.busqueda_adicional": True,
            }) as span_rerank:
                hits = _rerank(query, [dict(point.payload, id=str(point.id)) for point in points])
                anotar_span(span_rerank, {"rag_sin.retrieval.resultados": len(hits)})
            if trace is not None:
                trace.append({"etapa": stage, "consulta": query, "filtro": filter_json,
                              "pasaje_relacion": source, "candidatos": len(hits)})
            return hits

        def include(hit):
            if hit["id"] in {row["id"] for row in selected}:
                protected.add(hit["id"])
                return
            if len(selected) >= limit:
                replace = next((i for i in range(len(selected) - 1, 0, -1)
                                if selected[i]["id"] not in protected), None)
                if replace is None:
                    return
                selected.pop(replace)
            selected.append(hit)
            protected.add(hit["id"])

        def matches_reference(row, reference, year):
            return (row.get("norma_referencia") == reference
                    and (year is None or row.get("norma_anio") == year
                         or (year < 100 and (row.get("norma_anio") or 0) % 100 == year)))

        branches = {}
        for match in NORM_NUMBER.finditer(question):
            reference = _reference(match)
            year_match = NORM_YEAR.match(question, match.end())
            year = int(year_match[1]) if year_match else None
            source_query = match.group() + (year_match.group() if year_match else "")
            end = year_match.end() if year_match else match.end()
            preceding = re.search(rf"art[ií]culo\s+({ARTICLE_LABEL})\s+de\s+(?:la|el)\s+$", question[:match.start()], re.I)
            following = re.match(rf"\s*,?\s*art[ií]culo\s+({ARTICLE_LABEL})", question[end:], re.I)
            article = preceding or following
            if article:
                source_query += " artículo " + article[1]
            branches[reference, year] = source_query
        for reference in sorted(refs - {key[0] for key in branches}):
            branches[reference, None] = question

        if decompose and comparison and len(branches) > 1:
            # One branch per named act, retaining its own year and any shared article.
            if version:
                protected.update(row["id"] for row in selected if row.get("norma_version_hasta") == version)
            for (reference, year), source_query in branches.items():
                if reference in {version, base}:
                    continue
                scope = _norm_conditions(source_query, reference)
                articles = _article_references(source_query) or _article_references(question)
                if len(articles) == 1:
                    scope.append(models.FieldCondition(key="article", match=models.MatchValue(value=next(iter(articles)))))
                existing = next((row for row in selected if matches_reference(row, reference, year)
                                 and (len(articles) != 1 or row.get("article") in articles)), None)
                if existing:
                    protected.add(existing["id"])
                elif hits := extra("descomposicion", question, scope):
                    include(hits[0])
                allowed_years = {branch_year for ref, branch_year in branches if ref == reference}
                if None not in allowed_years:
                    selected[:] = [row for row in selected if row.get("norma_referencia") != reference
                                   or any(matches_reference(row, reference, allowed) for allowed in allowed_years)]

        if decompose and not (refs or _article_references(question) or TABLE_QUERY.search(question)
                              or FISCAL_YEAR.search(question) or CLAUSE_QUERY.search(question) or CODE_QUERY.search(question)):
            # Keep the original context with every question fragment. A fragment with
            # already represented terms does not require another search.
            clauses = re.split(r"\?\s*¿|[,;]?\s+y\s+(?=(?:c[oó]mo|qu[eé]|cu[aá]nto|por cu[aá]nto|d[oó]nde|cu[aá]ndo)\b)", question, flags=re.I)
            if len(clauses) > 1:
                common_scope = []
                sources = Counter((row.get("norma_referencia"), row.get("norma_anio"))
                                  for row in selected[:3] if row.get("norma_referencia"))
                if sources:
                    (common_reference, common_year), count = sources.most_common(1)[0]
                else:
                    common_reference, common_year, count = None, None, 0
                if (count >= 2 and common_reference is not None
                        and any(row.get("norma_referencia") == common_reference
                                and row.get("norma_anio") == common_year for row in selected[:2])):
                    common_scope.append(models.FieldCondition(
                        key="norma_referencia", match=models.MatchValue(value=common_reference)))
                    if common_year is not None:
                        common_scope.append(models.FieldCondition(
                            key="norma_anio", match=models.MatchValue(value=common_year)))
                for clause in clauses[:3]:
                    terms = _rank_terms(_words(_thematic_query(clause)))
                    if len(terms) < 3:
                        continue
                    def coverage(row, terms=terms):
                        return len(terms & _rank_terms(_words(row["text"])))
                    existing = max(selected, key=coverage, default=None)
                    if existing and coverage(existing) >= max(2, len(terms) // 2):
                        protected.add(existing["id"])
                        continue
                    query = _thematic_query(question + " " + clause)
                    hits = extra("descomposicion", query, common_scope)
                    candidate = max(hits[:5], key=coverage, default=None)
                    if candidate and coverage(candidate) > (coverage(existing) if existing else 0):
                        include(candidate)

        temporal_terms = (
            (r"\b(?:vigencia|vigente|entr\w* en vigor|rige)\b", r"\b(?:vigencia|entr\w* en vigor|regira)\b", "entrada en vigencia"),
            (r"\b(?:publicacion|publicad\w*|publico)\b", r"\b(?:publicacion|publicad\w*|boletin oficial)\b", "publicación Boletín Oficial"),
            (r"\b(?:sancion|sancionad\w*)\b", r"\b(?:sancion|sancionad\w*|sanciona)\b", "fecha de sanción"),
            (r"\b(?:funcionamiento|habilitacion|empezo a funcionar)\b", r"\b(?:funcionamiento|habilitacion|habilit\w*)\b", "puesta en funcionamiento habilitación"),
        )
        temporal = [(evidence_pattern, terms) for pattern, evidence_pattern, terms in temporal_terms
                    if re.search(pattern, normal)]
        if relations and (comparison or temporal or re.search(r"\b(?:reglament\w*|remite|relacion\w*|derog\w*)\b", normal)):
            for source in selected[:2]:
                for sentence in re.split(r"[;\n]|(?<=\.)\s+", source["text"]):
                    if not re.search(r"\b(?:modific\w*|sustitu\w*|derog\w*|reglament\w*|conforme|establecid\w*|previst\w*)\b", _plain_text(sentence)):
                        continue
                    for reference in sorted(norm_references(sentence) - refs - {source.get("norma_referencia")}):
                        if refs and source.get("norma_referencia") not in refs:
                            continue
                        year = _reference_year(sentence, reference)
                        if any(matches_reference(row, reference, year) for row in selected):
                            continue
                        if hits := extra("relaciones", question + " " + sentence, _norm_conditions(sentence, reference), source["id"]):
                            protected.add(source["id"])
                            include(hits[0])
                            break
                    if remaining <= 0:
                        break

        transformation = re.search(r"\b(?:convirti\w*|transform\w*|conversion)\b", normal)
        if followup and transformation and refs:
            # A comparison can retrieve both acts while missing the operative provision.
            # Look for the transformation in the act beyond the consolidated version.
            for (reference, year), source_query in branches.items():
                if reference in {version, base}:
                    continue
                pattern = r"\b(?:transform\w*|conviert\w*|conversion)\b"
                if any(matches_reference(row, reference, year) and re.search(pattern, _plain_text(row["text"]))
                       for row in selected):
                    continue
                scope = _norm_conditions(source_query, reference)
                hits = extra("adicional", question + " transformación transfórmese", scope)
                candidate = next((row for row in hits if re.search(pattern, _plain_text(row["text"]))), None)
                if candidate:
                    include(candidate)

        if followup and temporal and refs and not version:
            # Each requested legal date has its own evidence requirement and source scope.
            for (reference, year), source_query in branches.items():
                scope = _norm_conditions(source_query, reference)
                for pattern, temporal_evidence_terms in temporal:
                    existing = next((row for row in selected if matches_reference(row, reference, year)
                                     and re.search(pattern, _plain_text(row["text"]))), None)
                    if existing:
                        protected.add(existing["id"])
                    elif hits := extra("adicional", question + " " + temporal_evidence_terms, scope):
                        candidate = next((row for row in hits if re.search(pattern, _plain_text(row["text"]))), None)
                        if candidate:
                            include(candidate)
        if followup and not refs and DECISIVE_QUESTION.search(normal):
            # A thematic query may identify an act by subject before locating its
            # operative conclusion. Only follow a repeatedly retrieved source.
            sources = Counter((row["document_id"], row["revision"]) for row in selected[:3]
                              if (row.get("norma_referencia") or "").startswith("dictamen:"))
            if sources:
                (document, revision), count = sources.most_common(1)[0]
                if count >= 2 and document is not None and revision is not None and not any(row.get("conclusion") and row["document_id"] == document
                                          for row in selected):
                    scope = [
                        models.FieldCondition(key="document_id", match=models.MatchValue(value=document)),
                        models.FieldCondition(key="revision", match=models.MatchValue(value=revision)),
                        models.FieldCondition(key="conclusion", match=models.MatchValue(value=True)),
                    ]
                    hits = extra("conclusion", _thematic_query(question), scope)
                    if hits:
                        include(hits[0])
        return selected[:limit]

    def _rank_thematic(self, question, candidates, ranked):
        return thematic_rerank(
            question, candidates, ranked,
            balance_thematic=self.balance_thematic,
            semantic_ranker=self.semantic_ranker,
        )

    def _nearby_context(self, collection, vectors, selected, filtro: models.Filter | None = None):
        """Find one additional page in an anchor's document and observed revision."""
        represented = {(row["document_id"], row["page"]) for row in selected}
        for anchor in selected[:2]:
            scope = _merge_filters(filtro, _must_filter([
                models.FieldCondition(key="document_id", match=models.MatchValue(value=anchor["document_id"])),
                models.FieldCondition(key="revision", match=models.MatchValue(value=anchor["revision"])),
                models.FieldCondition(key="page", range=models.Range(
                    gte=max(1, anchor["page"] - 2), lte=anchor["page"] + 2)),
            ]))
            assert scope is not None
            nearby = sparse_candidates(self.client, collection, vectors, 6, scope)
            complement = next((point for point in nearby
                               if (point.payload["document_id"], point.payload["page"]) not in represented), None)
            if complement is None:
                adjacent, _ = self.client.scroll(collection, scroll_filter=scope, limit=16,
                                                 with_payload=True, with_vectors=False)
                eligible = [point for point in adjacent
                            if point.payload is not None
                            and (point.payload["document_id"], point.payload["page"]) not in represented]
                # When the text has no lexical overlap, prefer the nearest physical page.
                complement = min(eligible, key=lambda point: (
                    abs((point.payload or {})["page"] - anchor["page"]),
                    (point.payload or {})["page"], str(point.id),
                ), default=None)
            if complement:
                return dict(complement.payload or {}, id=str(complement.id))
        return None

    def _article_neighbor(self, collection: str, first: dict,
                          filtro: models.Filter | None = None) -> dict | None:
        if not first["article"] or "continuation" not in first or first.get("kind") != "articulo":
            return None
        previous = first["continuation"]
        page = first.get("article_start_page") if previous else first["page"] + 1
        if page is None:
            page = first["page"] - 1
        if page < 1:
            return None
        same_article = [
            models.FieldCondition(key=key, match=models.MatchValue(value=value))
            for key, value in (("document_id", first["document_id"]), ("revision", first["revision"]),
                               ("article", first["article"]), ("kind", "articulo"), ("page", page))
        ]
        if not previous:
            same_article.append(models.FieldCondition(key="continuation", match=models.MatchValue(value=True)))
        points, _ = self.client.scroll(
            collection, scroll_filter=_merge_filters(filtro, _must_filter(same_article)),
            limit=16, with_payload=True, with_vectors=False,
        )
        neighbors = [dict(point.payload or {}, id=str(point.id)) for point in points]
        return min(neighbors, key=lambda row: not bool(ARTICLE.match(row["text"])), default=None)
