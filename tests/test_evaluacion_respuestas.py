from rag_sin.juez import HASH_PROMPT, RUBRICA_VERSION, hash_prompt
from rag_sin.providers import ANSWER_PROMPT, ProviderConfig
from scripts import evaluar_respuestas_sin as evaluator
from scripts import verificar_bancos_evaluacion_sin as verifier
from scripts.evaluar_respuestas_sin import (
    audit_citations,
    cost_usd,
    development_bank,
    final_bank,
)


def test_development_bank_preserves_all_historical_cases():
    cases = list(development_bank())
    assert len(cases) == len({case['id'] for _, case, _ in cases}) == 134
    assert sum(group == 'insuficiencia' for group, _, _ in cases) == 13


def test_final_v3_preserves_respondible_regressions_and_uses_new_insufficiencies(monkeypatch):
    def case(id_, status):
        return {"id": id_, "resultado_esperado": status}

    respondible = "respuesta_con_evidencia"
    insufficient = "evidencia_insuficiente"
    monkeypatch.setattr(verifier, "main", lambda version: None)
    monkeypatch.setattr(evaluator, "development_cases", lambda: [
        ("regresion", case("historica", respondible), {}),
        ("tematica", case("desarrollo", respondible), {}),
    ])
    banks = {
        "banco-final-v2.json": {
            "casos": [case("respondible", respondible), case("anterior", insufficient)]},
        "banco-final-v3.json": {"casos": [case("nueva", insufficient)]},
    }
    monkeypatch.setattr(evaluator, "read_json", lambda path: banks[path.name])
    previous = list(final_bank(2))
    current = list(final_bank(3))
    assert len(current) == len({case["id"] for _, case, _ in current}) == 3
    assert [(group, case["id"]) for group, case, _ in current if group != "insuficiencia"] == [
        (group, case["id"]) for group, case, _ in previous if group != "insuficiencia"
    ]
    previous_missing = {case["id"] for group, case, _ in previous if group == "insuficiencia"}
    current_missing = {case["id"] for group, case, _ in current if group == "insuficiencia"}
    assert current_missing == {"nueva"}
    assert not previous_missing & current_missing


def test_strict_abstention_excludes_false_abstention_and_unbacked_context():
    row = {
        "error": None, "procedencia": True, "citas_exactas_indice": [],
        "respuesta": {"estado": "abstencion"},
        "auditoria": {"correccion": "correcta", "faltante_correcto": True,
                      "falsa_abstencion": False, "afirmaciones": []},
    }
    assert evaluator.correct_abstention(row)
    assert not evaluator.correct_abstention(
        row | {"auditoria": row["auditoria"] | {"falsa_abstencion": True}})
    assert not evaluator.correct_abstention(
        row | {"auditoria": row["auditoria"] | {"correccion": "parcial"}})


def test_citation_must_match_retrieved_passage_and_physical_record():
    passage = {'id': 'x', 'documento': 'd', 'norma': 'Ley 1', 'revision': 'r',
               'articulo': '1', 'pagina_pdf': 2, 'url': 'https://example.org#page=2', 'fragmento': 'Texto'}
    result = {'pasajes_recuperados': [passage], 'afirmaciones': [
        {'texto': 'Texto', 'citas': [passage]},
        {'texto': 'Texto', 'citas': [passage | {'pagina_pdf': 3}]},
    ]}
    assert audit_citations(result, {'x': passage}) == [[True], [False]]
    assert audit_citations(result, {}) == [[False], [False]]


def test_cost_uses_cache_and_output_rates():
    assert cost_usd({'prompt_cache_hit_tokens': 1000000, 'prompt_cache_miss_tokens': 1000000,
                     'completion_tokens': 1000000}, (0.003, 0.15, 0.6)) == 0.753


def test_metadatos_modelos_distinguen_generador_y_juez_y_claves_de_reanudacion():
    config = ProviderConfig.from_env({
        "SIN_PROVIDER": "opencode_go",
        "OPENCODE_API_KEY": "secreto",
    })
    meta = evaluator.metadatos_modelos(config)
    assert meta["modelo"] == "deepseek-v4.1-flash"
    assert meta["auditor"] == "claude-haiku-5-5"
    assert meta["proveedor"] == "opencode_go"
    assert meta["generador"] == {
        "proveedor": "opencode_go",
        "modelo": "deepseek-v4.1-flash",
        "familia": "deepseek",
        "prompt_sha256": hash_prompt(ANSWER_PROMPT),
        "rubrica_version": None,
    }
    assert meta["juez"] == {
        "proveedor": "opencode_go",
        "modelo": "claude-haiku-5-5",
        "familia": "anthropic",
        "prompt_sha256": HASH_PROMPT,
        "rubrica_version": RUBRICA_VERSION,
    }
    for key in ("modelo", "auditor", "generador", "juez", "reintentos_juez"):
        assert key in evaluator.CLAVES_REANUDACION
    previo_sin_campos_nuevos = {"modelo": meta["modelo"], "auditor": meta["auditor"]}
    assert any(
        previo_sin_campos_nuevos.get(key) != meta.get(key)
        for key in evaluator.CLAVES_REANUDACION
    )


def test_summarize_cuenta_intentos_reintentos_y_fallos_del_juez():
    def row(**extra):
        base = {
            "banco": "final", "error": None, "procedencia": True,
            "citas_exactas_indice": [], "posiciones_evidencia": [],
            "respuesta": {"estado": "completa"},
            "auditoria": {
                "correccion": "correcta", "faltante_correcto": False,
                "falsa_abstencion": False, "afirmaciones": [],
            },
            "generacion": [], "auditor": [],
        }
        return base | extra

    rows = [
        row(juez_intentos=1),
        row(juez_intentos=3),
        row(error="ErrorJuez: inválida", auditoria=None, juez_intentos=2,
            juez_error="ErrorJuez: inválida"),
    ]
    resumen = evaluator.summarize(rows)
    assert resumen["juez_intentos"] == 6
    assert resumen["juez_reintentos"] == 3
    assert resumen["juez_fallos"] == 1
    assert resumen["errores"] == 1
    assert resumen["procedencia_incorrecta"] == 0
    assert resumen["citas_incorrectas_indice"] == 0
