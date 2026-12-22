import json
import logging
from pathlib import Path

import httpx
import pytest

from rag_sin.contracts import Audit
from rag_sin.providers import (
    OPENCODE_GO_DEFAULT_BASE_URL,
    Budget,
    BudgetExceeded,
    BudgetLimits,
    CallRecord,
    ErrorFormatoSalida,
    FakeProvider,
    ProviderConfig,
    ProviderError,
    create_provider,
)

FIXTURES = Path(__file__).parent / "fixtures"


def fixture_json(relative: str) -> dict:
    return json.loads((FIXTURES / relative).read_text(encoding="utf-8"))


EVIDENCIA = [{
    "id": "P1",
    "documento": "123-456",
    "norma": "Resolución 25/2020",
    "articulo": "7",
    "pagina_pdf": 2,
    "fragmento": "Se autoriza la ejecución de una obra.",
}]


def go_env(**overrides: str) -> dict[str, str]:
    return {
        "SIN_PROVIDER": "opencode_go",
        "SIN_OPENCODE_SESSION": "sesion-prueba",
        **overrides,
    }


def test_fake_es_determinista_y_configurable_por_respuestas():
    provider = FakeProvider(responses={
        "¿Cuándo abre?": {
            "estado": "completa",
            "afirmaciones": [{"texto": "Abre el 1 de enero.", "evidencias": ["P1"]}],
            "evidencia_faltante": None,
        }
    })
    evidence = [{"id": "P1", "norma": "Ley 1", "pagina_pdf": 1, "fragmento": "Abre el 1 de enero."}]
    first = provider.answer("¿Cuándo abre?", evidence)
    assert first == {
        "estado": "completa",
        "afirmaciones": [{"texto": "Abre el 1 de enero.", "evidencias": ["P1"]}],
        "evidencia_faltante": None,
    }
    assert provider.answer("¿Cuándo abre?", evidence) == first
    assert FakeProvider(responses={"¿Cuándo abre?": first}).answer("¿Cuándo abre?", evidence) == first

    default = FakeProvider()
    blank = default.answer("¿Cuándo abre?", evidence)
    assert blank == default.answer("¿Cuándo abre?", evidence)
    assert blank["estado"] == "completa"
    assert blank["afirmaciones"][0]["evidencias"] == ["P1"]
    assert default.answer("¿Cuándo abre?", [])["estado"] == "abstencion"

    record = provider.calls[0]
    assert isinstance(record, CallRecord)
    assert record.etapa == "generacion"
    assert record.proveedor == "fake"
    assert record.endpoint == "fake://local"
    assert record.modelo_solicitado == "deepseek-v4.1-flash"
    assert record.modelo_devuelto == "deepseek-v4.1-flash"
    assert record.tokens_entrada is None
    assert record.costo_usd is None
    assert record.resultado == "ok"
    assert record.error is None


def test_fake_audita_alineado_al_contrato_y_acepta_fixtures():
    provider = FakeProvider()
    result = {
        "estado": "parcial",
        "afirmaciones": [{"texto": "Abre el 1 de enero.", "citas": [{"id": "x"}, {"id": "y"}]}],
        "evidencia_faltante": "Falta el horario.",
    }
    messages = [
        {"role": "system", "content": "auditá"},
        {"role": "user", "content": json.dumps({"pregunta": "¿Cuándo abre?", "respuesta": result})},
    ]
    audit = provider.audit(messages)
    validated = Audit.model_validate(audit)
    assert validated.correccion == "correcta"
    assert validated.faltante_correcto is True
    assert validated.falsa_abstencion is False
    assert len(validated.afirmaciones) == 1
    assert validated.afirmaciones[0].citas == ["exacta", "exacta"]
    assert provider.calls[-1].etapa == "auditoria"
    assert provider.calls[-1].modelo_solicitado == "claude-haiku-5-5"

    custom = FakeProvider(audits={
        "¿Cuándo abre?": {
            "correccion": "incorrecta",
            "faltante_correcto": False,
            "falsa_abstencion": True,
            "afirmaciones": [{
                "respaldo": "sin_respaldo",
                "citas": ["irrelevante", "irrelevante"],
                "error_temporal": False,
                "error_cifra": False,
                "motivo": "No respalda.",
            }],
            "motivo": "Inventa.",
        }
    })
    assert custom.audit(messages)["correccion"] == "incorrecta"


def test_config_selecciona_proveedor_y_modelos_por_entorno():
    fake = ProviderConfig.from_env({})
    assert fake.provider == "fake"
    assert create_provider(config=fake).provider_name == "fake"

    go = ProviderConfig.from_env({"OPENCODE_API_KEY": "test-opencode"})
    assert go.provider == "opencode_go"
    assert go.opencode_base_url == "https://opencode.ai/inference/go/openai/v1"
    assert go.generation_model == "deepseek-v4.1-flash"
    assert go.judge_model == "claude-haiku-5-5"
    assert go.opencode_session
    assert go.opencode_session.startswith("rag-sin-")

    deepseek = ProviderConfig.from_env({"DEEPSEEK_API_KEY": "test-deepseek"})
    assert deepseek.provider == "deepseek"
    assert deepseek.generation_model == "deepseek-flash"
    assert deepseek.judge_model == "deepseek-flash"

    both = ProviderConfig.from_env({"OPENCODE_API_KEY": "test-opencode", "DEEPSEEK_API_KEY": "test-deepseek"})
    assert both.provider == "opencode_go"

    explicit = ProviderConfig.from_env({
        "SIN_PROVIDER": "fake",
        "SIN_GENERATION_MODEL": "modelo-gen",
        "SIN_JUDGE_MODEL": "modelo-juez",
        "SIN_OPENCODE_SESSION": "run-42",
    })
    assert explicit.generation_model == "modelo-gen"
    assert explicit.judge_model == "modelo-juez"
    assert explicit.opencode_session == "run-42"

    with pytest.raises(ValueError, match="SIN_PROVIDER"):
        ProviderConfig.from_env({"SIN_PROVIDER": "otro"})
    with pytest.raises(ValueError, match="inference/go"):
        ProviderConfig.from_env({
            "SIN_PROVIDER": "opencode_go",
            "OPENCODE_GO_BASE_URL": "https://opencode.ai/inference/openai/v1",
        })


def test_presupuesto_corta_llamadas_y_marca_incompleta():
    budget = Budget(BudgetLimits(max_calls=1))
    provider = FakeProvider(budget=budget)
    evidence = [{"id": "P1", "norma": "Ley 1", "pagina_pdf": 1, "fragmento": "Texto."}]
    provider.answer("¿Uno?", evidence)
    assert not budget.exceeded
    with pytest.raises(BudgetExceeded, match="max_calls"):
        provider.answer("¿Dos?", evidence)
    assert budget.exceeded
    assert budget.incomplete
    assert budget.exceeded_reason == "max_calls"
    assert len(provider.calls) == 1


def test_presupuesto_corta_tokens_y_usd_configurados():
    config = ProviderConfig.from_env({
        "SIN_PROVIDER": "fake",
        "SIN_BUDGET_MAX_TOKENS": "100",
        "SIN_BUDGET_MAX_USD": "2.5",
        "SIN_BUDGET_MAX_CALLS": "4",
    })
    assert config.budget == BudgetLimits(max_calls=4, max_tokens=100, max_usd=2.5)

    budget = Budget(BudgetLimits(max_tokens=5, max_usd=0.001))
    budget.check()
    budget.record(tokens=10, cost_usd=0.002)
    assert budget.exceeded and budget.exceeded_reason == "max_tokens"
    with pytest.raises(BudgetExceeded, match="max_tokens"):
        budget.check()

    other = Budget(BudgetLimits(max_usd=0.1))
    other.record(tokens=1, cost_usd=0.2)
    assert other.exceeded and other.exceeded_reason == "max_usd"


def test_opencode_go_envia_headers_sesion_y_registra_usage_opencode(monkeypatch, caplog):
    secret = "secreto-go-no-log"
    monkeypatch.setenv("OPENCODE_API_KEY", secret)
    caplog.set_level(logging.INFO)
    payload = fixture_json("opencode_go/chat_completions.json")
    requests = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=payload)

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        provider = create_provider(client, env=go_env())
        first = provider.answer("¿Se autoriza la obra?", EVIDENCIA)
        second = provider.answer("¿Se autoriza la obra?", EVIDENCIA)

    assert first["estado"] == "completa"
    assert second == first
    assert len(requests) == 2
    request = requests[0]
    assert str(request.url) == f"{OPENCODE_GO_DEFAULT_BASE_URL}/chat/completions"
    assert request.headers["authorization"] == f"Bearer {secret}"
    assert request.headers["content-type"].startswith("application/json")
    assert "rag-sin" in request.headers["user-agent"]
    assert request.headers["x-opencode-session"] == "sesion-prueba"
    assert requests[1].headers["x-opencode-session"] == "sesion-prueba"
    body = json.loads(request.content)
    assert body["model"] == "deepseek-v4.1-flash"
    assert body["max_tokens"] == 2000
    assert body["response_format"] == {"type": "json_object"}
    assert body["thinking"] == {"type": "disabled"}
    assert body["messages"][0]["role"] == "system"
    user_payload = json.loads(body["messages"][1]["content"])
    assert user_payload["consulta"] == "¿Se autoriza la obra?"
    assert user_payload["evidencia"] == [{
        "id": "P1",
        "norma": "Resolución 25/2020",
        "pagina_pdf": 2,
        "fragmento": "Se autoriza la ejecución de una obra.",
    }]

    record = provider.calls[0]
    assert record.etapa == "generacion"
    assert record.proveedor == "opencode_go"
    assert record.endpoint == f"{OPENCODE_GO_DEFAULT_BASE_URL}/chat/completions"
    assert record.modelo_solicitado == "deepseek-v4.1-flash"
    assert record.modelo_devuelto == "deepseek-v4.1-flash"
    assert (record.tokens_entrada, record.tokens_salida, record.tokens_total) == (1200, 180, 1380)
    assert record.latencia_ms >= 0
    assert record.resultado == "ok"
    assert record.error is None
    assert record.usage_opencode == payload["usage"]["opencode"]
    assert record.usage == payload["usage"]
    assert record.costo_usd == 0.000288
    assert record.costo_origen == "list_cost"
    assert record.finish_reason == "stop"
    assert secret not in json.dumps(record.to_dict())
    assert secret not in str(provider.calls)
    assert secret not in repr(provider)
    assert secret not in caplog.text


def test_opencode_go_sesion_por_defecto_es_estable_por_instancia(monkeypatch):
    monkeypatch.setenv("OPENCODE_API_KEY", "secreto-go")
    monkeypatch.delenv("SIN_OPENCODE_SESSION", raising=False)
    sessions = []

    def respond(request: httpx.Request) -> httpx.Response:
        sessions.append(request.headers["x-opencode-session"])
        return httpx.Response(200, json=fixture_json("opencode_go/chat_completions.json"))

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        provider = create_provider(client, env=go_env(SIN_OPENCODE_SESSION=""))
        provider.answer("¿Uno?", EVIDENCIA)
        provider.answer("¿Dos?", EVIDENCIA)
        other = create_provider(client, env=go_env(SIN_OPENCODE_SESSION=""))
        other.answer("¿Tres?", EVIDENCIA)

    assert sessions[0] == sessions[1]
    assert sessions[0].startswith("rag-sin-")
    assert sessions[2] != sessions[0]


def test_opencode_go_usa_modelo_juez_y_audita(monkeypatch):
    monkeypatch.setenv("OPENCODE_API_KEY", "secreto-go")
    payload = fixture_json("opencode_go/chat_completions_audit.json")
    captured = []

    def respond(request: httpx.Request) -> httpx.Response:
        captured.append(json.loads(request.content))
        return httpx.Response(200, json=payload)

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        provider = create_provider(client, env=go_env())
        audit = provider.audit([
            {"role": "system", "content": "Auditá."},
            {"role": "user", "content": json.dumps({"pregunta": "¿Cuándo?"})},
        ])

    assert captured[0]["model"] == "claude-haiku-5-5"
    assert captured[0]["max_tokens"] == 3500
    assert "thinking" not in captured[0]
    assert Audit.model_validate(audit).correccion == "parcial"
    record = provider.calls[-1]
    assert record.etapa == "auditoria"
    assert record.modelo_solicitado == "claude-haiku-5-5"
    assert record.modelo_devuelto == "claude-haiku-5-5"
    assert (record.tokens_entrada, record.tokens_salida, record.tokens_total) == (900, 120, 1020)
    assert record.costo_usd == 0.000123
    assert record.usage_opencode == payload["usage"]["opencode"]


@pytest.mark.parametrize(
    "modelo",
    ["deepseek-v4.1-flash", "deepseek-flash", "opencode/deepseek-v4.1-flash"],
)
def test_opencode_go_desactiva_thinking_para_familia_deepseek(monkeypatch, modelo):
    monkeypatch.setenv("OPENCODE_API_KEY", "secreto-go")
    bodies = []

    def respond(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return httpx.Response(200, json=fixture_json("opencode_go/chat_completions.json"))

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        provider = create_provider(client, env=go_env(SIN_GENERATION_MODEL=modelo))
        provider.answer("¿Se autoriza?", EVIDENCIA)

    assert bodies[0]["model"] == modelo
    assert bodies[0]["thinking"] == {"type": "disabled"}


@pytest.mark.parametrize(
    "modelo",
    ["claude-haiku-5-5", "gpt-5.6-luna", "glm-5.4"],
)
def test_opencode_go_no_envia_thinking_a_otras_familias(monkeypatch, modelo):
    monkeypatch.setenv("OPENCODE_API_KEY", "secreto-go")
    bodies = []

    def respond(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return httpx.Response(200, json=fixture_json("opencode_go/chat_completions.json"))

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        provider = create_provider(client, env=go_env(SIN_GENERATION_MODEL=modelo))
        provider.answer("¿Se autoriza?", EVIDENCIA)

    assert bodies[0]["model"] == modelo
    assert "thinking" not in bodies[0]


@pytest.mark.parametrize(
    ("fixture", "status"),
    [
        ("opencode_go/error_429.json", 429),
        ("opencode_go/error_402.json", 402),
        ("opencode_go/error_502.json", 502),
    ],
)
def test_opencode_go_registra_errores_http(monkeypatch, fixture, status):
    secret = "secreto-go-error"
    monkeypatch.setenv("OPENCODE_API_KEY", secret)

    def respond(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json=fixture_json(fixture))

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        provider = create_provider(client, env=go_env())
        with pytest.raises(ProviderError) as exc:
            provider.answer("¿Se autoriza?", EVIDENCIA)

    assert str(status) in str(exc.value)
    assert secret not in str(exc.value)
    record = provider.calls[-1]
    assert record.resultado == "error"
    assert str(status) in (record.error or "")
    assert record.tokens_total is None
    assert record.costo_usd is None
    assert record.usage_opencode is None
    assert record.etapa == "generacion"


def test_opencode_go_registra_timeout(monkeypatch):
    monkeypatch.setenv("OPENCODE_API_KEY", "secreto-go")

    def respond(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("tiempo agotado", request=request)

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        provider = create_provider(client, env=go_env())
        with pytest.raises(ProviderError, match="tiempo"):
            provider.answer("¿Se autoriza?", EVIDENCIA)

    record = provider.calls[-1]
    assert record.resultado == "error"
    assert "tiempo" in (record.error or "")
    assert record.tokens_total is None
    assert record.costo_usd is None


def test_opencode_go_finish_reason_distinto_de_stop_registra_uso(monkeypatch):
    monkeypatch.setenv("OPENCODE_API_KEY", "secreto-go")
    payload = fixture_json("opencode_go/chat_completions.json")
    payload["choices"][0]["finish_reason"] = "length"

    def respond(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload)

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        provider = create_provider(client, env=go_env())
        with pytest.raises(ProviderError, match="incompleta"):
            provider.answer("¿Se autoriza?", EVIDENCIA)

    record = provider.calls[-1]
    assert record.resultado == "error"
    assert "incompleta" in (record.error or "")
    assert record.finish_reason == "length"
    assert record.tokens_total == 1380
    assert record.costo_usd == 0.000288
    assert record.usage_opencode == payload["usage"]["opencode"]


@pytest.mark.parametrize("content", ["esto no es json", "[1, 2]"])
def test_opencode_go_json_de_contenido_invalido(monkeypatch, content):
    monkeypatch.setenv("OPENCODE_API_KEY", "secreto-go")
    payload = fixture_json("opencode_go/chat_completions.json")
    payload["choices"][0]["message"]["content"] = content

    def respond(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload)

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        provider = create_provider(client, env=go_env())
        with pytest.raises(ProviderError, match="formato inesperado"):
            provider.answer("¿Se autoriza?", EVIDENCIA)

    record = provider.calls[-1]
    assert record.resultado == "error"
    assert record.tokens_total == 1380
    assert record.costo_usd == 0.000288


def test_opencode_go_clasifica_formato_de_salida_y_no_errores_de_transporte(monkeypatch):
    monkeypatch.setenv("OPENCODE_API_KEY", "secreto-go")
    payload = fixture_json("opencode_go/chat_completions.json")
    payload["choices"][0]["message"]["content"] = "esto no es json"

    def respond_invalido(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload)

    with httpx.Client(transport=httpx.MockTransport(respond_invalido)) as client:
        provider = create_provider(client, env=go_env())
        with pytest.raises(ErrorFormatoSalida, match="formato inesperado"):
            provider.answer("¿Se autoriza?", EVIDENCIA)

    truncado = fixture_json("opencode_go/chat_completions.json")
    truncado["choices"][0]["finish_reason"] = "length"

    def respond_truncado(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=truncado)

    with httpx.Client(transport=httpx.MockTransport(respond_truncado)) as client:
        provider = create_provider(client, env=go_env())
        with pytest.raises(ProviderError, match="incompleta") as excinfo:
            provider.answer("¿Se autoriza?", EVIDENCIA)
    assert not isinstance(excinfo.value, ErrorFormatoSalida)

    def respond_502(request: httpx.Request) -> httpx.Response:
        return httpx.Response(502, json=fixture_json("opencode_go/error_502.json"))

    with httpx.Client(transport=httpx.MockTransport(respond_502)) as client:
        provider = create_provider(client, env=go_env())
        with pytest.raises(ProviderError, match="502") as excinfo:
            provider.answer("¿Se autoriza?", EVIDENCIA)
    assert not isinstance(excinfo.value, ErrorFormatoSalida)


def test_opencode_go_cuerpo_http_json_invalido(monkeypatch):
    monkeypatch.setenv("OPENCODE_API_KEY", "secreto-go")

    def respond(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"{no es json", headers={"content-type": "application/json"})

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        provider = create_provider(client, env=go_env())
        with pytest.raises(ProviderError, match="JSON utilizable"):
            provider.answer("¿Se autoriza?", EVIDENCIA)

    record = provider.calls[-1]
    assert record.resultado == "error"
    assert record.tokens_total is None
    assert record.costo_usd is None


def test_opencode_go_reintenta_sin_response_format(monkeypatch):
    monkeypatch.setenv("OPENCODE_API_KEY", "secreto-go")
    bodies = []
    success = fixture_json("opencode_go/chat_completions.json")

    def respond(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        bodies.append(body)
        if len(bodies) == 1:
            return httpx.Response(400, json=fixture_json("opencode_go/error_response_format.json"))
        return httpx.Response(200, json=success)

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        provider = create_provider(client, env=go_env())
        result = provider.answer("¿Se autoriza?", EVIDENCIA)

    assert result["estado"] == "completa"
    assert "response_format" in bodies[0]
    assert "response_format" not in bodies[1]
    assert bodies[0]["thinking"] == {"type": "disabled"}
    assert bodies[1]["thinking"] == {"type": "disabled"}
    assert len(provider.calls) == 1
    record = provider.calls[0]
    assert record.resultado == "ok"
    assert record.ajuste == "sin_response_format"
    assert record.tokens_total == 1380
    assert record.costo_usd == 0.000288


def test_opencode_go_sin_clave_falla_sin_hacer_red(monkeypatch):
    monkeypatch.delenv("OPENCODE_API_KEY", raising=False)

    def respond(request: httpx.Request) -> httpx.Response:
        pytest.fail("no debe hacer red sin clave")

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        provider = create_provider(client, env=go_env())
        with pytest.raises(ProviderError, match="OPENCODE_API_KEY"):
            provider.answer("¿Se autoriza?", EVIDENCIA)

    record = provider.calls[-1]
    assert record.resultado == "error"
    assert "OPENCODE_API_KEY" in (record.error or "")


def test_opencode_go_base_url_configurable(monkeypatch):
    monkeypatch.setenv("OPENCODE_API_KEY", "secreto-go")
    urls = []

    def respond(request: httpx.Request) -> httpx.Response:
        urls.append(str(request.url))
        return httpx.Response(200, json=fixture_json("opencode_go/chat_completions.json"))

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        provider = create_provider(client, env=go_env(
            OPENCODE_GO_BASE_URL="https://gateway.example/v1/",
        ))
        provider.answer("¿Se autoriza?", EVIDENCIA)

    assert urls == ["https://gateway.example/v1/chat/completions"]


def test_deepseek_directo_contrato_y_registro(monkeypatch):
    secret = "secreto-deepseek"
    monkeypatch.setenv("DEEPSEEK_API_KEY", secret)
    payload = fixture_json("deepseek/chat_completions.json")
    requests = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=payload)

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        provider = create_provider(client, env={"SIN_PROVIDER": "deepseek"})
        result = provider.answer("¿Se autoriza?", EVIDENCIA)

    assert result["estado"] == "completa"
    request = requests[0]
    assert str(request.url) == "https://api.deepseek.com/chat/completions"
    assert request.headers["authorization"] == f"Bearer {secret}"
    body = json.loads(request.content)
    assert body["model"] == "deepseek-flash"
    assert body["thinking"] == {"type": "disabled"}
    assert body["response_format"] == {"type": "json_object"}
    assert body["max_tokens"] == 2000
    record = provider.calls[0]
    assert record.proveedor == "deepseek"
    assert record.endpoint == "https://api.deepseek.com/chat/completions"
    assert record.modelo_solicitado == "deepseek-flash"
    assert record.modelo_devuelto == "deepseek-flash"
    assert (record.tokens_entrada, record.tokens_salida, record.tokens_total) == (800, 90, 890)
    assert record.usage_opencode is None
    assert record.costo_usd is None
    assert record.costo_origen is None
    assert record.resultado == "ok"


def test_deepseek_directo_usa_tarifas_explicitas(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "secreto-deepseek")
    rates = json.dumps({
        "deepseek-flash": {
            "input_usd_per_million": 0.15,
            "output_usd_per_million": 0.60,
            "source": "catalogo-prueba",
            "date": "2026-12-21",
        }
    })

    def respond(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=fixture_json("deepseek/chat_completions.json"))

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        provider = create_provider(client, env={
            "SIN_PROVIDER": "deepseek",
            "SIN_MODEL_RATES": rates,
        })
        provider.answer("¿Se autoriza?", EVIDENCIA)

    record = provider.calls[0]
    assert record.costo_usd == 0.000174
    assert record.costo_origen == "tarifas"
    assert record.tarifa_fuente == "catalogo-prueba"
    assert record.tarifa_fecha == "2026-12-21"


def test_deepseek_directo_registra_error_http(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "secreto-deepseek")

    def respond(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json=fixture_json("opencode_go/error_429.json"))

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        provider = create_provider(client, env={"SIN_PROVIDER": "deepseek"})
        with pytest.raises(ProviderError, match="429"):
            provider.answer("¿Se autoriza?", EVIDENCIA)

    record = provider.calls[-1]
    assert record.proveedor == "deepseek"
    assert record.resultado == "error"
    assert "429" in (record.error or "")


def test_deepseek_directo_timeout_y_json_invalido(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "secreto-deepseek")

    def timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("tiempo agotado", request=request)

    with httpx.Client(transport=httpx.MockTransport(timeout)) as client:
        provider = create_provider(client, env={"SIN_PROVIDER": "deepseek"})
        with pytest.raises(ProviderError, match="tiempo"):
            provider.answer("¿Se autoriza?", EVIDENCIA)
    assert provider.calls[-1].resultado == "error"
    assert provider.calls[-1].costo_usd is None

    payload = fixture_json("deepseek/chat_completions.json")
    payload["choices"][0]["message"]["content"] = "no es json"

    def invalid(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload)

    with httpx.Client(transport=httpx.MockTransport(invalid)) as client:
        provider = create_provider(client, env={"SIN_PROVIDER": "deepseek"})
        with pytest.raises(ProviderError, match="formato inesperado"):
            provider.answer("¿Se autoriza?", EVIDENCIA)
    record = provider.calls[-1]
    assert record.resultado == "error"
    assert record.tokens_total == 890
    assert record.costo_usd is None


def test_costo_usa_tarifas_si_falta_list_cost_y_sino_queda_no_disponible(monkeypatch):
    monkeypatch.setenv("OPENCODE_API_KEY", "secreto-go")
    payload = fixture_json("opencode_go/chat_completions_no_list_cost.json")
    rates = json.dumps({
        "deepseek-v4.1-flash": {
            "input_usd_per_million": 0.15,
            "output_usd_per_million": 0.60,
            "source": "catalogo-prueba",
            "date": "2026-12-21",
        }
    })

    def respond(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload)

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        with_rates = create_provider(client, env=go_env(SIN_MODEL_RATES=rates))
        with_rates.answer("¿Se autoriza?", EVIDENCIA)
        without_rates = create_provider(client, env=go_env())
        without_rates.answer("¿Se autoriza?", EVIDENCIA)

    record = with_rates.calls[0]
    assert record.costo_usd == 0.00045
    assert record.costo_origen == "tarifas"
    assert record.tarifa_fuente == "catalogo-prueba"
    assert record.tarifa_fecha == "2026-12-21"
    assert without_rates.calls[0].costo_usd is None
    assert without_rates.calls[0].costo_origen is None

    non_numeric = json.loads(json.dumps(payload))
    non_numeric["usage"]["opencode"]["list_cost"] = "no-disponible"

    def respond_non_numeric(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=non_numeric)

    with httpx.Client(transport=httpx.MockTransport(respond_non_numeric)) as client:
        no_rates = create_provider(client, env=go_env())
        no_rates.answer("¿Se autoriza?", EVIDENCIA)
        fallback = create_provider(client, env=go_env(SIN_MODEL_RATES=rates))
        fallback.answer("¿Se autoriza?", EVIDENCIA)
    assert no_rates.calls[0].costo_usd is None
    assert fallback.calls[0].costo_usd == 0.00045
    assert fallback.calls[0].costo_origen == "tarifas"


def test_costo_sin_usage_queda_no_disponible_aunque_haya_tarifas(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "secreto-deepseek")
    payload = fixture_json("deepseek/chat_completions.json")
    payload.pop("usage")
    rates = json.dumps({"deepseek-flash": {"input_usd_per_million": 0.15, "output_usd_per_million": 0.60}})

    def respond(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload)

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        provider = create_provider(client, env={"SIN_PROVIDER": "deepseek", "SIN_MODEL_RATES": rates})
        provider.answer("¿Se autoriza?", EVIDENCIA)

    record = provider.calls[0]
    assert record.usage is None
    assert record.tokens_total is None
    assert record.costo_usd is None
    assert record.costo_origen is None
