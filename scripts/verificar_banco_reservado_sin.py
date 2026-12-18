"""Comprueba la integridad documental del banco reservado sin ejecutar consultas."""

from collections import Counter
from hashlib import sha256
import gzip
import json
from pathlib import Path
import unicodedata


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "docs" / "datos"
RESERVED = ROOT / "docs" / "evaluacion-reservada"
CATEGORIES = ("ley", "decreto", "resolución", "disposición", "dictamen")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path):
    data = path.read_bytes()
    if path.suffix == ".json":
        data = data.replace(b"\r\n", b"\n")
    return sha256(data).hexdigest()


def normalize(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def check_reference(reference, pages, documents):
    document = reference["documento"]
    number = reference["pagina_pdf"]
    page = pages[document, number]
    assert reference["pdf_sha256"] == page["pdf_sha256"]
    assert reference["enlace"] == documents[document]["catalogo"]["url"] + f"#page={number}"
    if "celda" in reference:
        matches = check_cell(reference["celda"], page)
        assert reference["registro_cotejo"] in {row["registro"] for row in matches}
    else:
        assert reference["ubicacion"].strip()
        assert normalize(reference["ancla_de_control"]) in normalize(page["extraccion"]["transcription"])


def check_cell(cell, page):
    expected = cell["fila"], cell["columna"], cell["valor"]
    matches = [
        row for row in page["cotejo"]["verificados"]
        if (row["fila_pdf"], row["columna_pdf"], row["valor_pdf"]) == expected
    ]
    assert matches, (page["documento"], page["pagina"], expected)
    return matches


def historical_cases(registry):
    history = {}
    counts = Counter()
    for source in registry["fuentes"]:
        path = DATA / source["archivo"]
        assert digest(path) == source["sha256"], path
        bank = read(path)
        rows = bank.get("preguntas", bank.get("casos"))
        expected_ids = {"regresiones": [], "insuficiencias": []}
        for row in rows:
            inadequate = (
                row.get("resultado_esperado") == "evidencia_insuficiente"
                or row.get("tipo") in ("faltante", "abstención")
                or row.get("clase") == "faltante"
            )
            group = "insuficiencias" if inadequate else "regresiones"
            expected_ids[group].append(row["id"])
            assert row["id"] not in history
            history[row["id"]] = row
        for group, ids in expected_ids.items():
            assert source[group] == ids, (path, group)
            counts[group] += len(ids)
    assert counts == {"regresiones": 80, "insuficiencias": 13}
    return history


def main(version=1):
    if not __debug__:
        raise RuntimeError("La verificación exige ejecutar Python sin optimizaciones (-O).")
    suffix = "" if version == 1 else f"-v{version}"
    manifest = read(RESERVED / f"manifiesto{suffix}.json")
    bank_path = RESERVED / f"banco-final{suffix}.json"
    registry_path = DATA / "registro-evaluacion-desarrollo-sin.json"
    snapshot_path = DATA / "corpus-cierre-sin.json.gz"
    for key, path in (
        ("sha256_banco", bank_path),
        ("sha256_registro_desarrollo", registry_path),
        ("sha256_instantanea", snapshot_path),
    ):
        assert manifest[key] == digest(path), path

    bank = read(bank_path)
    registry = read(registry_path)
    assert manifest["revision_corpus"] == bank["revision_corpus"] == registry["revision_corpus"]
    assert manifest["sha256_instantanea"] == bank["sha256_instantanea"]
    with gzip.open(snapshot_path, "rt", encoding="utf-8") as file:
        snapshot = json.load(file)
    pages = {(row["documento"], row["pagina"]): row for row in snapshot["paginas"]}
    documents = {row["documento"]: row for row in snapshot["inventario"]}
    history = historical_cases(registry)

    for case_id, change in registry["reanotaciones"].items():
        assert case_id in history and change["motivo"].strip()
        if "celda" in change:
            cell = change["celda"]
            check_cell(cell, pages[cell["documento"], cell["pagina_pdf"]])
        if "reemplazo_evidencia" in change:
            for reference in change["reemplazo_evidencia"]:
                text = pages[reference["documento"], reference["pagina_pdf"]]["extraccion"]["transcription"]
                assert all(normalize(term) in normalize(text) for term in reference["terminos"])

    development_questions = {normalize(row["pregunta"]) for row in history.values()}
    for path in DATA.glob("evaluacion-hibrida*.json"):
        development_questions.update(normalize(row["pregunta"]) for row in read(path)["casos"])
    if version >= 2:
        previous_bank = RESERVED / ("banco-final.json" if version == 2 else "banco-final-v2.json")
        assert manifest["sha256_banco_previo"] == digest(previous_bank)
        development_questions.update(normalize(row["pregunta"]) for row in read(previous_bank)["casos"])
        if version == 3:
            first_bank = RESERVED / "banco-final.json"
            assert manifest["sha256_banco_v1"] == digest(first_bank)
            development_questions.update(normalize(row["pregunta"]) for row in read(first_bank)["casos"])
        development_result = DATA / "evaluacion-recuperacion-v2-dev.json"
        if development_result.exists():
            development_questions.update(normalize(row["pregunta"]) for row in read(development_result)["casos"])

    cases = bank["casos"]
    expected_respondibles = 0 if version == 3 else 40
    total = expected_respondibles + 20
    assert len(cases) == len({case["id"] for case in cases}) == total
    questions = {normalize(case["pregunta"]) for case in cases}
    assert len(questions) == total and not questions & development_questions
    expected = {
        (category, status): count
        for category in CATEGORIES
        for status, count in (("respuesta_con_evidencia", expected_respondibles // 5),
                              ("evidencia_insuficiente", 4))
        if count
    }
    assert Counter((case["categoria"], case["resultado_esperado"]) for case in cases) == expected
    for case in cases:
        assert case["pregunta"].strip() and case["habilidades"]
        if case["resultado_esperado"] == "respuesta_con_evidencia":
            assert case["contenido_minimo"].strip() and case["evidencia_requerida"]
            assert case["evidencia_faltante"] is None
            references = case["evidencia_requerida"]
        else:
            assert case["evidencia_faltante"].strip()
            assert not case["evidencia_requerida"] and case["contenido_minimo"] is None
            references = case["evidencia_parcial"]
            assert references
        for reference in references:
            check_reference(reference, pages, documents)
    assert (manifest["respondibles"], manifest["insuficiencias"]) == (expected_respondibles, 20)
    assert (manifest["regresiones"], manifest["insuficiencias_historicas"]) == (80, 13)
    print(f"Banco final: {expected_respondibles} respondibles y 20 insuficiencias; cinco categorías.")
    print("Desarrollo: 80 regresiones y 13 insuficiencias históricas.")
    print("Huella SHA-256 y referencias documentales verificadas:", manifest["sha256_banco"])


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", type=int, choices=[1, 2, 3], default=1)
    main(parser.parse_args().version)
