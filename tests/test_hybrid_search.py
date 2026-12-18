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


def test_multistage_recovers_each_explicit_norm_with_its_year_and_keeps_budget():
    passages = [
        Passage(str(i), "Decreto 22/2024", "a", str(i), 1, f"https://example.org/{i}#page=1",
                "Habilitación del juzgado, publicación y funcionamiento.") for i in range(1, 7)
    ] + [
        Passage("old", "Decreto 22/2023", "b", "1", 1, "https://example.org/old#page=1", "Publicación del juzgado."),
        Passage("other", "Resolución 33/2024", "c", "1", 1, "https://example.org/other#page=1", "Puesta en funcionamiento."),
    ]
    with closing(QdrantClient(":memory:")) as client:
        index = Index(client)
        index.publish(passages)
        hits = index.search_multistage("Compará el Decreto 22/2024 y la Resolución 33/2024 sobre el juzgado")
        assert len(hits) <= 5
        assert {hit["norma_referencia"] for hit in hits} == {"decreto:22", "resolucion:33"}
        assert all(hit["document_id"] != "old" for hit in hits)


def test_multistage_follows_a_documented_relation_with_the_referenced_year():
    passages = [
        Passage("act", "Ley 100", "a", "1", 1, "https://example.org/act#page=1",
                "Se reglamenta el régimen establecido por el Decreto 22/2024."),
        Passage("target", "Decreto 22/2024", "b", "1", 1, "https://example.org/target#page=1",
                "El régimen comprende las oficinas de atención."),
        Passage("wrong", "Decreto 22/2023", "c", "1", 1, "https://example.org/wrong#page=1",
                "Reglamentación del régimen de la Ley 100."),
    ]
    with closing(QdrantClient(":memory:")) as client:
        index = Index(client)
        index.publish(passages)
        hits = index.search_multistage("Según la Ley 100, ¿qué régimen reglamenta?", limit=2)
        assert {hit["document_id"] for hit in hits} == {"act", "target"}
        assert all(hit["url"].endswith("#page=1") for hit in hits)
        assert len(index.search_multistage("Según la Ley 100, ¿qué régimen reglamenta?", limit=2,
                                           max_searches=1)) <= 2


def test_multistage_distinguishes_same_act_number_in_different_years():
    passages = [
        Passage(str(i), "Decreto 22/2024", "a", str(i), 1, f"https://example.org/{i}#page=1",
                "Régimen de publicación del juzgado.") for i in range(1, 7)
    ] + [
        Passage("old", "Decreto 22/2023", "b", "1", 1, "https://example.org/old#page=1",
                "Habilitación del juzgado."),
    ]
    with closing(QdrantClient(":memory:")) as client:
        index = Index(client)
        index.publish(passages)
        hits = index.search_multistage("Compará el Decreto 22/2024 y el Decreto 22/2023 sobre el juzgado")
        assert {row["norma_anio"] for row in hits} == {2023, 2024}


def test_api_recupera_el_acto_referenciado_y_conserva_su_cita():
    passages = [
        Passage("act", "Ley 100", "a", "1", 1, "https://example.org/act#page=1",
                "Se reglamenta el régimen establecido por el Decreto 22/2024."),
        Passage("target", "Decreto 22/2024", "b", "1", 2, "https://example.org/target#page=2",
                "El régimen comprende las oficinas de atención."),
    ]
    with closing(QdrantClient(":memory:")) as client:
        index = Index(client)
        index.publish(passages)
        def answer(question, evidence):
            references = [row["id"] for row in evidence if row["documento"] in {"act", "target"}]
            return {"estado": "completa", "afirmaciones": [
                {"texto": "El régimen comprende las oficinas de atención.", "evidencias": references}],
                "evidencia_faltante": None}
        with TestClient(api.create_app(index, answer)) as http:
            response = http.post("/consultas", json={"pregunta": "Según la Ley 100, ¿qué régimen reglamenta?"})
        assert response.status_code == 200
        result = response.json()
        assert any(row["documento"] == "target" and row["pagina_pdf"] == 2
                   and row["url"].endswith("#page=2") for row in result["pasajes_recuperados"])


def test_multistage_busca_evidencia_temporal_en_la_norma_solicitada():
    passages = [
        Passage(str(i), "Ley 100", "a", str(i), 1, f"https://example.org/{i}#page=1",
                "Publicación del régimen de habilitación del juzgado.") for i in range(1, 6)
    ] + [
        Passage("valid", "Ley 100", "b", "6", 2, "https://example.org/valid#page=2",
                "La vigencia se iniciará el día indicado en el decreto reglamentario."),
        Passage("different", "Ley 200", "c", "1", 1, "https://example.org/different#page=1",
                "La vigencia de la Ley 200 será inmediata."),
    ]
    with closing(QdrantClient(":memory:")) as client:
        index = Index(client)
        index.publish(passages)
        trace = []
        hits = index.search_multistage("Según la Ley 100, ¿cuál es su fecha de publicación y vigencia?",
                                       limit=3, trace=trace)
        assert any(row["document_id"] == "valid" for row in hits)
        assert all(row["document_id"] != "different" for row in hits)
        assert len(trace) <= 3
        assert len(hits) <= 3

def test_multistage_prioritizes_conclusion_of_repeatedly_retrieved_dictamen():
    question = "¿A quién debía comunicarse formalmente el dictamen sobre el expediente de previsión?"
    passages = [
        Passage("opinion", "Dictamen 17/2024", "a", None, page,
                f"https://example.org/opinion#page={page}",
                "Dictamen sobre el expediente de previsión. Comunicación formal del expediente.")
        for page in range(1, 8)
    ] + [
        Passage("opinion", "Dictamen 17/2024", "a", None, 8,
                "https://example.org/opinion#page=8",
                "III- CONCLUSIONES\nNotifíquese a la Caja de Previsión."),
        Passage("another", "Dictamen 16/2024", "b", None, 1,
                "https://example.org/another#page=1",
                "CONCLUSIONES\nNotifíquese al organismo municipal."),
    ]
    with closing(QdrantClient(":memory:")) as client:
        index = Index(client)
        index.publish(passages)
        assert not any(row["page"] == 8 for row in index.search(question))
        hits = index.search_multistage(question)
        assert len(hits) <= 5
        assert any(row["document_id"] == "opinion" and row["page"] == 8
                   and row["url"].endswith("#page=8") for row in hits)
