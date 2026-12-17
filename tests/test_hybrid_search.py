from contextlib import closing

from fastapi.testclient import TestClient
import pytest
from qdrant_client import QdrantClient

from rag_sin import api
from rag_sin.corpus import Passage
from rag_sin.dense import DenseIndex
from rag_sin.index import Index


def test_fusion_conserva_candidatos_de_ambas_ramas_para_el_reranking():
    def embed(texts):
        for text in texts:
            if "metálico" in text:
                yield [0.0, 1.0]
            elif "intermedio" in text:
                yield [0.8, 0.6]
            else:
                yield [1.0, 0.0]

    passages = [
        Passage("1", "Fuente uno", "a", None, 1, "https://example.org/1#page=1", "Apoyo intermedio."),
        Passage("2", "Fuente dos", "b", None, 1, "https://example.org/2#page=1", "Respaldo metálico."),
        Passage("3", "Fuente tres", "c", None, 1, "https://example.org/3#page=1", "Soporte principal."),
    ]
    with closing(QdrantClient(":memory:")) as client:
        index = Index(client)
        revision = index.publish(passages)["revision"]
        source = f"sin_judicial_{revision}"
        points, _ = client.scroll(source, limit=10)
        by_document = {p.payload["document_id"]: p for p in points if "text" in p.payload}
        dense = DenseIndex(client, embed, size=2)
        dense.prepare(index.alias)

        fused = dense.fuse(source, [1.0, 0.0], [by_document["1"], by_document["2"]], None, 2)
        assert [point.payload["document_id"] for point in fused] == ["1", "3", "2"]


def test_busqueda_hibrida_recupera_una_parafrasis_y_respeta_la_norma_citada():
    def embed(texts):
        for text in texts:
            related = "empezó a atender" in text or "habilitación" in text
            yield [float(related), float(not related)]

    passages = [
        Passage("1", "Ley 14.500", "a", "1", 1, "https://example.org/1#page=1",
                "Habilitación del juzgado."),
        Passage("2", "Ley 13.230", "b", "1", 1, "https://example.org/2#page=1",
                "Régimen de incompatibilidades."),
    ]
    with closing(QdrantClient(":memory:")) as client:
        lexical = Index(client)
        lexical.publish(passages)
        dense = DenseIndex(client, embed, size=2)
        assert dense.prepare(lexical.alias)["pasajes"] == 2
        assert dense.prepare(lexical.alias)["reutilizada"]
        hybrid = Index(client, dense=dense)

        assert lexical.search("¿Cuándo empezó a atender?") == []
        assert hybrid.search("¿Cuándo empezó a atender?")[0]["document_id"] == "1"
        scoped = hybrid.search("Según la Ley 13.230, ¿cuándo empezó a atender?")
        assert [hit["document_id"] for hit in scoped] == ["2"]


@pytest.mark.parametrize("question", [
    "¿Qué dispone el artículo 1 de la Ley 14.500?",
    "¿Qué importe indica el cuadro de la Administración Central?",
    "¿Qué recursos de capital estimaba el presupuesto de 2025?",
])
def test_consulta_estructurada_preserva_el_ranking_lexico_sin_calcular_un_embedding(question):
    def embed(texts):
        for text in texts:
            assert text != question, "La consulta estructurada debe usar la ruta exacta"
            yield [1.0, 0.0]

    passages = [
        Passage("1", "Ley 14.500", "a", "1", 1, "https://example.org/1#page=1",
                "Habilitación del juzgado."),
        Passage("2", "Presupuesto provincial 2025", "b", None, 1, "https://example.org/2#page=1",
                "Recursos de capital | Administración Central | 100", kind="tabla"),
    ]
    with closing(QdrantClient(":memory:")) as client:
        lexical = Index(client)
        lexical.publish(passages)
        dense = DenseIndex(client, embed, size=2)
        dense.prepare(lexical.alias)
        exact = lexical.search(question)
        assert exact
        assert Index(client, dense=dense).search(question) == exact


@pytest.mark.parametrize(("prepared", "mode", "expected"), [
    (True, None, ["1"]),
    (False, None, []),
    (True, "0", []),
])
def test_api_usa_la_coleccion_densa_publicada_si_no_se_desactiva(monkeypatch, prepared, mode, expected):
    def embed(texts):
        for _ in texts:
            yield [1.0, 0.0]

    with closing(QdrantClient(":memory:")) as database:
        index = Index(database)
        index.publish([Passage("1", "Ley 14.500", "a", "1", 1, "https://example.org/1#page=1",
                               "Habilitación del juzgado.")])
        dense = DenseIndex(database, embed, size=2)
        if prepared:
            dense.prepare(index.alias)
        monkeypatch.delenv("SIN_HYBRID_SEARCH", raising=False)
        if mode is not None:
            monkeypatch.setenv("SIN_HYBRID_SEARCH", mode)
        monkeypatch.setenv("SIN_INDEX_ALIAS", index.alias)
        monkeypatch.setattr(api, "qdrant_client", lambda: database)
        monkeypatch.setattr(api, "find_spec", lambda _: object(), raising=False)
        monkeypatch.setattr(DenseIndex, "local", lambda *_args, **_kwargs: dense)
        monkeypatch.setattr(api.Providers, "answer", lambda *_: {
            "estado": "abstencion", "afirmaciones": [], "evidencia_faltante": "Falta la fecha.",
        })
        with TestClient(api.create_app()) as client:
            response = client.post("/consultas", json={"pregunta": "¿Cuándo empezó a atender?"})

        assert response.status_code == 200
        assert [hit["documento"] for hit in response.json()["pasajes_recuperados"]] == expected

def test_reranking_semantico_prioriza_el_pasaje_pertinente_y_conserva_su_cita():
    question = "¿Puedo pedir una copia de los papeles del gobierno?"
    calls = []

    def embed(texts):
        for text in texts:
            yield [1.0, 0.0] if text == question or "acceso documental" in text else [0.0, 1.0]

    def score(query, documents):
        calls.append(query)
        return [10.0 if "acceso documental" in text else -10.0 for text in documents]

    passages = [
        Passage(str(i), f"Ley {12000 + i}", "a", "1", 1, f"https://example.org/{i}#page=1",
                "Papeles del gobierno. Copia de documentos para uso administrativo.")
        for i in range(1, 8)
    ]
    passages.append(Passage("8", "Ley 12008", "b", "2", 3, "https://example.org/8#page=3",
                            "Se garantiza el acceso documental a la ciudadanía."))
    with closing(QdrantClient(":memory:")) as database:
        lexical = Index(database)
        lexical.publish(passages)
        dense = DenseIndex(database, embed, size=2)
        dense.prepare(lexical.alias)
        ranked = Index(database, dense=dense, semantic_ranker=score,
                       balance_thematic=False, contextual_expansion=False, expand_terms=False)
        hits = ranked.search(question)

        assert calls == [question]
        assert len(hits) == 5
        assert hits[0]["document_id"] == "8"
        assert hits[0]["url"] == "https://example.org/8#page=3"
        assert hits[0]["revision"] == "b"
        ranked.search("Según la Ley 12001, ¿qué dispone el artículo 1?")
        assert calls == [question]

def test_expansion_tematica_incorpora_contexto_de_la_misma_revision():
    question = "¿Cómo puedo acceder al expediente?"

    def embed(texts):
        for text in texts:
            if "constancia" in text:
                yield [0.0, 1.0]
            elif "otro trámite" in text:
                yield [0.8, 0.6]
            else:
                yield [1.0, 0.0]

    passages = [
        Passage("1", "Dictamen 1", "a", None, 1, "https://example.org/1#page=1",
                "Cómo puedo acceder al expediente: se admite el pedido de información."),
        Passage("1", "Dictamen 1", "a", None, 2, "https://example.org/1#page=2",
                "La constancia se entrega por escrito."),
        Passage("2", "Dictamen 2", "b", None, 1, "https://example.org/2#page=1",
                "Acceder al expediente de otro trámite."),
        Passage("3", "Dictamen 3", "c", None, 1, "https://example.org/3#page=1",
                "Acceder a otro trámite administrativo."),
    ]
    with closing(QdrantClient(":memory:")) as database:
        lexical = Index(database)
        lexical.publish(passages)
        dense = DenseIndex(database, embed, size=2)
        dense.prepare(lexical.alias)
        index = Index(database, dense=dense, expand_terms=False)
        initial = index.search(question, limit=3, expand=False)
        assert {p["document_id"] for p in initial} == {"1", "2", "3"}
        assert any(p["document_id"] == "1" for p in initial[:2])
        expanded = index.search(question, limit=3)
        assert expanded[:2] == initial[:2]
        assert (expanded[2]["document_id"], expanded[2]["page"], expanded[2]["revision"]) == ("1", 2, "a")
