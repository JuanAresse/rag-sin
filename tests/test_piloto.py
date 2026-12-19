import json
from dataclasses import replace
from hashlib import sha256
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from qdrant_client import QdrantClient

from rag_sin.api import create_app
from rag_sin.corpus import Document, cache_path, ingest, passages
from rag_sin.index import Index
from rag_sin.providers import FLASH, ProviderError


def fixture_pdf(workspace: Path, page_count: int = 2) -> Document:
    path = workspace / "ley.pdf"
    writer = PdfWriter()
    for _ in range(page_count):
        writer.add_blank_page(600, 800)
    writer.write(path)
    return Document(
        "14500", "Ley 14.500", "https://example.org/ley.pdf", sha256(path.read_bytes()).hexdigest(),
        page_count, path.name, "modificatoria", 1, page_count,
    )


def test_planilla_escaneada_usa_su_propia_extraccion_y_pagina(tmp_path):
    doc = replace(fixture_pdf(tmp_path, 1), role="anexo", ocr_profile="tesseract-spa-220")
    old = tmp_path / doc.sha256 / doc.ocr_profile / "0001.json"
    old.parent.mkdir(parents=True)
    row = dict(page=1, pdf_sha256=doc.sha256, model=doc.ocr_profile,
               transcription="Planilla de gastos de capital", tables_html=[])
    old.write_text(json.dumps(row), encoding="utf-8")
    target = cache_path(tmp_path, doc, 200, 7000, 1)
    target.parent.mkdir(parents=True)
    target.write_text(json.dumps(row), encoding="utf-8")

    with pytest.raises(ValueError, match="Falta una extracción válida"):
        passages([doc], tmp_path)

    row["model"] = FLASH
    target.write_text(json.dumps(row), encoding="utf-8")
    chunk, = passages([doc], tmp_path)
    assert chunk.kind == "adjunto"
    assert chunk.url == doc.url + "#page=1"
    assert chunk.revision == doc.sha256


@pytest.fixture
def qdrant():
    client = QdrantClient(":memory:")
    yield client
    client.close()


def test_retry_and_cited_query(tmp_path, qdrant):
    document = fixture_pdf(tmp_path)
    calls = []
    cache = tmp_path / "cache"

    def extract(image, _limit):
        calls.append(image)
        if calls == [b"1", b"2"]:
            raise ProviderError("Respuesta truncada")
        if image == b"1":
            return {"transcription": "ARTÍCULO 1. Créase el juzgado de Gobernador Crespo.", "tables_html": []}, {}
        return {"transcription": "La sede estará en esa localidad.\nARTÍCULO 2. Comuníquese.", "tables_html": []}, {}

    def render(_pdf, page, _dpi):
        return str(page).encode()

    with httpx.Client() as session:
        first = ingest([document], tmp_path, cache, session, extract, render=render)
        assert first["pendientes"] == 1
        with pytest.raises(ValueError, match="Falta una extracción válida de 14500, página 2"):
            passages([document], cache)
        second = ingest([document], tmp_path, cache, session, extract, render=render)
    assert [row["estado"] for row in second["paginas"]] == ["reutilizada", "extraida"]
    assert calls == [b"1", b"2", b"2"]

    index = Index(qdrant)
    chunks = passages([document], cache)
    assert any(chunk.page == 2 and chunk.article == "1" and "sede" in chunk.text for chunk in chunks)
    published = index.publish(chunks)
    assert published["pasajes"] == 3
    assert index.publish(chunks)["reutilizada"]

    def answer(_question, evidence):
        chosen = next(row for row in evidence if row["pagina_pdf"] == 1)
        return {"estado": "completa", "afirmaciones": [
            {"texto": "La norma crea un juzgado en Gobernador Crespo.", "evidencias": [chosen["id"]]}
        ]}

    with TestClient(create_app(index, answer)) as client:
        reply = client.post("/consultas", json={"pregunta": "¿Qué dispuso la Ley 14.500 sobre Gobernador Crespo?"})
    assert reply.status_code == 200, reply.text
    citation = reply.json()["afirmaciones"][0]["citas"][0]
    assert citation["norma"] == "Ley 14.500"
    assert citation["articulo"] == "1"
    assert citation["pagina_pdf"] == 1
    assert citation["url"] == "https://example.org/ley.pdf#page=1"


def test_missing_index_returns_503(qdrant):
    with TestClient(create_app(Index(qdrant), lambda *_: {})) as client:
        response = client.post("/consultas", json={"pregunta": "¿Dónde tiene sede?"})
    assert response.status_code == 503


def test_unknown_citation_becomes_an_abstention(qdrant):
    from rag_sin.corpus import Passage

    index = Index(qdrant)
    index.publish([
        Passage("14500", "Ley 14.500", "revision", "1", 1, "https://example.org/ley.pdf#page=1", "La ley dispone la creación del juzgado.")
    ])
    response = {"estado": "completa", "afirmaciones": [{"texto": "Abrió ayer.", "evidencias": ["P99"]}]}
    with TestClient(create_app(index, lambda *_: response)) as client:
        reply = client.post("/consultas", json={"pregunta": "¿Cuándo abrió el juzgado?"})
        blank = client.post("/consultas", json={"pregunta": "  "})
    assert reply.status_code == 200
    assert reply.json()["estado"] == "abstencion"
    assert reply.json()["afirmaciones"] == []
    assert reply.json()["evidencia_faltante"]
    assert blank.status_code == 422


@pytest.mark.parametrize("empty_tables", [
    [],
    ["<table><tr><td></td></tr></table>"],
    ["<table><tr><td>&nbsp;</td></tr></table>"],
])
def test_cache_corruption_and_unverified_blank_are_recoverable(tmp_path, empty_tables):
    from io import BytesIO

    from PIL import Image

    from rag_sin.corpus import cache_path

    document = fixture_pdf(tmp_path)
    cache = tmp_path / "cache"
    destination = cache_path(cache, document, 200, 7000, 1)
    destination.parent.mkdir(parents=True)
    destination.write_text("{", encoding="utf-8")

    def png(shade):
        stream = BytesIO()
        Image.new("L", (3, 3), shade).save(stream, format="PNG")
        return stream.getvalue()

    def render(_pdf, page, _dpi):
        return png(20 if page == 1 else 255)

    with httpx.Client() as client:
        def empty(*_):
            return {"transcription": "", "tables_html": empty_tables}, {}

        first = ingest([document], tmp_path, cache, client, empty, render=render)
        assert [p["estado"] for p in first["paginas"]] == ["pendiente", "extraida"]

        def text(*_):
            return {"transcription": "ARTÍCULO 1. Créase el juzgado.", "tables_html": []}, {}

        second = ingest([document], tmp_path, cache, client, text, render=render)
    assert [p["estado"] for p in second["paginas"]] == ["extraida", "reutilizada"]
    assert len(passages([document], cache)) == 1


def test_demo_index_preserves_full_index_and_exact_reference(qdrant):
    from rag_sin.corpus import Passage
    from rag_sin.index import DEMO_ALIAS

    def item(doc, norm, article, text):
        return Passage(doc, norm, "revision", article, 1, "https://example.org/ley.pdf#page=1", text)

    exact = item("14500", "Ley 14.500", "7", "Gobernador Crespo es sede del Distrito 25.")
    distractors = [item("11111", "Ley 11.111", str(n), f"Ley 14500 artículo 7 referencia {n}.")
                   for n in range(11, 18)]
    promoted = Index(qdrant)
    promoted.publish([exact, *distractors])
    Index(qdrant, alias=DEMO_ALIAS).publish(distractors)
    for variant in ("Ley 14500", "Ley 14.500", "Ley N.º 14500", "Ley Nro. 14500", "Ley Núm. 14500"):
        found = promoted.search(f"¿Qué dice la {variant} en su artículo 7?")
        assert found[0]["document_id"] == "14500", variant
    assert all(p["document_id"] == "11111"
               for p in Index(qdrant, alias=DEMO_ALIAS).search("Ley 14500 artículo 7"))


def test_repeated_header_is_not_an_article_continuation(tmp_path):
    document = fixture_pdf(tmp_path)
    cache = tmp_path / "cache"
    texts = {
        b"1": "Expediente de la ley\nCámara de Senadores\nARTÍCULO 1. Texto inicial.\nPág. 1",
        b"2": "Expediente de la ley\nCámara de Senadores\nContinuación de la regla.\nARTÍCULO 2. Texto nuevo.",
    }
    with httpx.Client() as client:
        ingest(
            [document], tmp_path, cache, client, lambda page, _: ({"transcription": texts[page], "tables_html": []}, {}),
            render=lambda _path, page, _dpi: str(page).encode(),
        )
    chunks = passages([document], cache)
    assert all("Expediente" not in p.text and "Cámara" not in p.text for p in chunks)
    assert any(p.article == "1" and p.page == 2 and "Continuación" in p.text for p in chunks)


def test_model_free_search_handles_spelling_variations(qdrant):
    from rag_sin.corpus import Passage

    index = Index(qdrant)
    passages = [
        Passage("1", "Ley 10.001", "rev", "1", 1, "https://example.org/1", "Gobernador Crespo"),
        Passage("2", "Ley 10.002", "rev", "1", 1, "https://example.org/2", "Cañada Rosquín"),
    ]
    index.publish(passages)
    found = index.search("Gobernadr Crespo")
    assert found[0]["document_id"] == "1"
    assert index.search("¿...?!") == []
    collection = qdrant.get_collection(index.alias).config.params
    assert not collection.vectors
    assert set(collection.sparse_vectors) == {"lexica", "trigramas"}


def test_old_index_rebuilds_from_existing_passages(qdrant):
    from qdrant_client import models

    from rag_sin.corpus import Passage
    from rag_sin.index import ALIAS

    qdrant.create_collection("old", vectors_config=models.VectorParams(size=2, distance=models.Distance.COSINE))
    qdrant.update_collection_aliases([
        models.CreateAliasOperation(create_alias=models.CreateAlias(collection_name="old", alias_name=ALIAS))
    ])
    index = Index(qdrant)
    with TestClient(create_app(index, lambda *_: pytest.fail("no debe invocar el modelo"))) as client:
        response = client.post("/consultas", json={"pregunta": "¿Dónde tiene sede?"})
    assert response.status_code == 503
    assert "reconstruirse" in response.json()["detail"]
    index.publish([Passage(
        "14500", "Ley 14.500", "rev", "1", 1, "https://example.org/ley.pdf#page=1",
        "El juzgado está en Gobernador Crespo.",
    )])
    assert index.search("Gobernador Crespo")[0]["document_id"] == "14500"
    assert qdrant.collection_exists("old")


def test_exact_search_distinguishes_law_from_decree(qdrant):
    from rag_sin.corpus import Passage

    index = Index(qdrant)
    index.publish([
        Passage("ley", "Ley 14.500", "rev", "7", 1, "https://example.org/l",
                "Decreto 14.500 artículo 7. Decreto 14.500 artículo 7."),
        Passage("decreto", "Decreto 14.500", "rev", "7", 1, "https://example.org/d",
                "Regla sobre protocolo en oficinas."),
    ])
    assert index.search("¿Qué dice el Decreto 14.500 artículo 7?", limit=2)[0]["document_id"] == "decreto"


@pytest.mark.parametrize("question", [
    "¿Cuánto vale una hamburguesa en McDonald's?",
    "¿Cómo se cocina una hamburguesa?",
    "¿Quién ganó el Mundial de 2022?",
])
def test_clear_outside_question_is_redirected_without_retrieval_or_model(qdrant, question):
    with TestClient(create_app(Index(qdrant), lambda *_: pytest.fail("no debe invocar el modelo"))) as client:
        response = client.post("/consultas", json={"pregunta": question})
    assert response.status_code == 200
    result = response.json()
    assert result["tipo"] == "fuera_de_alcance"
    assert result["mensaje"] == "No puedo responder eso. Haceme una pregunta sobre la documentación."
    assert result["estado"] == "abstencion"
    assert result["pasajes_recuperados"] == []


def test_inventory_lists_actual_index_and_scanned_pages_without_model(tmp_path, qdrant):
    from PIL import Image

    from rag_sin.corpus import Passage, document_catalog

    scan_path = tmp_path / "escaneo.pdf"
    Image.new("RGB", (160, 220), "white").save(scan_path, format="PDF")
    scan = Document("escaneo", "Ley escaneada", "https://example.org/escaneo.pdf",
                    sha256(scan_path.read_bytes()).hexdigest(), 1, scan_path.name, "norma", 1, 1)
    other = fixture_pdf(tmp_path)
    index = Index(qdrant)
    index.publish(
        [Passage(scan.id, scan.title, scan.sha256, "1", 1, scan.url + "#page=1", "Texto extraído.")],
        document_catalog([scan, other], tmp_path),
    )

    with TestClient(create_app(index, lambda *_: pytest.fail("no debe invocar el modelo"))) as client:
        inventory = client.post("/consultas", json={"pregunta": "¿Qué documentos tenés en tu base?"}).json()
        scanned = client.post("/consultas", json={"pregunta": "¿Qué documentos tienes escaneados?"}).json()

    assert inventory["tipo"] == scanned["tipo"] == "inventario"
    assert {item["documento"] for item in inventory["documentos"]} == {"escaneo", "14500"}
    assert [item["documento"] for item in scanned["documentos"]] == ["escaneo"]
    assert scanned["documentos"][0]["paginas_escaneadas"] == [1]
    assert scanned["documentos"][0]["url"] == "https://example.org/escaneo.pdf"
    assert scanned["pasajes_recuperados"] == []


def test_inventory_can_be_queried_before_indexing(qdrant):
    with TestClient(create_app(Index(qdrant), lambda *_: pytest.fail("no debe invocar el modelo"))) as client:
        response = client.post("/consultas", json={"pregunta": "¿Qué hay en tu base?"})
    assert response.status_code == 200
    result = response.json()
    assert result["tipo"] == "inventario"
    assert result["documentos"] == []
    assert "aún no tiene documentos" in result["mensaje"]


@pytest.mark.parametrize("published", [True, False])
def test_ambiguous_outside_intent_uses_only_the_model_classification(qdrant, published):
    from rag_sin.corpus import Passage

    index = Index(qdrant)
    if published:
        index.publish([Passage("1", "Ley 1", "rev", "1", 1, "https://example.org/l",
                               "La jurisdicción del tribunal es San Justo.")])
    calls = []

    def answer(question, evidence):
        calls.append(question)
        return {"estado": "fuera_de_alcance", "afirmaciones": [], "evidencia_faltante": None}

    with TestClient(create_app(index, answer)) as client:
        result = client.post("/consultas", json={"pregunta": "¿Cómo se cambia una cuerda de guitarra?"}).json()
    assert len(calls) == 1
    assert result["tipo"] == "fuera_de_alcance"
    assert result["pasajes_recuperados"] == []


@pytest.mark.parametrize("question", [
    "¿Cuánto cuesta la tasa para habilitar un local de hamburguesas según la ordenanza?",
    "¿Qué documentos tiene que presentar el solicitante ante la municipalidad?",
    "¿Son válidas las firmas escaneadas en un trámite municipal?",
    "¿Son válidos los documentos escaneados?",
])
def test_legal_food_or_document_requirements_remain_normative(qdrant, question):
    from rag_sin.corpus import Passage

    index = Index(qdrant)
    index.publish([Passage("1", "Ordenanza de habilitación", "rev", "1", 1, "https://example.org/l",
                           "Tasa de habilitación, firmas y documentos escaneados que debe presentar el solicitante.")])

    def answer(_question, _evidence):
        return {"estado": "abstencion", "afirmaciones": [],
                "evidencia_faltante": "Falta el anexo tarifario o el listado de requisitos."}

    with TestClient(create_app(index, answer)) as client:
        result = client.post("/consultas", json={"pregunta": question}).json()
    assert result["tipo"] == "normativa"
    assert result["estado"] == "abstencion"
    assert result["pasajes_recuperados"]
    assert result["evidencia_faltante"]


def test_inventory_filters_scan_status_and_named_norm(qdrant):
    from rag_sin.corpus import IndexedDocument

    index = Index(qdrant)
    index.publish([], [
        IndexedDocument("1", "Ley 1", "r", "https://example.org/1", 1, [1], [1], []),
        IndexedDocument("2", "Ley 2", "r", "https://example.org/2", 1, [1], [], []),
        IndexedDocument("3", "Ley 3", "r", "https://example.org/3", 1, [1], [], [1]),
    ])

    with TestClient(create_app(index, lambda *_: pytest.fail("no debe invocar el modelo"))) as client:
        def query(question):
            response = client.post("/consultas", json={"pregunta": question})
            assert response.status_code == 200
            result = response.json()
            assert result["tipo"] == "inventario"
            return result

        all_documents = query("¿Cuántos documentos hay?")
        digital = query("¿Qué documentos no están escaneados?")
        named = query("¿Cuántas páginas escaneadas tiene la Ley 2?")
        missing = query("¿Cuántas páginas escaneadas tiene la Ley 4?")
        chatbot_inventory = query("¿Qué documentos tiene el RAG?")

    assert all_documents == chatbot_inventory
    assert len(all_documents["documentos"]) == 3
    assert [item["documento"] for item in digital["documentos"]] == ["2"]
    assert [item["documento"] for item in named["documentos"]] == ["2"]
    assert "0 páginas" in named["mensaje"]
    assert missing["documentos"] == []


def test_scan_detection_combines_tiles_and_marks_mixed_pages_unknown():
    from types import SimpleNamespace

    from rag_sin.corpus import _page_kind

    tiles = [
        {"x0": 0, "x1": 50, "top": 0, "bottom": 100},
        {"x0": 50, "x1": 100, "top": 0, "bottom": 100},
    ]
    page = SimpleNamespace(bbox=(0, 0, 100, 100), width=100, height=100, images=tiles, chars=[])
    assert _page_kind(page) == "escaneada"
    page.chars = [{"text": "Texto encima del fondo"}]
    assert _page_kind(page) == "sin_clasificar"
    page.images = [tiles[0], tiles[0]]
    assert _page_kind(page) == "digital"


@pytest.mark.parametrize("reference", [
    "texto ordenado hasta la Ley 20",
    "texto ordenado de la Ley 10 actualizado hasta la Ley 20",
    "texto ordenado de la Ley N.º 10 actualizado hasta la Ley N.º 20",
])
def test_versioned_article_query_prefers_the_consolidated_text(qdrant, reference):
    from rag_sin.corpus import Passage

    index = Index(qdrant)
    index.publish([
        Passage("20", "Ley 20", "r1", "6", 3, "https://example.org/20#page=3",
                "Artículo 6. Comuníquese al Poder Ejecutivo."),
        Passage("10-to-20", "Ley 10, texto ordenado actualizado hasta la Ley 20", "r2", "6", 8,
                "https://example.org/10#page=8", "Artículo 6. Las circunscripciones judiciales son cinco."),
    ])

    def answer(_question, evidence):
        assert evidence[0]["documento"] == "10-to-20"
        return {"estado": "completa", "afirmaciones": [
            {"texto": "Cinco circunscripciones.", "evidencias": [evidence[0]["id"]]},
        ]}

    with TestClient(create_app(index, answer)) as client:
        response = client.post("/consultas", json={
            "pregunta": f"¿En cuántas circunscripciones se divide la provincia según el artículo 6 del {reference}?",
        })
    assert response.status_code == 200
    assert response.json()["afirmaciones"][0]["citas"][0]["pagina_pdf"] == 8


@pytest.mark.parametrize(("last_page", "qualification"), [(2, ""), (3, ", que modifica la Ley 10.160")])
def test_high_ranked_continuation_brings_its_article_opening(tmp_path, qdrant, last_page, qualification):
    from rag_sin.corpus import Passage

    document = fixture_pdf(tmp_path, last_page)
    cache = tmp_path / "cache"
    texts = {
        b"1": "ARTÍCULO 13. Modifícase el artículo 78 de la Ley 10160.",
        str(last_page).encode(): "Los jueces de Distrito Judicial N° 18 y Distrito Judicial N° 25 se suplen automáticamente entre sí.",
    }
    if last_page == 3:
        texts[b"2"] = "Las actuaciones se registrarán según el reglamento."
    with httpx.Client() as client:
        ingest([document], tmp_path, cache, client,
               lambda page, _: ({"transcription": texts[page], "tables_html": []}, {}),
               render=lambda _path, page, _dpi: str(page).encode())

    chunks = passages([document], cache)
    distractions = [
        Passage(str(n), f"Ley {n}", "rev", "5", 1, "https://example.org/other#page=1",
                f"Cómo se reemplazan los jueces de los distritos 18 y 25. Licencia {n}.")
        for n in range(20, 28)
    ]
    index = Index(qdrant)
    index.publish([*chunks, *distractions])

    def answer(_question, evidence):
        linked = [row for row in evidence if row["documento"] == document.id]
        assert len(evidence) <= 5
        assert {1, last_page} <= {row["pagina_pdf"] for row in linked}
        linked = [row for row in linked if row["pagina_pdf"] in {1, last_page}]
        return {"estado": "completa", "afirmaciones": [
            {"texto": "El artículo 13 regula la suplencia recíproca.",
             "evidencias": [row["id"] for row in linked]},
        ]}

    with TestClient(create_app(index, answer)) as client:
        response = client.post("/consultas", json={
            "pregunta": f"¿Cómo se reemplazan los jueces de los distritos 18 y 25 según la Ley 14.500{qualification}?",
        })
    assert response.status_code == 200
    assert {c["pagina_pdf"] for c in response.json()["afirmaciones"][0]["citas"]} == {1, last_page}


@pytest.mark.parametrize("mixed", [False, True])
def test_promulgation_page_does_not_inherit_the_laws_last_article(tmp_path, qdrant, mixed):
    document = fixture_pdf(tmp_path, page_count=3)
    cache = tmp_path / "cache"
    attached = "Provincia de Santa Fe - Poder Ejecutivo\nNúmero: DEC-2026-0001\nPromúlgase la Ley 14.500."
    texts = {
        b"1": "ARTÍCULO 13. Modifícase la competencia territorial.",
        b"2": ("ARTÍCULO 16. Comuníquese al Poder Ejecutivo.\n" if mixed else "") + attached,
        b"3": "ARTÍCULO 2. Regístrese el decreto y archívese.",
    }
    with httpx.Client() as client:
        ingest([document], tmp_path, cache, client,
               lambda page, _: ({"transcription": texts[page], "tables_html": []}, {}),
               render=lambda _path, page, _dpi: str(page).encode())

    index = Index(qdrant)
    index.publish(passages([document], cache))
    with TestClient(create_app(index, lambda *_: {
        "estado": "abstencion", "afirmaciones": [], "evidencia_faltante": "Sin fecha visible.",
    })) as client:
        response = client.post("/consultas", json={"pregunta": "¿Qué decreto promulgó la Ley 14.500?"})

    evidence = response.json()["pasajes_recuperados"]
    decree, = [row for row in evidence if "Promúlgase" in row["fragmento"]]
    sequel, = [row for row in evidence if row["pagina_pdf"] == 3]
    assert decree["pagina_pdf"] == 2 and decree["articulo"] is None
    assert "Provincia de Santa Fe - Poder Ejecutivo" in decree["fragmento"]
    assert sequel["articulo"] is None
    if mixed:
        assert any(row["articulo"] == "16" and row["pagina_pdf"] == 2 for row in evidence)


def test_primary_decree_keeps_its_own_article(tmp_path, qdrant):
    from dataclasses import replace

    document = replace(fixture_pdf(tmp_path), title="Decreto 123")
    cache = tmp_path / "cache"
    texts = {
        b"1": "DECRETO N° 123\nARTÍCULO 1. Amplíase el horario de atención.",
        b"2": "ARTÍCULO 2. Notifíquese al organismo.",
    }
    with httpx.Client() as client:
        ingest([document], tmp_path, cache, client,
               lambda page, _: ({"transcription": texts[page], "tables_html": []}, {}),
               render=lambda _path, page, _dpi: str(page).encode())

    index = Index(qdrant)
    index.publish(passages([document], cache))
    with TestClient(create_app(index, lambda *_: {
        "estado": "abstencion", "afirmaciones": [], "evidencia_faltante": "Horario exacto.",
    })) as client:
        response = client.post("/consultas", json={"pregunta": "¿Qué dice el artículo 1 del Decreto 123?"})
    assert response.json()["pasajes_recuperados"][0]["articulo"] == "1"


def test_explicit_single_law_scope_ignores_conflicting_earlier_version(qdrant):
    from rag_sin.corpus import Passage

    index = Index(qdrant)
    index.publish([
        Passage("20", "Ley 20", "new", "6", 2, "https://example.org/20#page=2",
                "El Distrito N° 18 comprende el Circuito N° 27 y tiene sede en San Justo."),
        Passage("10-to-15", "Ley 10, texto ordenado hasta la Ley 15", "old", "5", 7,
                "https://example.org/10#page=7",
                "El Distrito N° 18 comprende los Circuitos N° 27 y N° 38 y tiene sede en San Justo."),
    ])

    def answer(_question, evidence):
        assert [item["documento"] for item in evidence] == ["20"]
        return {"estado": "completa", "afirmaciones": [
            {"texto": "Circuito 27 con sede en San Justo.", "evidencias": [evidence[0]["id"]]},
        ]}

    with TestClient(create_app(index, answer)) as client:
        response = client.post("/consultas", json={
            "pregunta": "Según la Ley 20, ¿qué circuito comprende el Distrito 18 y dónde tiene sede?",
        })
    assert response.status_code == 200
    assert response.json()["afirmaciones"][0]["citas"][0]["pagina_pdf"] == 2


def test_partial_model_response_without_supported_claims_preserves_the_missing_source(qdrant):
    from rag_sin.corpus import Passage

    index = Index(qdrant)
    index.publish([Passage("1", "Ley 1", "r", "2", 1, "https://example.org/ley#page=1",
                           "La ley fija el presupuesto provincial para el ejercicio 2025.")])
    reason = "Falta el informe oficial de ejecución presupuestaria de 2025."
    with TestClient(create_app(index, lambda *_: {
        "estado": "parcial", "afirmaciones": [], "evidencia_faltante": reason,
    })) as client:
        response = client.post("/consultas", json={
            "pregunta": "¿Cuánto se ejecutó efectivamente del presupuesto según la Ley 1?",
        })

    assert response.status_code == 200
    result = response.json()
    assert result["estado"] == "abstencion"
    assert result["afirmaciones"] == []
    assert result["evidencia_faltante"] == reason


def test_shared_article_comparison_recovers_each_law_with_intervening_sources(qdrant):
    from rag_sin.corpus import Passage

    index = Index(qdrant)
    comparisons = [
        Passage("12396", "Ley 12.396", "a", "1", 1, "https://example.org/12396#page=1",
                "Se autorizan $100 para el ejercicio 2005."),
        Passage("14385", "Ley 14.385", "b", "1", 1, "https://example.org/14385#page=1",
                "Se autorizan $200 para el ejercicio 2025."),
    ]
    distractors = [
        Passage(str(n), f"Ley {n}", "r", "9", 2, f"https://example.org/{n}#page=2",
                f"El gasto total fijado por ejercicio en pesos nominales. Fondo {n}.")
        for n in range(13000, 13026)
    ]
    index.publish(comparisons + distractors)

    def answer(_question, evidence):
        relevant = [p for p in evidence if p["documento"] in {"12396", "14385"}]
        assert {p["documento"] for p in relevant} == {"12396", "14385"}
        return {"estado": "completa", "afirmaciones": [
            {"texto": "Los créditos autorizados fueron 100 y 200 pesos.",
             "evidencias": [p["id"] for p in relevant]},
        ]}

    with TestClient(create_app(index, answer)) as client:
        result = client.post("/consultas", json={
            "pregunta": "Compará el gasto total fijado en el artículo 1 de las leyes N.º 12.396 y N.º 14.385 por ejercicio, en pesos nominales.",
        })

    assert result.status_code == 200
    assert {row["documento"] for row in result.json()["afirmaciones"][0]["citas"]} == {"12396", "14385"}


def test_ordinal_article_citation_uses_the_heading_on_the_page(tmp_path, qdrant):
    doc = fixture_pdf(tmp_path)
    cache = tmp_path / "cache"
    text = {
        b"1": "ARTÍCULO 2. La comisión saliente presenta su informe.",
        b"2": "La designación se comunica.\nARTÍCULO 3º.- Emplácese a presentar el acta en sesenta días.",
    }
    with httpx.Client() as client:
        ingest([doc], tmp_path, cache, client,
               lambda page, _: ({"transcription":text[page], "tables_html":[]}, {}),
               render=lambda _path,page,_dpi: str(page).encode())
    index = Index(qdrant)
    index.publish(passages([doc],cache))
    def answer(_, evidence):
        match = next(p for p in evidence if "sesenta días" in p["fragmento"])
        return {"estado":"completa","afirmaciones":[{"texto":"Sesenta días.", "evidencias":[match["id"]]}]}
    with TestClient(create_app(index,answer)) as client:
        response=client.post("/consultas",json={"pregunta":"¿En qué plazo se presenta el acta?"})
    assert response.json()["afirmaciones"][0]["citas"][0]["articulo"] == "3"


def test_disposition_number_without_padding_retrieves_its_order(qdrant):
    from rag_sin.corpus import Passage

    index=Index(qdrant)
    desired=Passage("a","Disposición 0815/2026","r","2",2,"https://example.org/a#page=2",
                    "Adjudicar la provisión por la suma mensual de 300 pesos.")
    distractors=[Passage(str(n),f"Disposición {n}/2026","r","1",1,f"https://example.org/{n}#page=1",
                         f"Monto mensual de la contratación de dispensadores adjudicada: {n} pesos.")
                 for n in range(901,928)]
    index.publish([desired,*distractors])
    def answer(_, evidence):
        assert evidence[0]["documento"] == "a"
        return {"estado":"completa","afirmaciones":[{"texto":"300 pesos.", "evidencias":[evidence[0]["id"]]}]}
    with TestClient(create_app(index,answer)) as client:
        response=client.post("/consultas",json={"pregunta":"¿Cuál fue el monto mensual de la contratación de dispensadores adjudicada por la Disposición 815/2026?"})
    assert response.status_code == 200


def test_numbered_disposition_selects_the_requested_year(qdrant):
    from rag_sin.corpus import Passage

    index = Index(qdrant)
    index.publish([
        Passage("old", "Disposición 0012/2025", "old", "2", 1, "https://example.org/old#page=1",
                "La adjudicación de dispensadores fija el monto mensual por contrato."),
        Passage("new", "Disposición 12/2026", "new", "2", 1, "https://example.org/new#page=1",
                "Se establece un importe mensual de trescientos pesos."),
    ])
    def answer(_, evidence):
        assert {p["documento"] for p in evidence} == {"new"}
        return {"estado":"completa","afirmaciones":[{"texto":"Trescientos pesos.","evidencias":["P1"]}]}
    with TestClient(create_app(index, answer)) as client:
        response = client.post("/consultas", json={
            "pregunta":"¿Qué monto mensual fijó el artículo 2 de la Disposición 12/2026?"
        })
    assert response.status_code == 200


@pytest.mark.parametrize("question", [
    "En el Pliego Único adjunto al Decreto 0287/2026, ¿qué documentos encabezan la lista de la cláusula 3.2.5?",
    "¿Qué documentos enumera la cláusula 3.2.5 del Decreto 0287/2026?",
    "Enumerame los documentos de la cláusula 3.2.5 del Decreto 0287/2026.",
])
def test_pliego_clause_is_a_normative_question_and_recovers_the_clause(qdrant, question):
    from rag_sin.corpus import Passage

    index = Index(qdrant)
    index.publish([
        Passage("pliego", "Decreto 0287/2026 — Pliego Único", "r", None, 10,
                "https://example.org/pliego#page=10", "3.2.5. Documentos de la oferta. Garantía y personería."),
        *[Passage("pliego", "Decreto 0287/2026 — Pliego Único", "r", None, n,
                  f"https://example.org/pliego#page={n}", f"Tres documentos encabezan la lista del apéndice {n}.")
          for n in range(20,47)],
    ])
    def answer(_, evidence):
        assert evidence[0]["pagina_pdf"] == 10
        return {"estado":"completa","afirmaciones":[{"texto":"Garantía y personería.","evidencias":["P1"]}]}
    with TestClient(create_app(index,answer)) as client:
        response=client.post("/consultas",json={
            "pregunta":question
        })
    result=response.json()
    assert result["tipo"]=="normativa"
    assert result["afirmaciones"][0]["citas"][0]["pagina_pdf"]==10


def test_text_ordered_seat_question_keeps_the_requested_circuit_evidence(qdrant):
    from rag_sin.corpus import Passage

    title="Ley 10.160, texto ordenado hasta la Ley 14.418"
    index=Index(qdrant)
    index.publish([
        Passage("base",title,"r","4",6,"https://example.org/base#page=6",
                "Circuito Nº 38: Con sede en la localidad de Gobernador Crespo."),
        *[Passage("base",title,"r",str(n),n,f"https://example.org/base#page={n}",
                  f"En el texto ordenado, el Circuito Judicial {n} tenía sede en esta unidad judicial.")
          for n in range(40,68)],
    ])
    def answer(_, evidence):
        assert evidence[0]["pagina_pdf"]==6
        return {"estado":"completa","afirmaciones":[{"texto":"Gobernador Crespo.","evidencias":["P1"]}]}
    with TestClient(create_app(index,answer)) as client:
        response=client.post("/consultas",json={
            "pregunta":"En el texto ordenado hasta la Ley 14.418, ¿dónde tenía sede el Circuito Judicial 38?"
        })
    assert response.status_code == 200


def test_numbered_clause_respects_the_requested_consolidated_version(qdrant):
    from rag_sin.corpus import Passage

    index=Index(qdrant)
    index.publish([Passage(id_,title,id_,None,1,"https://example.org/ley#page=1",text) for id_,title,text in [
        ("correcta","Ley 10.160, texto ordenado hasta la Ley 14.418","3.2.5. Requiere un formulario."),
        ("anterior","Ley 10.160, texto ordenado hasta la Ley 14.000","3.2.5. Enumera documentos de acreditación y trámite."),
        ("otra","Ley 999, texto ordenado hasta la Ley 14.418","3.2.5. Enumera documentos del expediente."),
    ]])
    evidence=index.search(
        "¿Qué documentos pide la cláusula 3.2.5 del texto ordenado de la Ley 10.160 hasta la Ley 14.418?"
    )
    assert [p["document_id"] for p in evidence] == ["correcta"]


def test_multi_source_question_recovers_the_singular_dictamen_conclusion(qdrant):
    from rag_sin.corpus import Passage

    index = Index(qdrant)
    same_opinion = [
        Passage("opinion", "Dictamen 001/2013", "r", None, n, f"https://example.org/opinion#page={n}",
                f"Contestar preguntas alcanza para rechazar una solicitud escrita como pregunta. Antecedente {n}.")
        for n in range(20,45)
    ]
    index.publish([
        Passage("decreto", "Decreto 0692/2009", "r", "13", 7, "https://example.org/decreto#page=7",
                "ARTÍCULO 13. No existe obligación de contestar preguntas."),
        Passage("opinion", "Dictamen 001/2013", "r", None, 6, "https://example.org/opinion#page=6",
                "III- CONCLUSION\nLa respuesta debe constar en información pública existente."),
        *same_opinion,
    ])
    evidence = index.search(
        "Según el artículo 13 del Decreto 0692/2009 y el Dictamen 001/2013, "
        "¿la regla de no contestar preguntas alcanza para rechazar una solicitud escrita como pregunta? "
        "¿Qué tiene que comprobar el organismo?"
    )
    assert ("decreto",7) in {(p["document_id"],p["page"]) for p in evidence}
    assert ("opinion",6) in {(p["document_id"],p["page"]) for p in evidence}
