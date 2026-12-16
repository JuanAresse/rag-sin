from contextlib import closing
from pathlib import Path

import httpx
import pytest
from qdrant_client import QdrantClient

from rag_sin.corpus import cache_path, ingest, manifest, passages, write_atomic
from rag_sin.index import Index


def test_anexo_digital_recupera_pagina_fisica_y_revision(tmp_path):
    doc, = manifest(Path("docs/datos/lote-sin-tanda-02.json"), None)
    if not Path(doc.local_pdf).exists():
        pytest.skip("Requiere el original oficial del anexo")
    native = (f'{{"pdf_sha256":"{doc.sha256}","page":10,"model":"pypdf-6",'
              '"transcription":"Caché histórica", "tables_html":[]}').encode()
    write_atomic(tmp_path / doc.sha256 / "pypdf-6" / "0010.json", native)
    target = cache_path(tmp_path, doc, 200, 7000, 10)
    write_atomic(target, native)
    with pytest.raises(ValueError, match="Falta una extracción válida"):
        passages([doc], tmp_path, pages={10})

    requested = []

    def extract(image, limit):
        requested.append((image, limit))
        return {"transcription": "ARTÍCULO 4. ID Ciudadana y Domicilio Digital.", "tables_html": []}, {}

    with httpx.Client() as client:
        report = ingest([doc], Path.cwd(), tmp_path, client, extract, pages={10},
                        render=lambda _path, page, _dpi: f"página {page}".encode())
    assert report["pendientes"] == 0
    assert requested == [("página 10".encode(), 7000)]
    chunks = passages([doc], tmp_path, pages={10})
    with closing(QdrantClient(":memory:")) as db:
        index = Index(db)
        index.publish(chunks)
        hits = index.search("Artículo 4 de la Resolución 0036/2026, ID Ciudadana y Domicilio Digital")
    assert any(hit["url"] == doc.url + "#page=10" and hit["revision"] == doc.sha256
               and "Domicilio Digital" in hit["text"] for hit in hits)


def test_anexo_conserva_las_firmas_devueltas_por_deepseek(tmp_path):
    documents = manifest(Path("docs/datos/lote-sin-tanda-03.json"), None)
    doc = next(document for document in documents if document.id == "334579-1639840")
    if not Path(doc.local_pdf).exists():
        pytest.skip("Requiere el original oficial del anexo")

    def extract(_image, _limit):
        return {"transcription": "Firma digital\nAdministración Provincial de Impuestos\nFirma digital\nTimbó",
                "tables_html": []}, {}

    with httpx.Client() as client:
        report = ingest([doc], Path.cwd(), tmp_path, client, extract, pages={277}, render=lambda *_: b"page")
    assert report["pendientes"] == 0
    chunks = passages([doc], tmp_path, pages={277})

    assert len(chunks) == 1
    assert chunks[0].url == doc.url + "#page=277"
    assert chunks[0].revision == doc.sha256
    assert chunks[0].text.count("Firma digital") == 2
    assert "Administración Provincial de Impuestos" in chunks[0].text
    assert "Timbó" in chunks[0].text

