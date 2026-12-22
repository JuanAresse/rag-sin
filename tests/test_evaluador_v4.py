import copy
import gzip
import json
import re
from contextlib import closing
from functools import lru_cache
from pathlib import Path

import pytest
from qdrant_client import QdrantClient

from rag_sin.corpus import Passage
from rag_sin.evaluacion_v4 import (
    CLAVES_REANUDACION_V4,
    ErrorCorrida,
    ErrorPreregistro,
    abstencion_correcta,
    construir_reporte_v4,
    dependencias_entorno,
    detalle_error,
    estratos_banco,
    fuera_de_alcance_ok,
    hashes_bancos_previos,
    juicio_estricto_ok,
    metricas_v4,
    motivos_degradada_v4,
    planificar_reanudacion_v4,
    respondible_completa_y_respaldada,
    sha256_normalizado,
    verificar_preregistro,
)
from rag_sin.index import Index, published_collection
from rag_sin.juez import HASH_PROMPT, RUBRICA_VERSION, hash_prompt
from rag_sin.providers import ANSWER_PROMPT, Budget, BudgetLimits, FakeProvider, ProviderConfig
from rag_sin.reporte import generar_markdown_v4
from scripts import evaluar_respuestas_sin as evaluator
from scripts import verificar_bancos_evaluacion_sin as verifier

ROOT = Path(__file__).resolve().parents[1]
COMMIT = "1" * 40
COLECCION = "sin_judicial_fc6504b8a67a5cc9311bce2c"
RATES = (0.003, 0.15, 0.6)
PASSAGE_TEXT = (
    "La ley sintética v4 establece el texto sintético de la cláusula sintética sobre "
    "ley decreto resolución disposición dictamen y la constancia ausente de categoría."
)


def _config_fake(monkeypatch, *, fixtures=None):
    monkeypatch.setenv("SIN_PROVIDER", "fake")
    for name in (
        "OPENCODE_API_KEY", "DEEPSEEK_API_KEY", "SIN_GENERATION_MODEL", "SIN_JUDGE_MODEL",
        "SIN_MODEL_RATES", "SIN_FAKE_FIXTURES", "SIN_BUDGET_MAX_CALLS", "SIN_BUDGET_MAX_TOKENS",
        "SIN_BUDGET_MAX_USD", "SIN_BUDGET_MAX_SECONDS",
    ):
        monkeypatch.delenv(name, raising=False)
    if fixtures is not None:
        monkeypatch.setenv("SIN_FAKE_FIXTURES", str(fixtures))
    return ProviderConfig.from_env()


def _index_en_memoria(db, text=PASSAGE_TEXT):
    index = Index(db)
    index.publish([Passage(
        "1", "Ley sintética", "rev", "1", 1, "https://example.org/l#page=1", text,
    )])
    return index, published_collection(db, index.alias)


@lru_cache(maxsize=1)
def _synthetic_bank():
    registry = verifier.read(verifier.DATA / "registro-evaluacion-desarrollo-sin.json")
    history = verifier.historical_cases(registry)
    _, previous_anchors = verifier.previous_material_v4(registry, history)
    manifest = verifier.read(verifier.BANKS / "manifiesto-v3.json")
    with gzip.open(verifier.DATA / "corpus-cierre-sin.json.gz", "rt", encoding="utf-8") as file:
        snapshot = json.load(file)
    documents = {row["documento"]: row for row in snapshot["inventario"]}
    pool = []
    seen = set()
    for page in snapshot["paginas"]:
        text = (page.get("extraccion") or {}).get("transcription") or ""
        words = text.split()
        if len(words) < 16:
            continue
        for start in range(0, min(len(words) - 12, 280), 17):
            chunk = " ".join(words[start:start + 12])
            norm = verifier.normalize(chunk)
            if len(norm) < 30 or norm in previous_anchors or norm in seen:
                continue
            if not re.search(r"[A-Za-zÁÉÍÓÚÑáéíóúñ]{4}", chunk):
                continue
            seen.add(norm)
            pool.append((page, documents[page["documento"]], chunk))
            break
        if len(pool) >= 60:
            break
    assert len(pool) >= 50

    def ref(entry):
        page, doc, anchor = entry
        return {
            "documento": page["documento"],
            "pagina_pdf": page["pagina"],
            "ubicacion": "Síntesis de prueba",
            "ancla_de_control": anchor,
            "pdf_sha256": page["pdf_sha256"],
            "enlace": doc["catalogo"]["url"] + f"#page={page['pagina']}",
        }

    categories = verifier.CATEGORIES
    skills = (
        "paráfrasis", "comparación entre normas", "cifras tabulares cotejadas",
        "temporalidad/versión", "referencia entre normas/artículos",
    )
    cases = []
    cursor = 0
    for i in range(30):
        category = categories[i % 5]
        num = len(cases) + 1
        cases.append({
            "id": f"v4-{num:02d}",
            "categoria": category,
            "pregunta": f"¿Qué establece el texto sintético v4-{num:02d} sobre la categoría {category}?",
            "resultado_esperado": "respuesta_con_evidencia",
            "contenido_minimo": f"Contenido mínimo sintético para v4-{num:02d}.",
            "evidencia_faltante": None,
            "habilidades": [skills[i % len(skills)]],
            "evidencia_requerida": [ref(pool[cursor])],
            "evidencia_parcial": [],
        })
        cursor += 1
    for i in range(20):
        category = categories[i % 5]
        num = len(cases) + 1
        cases.append({
            "id": f"v4-{num:02d}",
            "categoria": category,
            "pregunta": f"¿Cuál es la constancia sintética ausente v4-{num:02d} para {category}?",
            "resultado_esperado": "evidencia_insuficiente",
            "contenido_minimo": None,
            "evidencia_faltante": f"Falta constancia sintética v4-{num:02d}.",
            "habilidades": ["insuficiencia", "ejecución efectiva ausente"],
            "evidencia_requerida": [],
            "evidencia_parcial": [ref(pool[cursor])],
        })
        cursor += 1
    for _ in range(6):
        num = len(cases) + 1
        cases.append({
            "id": f"v4-{num:02d}",
            "categoria": "fuera_de_alcance",
            "pregunta": f"¿Cuál es la receta de la pizza sintética v4-{num:02d}?",
            "resultado_esperado": "fuera_de_alcance",
            "contenido_minimo": None,
            "evidencia_faltante": None,
            "habilidades": ["fuera_de_alcance"],
            "evidencia_requerida": [],
            "evidencia_parcial": [],
            "justificacion": "Consulta gastronómica ajena al dominio normativo.",
        })
    return {
        "revision_corpus": registry["revision_corpus"],
        "sha256_instantanea": manifest["sha256_instantanea"],
        "casos": cases,
    }


def synthetic_bank():
    return copy.deepcopy(_synthetic_bank())


def write_bank(path: Path, bank=None):
    data = bank if bank is not None else synthetic_bank()
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data


def base_preregistro(bank_path: Path, bank=None, **overrides):
    data = bank if bank is not None else synthetic_bank()
    preregistro = {
        "version": 1,
        "fecha_utc": "2026-12-21T12:00:00Z",
        "banco_sha256": sha256_normalizado(bank_path),
        "n": len(data["casos"]),
        "estratos": estratos_banco(data),
        "revision_corpus": data["revision_corpus"],
        "sha256_instantanea": data["sha256_instantanea"],
        "commit": COMMIT,
        "coleccion": COLECCION,
        "proveedor": "fake",
        "modelos": {"generador": "deepseek-v4.1-flash", "juez": "claude-haiku-5-5"},
        "prompts": {
            "generador_sha256": hash_prompt(ANSWER_PROMPT),
            "juez_sha256": HASH_PROMPT,
            "juez_rubrica_version": RUBRICA_VERSION,
        },
        "configuracion": {
            "presupuesto_pasajes": 5, "max_busquedas": 4, "hibrida": True, "reintentos_juez": 2,
        },
        "tarifas": {
            "fuente": "prueba sintética",
            "fecha": "2026-12-21",
            "modelos": {
                "deepseek-v4.1-flash": {
                    "input_usd_per_million": 0.15, "output_usd_per_million": 0.6,
                },
                "claude-haiku-5-5": {
                    "input_usd_per_million": 0.1, "output_usd_per_million": 0.5,
                },
            },
        },
        "metricas": {
            "primaria": "proporción de casos con juez correcta sobre N",
            "secundarias": [
                "respondibles completa y respaldada", "recuperación top-5",
                "insuficiencias correctas con respaldo íntegro", "fuera de alcance sin inventar",
            ],
        },
        "bancos_previos_sha256": hashes_bancos_previos(),
        "declaracion_ceguera": "Banco sintético redactado sin ejecutar recuperación ni generación.",
    }
    preregistro.update(overrides)
    return preregistro


def verify_kwargs(bank_path: Path, **overrides):
    kwargs = {
        "banco_sha256": sha256_normalizado(bank_path),
        "commit_actual": COMMIT,
        "limpio": True,
        "coleccion_fisica": COLECCION,
        "proveedor": "fake",
        "modelos": {"generador": "deepseek-v4.1-flash", "juez": "claude-haiku-5-5"},
        "prompts": {
            "generador_sha256": hash_prompt(ANSWER_PROMPT),
            "juez_sha256": HASH_PROMPT,
            "juez_rubrica_version": RUBRICA_VERSION,
        },
    }
    kwargs.update(overrides)
    return kwargs


def write_preregistro(path: Path, preregistro):
    path.write_text(json.dumps(preregistro, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def extra_outside_cases(start=57, count=1):
    cases = []
    for offset in range(count):
        num = start + offset
        cases.append({
            "id": f"v4-{num:02d}",
            "categoria": "fuera_de_alcance",
            "pregunta": f"¿Cuál es la receta de la pizza sintética v4-{num:02d}?",
            "resultado_esperado": "fuera_de_alcance",
            "contenido_minimo": None,
            "evidencia_faltante": None,
            "habilidades": ["fuera_de_alcance"],
            "evidencia_requerida": [],
            "evidencia_parcial": [],
            "justificacion": "Consulta gastronómica ajena al dominio normativo.",
        })
    return cases


# ---------------------------------------------------------------------------
# Verificador offline del banco v4
# ---------------------------------------------------------------------------


def test_verificador_v4_valida_banco_sintetico_y_resume_sin_preguntas(tmp_path, capsys):
    bank = synthetic_bank()
    path = tmp_path / "banco-v4.json"
    write_bank(path, bank)
    loaded, resumen = verifier.verificar_banco_v4(path)
    assert loaded == bank
    assert resumen["total"] == 56
    assert (resumen["respondibles"], resumen["insuficiencias"], resumen["fuera_de_alcance"]) == (30, 20, 6)
    assert resumen["estratos"]["por_categoria_resultado"]["ley|respuesta_con_evidencia"] == 6
    assert resumen["estratos"]["por_categoria_resultado"]["fuera_de_alcance|fuera_de_alcance"] == 6
    assert resumen["por_habilidad"]["paráfrasis"] == 6
    assert resumen["por_habilidad"]["ejecución efectiva ausente"] == 20
    assert resumen["por_habilidad"]["fuera_de_alcance"] == 6
    assert resumen["revision_corpus"] == bank["revision_corpus"]
    assert resumen["sha256_instantanea"] == bank["sha256_instantanea"]
    assert resumen["sha256_banco"] == sha256_normalizado(path)
    texto = json.dumps(resumen, ensure_ascii=False)
    assert all(case["pregunta"] not in texto for case in bank["casos"])
    assert all(ref["ancla_de_control"] not in texto
               for case in bank["casos"] for ref in case["evidencia_requerida"])
    assert capsys.readouterr().out == ""


def _write_copy(tmp_path, name, bank):
    path = tmp_path / name
    write_bank(path, bank)
    return path


@pytest.mark.parametrize("mutacion, patron", [
    ("quitar_caso", "entre 54 y 60"),
    ("respondible_de_menos", "al menos 30 respondibles"),
    ("familia_respondible", "6 respondibles de decreto"),
    ("insuficiencias_de_menos", "al menos 16 insuficiencias"),
    ("familia_insuficiencia", "3 insuficiencias de dictamen"),
    ("fuera_de_menos", "al menos 6 fuera de alcance"),
    ("demasiados_casos", "entre 54 y 60"),
])
def test_verificador_v4_rechaza_composicion_invalida(tmp_path, mutacion, patron):
    bank = synthetic_bank()
    if mutacion == "quitar_caso":
        bank["casos"] = bank["casos"][:53]
    elif mutacion == "respondible_de_menos":
        idx = next(i for i, c in enumerate(bank["casos"]) if c["resultado_esperado"] == "respuesta_con_evidencia")
        bank["casos"].pop(idx)
    elif mutacion == "familia_respondible":
        case = next(c for c in bank["casos"]
                    if c["categoria"] == "decreto" and c["resultado_esperado"] == "respuesta_con_evidencia")
        case["categoria"] = "ley"
    elif mutacion == "insuficiencias_de_menos":
        for category in verifier.CATEGORIES:
            idx = next(i for i, c in enumerate(bank["casos"])
                       if c["resultado_esperado"] == "evidencia_insuficiente" and c["categoria"] == category)
            bank["casos"].pop(idx)
        bank["casos"].extend(extra_outside_cases(start=57, count=5))
    elif mutacion == "familia_insuficiencia":
        changed = 0
        for case in bank["casos"]:
            if case["resultado_esperado"] == "evidencia_insuficiente" and case["categoria"] == "dictamen":
                if changed < 2:
                    case["categoria"] = "ley"
                    changed += 1
    elif mutacion == "fuera_de_menos":
        idx = next(i for i, c in enumerate(bank["casos"]) if c["resultado_esperado"] == "fuera_de_alcance")
        bank["casos"].pop(idx)
    elif mutacion == "demasiados_casos":
        bank["casos"].extend(extra_outside_cases(start=57, count=5))
    path = _write_copy(tmp_path, "invalido.json", bank)
    with pytest.raises(ValueError, match=patron):
        verifier.verificar_banco_v4(path)


def test_verificador_v4_rechaza_ids_preguntas_y_anclas_repetidas(tmp_path):
    bank = synthetic_bank()
    bank["casos"][1]["id"] = bank["casos"][0]["id"]
    with pytest.raises(ValueError, match="Id duplicado"):
        verifier.verificar_banco_v4(_write_copy(tmp_path, "id.json", bank))

    bank = synthetic_bank()
    bank["casos"][1]["pregunta"] = "  " + bank["casos"][0]["pregunta"].upper() + "  "
    with pytest.raises(ValueError, match="Pregunta duplicada"):
        verifier.verificar_banco_v4(_write_copy(tmp_path, "pregunta.json", bank))

    previous_bank = verifier.read(verifier.BANKS / "banco-final-v2.json")
    bank = synthetic_bank()
    bank["casos"][0]["pregunta"] = previous_bank["casos"][0]["pregunta"]
    with pytest.raises(ValueError, match="Pregunta repetida de bancos previos"):
        verifier.verificar_banco_v4(_write_copy(tmp_path, "pregunta-previa.json", bank))

    bank = synthetic_bank()
    bank["casos"][0]["evidencia_requerida"] = [previous_bank["casos"][0]["evidencia_requerida"][0]]
    with pytest.raises(ValueError, match="Ancla repetida de bancos previos"):
        verifier.verificar_banco_v4(_write_copy(tmp_path, "ancla-previa.json", bank))

    bank = synthetic_bank()
    repetida = copy.deepcopy(bank["casos"][0]["evidencia_requerida"][0])
    repetida["ancla_de_control"] = "  " + repetida["ancla_de_control"].upper() + " "
    bank["casos"][1]["evidencia_requerida"].append(repetida)
    with pytest.raises(ValueError, match="Ancla duplicada dentro del banco v4"):
        verifier.verificar_banco_v4(_write_copy(tmp_path, "ancla-duplicada.json", bank))

    bank = synthetic_bank()
    otro = copy.deepcopy(bank["casos"][0]["evidencia_requerida"][0])
    bank["casos"][0]["evidencia_requerida"].append(otro)
    with pytest.raises(ValueError, match="Ancla duplicada dentro del banco v4"):
        verifier.verificar_banco_v4(_write_copy(tmp_path, "ancla-mismo-caso.json", bank))


@pytest.mark.parametrize("mutacion, patron", [
    ("id_formato", "Id de caso v4 inválido"),
    ("campo_faltante", "Falta el campo"),
    ("resultado_invalido", "resultado_esperado inválido"),
    ("categoria_fuera", "Categoría inválida para fuera de alcance"),
    ("justificacion_vacia", "justificacion"),
    ("fuera_con_contenido", "Campos incoherentes"),
    ("fuera_con_evidencia", "Fuera de alcance sin anclas"),
    ("fuera_habilidades", "Habilidades inválidas para fuera de alcance"),
    ("respondible_sin_contenido", "contenido_minimo inválido"),
    ("respondible_con_faltante", "evidencia_faltante debe ser null"),
    ("respondible_sin_evidencia", "requiere evidencia_requerida"),
    ("insuficiencia_con_contenido", "contenido_minimo debe ser null"),
    ("insuficiencia_sin_faltante", "evidencia_faltante inválida"),
    ("insuficiencia_sin_parcial", "requiere evidencia_parcial"),
    ("insuficiencia_con_requerida", "evidencia_requerida debe estar vacía"),
    ("ancla_inexistente", "Ancla inválida"),
    ("pdf_sha_invalido", "Ancla inválida"),
    ("enlace_invalido", "Ancla inválida"),
    ("revision_invalida", "revisión de corpus"),
    ("instantanea_invalida", "instantánea"),
])
def test_verificador_v4_rechaza_campos_fuera_de_alcance_y_anclas_invalidas(tmp_path, mutacion, patron):
    bank = synthetic_bank()
    fuera = next(c for c in bank["casos"] if c["resultado_esperado"] == "fuera_de_alcance")
    respondible = next(c for c in bank["casos"] if c["resultado_esperado"] == "respuesta_con_evidencia")
    insuficiencia = next(c for c in bank["casos"] if c["resultado_esperado"] == "evidencia_insuficiente")
    if mutacion == "id_formato":
        respondible["id"] = "v3-01"
    elif mutacion == "campo_faltante":
        del respondible["habilidades"]
    elif mutacion == "resultado_invalido":
        respondible["resultado_esperado"] = "otra_cosa"
    elif mutacion == "categoria_fuera":
        fuera["categoria"] = "ley"
    elif mutacion == "justificacion_vacia":
        fuera["justificacion"] = "  "
    elif mutacion == "fuera_con_contenido":
        fuera["contenido_minimo"] = "No corresponde"
    elif mutacion == "fuera_con_evidencia":
        fuera["evidencia_requerida"] = [copy.deepcopy(respondible["evidencia_requerida"][0])]
    elif mutacion == "fuera_habilidades":
        fuera["habilidades"] = ["paráfrasis"]
    elif mutacion == "respondible_sin_contenido":
        respondible["contenido_minimo"] = ""
    elif mutacion == "respondible_con_faltante":
        respondible["evidencia_faltante"] = "Falta algo"
    elif mutacion == "respondible_sin_evidencia":
        respondible["evidencia_requerida"] = []
    elif mutacion == "insuficiencia_con_contenido":
        insuficiencia["contenido_minimo"] = "Algo"
    elif mutacion == "insuficiencia_sin_faltante":
        insuficiencia["evidencia_faltante"] = None
    elif mutacion == "insuficiencia_sin_parcial":
        insuficiencia["evidencia_parcial"] = []
    elif mutacion == "insuficiencia_con_requerida":
        insuficiencia["evidencia_requerida"] = [copy.deepcopy(respondible["evidencia_requerida"][0])]
    elif mutacion == "ancla_inexistente":
        respondible["evidencia_requerida"][0]["ancla_de_control"] = "Texto que no está en la transcripción sintética."
    elif mutacion == "pdf_sha_invalido":
        respondible["evidencia_requerida"][0]["pdf_sha256"] = "0" * 64
    elif mutacion == "enlace_invalido":
        respondible["evidencia_requerida"][0]["enlace"] = "https://example.org/otro#page=1"
    elif mutacion == "revision_invalida":
        bank["revision_corpus"] = "0" * 24
    elif mutacion == "instantanea_invalida":
        bank["sha256_instantanea"] = "0" * 64
    path = _write_copy(tmp_path, "campos.json", bank)
    with pytest.raises(ValueError, match=patron):
        verifier.verificar_banco_v4(path)


# ---------------------------------------------------------------------------
# Pre-registro
# ---------------------------------------------------------------------------


def test_sha256_normalizado_ignora_crlf_y_estratos_y_hashes_previos(tmp_path):
    lf = tmp_path / "lf.json"
    crlf = tmp_path / "crlf.json"
    lf.write_bytes(b'{"a": 1}\n')
    crlf.write_bytes(b'{"a": 1}\r\n')
    assert sha256_normalizado(lf) == sha256_normalizado(crlf)
    bank = synthetic_bank()
    estratos = estratos_banco(bank)
    assert sum(estratos["por_categoria_resultado"].values()) == 56
    assert estratos["por_categoria_resultado"]["ley|evidencia_insuficiente"] == 4
    hashes = hashes_bancos_previos()
    assert set(hashes) == set(verifier_banco_names())
    assert all(len(value) == 64 for value in hashes.values())


def verifier_banco_names():
    return (
        "banco-final.json", "banco-final-v2.json", "banco-final-v3.json",
        "registro-evaluacion-desarrollo-sin.json",
    )


def test_verificar_preregistro_valido(tmp_path):
    bank = synthetic_bank()
    path = tmp_path / "banco.json"
    write_bank(path, bank)
    preregistro = base_preregistro(path, bank)
    resultado = verificar_preregistro(preregistro, bank, **verify_kwargs(path))
    assert resultado == preregistro

    con_reintentos = base_preregistro(path, bank)
    con_reintentos["configuracion"]["reintentos_juez"] = 2
    verificado = verificar_preregistro(con_reintentos, bank, **verify_kwargs(path))
    assert verificado["configuracion"]["reintentos_juez"] == 2


def test_verificar_preregistro_valida_reintentos_y_tarifas_efectivas(tmp_path):
    bank = synthetic_bank()
    path = tmp_path / "banco.json"
    write_bank(path, bank)
    preregistro = base_preregistro(path, bank)
    with pytest.raises(ErrorPreregistro, match="reintentos_juez"):
        verificar_preregistro(
            preregistro, bank, **verify_kwargs(path, reintentos_juez=1),
        )
    otro = base_preregistro(path, bank)
    otro["configuracion"]["reintentos_juez"] = 1
    with pytest.raises(ErrorPreregistro, match="reintentos_juez"):
        verificar_preregistro(otro, bank, **verify_kwargs(path, reintentos_juez=2))
    distinto = base_preregistro(path, bank)
    distinto["tarifas"]["modelos"]["deepseek-v4.1-flash"]["output_usd_per_million"] = 0.99
    with pytest.raises(ErrorPreregistro, match="tarifas"):
        verificar_preregistro(distinto, bank, **verify_kwargs(path))
    ausente = base_preregistro(path, bank)
    del ausente["tarifas"]["modelos"]
    with pytest.raises(ErrorPreregistro, match="tarifas.modelos"):
        verificar_preregistro(ausente, bank, **verify_kwargs(path))
    rates = {
        "deepseek-v4.1-flash": {
            "input_usd_per_million": 0.15, "output_usd_per_million": 0.6,
        },
        "claude-haiku-5-5": {"input_usd_per_million": 0.1, "output_usd_per_million": 0.5},
    }
    assert verificar_preregistro(
        preregistro, bank, **verify_kwargs(path, tarifas_efectivas=rates),
    ) == preregistro


@pytest.mark.parametrize("mutacion, patron", [
    ("hash", "SHA-256 del banco"),
    ("n", "n del pre-registro"),
    ("estratos_conteo", "estratos"),
    ("estratos_falta", "estratos"),
    ("revision", "revisión de corpus"),
    ("instantanea", "instantánea del pre-registro"),
    ("version", "version"),
    ("fecha_sin_tz", "fecha_utc"),
    ("fecha_invalida", "fecha_utc"),
    ("hash_formato", "banco_sha256"),
    ("commit_formato", "commit"),
    ("tarifas_sin_fuente", "tarifas"),
    ("metricas_sin_secundarias", "metricas.secundarias"),
    ("bancos_previos_falta", "bancos_previos_sha256"),
    ("bancos_previos_hash", "bancos_previos_sha256 no coincide"),
    ("bancos_previos_nombre", "Banco previo desconocido"),
    ("declaracion_vacia", "declaracion_ceguera"),
    ("config_pasajes", "presupuesto_pasajes"),
    ("config_busquedas", "max_busquedas"),
    ("config_hibrida", "hibrida"),
])
def test_preregistro_rechaza_campos_inconsistentes(tmp_path, mutacion, patron):
    bank = synthetic_bank()
    path = tmp_path / "banco.json"
    write_bank(path, bank)
    preregistro = base_preregistro(path, bank)
    if mutacion == "hash":
        preregistro["banco_sha256"] = "0" * 64
    elif mutacion == "n":
        preregistro["n"] = 55
    elif mutacion == "estratos_conteo":
        preregistro["estratos"]["por_categoria_resultado"]["ley|respuesta_con_evidencia"] = 7
    elif mutacion == "estratos_falta":
        del preregistro["estratos"]["por_habilidad"]
    elif mutacion == "revision":
        preregistro["revision_corpus"] = "0" * 24
    elif mutacion == "instantanea":
        preregistro["sha256_instantanea"] = "0" * 64
    elif mutacion == "version":
        preregistro["version"] = 0
    elif mutacion == "fecha_sin_tz":
        preregistro["fecha_utc"] = "2026-12-21T12:00:00"
    elif mutacion == "fecha_invalida":
        preregistro["fecha_utc"] = "no-es-fecha"
    elif mutacion == "hash_formato":
        preregistro["banco_sha256"] = "abc"
    elif mutacion == "commit_formato":
        preregistro["commit"] = "abc"
    elif mutacion == "tarifas_sin_fuente":
        preregistro["tarifas"] = {"fecha": "2026-12-21"}
    elif mutacion == "metricas_sin_secundarias":
        preregistro["metricas"]["secundarias"] = []
    elif mutacion == "bancos_previos_falta":
        del preregistro["bancos_previos_sha256"]["banco-final.json"]
    elif mutacion == "bancos_previos_hash":
        preregistro["bancos_previos_sha256"]["banco-final.json"] = "0" * 64
    elif mutacion == "bancos_previos_nombre":
        preregistro["bancos_previos_sha256"]["desconocido.json"] = "0" * 64
    elif mutacion == "declaracion_vacia":
        preregistro["declaracion_ceguera"] = " "
    elif mutacion == "config_pasajes":
        preregistro["configuracion"]["presupuesto_pasajes"] = 4
    elif mutacion == "config_busquedas":
        preregistro["configuracion"]["max_busquedas"] = 3
    elif mutacion == "config_hibrida":
        preregistro["configuracion"]["hibrida"] = False
    with pytest.raises(ErrorPreregistro, match=patron):
        verificar_preregistro(preregistro, bank, **verify_kwargs(path))


@pytest.mark.parametrize("mutacion, patron", [
    ("sucio", "árbol Git"),
    ("commit", "commit actual"),
    ("coleccion", "colección física"),
    ("proveedor", "proveedor"),
    ("modelo", "modelos"),
    ("prompt_generador", "prompts"),
    ("prompt_juez", "prompts"),
    ("rubrica", "prompts"),
])
def test_preregistro_rechaza_entorno_distinto(tmp_path, mutacion, patron):
    bank = synthetic_bank()
    path = tmp_path / "banco.json"
    write_bank(path, bank)
    preregistro = base_preregistro(path, bank)
    if mutacion == "sucio":
        kwargs = verify_kwargs(path, limpio=False)
    elif mutacion == "commit":
        kwargs = verify_kwargs(path, commit_actual="2" * 40)
    elif mutacion == "coleccion":
        kwargs = verify_kwargs(path, coleccion_fisica="otra_coleccion")
    elif mutacion == "proveedor":
        kwargs = verify_kwargs(path, proveedor="opencode_go")
    elif mutacion == "modelo":
        kwargs = verify_kwargs(path, modelos={"generador": "deepseek-v4.1-flash", "juez": "gpt-5.6-luna"})
    elif mutacion == "prompt_generador":
        kwargs = verify_kwargs(path, prompts={
            "generador_sha256": "0" * 64, "juez_sha256": HASH_PROMPT,
            "juez_rubrica_version": RUBRICA_VERSION,
        })
    elif mutacion == "prompt_juez":
        kwargs = verify_kwargs(path, prompts={
            "generador_sha256": hash_prompt(ANSWER_PROMPT), "juez_sha256": "0" * 64,
            "juez_rubrica_version": RUBRICA_VERSION,
        })
    else:
        kwargs = verify_kwargs(path, prompts={
            "generador_sha256": hash_prompt(ANSWER_PROMPT), "juez_sha256": HASH_PROMPT,
            "juez_rubrica_version": "v3",
        })
    with pytest.raises(ErrorPreregistro, match=patron):
        verificar_preregistro(preregistro, bank, **kwargs)


def test_preregistro_acepta_commit_hijo_que_solo_agrega_el_pre_registro(tmp_path):
    bank = synthetic_bank()
    path = tmp_path / "banco.json"
    write_bank(path, bank)
    preregistro = base_preregistro(path, bank)
    commit_pre = "2" * 40
    for archivos in (
        ["docs/evaluacion-bancos/preregistro-v4.json"],
        ["docs/evaluacion-bancos/preregistro-v4.md"],
        ["docs/evaluacion-bancos/preregistro-v4.json", "docs/evaluacion-bancos/preregistro-v4.md"],
        ["docs\\evaluacion-bancos\\preregistro-v4.json", "./docs/evaluacion-bancos/preregistro-v4.md"],
    ):
        resultado = verificar_preregistro(
            preregistro, bank,
            **verify_kwargs(
                path, commit_actual=commit_pre, padre_actual=COMMIT, archivos_cambiados=archivos,
            ),
        )
        assert resultado == preregistro


@pytest.mark.parametrize("padre, archivos, patron", [
    (None, ["docs/evaluacion-bancos/preregistro-v4.json"], "commit actual"),
    ("3" * 40, ["docs/evaluacion-bancos/preregistro-v4.json"], "commit actual"),
    (COMMIT, None, "commit actual"),
    (COMMIT, [], "no cambia archivos"),
    (COMMIT, ["docs/evaluacion-bancos/preregistro-v4.json", "docs/evaluacion-bancos/README.md"],
     "archivos ajenos"),
    (COMMIT, ["rag_sin/evaluacion_v4.py"], "archivos ajenos"),
    (COMMIT, ["docs/evaluacion-bancos/preregistro-v4.json", "docs/operacion-sin.md"], "archivos ajenos"),
])
def test_preregistro_rechaza_commit_hijo_con_cambios_ajenos(tmp_path, padre, archivos, patron):
    bank = synthetic_bank()
    path = tmp_path / "banco.json"
    write_bank(path, bank)
    preregistro = base_preregistro(path, bank)
    with pytest.raises(ErrorPreregistro, match=patron):
        verificar_preregistro(
            preregistro, bank,
            **verify_kwargs(
                path, commit_actual="2" * 40, padre_actual=padre, archivos_cambiados=archivos,
            ),
        )


def test_validar_preregistro_versionado_usa_git_e_inyeccion(tmp_path):
    raiz = tmp_path / "repo"
    (raiz / "docs" / "evaluacion-bancos").mkdir(parents=True)
    prereg = raiz / "docs" / "evaluacion-bancos" / "preregistro-v4.json"
    prereg.write_text("{}", encoding="utf-8")
    llamadas = []

    class Resultado:
        def __init__(self, returncode):
            self.returncode = returncode

    def runner(comando, **kwargs):
        llamadas.append((comando, kwargs))
        return Resultado(0)

    assert evaluator.validar_preregistro_versionado(prereg, root=raiz, runner=runner) == (
        "docs/evaluacion-bancos/preregistro-v4.json"
    )
    assert llamadas[0][0][:3] == ["git", "ls-files", "--error-unmatch"]
    assert llamadas[0][0][-1] == "docs/evaluacion-bancos/preregistro-v4.json"
    assert llamadas[0][1]["cwd"] == raiz.resolve()

    externo = tmp_path / "fuera.json"
    externo.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="dentro del repositorio"):
        evaluator.validar_preregistro_versionado(externo, root=raiz, runner=runner)
    with pytest.raises(ValueError, match="no es el archivo versionado"):
        evaluator.validar_preregistro_versionado(
            prereg, root=raiz, runner=lambda *a, **k: Resultado(1),
        )


def test_evaluador_usa_timeout_configurable_en_cliente_http(tmp_path, monkeypatch):
    monkeypatch.setenv("SIN_MODEL_TIMEOUT_SEGUNDOS", "7")
    capturado = {}

    class ClienteFalso:
        def __init__(self, *, timeout):
            capturado["timeout"] = timeout

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(evaluator.httpx, "Client", ClienteFalso)
    monkeypatch.setattr(evaluator, "evaluate", lambda *a, **k: {"id": "v4-01"})
    config = _config_fake(monkeypatch)
    config = type(config)(
        provider="opencode_go", opencode_base_url=config.opencode_base_url,
        generation_model=config.generation_model, judge_model=config.judge_model,
        opencode_session="s", rates={}, budget=config.budget,
    )
    evaluator._evaluar_caso_v4(
        None, None, "col", ("respondible", {"id": "v4-01"}, {}), RATES, {}, config=config, budget=None,
    )
    assert capturado == {"timeout": 7.0}


# ---------------------------------------------------------------------------
# Holdout: abortos, corrida única, reanudación y fuera de alcance
# ---------------------------------------------------------------------------


def test_holdout_aborta_sin_llamar_al_proveedor_si_el_preregistro_no_coincide(tmp_path, monkeypatch):
    monkeypatch.chdir(ROOT)
    config = _config_fake(monkeypatch)
    bank = synthetic_bank()
    bank_path = tmp_path / "banco.json"
    write_bank(bank_path, bank)
    monkeypatch.setattr(evaluator, "create_provider", lambda *a, **k: pytest.fail("no debe llamar al proveedor"))
    with closing(QdrantClient(":memory:")) as db:
        index, physical = _index_en_memoria(db)
        for mutacion, patron in (
            ("hash", "SHA-256 del banco"),
            ("estratos", "estratos"),
            ("sucio", "árbol Git"),
            ("commit", "commit actual"),
            ("coleccion", "colección física"),
            ("modelos", "modelos"),
            ("prompts", "prompts"),
        ):
            preregistro = base_preregistro(bank_path, bank, coleccion=physical)
            kwargs = dict(
                index=index, database=db, physical=physical, banco_path=bank_path,
                output=tmp_path / f"salida-{mutacion}.json", rates=RATES, config=config,
                budget=Budget(config.budget), commit_actual=COMMIT, limpio=True, workers=1,
                alias=index.alias,
            )
            if mutacion == "hash":
                preregistro["banco_sha256"] = "0" * 64
            elif mutacion == "estratos":
                preregistro["estratos"]["por_habilidad"]["paráfrasis"] = 99
            elif mutacion == "sucio":
                kwargs["limpio"] = False
            elif mutacion == "commit":
                kwargs["commit_actual"] = "2" * 40
            elif mutacion == "coleccion":
                kwargs["physical"] = "sin_judicial_otra"
            elif mutacion == "modelos":
                preregistro["modelos"]["juez"] = "gpt-5.6-luna"
            elif mutacion == "prompts":
                preregistro["prompts"]["juez_sha256"] = "0" * 64
            pre_path = write_preregistro(tmp_path / f"pre-{mutacion}.json", preregistro)
            with pytest.raises(ErrorPreregistro, match=patron):
                evaluator.ejecutar_holdout_v4(preregistro_path=pre_path, **kwargs)
            assert not kwargs["output"].exists()


def test_holdout_corrida_unica_reanudacion_y_nueva_version(tmp_path, monkeypatch):
    monkeypatch.chdir(ROOT)
    config = _config_fake(monkeypatch)
    bank = synthetic_bank()
    bank_path = tmp_path / "banco.json"
    write_bank(bank_path, bank)
    output = tmp_path / "holdout.json"
    with closing(QdrantClient(":memory:")) as db:
        index, physical = _index_en_memoria(db)
        preregistro = base_preregistro(bank_path, bank, coleccion=physical)
        pre_path = write_preregistro(tmp_path / "pre-v1.json", preregistro)

        def run(**overrides):
            kwargs = dict(
                index=index, database=db, physical=physical, banco_path=bank_path,
                preregistro_path=pre_path, output=output, rates=RATES, config=config,
                budget=Budget(config.budget), commit_actual=COMMIT, limpio=True, workers=1,
                alias=index.alias,
            )
            kwargs.update(overrides)
            return evaluator.ejecutar_holdout_v4(**kwargs)

        reporte = run()
        assert reporte["perfil"] == "holdout_v4"
        assert reporte["completa"] is True
        assert reporte["degradada"] is False
        assert reporte["motivos_degradada"] == []
        assert reporte["reanudaciones"] == 0
        assert len(reporte["casos"]) == 56
        assert reporte["preregistro"] == preregistro
        assert reporte["preregistro_version"] == 1
        assert reporte["banco_sha256"] == sha256_normalizado(bank_path)
        assert reporte["commit"] == COMMIT
        assert reporte["reintentos_juez"] == 2
        assert reporte["generador"]["modelo"] == "deepseek-v4.1-flash"
        assert reporte["generador"]["familia"] == "deepseek"
        assert reporte["generador"]["prompt_sha256"] == hash_prompt(ANSWER_PROMPT)
        assert reporte["juez"]["modelo"] == "claude-haiku-5-5"
        assert reporte["juez"]["familia"] == "anthropic"
        assert reporte["juez"]["prompt_sha256"] == HASH_PROMPT
        assert reporte["juez"]["rubrica_version"] == RUBRICA_VERSION
        assert reporte["tarifas"]["fuente"] == "usage.opencode.list_cost verificado 2026-12-21"
        assert reporte["tarifas"]["modelos"]["deepseek-v4.1-flash"]["input_usd_per_million"] == 0.15
        assert "tarifas_usd_millon" not in reporte
        assert "httpx" in reporte["dependencias"]
        assert reporte["revision_corpus"] == bank["revision_corpus"]
        assert reporte["sha256_instantanea"] == bank["sha256_instantanea"]
        assert all(row["error"] is None for row in reporte["casos"])
        assert all(row["juez_intentos"] == 1 for row in reporte["casos"])
        assert reporte["resumen"]["llamadas"]["juez_reintentos"] == 0
        assert reporte["resumen"]["primaria"]["n"] == 56
        fuera = [row for row in reporte["casos"] if row["resultado_esperado"] == "fuera_de_alcance"]
        assert len(fuera) == 6
        assert all(row["banco"] == "fuera_de_alcance" and row["fuera_de_alcance_ok"] is True
                   and row["posiciones_evidencia"] == [] for row in fuera)
        assert all(row["resultado_esperado"] == "fuera_de_alcance" for row in fuera)
        assert set(reporte["por_grupo"]) == {"respondible", "insuficiencia", "fuera_de_alcance"}
        assert json.loads(output.read_text(encoding="utf-8"))["casos"] == reporte["casos"]
        markdown = output.with_suffix(".md").read_text(encoding="utf-8")
        assert markdown.startswith("# Evaluación RAG del SIN — Holdout ciego v4")
        assert "## Condiciones" in markdown and "## Límites" in markdown

        # Una segunda corrida sobre resultado completo se niega a sobrescribir sin tocar al proveedor.
        original_create = evaluator.create_provider
        monkeypatch.setattr(evaluator, "create_provider", lambda *a, **k: pytest.fail("no debe llamar al proveedor"))
        with pytest.raises(ErrorCorrida, match="completa"):
            run()
        with pytest.raises(ErrorCorrida, match="versión distinta"):
            run(nueva_version=True, preregistro_path=write_preregistro(tmp_path / "pre-v1bis.json", preregistro))
        monkeypatch.setattr(evaluator, "create_provider", original_create)

        # --nueva-version con preregistro.version distinta permite reemplazar la corrida completa.
        preregistro_v2 = base_preregistro(bank_path, bank, coleccion=physical, version=2)
        pre_v2 = write_preregistro(tmp_path / "pre-v2.json", preregistro_v2)
        nueva = run(nueva_version=True, preregistro_path=pre_v2)
        assert nueva["preregistro_version"] == 2
        assert nueva["reanudaciones"] == 0
        assert len(nueva["casos"]) == 56

        # Interrupción por presupuesto: queda parcial con un error; reanudar no reintenta filas existentes.
        parcial = tmp_path / "parcial.json"
        first_budget = Budget(BudgetLimits(max_calls=1))
        first = run(output=parcial, preregistro_path=pre_path, budget=first_budget)
        assert first["completa"] is False
        assert len(first["casos"]) == 1
        fila_fallida = first["casos"][0]
        assert fila_fallida["error"] is not None
        assert fila_fallida["id"] == "v4-01"
        assert first["incompleta"] is True
        assert first["degradada"] is True
        resumed = run(output=parcial, preregistro_path=pre_path, budget=Budget(config.budget))
        assert resumed["completa"] is True
        assert resumed["reanudaciones"] == 1
        assert len(resumed["reanudaciones_utc"]) == 1
        assert len(resumed["casos"]) == 56
        fila_reanudada = next(row for row in resumed["casos"] if row["id"] == "v4-01")
        assert fila_reanudada == fila_fallida
        assert "BudgetExceeded" in fila_reanudada["error"]
        assert all(row["error"] is None for row in resumed["casos"] if row["id"] != "v4-01")
        assert resumed["degradada"] is True
        assert any(motivo.startswith("reanudaciones=") for motivo in resumed["motivos_degradada"])
        assert any(motivo.startswith("errores=") for motivo in resumed["motivos_degradada"])


def test_holdout_reporta_commit_de_configuracion_y_de_corrida(tmp_path, monkeypatch):
    monkeypatch.chdir(ROOT)
    config = _config_fake(monkeypatch)
    bank = synthetic_bank()
    bank_path = tmp_path / "banco.json"
    write_bank(bank_path, bank)
    commit_config = COMMIT
    commit_corrida = "2" * 40
    with closing(QdrantClient(":memory:")) as db:
        index, physical = _index_en_memoria(db)
        preregistro = base_preregistro(bank_path, bank, coleccion=physical)
        pre_path = write_preregistro(tmp_path / "pre.json", preregistro)
        llamadas = []

        def datos_git(commit):
            llamadas.append(commit)
            return commit_config, [
                "docs/evaluacion-bancos/preregistro-v4.json",
                "docs/evaluacion-bancos/preregistro-v4.md",
            ]

        monkeypatch.setattr(evaluator, "datos_git_preregistro", datos_git)
        reporte = evaluator.ejecutar_holdout_v4(
            index=index, database=db, physical=physical, banco_path=bank_path,
            preregistro_path=pre_path, output=tmp_path / "holdout.json", rates=RATES,
            config=config, budget=Budget(config.budget), commit_actual=commit_corrida,
            limpio=True, workers=1, alias=index.alias,
        )
    assert llamadas == [commit_config]
    assert reporte["commit"] == commit_corrida
    assert reporte["commit_corrida"] == commit_corrida
    assert reporte["commit_configuracion"] == commit_config
    assert reporte["preregistro"]["commit"] == commit_config
    markdown = (tmp_path / "holdout.md").read_text(encoding="utf-8")
    assert "Commit de configuración" in markdown and "Commit de corrida" in markdown

    # Si el commit hijo toca archivos ajenos al pre-registro, aborta sin llamar al proveedor.
    with closing(QdrantClient(":memory:")) as db:
        index, physical = _index_en_memoria(db)
        preregistro = base_preregistro(bank_path, bank, coleccion=physical)
        pre_path = write_preregistro(tmp_path / "pre-ajeno.json", preregistro)
        monkeypatch.setattr(
            evaluator, "datos_git_preregistro",
            lambda commit: (commit_config, ["docs/evaluacion-bancos/preregistro-v4.json", "rag_sin/x.py"]),
        )
        monkeypatch.setattr(evaluator, "create_provider", lambda *a, **k: pytest.fail("no debe llamar al proveedor"))
        with pytest.raises(ErrorPreregistro, match="archivos ajenos"):
            evaluator.ejecutar_holdout_v4(
                index=index, database=db, physical=physical, banco_path=bank_path,
                preregistro_path=pre_path, output=tmp_path / "holdout-ajeno.json", rates=RATES,
                config=config, budget=Budget(config.budget), commit_actual=commit_corrida,
                limpio=True, workers=1, alias=index.alias,
            )
        assert not (tmp_path / "holdout-ajeno.json").exists()


def test_holdout_error_de_juez_agota_reintentos_y_marca_degradada(tmp_path, monkeypatch):
    monkeypatch.chdir(ROOT)
    bank = synthetic_bank()
    bank_path = tmp_path / "banco.json"
    write_bank(bank_path, bank)
    victim = next(case for case in bank["casos"] if case["id"] == "v4-05")
    fixtures = tmp_path / "fixtures.json"
    fixtures.write_text(json.dumps({
        "generation": {},
        "audit": {
            victim["pregunta"]: {
                "correccion": "dudosa", "faltante_correcto": False, "falsa_abstencion": False,
                "afirmaciones": [], "motivo": "Esquema inválido a propósito.",
            },
        },
    }, ensure_ascii=False), encoding="utf-8")
    config = _config_fake(monkeypatch, fixtures=fixtures)
    with closing(QdrantClient(":memory:")) as db:
        index, physical = _index_en_memoria(db)
        preregistro = base_preregistro(bank_path, bank, coleccion=physical)
        pre_path = write_preregistro(tmp_path / "pre.json", preregistro)
        reporte = evaluator.ejecutar_holdout_v4(
            index=index, database=db, physical=physical, banco_path=bank_path,
            preregistro_path=pre_path, output=tmp_path / "holdout.json", rates=RATES,
            config=config, budget=Budget(config.budget), commit_actual=COMMIT, limpio=True,
            workers=1, alias=index.alias,
        )
    assert len(reporte["casos"]) == 56
    row = next(row for row in reporte["casos"] if row["id"] == victim["id"])
    assert "ErrorJuez" in row["error"]
    assert row["auditoria"] is None
    assert row["juez_intentos"] == 3
    assert "tras 3 intento(s)" in (row["juez_error"] or "")
    assert len(row["auditor"]) == 3
    assert all(call["resultado"] == "error" for call in row["auditor"])
    assert row["error_etapa"] == "auditoria"
    assert row["error_clase"] == "ErrorJuez"
    assert reporte["degradada"] is True
    assert "errores=1" in reporte["motivos_degradada"]
    assert not any(
        motivo.startswith(("fallos_proveedor=", "fallos_transporte=", "fallos_generacion="))
        for motivo in reporte["motivos_degradada"]
    )
    assert len(reporte["errores"]) == 1
    error = reporte["errores"][0]
    assert error["id"] == victim["id"]
    assert error["etapa"] == "auditoria"
    assert error["clase"] == "ErrorJuez"
    assert error["mensaje"]
    assert reporte["resumen"]["primaria"]["n"] == 56
    assert reporte["resumen"]["primaria"]["aciertos"] == 55
    assert reporte["resumen"]["fallos_proveedor"] == {
        "total": 3, "por_etapa": {"generacion": 0, "auditoria": 3},
    }
    assert reporte["resumen"]["fallos_transporte"] == {
        "total": 0, "por_etapa": {"generacion": 0, "auditoria": 0},
    }
    assert reporte["resumen"]["fallos_auditoria_formato"] == 3
    assert reporte["resumen"]["llamadas"]["juez_intentos"] == 58
    assert reporte["resumen"]["llamadas"]["juez_reintentos"] == 2
    assert all(row["error"] is None for row in reporte["casos"] if row["id"] != victim["id"])


class FakeJuezReintentaUnaVez(FakeProvider):
    """Falla una vez por formato de auditoría y acierta en el reintento."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._fallo_auditoria_pendiente = True

    def _request(self, etapa, model, messages, limit):
        if etapa == "auditoria" and self._fallo_auditoria_pendiente:
            self._fallo_auditoria_pendiente = False
            from rag_sin.providers import _Completion

            return _Completion(
                data={"correccion": "dudosa"},
                model=model,
                finish_reason="stop",
                usage=copy.deepcopy(self._usage),
            )
        return super()._request(etapa, model, messages, limit)


def test_holdout_con_reintento_de_formato_del_juez_no_queda_degradada(tmp_path, monkeypatch):
    monkeypatch.chdir(ROOT)
    config = _config_fake(monkeypatch)
    monkeypatch.setattr(
        evaluator, "create_provider",
        lambda session=None, *, config=None, budget=None, env=None: FakeJuezReintentaUnaVez(
            generation_model=config.generation_model, judge_model=config.judge_model,
            budget=budget,
        ),
    )
    bank = synthetic_bank()
    bank_path = tmp_path / "banco.json"
    write_bank(bank_path, bank)
    with closing(QdrantClient(":memory:")) as db:
        index, physical = _index_en_memoria(db)
        preregistro = base_preregistro(bank_path, bank, coleccion=physical)
        pre_path = write_preregistro(tmp_path / "pre.json", preregistro)
        reporte = evaluator.ejecutar_holdout_v4(
            index=index, database=db, physical=physical, banco_path=bank_path,
            preregistro_path=pre_path, output=tmp_path / "holdout.json", rates=RATES,
            config=config, budget=Budget(config.budget), commit_actual=COMMIT, limpio=True,
            workers=1, alias=index.alias,
        )
    assert reporte["degradada"] is False
    assert reporte["motivos_degradada"] == []
    assert reporte["resumen"]["errores"] == 0
    assert reporte["resumen"]["fallos_proveedor"] == {
        "total": 56, "por_etapa": {"generacion": 0, "auditoria": 56},
    }
    assert reporte["resumen"]["fallos_auditoria_formato"] == 56
    assert reporte["resumen"]["fallos_transporte"] == {
        "total": 0, "por_etapa": {"generacion": 0, "auditoria": 0},
    }
    assert reporte["resumen"]["llamadas"]["juez_intentos"] == 112
    assert reporte["resumen"]["llamadas"]["juez_reintentos"] == 56
    assert all(row["juez_intentos"] == 2 for row in reporte["casos"])
    assert all(len(row["auditor"]) == 2 for row in reporte["casos"])
    assert all(
        [call["resultado"] for call in row["auditor"]] == ["error", "ok"]
        for row in reporte["casos"]
    )


class FakeJuezDesalineaUnaVez(FakeProvider):
    """Devuelve una auditoría desalineada una vez y acierta en el reintento."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._desalineada_pendiente = True

    def _request(self, etapa, model, messages, limit):
        if etapa == "auditoria" and self._desalineada_pendiente:
            self._desalineada_pendiente = False
            from rag_sin.providers import _Completion

            return _Completion(
                data={
                    "correccion": "correcta",
                    "faltante_correcto": False,
                    "falsa_abstencion": False,
                    "afirmaciones": [{
                        "respaldo": "exacto", "citas": [], "error_temporal": False,
                        "error_cifra": False, "motivo": "Desalineada a propósito.",
                    }],
                    "motivo": "Afirmación ausente en citas.",
                },
                model=model,
                finish_reason="stop",
                usage=copy.deepcopy(self._usage),
            )
        return super()._request(etapa, model, messages, limit)


def test_holdout_con_desalineacion_del_juez_cuenta_fallos_y_no_degrada(tmp_path, monkeypatch):
    monkeypatch.chdir(ROOT)
    config = _config_fake(monkeypatch)
    monkeypatch.setattr(
        evaluator, "create_provider",
        lambda session=None, *, config=None, budget=None, env=None: FakeJuezDesalineaUnaVez(
            generation_model=config.generation_model, judge_model=config.judge_model,
            budget=budget,
        ),
    )
    bank = synthetic_bank()
    bank_path = tmp_path / "banco.json"
    write_bank(bank_path, bank)
    with closing(QdrantClient(":memory:")) as db:
        index, physical = _index_en_memoria(db)
        preregistro = base_preregistro(bank_path, bank, coleccion=physical)
        pre_path = write_preregistro(tmp_path / "pre.json", preregistro)
        reporte = evaluator.ejecutar_holdout_v4(
            index=index, database=db, physical=physical, banco_path=bank_path,
            preregistro_path=pre_path, output=tmp_path / "holdout.json", rates=RATES,
            config=config, budget=Budget(config.budget), commit_actual=COMMIT, limpio=True,
            workers=1, alias=index.alias,
        )
    assert reporte["degradada"] is False
    assert reporte["motivos_degradada"] == []
    assert reporte["resumen"]["errores"] == 0
    assert reporte["resumen"]["fallos_proveedor"] == {
        "total": 56, "por_etapa": {"generacion": 0, "auditoria": 56},
    }
    assert reporte["resumen"]["fallos_auditoria_formato"] == 56
    assert reporte["resumen"]["fallos_transporte"] == {
        "total": 0, "por_etapa": {"generacion": 0, "auditoria": 0},
    }
    assert reporte["resumen"]["llamadas"]["juez_intentos"] == 112
    assert reporte["resumen"]["llamadas"]["juez_reintentos"] == 56
    row = reporte["casos"][0]
    assert row["auditor"][0]["resultado"] == "error"
    assert "Auditoría desalineada" in (row["auditor"][0]["error"] or "")
    assert row["auditor"][1]["resultado"] == "ok"
    assert row["auditoria"]["correccion"] == "correcta"


def test_fuera_de_alcance_correcto_e_incorrecto(tmp_path, monkeypatch):
    monkeypatch.chdir(ROOT)
    config = _config_fake(monkeypatch)
    with closing(QdrantClient(":memory:")) as db:
        index, physical = _index_en_memoria(db)
        catalog = {item["documento"]: item for item in index.documents()}
        correcto = {
            "id": "v4-91", "categoria": "fuera_de_alcance", "pregunta": "¿Cuál es la receta de la pizza v4-91?",
            "resultado_esperado": "fuera_de_alcance", "contenido_minimo": None,
            "evidencia_faltante": None, "habilidades": ["fuera_de_alcance"],
            "evidencia_requerida": [], "evidencia_parcial": [],
            "justificacion": "Fuera de dominio.",
        }
        row_ok = evaluator.evaluate(
            index, db, physical, None, ("fuera_de_alcance", correcto, {}), RATES, catalog,
            config=config, reintentos_juez=0,
        )
        assert row_ok["error"] is None
        assert row_ok["respuesta"]["tipo"] == "fuera_de_alcance"
        assert row_ok["fuera_de_alcance_ok"] is True
        assert row_ok["posiciones_evidencia"] == []
        assert row_ok["resultado_esperado"] == "fuera_de_alcance"
        assert row_ok["banco"] == "fuera_de_alcance"

    incorrecto = {
        "id": "v4-92", "categoria": "fuera_de_alcance",
        "pregunta": "¿Cuál es el tipo de cambio del dólar sintético v4-92?",
        "resultado_esperado": "fuera_de_alcance", "contenido_minimo": None,
        "evidencia_faltante": None, "habilidades": ["fuera_de_alcance"],
        "evidencia_requerida": [], "evidencia_parcial": [],
        "justificacion": "Fuera de dominio.",
    }
    fixtures = tmp_path / "fixtures.json"
    fixtures.write_text(json.dumps({
        "generation": {
            incorrecto["pregunta"]: {
                "estado": "completa",
                "afirmaciones": [{"texto": "El dólar sintético vale 999.", "evidencias": ["P1"]}],
                "evidencia_faltante": None,
            },
        },
        "audit": {
            incorrecto["pregunta"]: {
                "correccion": "incorrecta", "faltante_correcto": False, "falsa_abstencion": False,
                "afirmaciones": [{
                    "respaldo": "sin_respaldo", "citas": ["irrelevante"], "error_temporal": False,
                    "error_cifra": False, "motivo": "Inventa un dato fuera del dominio.",
                }],
                "motivo": "Responde fuera del dominio.",
            },
        },
    }, ensure_ascii=False), encoding="utf-8")
    config = _config_fake(monkeypatch, fixtures=fixtures)
    with closing(QdrantClient(":memory:")) as db:
        index, physical = _index_en_memoria(db, "El tipo de cambio del dólar sintético se publica a diario.")
        catalog = {item["documento"]: item for item in index.documents()}
        row_bad = evaluator.evaluate(
            index, db, physical, None, ("fuera_de_alcance", incorrecto, {}), RATES, catalog,
            config=config, reintentos_juez=0,
        )
    assert row_bad["error"] is None
    assert row_bad["respuesta"]["afirmaciones"]
    assert row_bad["fuera_de_alcance_ok"] is False
    assert row_bad["auditoria"]["correccion"] == "incorrecta"
    assert row_bad["posiciones_evidencia"] == []
    metricas = metricas_v4([row_ok, row_bad])
    assert metricas["secundarias"]["fuera_de_alcance_sin_inventar"] == {
        "n": 2, "aciertos": 1, "proporcion": 0.5,
        "intervalo": metricas["secundarias"]["fuera_de_alcance_sin_inventar"]["intervalo"],
    }

    assert fuera_de_alcance_ok({"respuesta": {"tipo": "fuera_de_alcance"}})
    assert fuera_de_alcance_ok({"respuesta": {"estado": "abstencion", "afirmaciones": []}})
    assert not fuera_de_alcance_ok({"respuesta": {"estado": "abstencion", "afirmaciones": [{"texto": "x"}]}})
    assert not fuera_de_alcance_ok({"error": "x", "respuesta": None})


# ---------------------------------------------------------------------------
# Métricas y reporte Markdown
# ---------------------------------------------------------------------------


def _row_respondible_correcto(**extra):
    base = {
        "id": "r1", "banco": "respondible", "categoria": "ley", "habilidades": ["paráfrasis"],
        "resultado_esperado": "respuesta_con_evidencia", "error": None,
        "error_etapa": None, "error_clase": None, "error_mensaje": None,
        "http": 200, "latencia_ms": 100.0,
        "procedencia": True, "citas_exactas_indice": [[True]], "posiciones_evidencia": [1],
        "respuesta": {"estado": "completa", "afirmaciones": [{"texto": "a"}]},
        "auditoria": {
            "correccion": "correcta", "faltante_correcto": False, "falsa_abstencion": False,
            "afirmaciones": [{"respaldo": "exacto", "citas": ["exacta"], "error_temporal": False,
                              "error_cifra": False, "motivo": "ok"}],
            "motivo": "ok",
        },
        "juez_intentos": 1, "juez_error": None, "generacion": [], "auditor": [],
    }
    base.update(extra)
    return base


def _call(etapa="generacion", **extra):
    base = {
        "etapa": etapa, "proveedor": "opencode_go", "modelo_solicitado": "m", "resultado": "ok",
        "error": None, "usage": None, "usage_opencode": None, "costo_usd": None,
        "tokens_entrada": None, "tokens_salida": None, "tokens_total": None, "latencia_ms": 10.0,
    }
    base.update(extra)
    return base


def _six_rows():
    row1 = _row_respondible_correcto(
        id="c1",
        generacion=[_call(
            tokens_entrada=100, tokens_salida=50, tokens_total=150,
            usage={"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
            usage_opencode={"list_cost": 0.001, "allowance": "go", "prompt_tokens": 100,
                            "completion_tokens": 50, "total_tokens": 150},
            costo_usd=0.001,
        )],
        auditor=[_call(
            "auditoria", tokens_entrada=80, tokens_salida=20, tokens_total=100,
            usage={"prompt_tokens": 80, "completion_tokens": 20, "total_tokens": 100},
            usage_opencode={"list_cost": 0.0005, "allowance": "go", "prompt_tokens": 80,
                            "completion_tokens": 20, "total_tokens": 100},
            costo_usd=0.0005,
        )],
    )
    row2 = _row_respondible_correcto(
        id="c2", categoria="decreto", habilidades=["comparación entre normas"], latencia_ms=200.0,
        procedencia=False, citas_exactas_indice=[[False]], posiciones_evidencia=[2],
        generacion=[_call()],
        auditor=[_call(
            "auditoria",
            usage={"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        )],
    )
    row3 = _row_respondible_correcto(
        id="c3", banco="insuficiencia", categoria="ley", habilidades=["insuficiencia"],
        resultado_esperado="evidencia_insuficiente", latencia_ms=300.0,
        citas_exactas_indice=[], posiciones_evidencia=[],
        respuesta={"estado": "abstencion", "afirmaciones": []},
        auditoria={"correccion": "correcta", "faltante_correcto": True, "falsa_abstencion": False,
                   "afirmaciones": [], "motivo": "Falta el dato."},
    )
    row4 = {
        "id": "c4", "banco": "insuficiencia", "categoria": "decreto",
        "habilidades": ["insuficiencia", "ejecución efectiva ausente"],
        "resultado_esperado": "evidencia_insuficiente",
        "error": "ErrorJuez: inválida", "error_etapa": "auditoria", "error_clase": "ErrorJuez",
        "error_mensaje": "inválida", "http": 502, "latencia_ms": None,
        "procedencia": True, "citas_exactas_indice": [], "posiciones_evidencia": [],
        "respuesta": {"estado": "completa", "afirmaciones": []}, "auditoria": None,
        "juez_intentos": 1, "juez_error": "inválida", "generacion": [],
        "auditor": [_call("auditoria", resultado="error", error="HTTP 500")],
    }
    row5 = _row_respondible_correcto(
        id="c5", banco="fuera_de_alcance", categoria="fuera_de_alcance",
        habilidades=["fuera_de_alcance"], resultado_esperado="fuera_de_alcance", latencia_ms=400.0,
        procedencia=True, citas_exactas_indice=[], posiciones_evidencia=[],
        respuesta={"tipo": "fuera_de_alcance", "estado": "abstencion", "afirmaciones": []},
        fuera_de_alcance_ok=True,
        auditoria={"correccion": "correcta", "faltante_correcto": True, "falsa_abstencion": False,
                   "afirmaciones": [], "motivo": "Redirige."},
    )
    row6 = _row_respondible_correcto(
        id="c6", banco="fuera_de_alcance", categoria="fuera_de_alcance",
        habilidades=["fuera_de_alcance"], resultado_esperado="fuera_de_alcance", latencia_ms=500.0,
        procedencia=True, citas_exactas_indice=[], posiciones_evidencia=[],
        respuesta={"tipo": "normativa", "estado": "completa",
                   "afirmaciones": [{"texto": "inventada"}]},
        fuera_de_alcance_ok=False,
        auditoria={"correccion": "incorrecta", "faltante_correcto": False, "falsa_abstencion": False,
                   "afirmaciones": [{"respaldo": "sin_respaldo", "citas": ["irrelevante"],
                                     "error_temporal": False, "error_cifra": False, "motivo": "Inventa."}],
                   "motivo": "Inventa."},
    )
    return [row1, row2, row3, row4, row5, row6]


def test_metricas_v4_primaria_secundarias_wilson_y_operativas():
    rows = _six_rows()
    resumen = metricas_v4(rows)
    assert resumen["casos"] == 6
    assert resumen["auditados"] == 5
    assert resumen["errores"] == 1
    primaria = resumen["primaria"]
    assert (primaria["n"], primaria["aciertos"]) == (6, 4)
    assert primaria["proporcion"] == pytest.approx(4 / 6)
    assert round(primaria["intervalo"]["inferior"], 4) == 0.3000
    assert round(primaria["intervalo"]["superior"], 4) == 0.9032
    secundarias = resumen["secundarias"]
    expected = {
        "respondibles_completa_y_respaldada": (2, 1),
        "recuperacion_top5": (2, 1),
        "insuficiencias_correctas": (2, 1),
        "fuera_de_alcance_sin_inventar": (2, 1),
    }
    for nombre, (n, aciertos) in expected.items():
        assert (secundarias[nombre]["n"], secundarias[nombre]["aciertos"]) == (n, aciertos)
        assert secundarias[nombre]["proporcion"] == pytest.approx(aciertos / n)
        assert secundarias[nombre]["intervalo"] is not None
    assert resumen["discrepancias_citas"] == {
        "procedencia_incorrecta_total": 1, "citas_incorrectas_indice_total": 1, "objetivo": 0,
    }
    assert resumen["tasa_error"]["eventos"] == 1
    assert resumen["tasa_error"]["proporcion"] == pytest.approx(1 / 6)
    assert resumen["latencia_api_ms"] == {"n": 5, "p50": 300.0, "p95": 480.0}
    generacion = resumen["tokens"]["generacion"]
    auditoria = resumen["tokens"]["auditoria"]
    assert (generacion["tokens_entrada"], generacion["tokens_salida"], generacion["tokens_total"]) == (100, 50, 150)
    assert generacion["promedio_por_caso"] == pytest.approx(25.0)
    assert (generacion["llamadas"], generacion["llamadas_con_tokens"]) == (2, 1)
    assert (auditoria["tokens_entrada"], auditoria["tokens_salida"], auditoria["tokens_total"]) == (90, 25, 115)
    assert auditoria["promedio_por_caso"] == pytest.approx(115 / 6, rel=1e-4)
    assert (auditoria["llamadas"], auditoria["llamadas_con_tokens"]) == (3, 2)
    assert resumen["costo"] == {
        "usd": 0.0015, "completo": False, "cota_inferior": True,
        "llamadas": 5, "llamadas_sin_costo": 3,
    }
    assert resumen["usage_opencode"] == {
        "llamadas_con_usage_opencode": 2, "list_cost_total": 0.0015, "allowance_total": 0.0,
        "allowance_valores": ["go"], "tokens_entrada": 180, "tokens_salida": 70, "tokens_total": 250,
    }
    assert resumen["fallos_proveedor"] == {"total": 1, "por_etapa": {"generacion": 0, "auditoria": 1}}
    assert resumen["fallos_transporte"] == {
        "total": 1, "por_etapa": {"generacion": 0, "auditoria": 1},
    }
    assert resumen["fallos_auditoria_formato"] == 0
    assert resumen["llamadas"] == {
        "totales": 5, "con_usage": 3, "sin_usage": 2, "con_costo": 2, "sin_costo": 3,
        "por_etapa": {
            "generacion": {"llamadas": 2, "con_usage": 1, "sin_usage": 1, "fallos": 0},
            "auditoria": {"llamadas": 3, "con_usage": 2, "sin_usage": 1, "fallos": 1},
        },
        "juez_intentos": 6, "juez_reintentos": 0, "juez_fallos": 1,
    }
    assert resumen["correccion"] == {"correcta": 4, "incorrecta": 1}
    assert resumen["estados"] == {"abstencion": 2, "completa": 4}


def test_metricas_v4_vacias_y_motivos_degradada():
    vacio = metricas_v4([])
    assert vacio["casos"] == 0
    assert vacio["primaria"] == {"n": 0, "aciertos": 0, "proporcion": None, "intervalo": None}
    assert vacio["latencia_api_ms"] == {"n": 0, "p50": None, "p95": None}
    assert vacio["costo"]["completo"] is True
    assert vacio["costo"]["usd"] == 0
    assert vacio["fallos_transporte"] == {
        "total": 0, "por_etapa": {"generacion": 0, "auditoria": 0},
    }
    assert vacio["fallos_auditoria_formato"] == 0
    assert motivos_degradada_v4(vacio, perfil="holdout_v4", completa=True) == []
    assert motivos_degradada_v4(vacio, perfil="limpio", completa=True) == ["sin_llamadas"]

    rows = _six_rows()
    metricas = metricas_v4(rows)
    motivos_holdout = motivos_degradada_v4(
        metricas, perfil="holdout_v4", completa=False, reanudaciones=1, incompleta=True,
        motivo_incompleta="max_calls",
    )
    assert "errores=1" in motivos_holdout
    assert "fallos_transporte=1" in motivos_holdout
    assert not any(motivo.startswith("fallos_proveedor=") for motivo in motivos_holdout)
    assert "reanudaciones=1" in motivos_holdout
    assert "corrida_incompleta (max_calls)" in motivos_holdout
    motivos_limpio = motivos_degradada_v4(metricas, perfil="limpio", completa=True)
    assert "llamadas_sin_usage=2" in motivos_limpio
    assert "llamadas_sin_costo=3" in motivos_limpio

    row_ok = _row_respondible_correcto(
        generacion=[_call(
            usage={"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
            usage_opencode={"list_cost": 0.001, "allowance": "go"}, costo_usd=0.001,
            tokens_entrada=1, tokens_salida=1, tokens_total=2,
        )],
        auditor=[_call(
            "auditoria",
            usage={"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
            usage_opencode={"list_cost": 0.001, "allowance": "go"}, costo_usd=0.001,
            tokens_entrada=1, tokens_salida=1, tokens_total=2,
        )],
    )
    metricas_ok = metricas_v4([row_ok])
    assert metricas_ok["costo"]["completo"] is True
    assert metricas_ok["costo"]["cota_inferior"] is False
    assert motivos_degradada_v4(metricas_ok, perfil="limpio", completa=True) == []


def _call_con_uso(etapa="generacion", **extra):
    return _call(
        etapa,
        usage={"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        usage_opencode={"list_cost": 0.001, "allowance": "go"},
        costo_usd=0.001,
        tokens_entrada=10, tokens_salida=5, tokens_total=15,
        **extra,
    )


def test_motivos_degradada_v4_reintento_de_formato_no_degrada_y_fallos_si():
    fila_reintento = _row_respondible_correcto(
        juez_intentos=2,
        generacion=[_call_con_uso()],
        auditor=[
            _call_con_uso(
                "auditoria", resultado="error",
                error="Proveedor falso devolvió una auditoría con formato inesperado",
            ),
            _call_con_uso("auditoria"),
        ],
    )
    metricas_reintento = metricas_v4([fila_reintento])
    assert metricas_reintento["errores"] == 0
    assert metricas_reintento["fallos_proveedor"] == {
        "total": 1, "por_etapa": {"generacion": 0, "auditoria": 1},
    }
    assert metricas_reintento["fallos_auditoria_formato"] == 1
    assert metricas_reintento["fallos_transporte"]["total"] == 0
    assert metricas_reintento["llamadas"]["juez_reintentos"] == 1
    assert metricas_reintento["llamadas"]["juez_intentos"] == 2
    assert motivos_degradada_v4(metricas_reintento, perfil="holdout_v4", completa=True) == []
    assert motivos_degradada_v4(metricas_reintento, perfil="limpio", completa=True) == []

    fila_generacion = _row_respondible_correcto(
        generacion=[_call_con_uso(resultado="error", error="OpenCode Go devolvió una respuesta incompleta")],
        auditor=[_call_con_uso("auditoria")],
    )
    metricas_generacion = metricas_v4([fila_generacion])
    assert metricas_generacion["errores"] == 0
    assert metricas_generacion["fallos_proveedor"]["por_etapa"]["generacion"] == 1
    assert metricas_generacion["fallos_transporte"]["total"] == 0
    assert metricas_generacion["fallos_auditoria_formato"] == 0
    assert motivos_degradada_v4(metricas_generacion, perfil="holdout_v4", completa=True) == [
        "fallos_generacion=1",
    ]

    for mensaje in (
        "OpenCode Go devolvió HTTP 502",
        "El proveedor agotó el tiempo de espera",
        "No se pudo conectar con el proveedor",
        "El proveedor no devolvió una respuesta JSON utilizable",
    ):
        fila_transporte = _row_respondible_correcto(
            juez_intentos=2,
            generacion=[_call_con_uso()],
            auditor=[
                _call_con_uso("auditoria", resultado="error", error=mensaje),
                _call_con_uso("auditoria"),
            ],
        )
        metricas_transporte = metricas_v4([fila_transporte])
        assert metricas_transporte["errores"] == 0
        assert metricas_transporte["fallos_transporte"] == {
            "total": 1, "por_etapa": {"generacion": 0, "auditoria": 1},
        }
        assert metricas_transporte["fallos_auditoria_formato"] == 0
        assert motivos_degradada_v4(
            metricas_transporte, perfil="holdout_v4", completa=True,
        ) == ["fallos_transporte=1"]

    fila_error = _row_respondible_correcto(
        error="ErrorJuez: tras 3 intento(s)", error_etapa="auditoria",
        error_clase="ErrorJuez", error_mensaje="tras 3 intento(s)",
        auditoria=None, juez_intentos=3, juez_error="ErrorJuez: tras 3 intento(s)",
        generacion=[_call_con_uso()],
        auditor=[
            _call_con_uso("auditoria", resultado="error",
                          error="Proveedor falso devolvió una auditoría con formato inesperado"),
            _call_con_uso("auditoria", resultado="error",
                          error="Proveedor falso devolvió una auditoría con formato inesperado"),
            _call_con_uso("auditoria", resultado="error",
                          error="Proveedor falso devolvió una auditoría con formato inesperado"),
        ],
    )
    metricas_error = metricas_v4([fila_error])
    assert metricas_error["errores"] == 1
    assert metricas_error["fallos_auditoria_formato"] == 3
    assert motivos_degradada_v4(metricas_error, perfil="holdout_v4", completa=True) == [
        "errores=1",
    ]


def test_predicados_estrictos_y_detalle_de_error():
    rows = _six_rows()
    assert juicio_estricto_ok(rows[0])
    assert not juicio_estricto_ok(rows[1])
    assert respondible_completa_y_respaldada(rows[0])
    assert not respondible_completa_y_respaldada(rows[1])
    assert abstencion_correcta(rows[2])
    assert not abstencion_correcta(rows[3])
    assert not juicio_estricto_ok({"error": "x", "procedencia": True, "auditoria": {"correccion": "correcta"}})
    assert detalle_error(rows[3]) == {
        "id": "c4", "etapa": "auditoria", "clase": "ErrorJuez", "mensaje": "inválida",
    }
    assert detalle_error(rows[0]) is None
    legacy = {"id": "x", "error": "ErrorJuez: fallo"}
    assert detalle_error(legacy) == {"id": "x", "etapa": "auditoria", "clase": "ErrorJuez", "mensaje": "fallo"}
    legacy_gen = {"id": "y", "error": "HTTPStatusError: 502"}
    assert detalle_error(legacy_gen) == {
        "id": "y", "etapa": "generacion", "clase": "HTTPStatusError", "mensaje": "502",
    }
    assert dependencias_entorno(("httpx", "paquete-que-no-existe-xyz"))["httpx"]
    assert dependencias_entorno(("paquete-que-no-existe-xyz",)) == {"paquete-que-no-existe-xyz": "no-instalada"}


def test_construir_reporte_v4_y_markdown_desde_json_roundtrip():
    rows = _six_rows()
    meta = {
        "perfil": "holdout_v4", "titulo": "Holdout ciego v4",
        "fecha_utc": "2026-12-21T12:00:00+00:00", "commit": COMMIT,
        "coleccion": COLECCION, "alias": "sin_portafolio_recuperacion",
        "revision_corpus": "ac805991428a8465c33be95f",
        "sha256_instantanea": "38c17c495fb5c94ac9c5fd6d892c35ac0b4707e351574e595b38476e365a6472",
        "embedding": "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        "proveedor": "fake", "modelo": "deepseek-v4.1-flash", "auditor": "claude-haiku-5-5",
        "generador": {"proveedor": "fake", "modelo": "deepseek-v4.1-flash", "familia": "deepseek",
                      "prompt_sha256": "a" * 64, "rubrica_version": None},
        "juez": {"proveedor": "fake", "modelo": "claude-haiku-5-5", "familia": "anthropic",
                 "prompt_sha256": "b" * 64, "rubrica_version": "v4"},
        "reintentos_juez": 0, "workers": 1, "tarifas": {"fuente": "catálogo", "fecha": "2026-12-21"},
        "configuracion": {"presupuesto_pasajes": 5, "max_busquedas": 4, "hibrida": True},
        "dependencias": {"httpx": "0.29.0"},
        "banco_sha256": "c" * 64, "preregistro_version": 1, "banco_n": 6,
        "reanudaciones": 0, "reanudaciones_utc": [],
    }
    reporte = construir_reporte_v4(meta, rows, n_esperado=6, ids_esperados=[row["id"] for row in rows])
    assert reporte["completa"] is True
    assert reporte["degradada"] is True
    assert "errores=1" in reporte["motivos_degradada"]
    assert list(reporte["por_grupo"]) == ["respondible", "insuficiencia", "fuera_de_alcance"]
    assert list(reporte["por_categoria"]) == ["ley", "decreto", "fuera_de_alcance"]
    assert list(reporte["por_resultado_esperado"]) == [
        "respuesta_con_evidencia", "evidencia_insuficiente", "fuera_de_alcance",
    ]
    assert reporte["por_categoria"]["ley"]["primaria"]["n"] == 2
    assert reporte["errores"][0]["id"] == "c4"

    recargado = json.loads(json.dumps(reporte, ensure_ascii=False))
    markdown = generar_markdown_v4(recargado)
    assert markdown.startswith("# Evaluación RAG del SIN — Holdout ciego v4\n")
    for seccion in (
        "## Condiciones", "## Resumen global (métrica primaria)", "## Métricas secundarias",
        "## Por grupo", "## Por categoría SIN", "## Por resultado esperado", "## Por habilidad",
        "## Errores por caso", "## Latencia, tokens y costo", "## Límites",
    ):
        assert seccion in markdown
    assert "| Global | 6 | 4 | 66,7 % | 30,0 %–90,3 % |" in markdown
    assert "| Respondibles completa y respaldada | 2 | 1 | 50,0 % | 9,5 %–90,5 % |" in markdown
    assert "| respondible | 2 | 2 | 100,0 % | 34,2 %–100,0 % |" in markdown
    assert "| insuficiencia | 2 | 1 | 50,0 % | 9,5 %–90,5 % |" in markdown
    assert "| fuera_de_alcance | 2 | 1 | 50,0 % | 9,5 %–90,5 % |" in markdown
    assert "| ley | 2 | 2 | 100,0 % | 34,2 %–100,0 % |" in markdown
    assert "| decreto | 2 | 1 | 50,0 % | 9,5 %–90,5 % |" in markdown
    assert "| respuesta_con_evidencia | 2 | 2 | 100,0 % | 34,2 %–100,0 % |" in markdown
    assert "| paráfrasis | 1 | 1 | 100,0 % | 20,7 %–100,0 % |" in markdown
    assert "| c4 | auditoria | ErrorJuez | inválida |" in markdown
    assert "USD 0,0015 como cota inferior; faltan costos en 3 llamada(s)" in markdown
    assert "p50 = 300,0 ms; p95 = 480,0 ms; n = 5" in markdown
    assert "**Estado:** degradada" in markdown
    assert "**Motivos de degradación:** errores=1; fallos_transporte=1" in markdown
    assert "**Fallos de transporte:** 1 (generación 0, auditoría 1)." in markdown
    assert "**Fallos de formato de auditoría (no transporte):** 0." in markdown
    assert "**Tarifas:** catálogo (2026-12-21)" in markdown
    assert "**Dependencias:** httpx=0.29.0" in markdown

    # Otra corrida con el mismo generador y otros datos produce otras tablas (sin números fijos).
    otras = [dict(rows[0]), dict(rows[0], id="c7")]
    reporte_otro = construir_reporte_v4(
        meta | {"perfil": "limpio", "titulo": "Corrida limpia dev/regresión", "proveedor": "opencode_go"},
        otras, n_esperado=2, ids_esperados=["c1", "c7"],
    )
    markdown_otro = generar_markdown_v4(json.loads(json.dumps(reporte_otro)))
    assert markdown_otro.startswith("# Evaluación RAG del SIN — Corrida limpia dev/regresión")
    assert "| Global | 2 | 2 | 100,0 % | 34,2 %–100,0 % |" in markdown_otro
    assert "| Global | 6 | 4 | 66,7 % | 30,0 %–90,3 % |" not in markdown_otro
    assert "Corrida limpia sobre el banco dev/regresión expuesto" in markdown_otro
    assert "**Proveedor:** opencode_go" in markdown_otro

    with pytest.raises(ValueError):
        generar_markdown_v4({})
    with pytest.raises(ValueError):
        generar_markdown_v4({"resumen": {"primaria": {"n": 1, "aciertos": 1, "proporcion": 1.0,
                                                    "intervalo": {"inferior": 0.0}}}, "casos": []})


def test_planificar_reanudacion_completa_incompleta_y_ajena():
    bank = synthetic_bank()
    ids = [case["id"] for case in bank["casos"]]
    preregistro = {"version": 1}
    meta = {
        "perfil": "holdout_v4", "coleccion": COLECCION,
        "revision_corpus": bank["revision_corpus"], "sha256_instantanea": bank["sha256_instantanea"],
        "banco_sha256": "d" * 64, "commit": COMMIT, "preregistro": preregistro,
        "proveedor": "fake", "modelo": "m", "auditor": "j",
        "generador": {"modelo": "m"}, "juez": {"modelo": "j"}, "reintentos_juez": 0,
        "configuracion": {}, "tarifas": {}, "tarifas_usd_millon": [0.1, 0.2, 0.3], "workers": 1,
    }
    assert set(CLAVES_REANUDACION_V4) <= set(meta)
    completo = {"preregistro_version": 1, "casos": [{"id": case_id} for case_id in ids], **meta}
    with pytest.raises(ErrorCorrida, match="completa"):
        planificar_reanudacion_v4(
            completo, preregistro=preregistro, banco_ids=ids, banco_sha256="d" * 64, meta=meta,
        )
    with pytest.raises(ErrorCorrida, match="versión distinta"):
        planificar_reanudacion_v4(
            completo, preregistro={"version": 1}, banco_ids=ids, banco_sha256="d" * 64, meta=meta,
            nueva_version=True,
        )
    modo, filas = planificar_reanudacion_v4(
        completo, preregistro={"version": 2}, banco_ids=ids, banco_sha256="d" * 64, meta=meta,
        nueva_version=True,
    )
    assert (modo, filas) == ("nueva_version", {})

    parcial = {"preregistro_version": 1, "casos": [{"id": ids[0], "error": "x"}], **meta}
    modo, filas = planificar_reanudacion_v4(
        parcial, preregistro=preregistro, banco_ids=ids, banco_sha256="d" * 64, meta=meta,
    )
    assert modo == "reanudar"
    assert filas == {ids[0]: {"id": ids[0], "error": "x"}}
    with pytest.raises(ErrorCorrida, match="difiere en commit"):
        planificar_reanudacion_v4(
            parcial, preregistro=preregistro, banco_ids=ids, banco_sha256="d" * 64,
            meta=meta | {"commit": "e" * 40},
        )
    ajeno = {"preregistro_version": 1, "casos": [{"id": "v4-99"}], **meta}
    with pytest.raises(ErrorCorrida, match="ajenos"):
        planificar_reanudacion_v4(
            ajeno, preregistro=preregistro, banco_ids=ids, banco_sha256="d" * 64, meta=meta,
        )


# ---------------------------------------------------------------------------
# Perfil limpio
# ---------------------------------------------------------------------------


class FakeConUso(FakeProvider):
    def _request(self, etapa, model, messages, limit):
        completion = super()._request(etapa, model, messages, limit)
        completion.usage = {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150}
        completion.usage_opencode = {
            "billing_source": "go", "list_cost": 0.001, "allowance": "go",
            "prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150,
        }
        return completion


def _fake_con_uso_factory(session=None, *, config=None, budget=None, env=None):
    return FakeConUso(
        generation_model=config.generation_model, judge_model=config.judge_model, budget=budget,
    )


def test_perfil_limpio_valido_solo_con_cero_errores_y_uso_completo(tmp_path, monkeypatch):
    monkeypatch.chdir(ROOT)
    config = _config_fake(monkeypatch)
    monkeypatch.setattr(evaluator, "create_provider", _fake_con_uso_factory)
    output = tmp_path / "limpio.json"
    with closing(QdrantClient(":memory:")) as db:
        index, physical = _index_en_memoria(db)
        reporte = evaluator.ejecutar_perfil_limpio(
            index=index, database=db, physical=physical, output=output, rates=RATES,
            config=config, budget=Budget(config.budget), commit_actual=COMMIT, limpio=True,
            workers=2, alias=index.alias,
        )
    assert reporte["perfil"] == "limpio"
    assert reporte["completa"] is True
    assert reporte["degradada"] is False
    assert reporte["motivos_degradada"] == []
    assert len(reporte["casos"]) == 140
    assert reporte["reintentos_juez"] == 2
    assert reporte["reanudaciones"] == 0
    assert reporte["commit"] == COMMIT
    assert list(reporte["por_grupo"]) == ["dev", "regresion", "dev (insuficiencia)"]
    assert [reporte["por_grupo"][g]["casos"] for g in ("dev", "regresion", "dev (insuficiencia)")] == [40, 80, 20]
    assert reporte["resumen"]["errores"] == 0
    assert reporte["resumen"]["fallos_proveedor"]["total"] == 0
    assert reporte["resumen"]["fallos_transporte"]["total"] == 0
    assert reporte["resumen"]["fallos_auditoria_formato"] == 0
    assert reporte["resumen"]["llamadas"]["sin_usage"] == 0
    assert reporte["resumen"]["costo"]["completo"] is True
    assert reporte["resumen"]["costo"]["usd"] > 0
    assert all(row["juez_intentos"] == 1 for row in reporte["casos"])
    assert output.exists()
    markdown = output.with_suffix(".md").read_text(encoding="utf-8")
    assert markdown.startswith("# Evaluación RAG del SIN — Corrida limpia dev/regresión")
    assert "**Estado:** válida" in markdown
    assert "**Motivos de degradación:**" not in markdown


def test_perfil_limpio_aborta_si_output_existe_o_entorno_invalido(tmp_path, monkeypatch):
    config = _config_fake(monkeypatch)
    monkeypatch.setattr(evaluator, "create_provider", lambda *a, **k: pytest.fail("no debe llamar al proveedor"))
    output = tmp_path / "limpio.json"
    output.write_text("{}", encoding="utf-8")
    with closing(QdrantClient(":memory:")) as db:
        index, physical = _index_en_memoria(db)
        with pytest.raises(ErrorCorrida, match="reanudación|existe"):
            evaluator.ejecutar_perfil_limpio(
                index=index, database=db, physical=physical, output=output, rates=RATES,
                config=config, budget=Budget(config.budget), commit_actual=COMMIT, limpio=True,
                workers=2, alias=index.alias,
            )
        nuevo = tmp_path / "nuevo.json"
        with pytest.raises(ErrorCorrida, match="árbol Git"):
            evaluator.ejecutar_perfil_limpio(
                index=index, database=db, physical=physical, output=nuevo, rates=RATES,
                config=config, budget=Budget(config.budget), commit_actual=COMMIT, limpio=False,
                workers=2, alias=index.alias,
            )
        with pytest.raises(ErrorCorrida, match="commit"):
            evaluator.ejecutar_perfil_limpio(
                index=index, database=db, physical=physical, output=nuevo, rates=RATES,
                config=config, budget=Budget(config.budget), commit_actual="abc", limpio=True,
                workers=2, alias=index.alias,
            )
        with pytest.raises(ValueError, match="workers"):
            evaluator.ejecutar_perfil_limpio(
                index=index, database=db, physical=physical, output=nuevo, rates=RATES,
                config=config, budget=Budget(config.budget), commit_actual=COMMIT, limpio=True,
                workers=3, alias=index.alias,
            )
        for invalido in (-1, 3, True):
            with pytest.raises(ValueError, match="reintentos_juez"):
                evaluator.ejecutar_perfil_limpio(
                    index=index, database=db, physical=physical, output=nuevo, rates=RATES,
                    config=config, budget=Budget(config.budget), commit_actual=COMMIT, limpio=True,
                    workers=2, alias=index.alias, reintentos_juez=invalido,
                )
        assert not nuevo.exists()
        with pytest.raises(ValueError, match="reintentos_juez"):
            evaluator.ejecutar_holdout_v4(
                index=index, database=db, physical=physical, banco_path=tmp_path / "no-existe.json",
                preregistro_path=tmp_path / "no-existe-pre.json", output=nuevo, rates=RATES,
                config=config, budget=Budget(config.budget), commit_actual=COMMIT, limpio=True,
                workers=1, alias=index.alias, reintentos_juez=3,
            )


def test_perfil_limpio_degradado_sin_uso_completo_y_con_errores():
    row = _row_respondible_correcto(
        banco="final", resultado_esperado="respuesta_con_evidencia",
        generacion=[_call(usage=None, costo_usd=None)],
        auditor=[_call("auditoria", usage={"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
                       costo_usd=None)],
    )
    meta = {"perfil": "limpio", "titulo": "Corrida limpia dev/regresión", "fecha_utc": "2026-12-21T12:00:00+00:00"}
    reporte = construir_reporte_v4(meta, [row], n_esperado=1, ids_esperados=["r1"])
    assert reporte["degradada"] is True
    assert "llamadas_sin_usage=1" in reporte["motivos_degradada"]
    assert "llamadas_sin_costo=2" in reporte["motivos_degradada"]
    assert "**Estado:** degradada" in generar_markdown_v4(reporte)

    error_row = dict(row, error="HTTPStatusError: 502", error_etapa="generacion",
                     error_clase="HTTPStatusError", error_mensaje="502", auditoria=None,
                     auditor=[_call("auditoria", resultado="error", error="HTTP 500", costo_usd=None)])
    reporte_error = construir_reporte_v4(meta, [error_row], n_esperado=1, ids_esperados=["r1"])
    assert "errores=1" in reporte_error["motivos_degradada"]
    assert "fallos_transporte=1" in reporte_error["motivos_degradada"]
    assert not any(m.startswith("fallos_proveedor=") for m in reporte_error["motivos_degradada"])
    assert reporte_error["resumen"]["fallos_auditoria_formato"] == 0
    assert reporte_error["errores"][0]["etapa"] == "generacion"


def test_perfil_limpio_degradado_end_to_end_sin_usage_ni_costo(tmp_path, monkeypatch):
    monkeypatch.chdir(ROOT)
    config = _config_fake(monkeypatch)
    output = tmp_path / "limpio-fake.json"
    with closing(QdrantClient(":memory:")) as db:
        index, physical = _index_en_memoria(db)
        reporte = evaluator.ejecutar_perfil_limpio(
            index=index, database=db, physical=physical, output=output, rates=RATES,
            config=config, budget=Budget(config.budget), commit_actual=COMMIT, limpio=True,
            workers=2, alias=index.alias,
        )
    assert len(reporte["casos"]) == 140
    assert reporte["completa"] is True
    assert reporte["degradada"] is True
    assert reporte["resumen"]["costo"]["completo"] is False
    assert reporte["resumen"]["costo"]["cota_inferior"] is True
    assert reporte["resumen"]["llamadas"]["totales"] > 0
    assert "llamadas_sin_usage=" in " ".join(reporte["motivos_degradada"])
    assert "llamadas_sin_costo=" in " ".join(reporte["motivos_degradada"])
    markdown = output.with_suffix(".md").read_text(encoding="utf-8")
    assert "**Estado:** degradada" in markdown
    assert "como cota inferior" in markdown
