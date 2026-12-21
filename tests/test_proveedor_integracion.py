import json
from contextlib import closing
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient

from rag_sin import api
from rag_sin.corpus import Passage
from rag_sin.index import Index, published_collection
from rag_sin.providers import (
    Budget,
    BudgetExceeded,
    BudgetLimits,
    FakeProvider,
    ProviderError,
    create_provider,
)
from scripts import evaluar_respuestas_sin as evaluator

FIXTURES = Path(__file__).parent / "fixtures"


def fixture_json(relative: str) -> dict:
    return json.loads((FIXTURES / relative).read_text(encoding="utf-8"))


EVIDENCIA = [{"id": "P1", "norma": "Ley 1", "pagina_pdf": 1, "fragmento": "Texto."}]


def test_api_con_sin_provider_fake_responde_sin_claves_ni_red(monkeypatch):
    monkeypatch.delenv("OPENCODE_API_KEY", raising=False)
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.setenv("SIN_PROVIDER", "fake")
    monkeypatch.setattr(httpx.Client, "post", lambda *args, **kwargs: pytest.fail("no debe hacer red"))
    with closing(QdrantClient(":memory:")) as database:
        index = Index(database)
        index.publish([Passage(
            "1", "Ley 14.500", "rev", "1", 1, "https://example.org/ley#page=1",
            "El juzgado está en Gobernador Crespo.",
        )])
        monkeypatch.setattr(api, "qdrant_client", lambda: database)
        monkeypatch.setattr(api, "find_spec", lambda _: None, raising=False)
        with TestClient(api.create_app()) as client:
            response = client.post("/consultas", json={"pregunta": "¿Dónde está el juzgado?"})
            provider = client.app.state.provider
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["estado"] == "completa"
    assert result["afirmaciones"][0]["citas"][0]["norma"] == "Ley 14.500"
    assert provider.provider_name == "fake"
    assert [call.etapa for call in provider.calls] == ["generacion"]


def test_evaluador_con_sin_provider_fake_genera_y_audita_sin_red(monkeypatch):
    monkeypatch.delenv("OPENCODE_API_KEY", raising=False)
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.setenv("SIN_PROVIDER", "fake")
    monkeypatch.setattr(httpx.Client, "post", lambda *args, **kwargs: pytest.fail("no debe hacer red"))
    with closing(QdrantClient(":memory:")) as database:
        index = Index(database)
        index.publish([Passage(
            "1", "Ley 1", "rev", "1", 1, "https://example.org/l#page=1",
            "La ley fija el horario de atención.",
        )])
        physical = published_collection(database, index.alias)
        catalog = {item["documento"]: item for item in index.documents()}
        case = {
            "id": "caso-1",
            "pregunta": "¿Qué horario fija la Ley 1?",
            "resultado_esperado": "respuesta_con_evidencia",
        }
        with httpx.Client() as session:
            row = evaluator.evaluate(
                index, database, physical, session, ("final", case, {}),
                (0.003, 0.15, 0.6), catalog,
            )
    assert row["error"] is None, row["error"]
    assert row["respuesta"]["estado"] == "completa"
    assert row["auditoria"]["correccion"] == "correcta"
    assert row["auditoria"]["afirmaciones"][0]["citas"] == ["exacta"]
    assert [(call["etapa"], call["proveedor"]) for call in row["generacion"]] == [("generacion", "fake")]
    assert [(call["etapa"], call["proveedor"]) for call in row["auditor"]] == [("auditoria", "fake")]


def test_evaluador_detiene_el_caso_al_agotarse_el_presupuesto(monkeypatch):
    monkeypatch.delenv("OPENCODE_API_KEY", raising=False)
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.setenv("SIN_PROVIDER", "fake")
    budget = Budget(BudgetLimits(max_calls=1))
    with closing(QdrantClient(":memory:")) as database:
        index = Index(database)
        index.publish([Passage(
            "1", "Ley 1", "rev", "1", 1, "https://example.org/l#page=1",
            "La ley fija el horario de atención.",
        )])
        physical = published_collection(database, index.alias)
        catalog = {item["documento"]: item for item in index.documents()}
        case = {
            "id": "caso-1",
            "pregunta": "¿Qué horario fija la Ley 1?",
            "resultado_esperado": "respuesta_con_evidencia",
        }
        with httpx.Client() as session:
            row = evaluator.evaluate(
                index, database, physical, session, ("final", case, {}),
                (0.003, 0.15, 0.6), catalog, budget=budget,
            )
    assert budget.incomplete and budget.exceeded_reason == "max_calls"
    assert "BudgetExceeded" in (row["error"] or "")
    assert len(row["generacion"]) == 1
    assert row["auditor"] == []
    assert row["auditoria"] is None


def test_judge_usa_auditoria_del_proveedor_y_valida_alineacion():
    provider = FakeProvider()
    case = {"id": "c1", "pregunta": "¿Cuándo?", "resultado_esperado": "respuesta_con_evidencia"}
    result = {"afirmaciones": [{"texto": "Abre el 1 de enero.", "citas": [{"id": "x"}]}]}
    audit = evaluator.judge(provider, case, {}, "final", result)
    assert audit["correccion"] == "correcta"
    assert provider.calls[-1].etapa == "auditoria"
    with pytest.raises(ValueError, match="omitió"):
        evaluator.judge(FakeProvider(audits={"¿Cuándo?": {
            "correccion": "correcta", "faltante_correcto": False, "falsa_abstencion": False,
            "afirmaciones": [], "motivo": "Vacía.",
        }}), case, {}, "final", result)


def test_presupuesto_compartido_entre_etapas_y_segundos(monkeypatch):
    monkeypatch.setenv("OPENCODE_API_KEY", "secreto-go")

    def respond(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=fixture_json("opencode_go/chat_completions.json"))

    budget = Budget(BudgetLimits(max_calls=1))
    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        provider = create_provider(
            client,
            env={"SIN_PROVIDER": "opencode_go", "SIN_OPENCODE_SESSION": "s"},
            budget=budget,
        )
        provider.answer("¿Uno?", EVIDENCIA)
        with pytest.raises(BudgetExceeded, match="max_calls"):
            provider.audit([{"role": "user", "content": "{}"}])
    assert budget.incomplete and len(provider.calls) == 1

    now = [0.0]
    time_budget = Budget(BudgetLimits(max_seconds=5), clock=lambda: now[0])
    fake = FakeProvider(budget=time_budget)
    fake.answer("¿Uno?", EVIDENCIA)
    now[0] = 10.0
    with pytest.raises(BudgetExceeded, match="max_seconds"):
        fake.answer("¿Dos?", EVIDENCIA)
    assert time_budget.exceeded_reason == "max_seconds"


def test_proveedor_corta_corrida_al_superar_tokens_o_usd(monkeypatch):
    monkeypatch.setenv("OPENCODE_API_KEY", "secreto-go")

    def respond(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=fixture_json("opencode_go/chat_completions.json"))

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        token_provider = create_provider(
            client,
            env={"SIN_PROVIDER": "opencode_go", "SIN_OPENCODE_SESSION": "s"},
            budget=Budget(BudgetLimits(max_tokens=1000)),
        )
        with pytest.raises(BudgetExceeded, match="max_tokens"):
            token_provider.answer("¿Uno?", EVIDENCIA)
        assert token_provider.budget.incomplete
        assert token_provider.calls[0].resultado == "ok"
        assert token_provider.calls[0].tokens_total == 1380
        with pytest.raises(BudgetExceeded, match="max_tokens"):
            token_provider.answer("¿Dos?", EVIDENCIA)
        assert len(token_provider.calls) == 1

        usd_provider = create_provider(
            client,
            env={"SIN_PROVIDER": "opencode_go", "SIN_OPENCODE_SESSION": "s"},
            budget=Budget(BudgetLimits(max_usd=0.0002)),
        )
        with pytest.raises(BudgetExceeded, match="max_usd"):
            usd_provider.answer("¿Uno?", EVIDENCIA)
        assert usd_provider.budget.exceeded_reason == "max_usd"
        assert usd_provider.budget.snapshot()["incompleta"] is True


def test_fake_acepta_fixtures_en_archivo_y_valida_esquema(tmp_path):
    path = tmp_path / "fixtures.json"
    path.write_text(json.dumps({
        "generation": {
            "¿Pregunta grabada?": {
                "estado": "parcial",
                "afirmaciones": [{"texto": "Dato grabado.", "evidencias": ["P1"]}],
                "evidencia_faltante": "Falta el resto.",
            },
        },
        "audit": {
            "default": {
                "correccion": "dudosa", "faltante_correcto": False, "falsa_abstencion": False,
                "afirmaciones": [], "motivo": "Fixture con esquema inválido.",
            },
        },
    }), encoding="utf-8")
    provider = create_provider(env={"SIN_PROVIDER": "fake", "SIN_FAKE_FIXTURES": str(path)})
    answer = provider.answer("¿Pregunta grabada?", EVIDENCIA)
    assert answer["estado"] == "parcial"
    audit_messages = [{
        "role": "user",
        "content": json.dumps({
            "pregunta": "¿Pregunta grabada?",
            "respuesta": {"afirmaciones": [{"texto": "Dato.", "citas": [{"id": "x"}]}]},
        }),
    }]
    with pytest.raises(ProviderError, match="auditoría"):
        provider.audit(audit_messages)
    assert provider.calls[-1].resultado == "error"

    with pytest.raises(ProviderError, match="fixtures"):
        create_provider(env={"SIN_PROVIDER": "fake", "SIN_FAKE_FIXTURES": str(tmp_path / "no-existe.json")})


def test_config_rechaza_tarifas_y_presupuestos_invalidos():
    with pytest.raises(ValueError, match="SIN_MODEL_RATES"):
        create_provider(env={"SIN_PROVIDER": "fake", "SIN_MODEL_RATES": "no-json"})
    with pytest.raises(ValueError, match="SIN_BUDGET_MAX_CALLS"):
        create_provider(env={"SIN_PROVIDER": "fake", "SIN_BUDGET_MAX_CALLS": "-1"})
    with pytest.raises(ValueError, match="SIN_BUDGET_MAX_USD"):
        create_provider(env={"SIN_PROVIDER": "fake", "SIN_BUDGET_MAX_USD": "mucho"})
