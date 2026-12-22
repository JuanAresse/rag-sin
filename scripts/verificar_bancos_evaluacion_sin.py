"""Comprueba la integridad documental de los bancos de evaluación sin ejecutar consultas."""

import gzip
import json
import re
import sys
import unicodedata
from collections import Counter
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rag_sin.evaluacion_v4 import estratos_banco, sha256_normalizado  # noqa: E402

DATA = ROOT / "docs" / "datos"
BANKS = ROOT / "docs" / "evaluacion-bancos"
CATEGORIES = ("ley", "decreto", "resolución", "disposición", "dictamen")
V4_RESULTS = ("respuesta_con_evidencia", "evidencia_insuficiente", "fuera_de_alcance")
V4_FIELDS = (
    "id", "categoria", "pregunta", "resultado_esperado", "contenido_minimo",
    "evidencia_faltante", "habilidades", "evidencia_requerida", "evidencia_parcial",
)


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
    manifest = read(BANKS / f"manifiesto{suffix}.json")
    bank_path = BANKS / f"banco-final{suffix}.json"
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
        previous_bank = BANKS / ("banco-final.json" if version == 2 else "banco-final-v2.json")
        assert manifest["sha256_banco_previo"] == digest(previous_bank)
        development_questions.update(normalize(row["pregunta"]) for row in read(previous_bank)["casos"])
        if version == 3:
            first_bank = BANKS / "banco-final.json"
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
    print(f"Banco abierto: {expected_respondibles} respondibles y 20 insuficiencias; cinco categorías.")
    print("Desarrollo: 80 regresiones y 13 insuficiencias históricas.")
    print("Huella SHA-256 y referencias documentales verificadas:", manifest["sha256_banco"])


def _anchors_from(refs):
    anchors = set()
    if isinstance(refs, list):
        for ref in refs:
            if isinstance(ref, dict) and isinstance(ref.get("ancla_de_control"), str):
                text = normalize(ref["ancla_de_control"])
                if text:
                    anchors.add(text)
    return anchors


def previous_material_v4(registry, history):
    """Preguntas y anclas normalizadas de todos los bancos previos y desarrollo."""

    questions = set()
    anchors = set()

    def add_case(case):
        question = case.get("pregunta")
        if isinstance(question, str) and question.strip():
            questions.add(normalize(question))
        for key in ("evidencia_requerida", "evidencia_parcial", "evidencia", "evidencia_alternativa",
                    "reemplazo_evidencia"):
            anchors.update(_anchors_from(case.get(key)))

    for name in ("banco-final.json", "banco-final-v2.json", "banco-final-v3.json"):
        path = BANKS / name
        if path.exists():
            for case in read(path).get("casos", []):
                add_case(case)
    for case in history.values():
        add_case(case)
    for change in registry.get("reanotaciones", {}).values():
        ancla = change.get("ancla")
        if isinstance(ancla, str) and ancla.strip():
            anchors.add(normalize(ancla))
        add_case(change)
    for path in sorted(DATA.glob("evaluacion-hibrida*.json")):
        for case in read(path).get("casos", []):
            add_case(case)
    development = DATA / "evaluacion-recuperacion-v2-dev.json"
    if development.exists():
        for case in read(development).get("casos", []):
            add_case(case)
    return questions, anchors


def _validate_v4_refs(refs, case_id, pages, documents, previous_anchors, anchors_v4):
    if not isinstance(refs, list):
        raise ValueError(f"Referencias inválidas en {case_id}")
    for reference in refs:
        if not isinstance(reference, dict):
            raise ValueError(f"Referencia inválida en {case_id}")
        anchor = reference.get("ancla_de_control")
        if isinstance(anchor, str) and anchor.strip():
            text = normalize(anchor)
            if text in previous_anchors:
                raise ValueError(f"Ancla repetida de bancos previos en {case_id}")
            if text in anchors_v4:
                raise ValueError(f"Ancla duplicada dentro del banco v4 en {case_id}")
            anchors_v4.add(text)
        try:
            check_reference(reference, pages, documents)
        except (AssertionError, KeyError, TypeError, AttributeError):
            raise ValueError(f"Ancla inválida en {case_id}") from None


def verificar_banco_v4(banco_path):
    """Verifica offline un banco holdout v4 y devuelve (banco, resumen) sin exponer preguntas."""

    path = Path(banco_path)
    bank = read(path)
    registry_path = DATA / "registro-evaluacion-desarrollo-sin.json"
    manifest_path = BANKS / "manifiesto-v3.json"
    snapshot_path = DATA / "corpus-cierre-sin.json.gz"
    registry = read(registry_path)
    manifest = read(manifest_path)
    if digest(registry_path) != manifest["sha256_registro_desarrollo"]:
        raise ValueError("El registro de desarrollo no coincide con el manifiesto")
    revision = registry["revision_corpus"]
    snapshot_sha = manifest["sha256_instantanea"]
    if digest(snapshot_path) != snapshot_sha:
        raise ValueError("La instantánea documental no coincide con el manifiesto")
    with gzip.open(snapshot_path, "rt", encoding="utf-8") as file:
        snapshot = json.load(file)
    pages = {(row["documento"], row["pagina"]): row for row in snapshot["paginas"]}
    documents = {row["documento"]: row for row in snapshot["inventario"]}
    history = historical_cases(registry)
    if bank.get("revision_corpus") != revision:
        raise ValueError("La revisión de corpus del banco v4 no coincide con la instantánea")
    if bank.get("sha256_instantanea") != snapshot_sha:
        raise ValueError("El SHA-256 de la instantánea del banco v4 no coincide con la instantánea")
    previous_questions, previous_anchors = previous_material_v4(registry, history)
    cases = bank.get("casos")
    if not isinstance(cases, list):
        raise ValueError("El banco v4 no contiene una lista 'casos'")
    total = len(cases)
    if not 54 <= total <= 60:
        raise ValueError(f"El banco v4 debe tener entre 54 y 60 casos; tiene {total}")
    ids = set()
    questions = set()
    anchors_v4 = set()
    counts = Counter()
    for case in cases:
        if not isinstance(case, dict):
            raise ValueError("Caso v4 inválido")
        case_id = case.get("id")
        if not isinstance(case_id, str) or not re.fullmatch(r"v4-\d{2}", case_id):
            raise ValueError("Id de caso v4 inválido; se espera v4-XX")
        if case_id in ids:
            raise ValueError(f"Id duplicado en el banco v4: {case_id}")
        ids.add(case_id)
        for field in V4_FIELDS:
            if field not in case:
                raise ValueError(f"Falta el campo '{field}' en {case_id}")
        resultado = case["resultado_esperado"]
        if resultado not in V4_RESULTS:
            raise ValueError(f"resultado_esperado inválido en {case_id}")
        categoria = case["categoria"]
        if resultado == "fuera_de_alcance":
            if categoria != "fuera_de_alcance":
                raise ValueError(f"Categoría inválida para fuera de alcance en {case_id}")
        elif categoria not in CATEGORIES:
            raise ValueError(f"Categoría inválida en {case_id}")
        question = case["pregunta"]
        if not isinstance(question, str) or not question.strip():
            raise ValueError(f"Pregunta vacía en {case_id}")
        normalized = normalize(question)
        if normalized in questions:
            raise ValueError(f"Pregunta duplicada en el banco v4: {case_id}")
        if normalized in previous_questions:
            raise ValueError(f"Pregunta repetida de bancos previos en {case_id}")
        questions.add(normalized)
        habilidades = case["habilidades"]
        if (not isinstance(habilidades, list) or not habilidades
                or any(not isinstance(skill, str) or not skill.strip() for skill in habilidades)
                or len(set(habilidades)) != len(habilidades)):
            raise ValueError(f"Habilidades inválidas en {case_id}")
        required = case["evidencia_requerida"]
        partial = case["evidencia_parcial"]
        if not isinstance(required, list) or not isinstance(partial, list):
            raise ValueError(f"Evidencias inválidas en {case_id}")
        if resultado == "respuesta_con_evidencia":
            if not isinstance(case["contenido_minimo"], str) or not case["contenido_minimo"].strip():
                raise ValueError(f"contenido_minimo inválido en {case_id}")
            if case["evidencia_faltante"] is not None:
                raise ValueError(f"evidencia_faltante debe ser null en {case_id}")
            if not required:
                raise ValueError(f"El respondible {case_id} requiere evidencia_requerida")
            _validate_v4_refs(required, case_id, pages, documents, previous_anchors, anchors_v4)
            _validate_v4_refs(partial, case_id, pages, documents, previous_anchors, anchors_v4)
            counts[("respuesta_con_evidencia", categoria)] += 1
        elif resultado == "evidencia_insuficiente":
            if case["contenido_minimo"] is not None:
                raise ValueError(f"contenido_minimo debe ser null en {case_id}")
            if not isinstance(case["evidencia_faltante"], str) or not case["evidencia_faltante"].strip():
                raise ValueError(f"evidencia_faltante inválida en {case_id}")
            if required:
                raise ValueError(f"evidencia_requerida debe estar vacía en {case_id}")
            if not partial:
                raise ValueError(f"La insuficiencia {case_id} requiere evidencia_parcial")
            _validate_v4_refs(partial, case_id, pages, documents, previous_anchors, anchors_v4)
            counts[("evidencia_insuficiente", categoria)] += 1
        else:
            if case["contenido_minimo"] is not None or case["evidencia_faltante"] is not None:
                raise ValueError(f"Campos incoherentes para fuera de alcance en {case_id}")
            if required or partial:
                raise ValueError(f"Fuera de alcance sin anclas en {case_id}")
            justificacion = case.get("justificacion")
            if not isinstance(justificacion, str) or not justificacion.strip():
                raise ValueError(f"Falta justificacion en fuera de alcance {case_id}")
            if habilidades != ["fuera_de_alcance"]:
                raise ValueError(f"Habilidades inválidas para fuera de alcance en {case_id}")
            counts[("fuera_de_alcance", "fuera_de_alcance")] += 1
    by_category = {
        category: (counts[("respuesta_con_evidencia", category)],
                   counts[("evidencia_insuficiente", category)])
        for category in CATEGORIES
    }
    respondibles = sum(pair[0] for pair in by_category.values())
    insuficiencias = sum(pair[1] for pair in by_category.values())
    fuera = counts[("fuera_de_alcance", "fuera_de_alcance")]
    if respondibles < 30:
        raise ValueError(f"El banco v4 requiere al menos 30 respondibles; tiene {respondibles}")
    if insuficiencias < 16:
        raise ValueError(f"El banco v4 requiere al menos 16 insuficiencias; tiene {insuficiencias}")
    if fuera < 6:
        raise ValueError(f"El banco v4 requiere al menos 6 fuera de alcance; tiene {fuera}")
    for category, (resp_count, ins_count) in by_category.items():
        if resp_count < 6:
            raise ValueError(f"El banco v4 requiere al menos 6 respondibles de {category}; tiene {resp_count}")
        if ins_count < 3:
            raise ValueError(f"El banco v4 requiere al menos 3 insuficiencias de {category}; tiene {ins_count}")
    estratos = estratos_banco(bank)
    resumen = {
        "total": total,
        "respondibles": respondibles,
        "insuficiencias": insuficiencias,
        "fuera_de_alcance": fuera,
        "estratos": estratos,
        "por_categoria_resultado": estratos["por_categoria_resultado"],
        "por_habilidad": estratos["por_habilidad"],
        "sha256_banco": sha256_normalizado(path),
        "revision_corpus": bank["revision_corpus"],
        "sha256_instantanea": bank["sha256_instantanea"],
    }
    return bank, resumen


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", type=int, choices=[1, 2, 3, 4], default=1)
    parser.add_argument("--banco", type=Path, help="Ruta externa del banco holdout v4")
    args = parser.parse_args()
    if args.version == 4:
        if args.banco is None:
            parser.error("--version 4 requiere --banco <ruta>")
        _, resumen_v4 = verificar_banco_v4(args.banco)
        print(f"Banco holdout v4 verificado: {resumen_v4['total']} casos "
              f"({resumen_v4['respondibles']} respondibles, {resumen_v4['insuficiencias']} insuficiencias, "
              f"{resumen_v4['fuera_de_alcance']} fuera de alcance).")
        print("Huella SHA-256 verificada:", resumen_v4["sha256_banco"])
    else:
        main(args.version)
