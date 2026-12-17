import gzip
import json
from hashlib import sha256
from pathlib import Path

from rag_sin.corpus import Document, cache_path, passages, write_atomic


DATA = Path(__file__).parents[1] / "docs" / "datos"


def test_cierre_publica_evidencia_cotejada_y_preserva_prosa_normativa(tmp_path):
    snapshot = json.loads(gzip.decompress((DATA / "corpus-cierre-sin.json.gz").read_bytes()))
    documents = {row["documento"]: Document.from_record(row["manifiesto"]) for row in snapshot["inventario"]}
    selected = {("104779-163321", 3), ("12396", 13), ("14385", 44)}
    for row in snapshot["paginas"]:
        identity = row["documento"], row["pagina"]
        if identity in selected:
            target = cache_path(tmp_path, documents[identity[0]], 200, 7000, identity[1])
            write_atomic(target, json.dumps(row["extraccion"], ensure_ascii=False).encode())

    forestry = passages([documents["104779-163321"]], tmp_path, pages={3})
    assert any(chunk.kind == "tabla" and "Desde 1.001 a 2.500 Has." in chunk.text and "1%" in chunk.text for chunk in forestry)
    assert not any(chunk.kind != "tabla" and "desde 1.001 a 2.500" in chunk.text.casefold() for chunk in forestry)

    statute = passages([documents["12396"]], tmp_path, pages={13})
    assert any(chunk.article == "29" and "13.500.000" in chunk.text for chunk in statute)

    budget = passages([documents["14385"]], tmp_path, pages={44})
    assert any(chunk.kind == "tabla" and "VALOR AGREGADO" in chunk.text
               and "Administración Central, origen nacional" in chunk.text
               and "2.418.917.714.000" in chunk.text for chunk in budget)
    assert not any("2 615 058.205.000" in chunk.text for chunk in budget)


def test_cierre_snapshot_vincula_registros_y_fichas_del_corpus():
    snapshot = json.loads(gzip.decompress((DATA / "corpus-cierre-sin.json.gz").read_bytes()))

    assert len(snapshot["inventario"]) == 61
    assert len({(row["documento"], row["pagina"]) for row in snapshot["paginas"]}) == 1502
    assert all(row["ficha"] and row["sha256"] == row["revision_documental"] for row in snapshot["inventario"])
    official = [row for row in snapshot["inventario"] if row["fuente"] == "SIN"]
    assert len(official) == 60 and len({row["ficha_id"] for row in official}) == 49
    assert all(row["observacion_ficha"]["estado"] == "accesible" for row in official)
    for filename, expected in snapshot["registros_sha256"].items():
        assert sha256((DATA / filename).read_bytes()).hexdigest() == expected
