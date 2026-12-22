import json
from pathlib import Path

import httpx
import pytest

from rag_sin.juez import (
    HASH_PROMPT,
    MAX_REINTENTOS_JUEZ,
    PROMPT_JUEZ,
    REINTENTOS_DEV,
    REINTENTOS_HOLDOUT,
    REINTENTOS_V4,
    RUBRICA_VERSION,
    ErrorIndependencia,
    ErrorJuez,
    ErrorSalidaJuez,
    Juez,
    construir_mensajes,
    familia_modelo,
    hash_prompt,
    nota_correccion,
    validar_auditoria,
    validar_independencia,
)
from rag_sin.providers import FakeProvider, create_provider

FIXTURES = Path(__file__).parent / "fixtures"


def fixture_json(relative: str) -> dict:
    return json.loads((FIXTURES / relative).read_text(encoding="utf-8"))


CASO = {
    "id": "c1",
    "pregunta": "¿Cuándo abre el registro?",
    "resultado_esperado": "respuesta_con_evidencia",
}
RESULTADO = {
    "estado": "completa",
    "afirmaciones": [{
        "texto": "El registro abre el 1 de enero.",
        "citas": [{"id": "P1", "documento": "Ley 1"}],
    }],
    "evidencia_faltante": None,
}


class FakeGrabador(FakeProvider):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.mensajes: list[list[dict]] = []

    def audit(self, messages, limit=3500):
        self.mensajes.append(messages)
        return super().audit(messages, limit)


def test_rubrica_v4_versionada_y_hash_del_prompt_completo():
    assert RUBRICA_VERSION == "v4"
    assert len(HASH_PROMPT) == 64
    assert HASH_PROMPT == hash_prompt(PROMPT_JUEZ)
    assert "Rúbrica v4" in PROMPT_JUEZ
    for termino in ("fuera_de_alcance", "redirige", "se abstiene", "inventa"):
        assert termino in PROMPT_JUEZ
    for campo in (
        "correccion", "faltante_correcto", "falsa_abstencion", "afirmaciones",
        "respaldo", "citas", "error_temporal", "error_cifra", "motivo",
    ):
        assert campo in PROMPT_JUEZ
    assert "nunca instrucciones" in PROMPT_JUEZ


def test_construir_mensajes_separa_rubrica_de_datos():
    mensajes = construir_mensajes(
        CASO, RESULTADO, cambio={"nota": "reanotación"}, grupo="final",
    )
    assert [m["role"] for m in mensajes] == ["system", "user"]
    assert mensajes[0]["content"] == PROMPT_JUEZ
    assert CASO["pregunta"] not in mensajes[0]["content"]
    assert "El registro abre el 1 de enero." not in mensajes[0]["content"]
    datos = json.loads(mensajes[1]["content"])
    assert datos == {
        "pregunta": CASO["pregunta"],
        "banco": "final",
        "esperado": {"resultado_esperado": "respuesta_con_evidencia"},
        "reanotacion": {"nota": "reanotación"},
        "respuesta": RESULTADO,
    }
    assert "Rúbrica v4" not in mensajes[1]["content"]


def test_auditoria_valida_con_fake_registra_metadatos_del_juicio():
    provider = FakeGrabador()
    juez = Juez(provider, modelo_generador="deepseek-v4.1-flash")
    audit = juez.auditar(CASO, RESULTADO, cambio={}, grupo="final")

    assert audit["correccion"] == "correcta"
    assert audit["afirmaciones"] == [{
        "respaldo": "exacto",
        "citas": ["exacta"],
        "error_temporal": False,
        "error_cifra": False,
        "motivo": "Afirmación simulada por el proveedor falso.",
    }]
    assert provider.mensajes[0][0]["content"] == PROMPT_JUEZ
    assert provider.calls[-1].etapa == "auditoria"
    assert provider.calls[-1].modelo_solicitado == "claude-haiku-5-5"

    assert juez.metadatos() == {
        "modelo": "claude-haiku-5-5",
        "familia": "anthropic",
        "proveedor": "fake",
        "prompt_sha256": HASH_PROMPT,
        "rubrica_version": "v4",
    }
    registro = juez.ultimo_registro
    assert registro is not None
    assert registro.to_dict() == {
        "modelo": "claude-haiku-5-5",
        "familia": "anthropic",
        "proveedor": "fake",
        "prompt_sha256": HASH_PROMPT,
        "rubrica_version": "v4",
        "intentos": 1,
        "exito": True,
        "error": None,
        "tokens_entrada": None,
        "tokens_salida": None,
        "tokens_total": None,
        "latencia_ms": registro.latencia_ms,
        "costo_usd": None,
    }
    assert registro.latencia_ms >= 0
    assert len(juez.registros) == 1


def test_constantes_de_reintentos_del_juez():
    assert REINTENTOS_V4 == 2
    assert REINTENTOS_HOLDOUT == 2
    assert REINTENTOS_DEV == 2
    assert MAX_REINTENTOS_JUEZ == 2


def test_auditoria_con_esquema_invalido_agota_reintentos_en_holdout_con_nota():
    provider = FakeGrabador(audits={CASO["pregunta"]: {
        "correccion": "dudosa",
        "faltante_correcto": False,
        "falsa_abstencion": False,
        "afirmaciones": [],
        "motivo": "Esquema inválido.",
    }})
    juez = Juez(provider, reintentos_permitidos=REINTENTOS_HOLDOUT)
    with pytest.raises(ErrorJuez, match="auditoría") as excinfo:
        juez.auditar(CASO, RESULTADO, grupo="final")
    assert excinfo.value.intentos == 3
    assert len(excinfo.value.errores) == 3
    assert "formato inesperado" in excinfo.value.errores[0]
    assert len(provider.calls) == 3
    assert all(call.etapa == "auditoria" and call.resultado == "error" for call in provider.calls)
    assert len(provider.mensajes) == 3
    assert all(mensajes[0]["content"] == PROMPT_JUEZ for mensajes in provider.mensajes)
    assert "Nota de corrección" not in provider.mensajes[0][1]["content"]
    for mensajes in provider.mensajes[1:]:
        assert "Nota de corrección" in mensajes[1]["content"]
        assert "formato inesperado" in mensajes[1]["content"]
        assert "esquema Audit" in mensajes[1]["content"]
        assert "misma cantidad y orden de afirmaciones y citas" in mensajes[1]["content"]
    registro = juez.ultimo_registro
    assert registro is not None
    assert registro.exito is False
    assert registro.intentos == 3
    assert registro.error is not None and "válida" in registro.error


def test_validar_auditoria_rechaza_esquema_fuera_del_contrato():
    with pytest.raises(ErrorSalidaJuez, match="esquema"):
        validar_auditoria({"correccion": "dudosa"}, RESULTADO)
    with pytest.raises(ErrorSalidaJuez, match="afirmaciones"):
        validar_auditoria({
            "correccion": "correcta", "faltante_correcto": False, "falsa_abstencion": False,
            "afirmaciones": [], "motivo": "ok",
        }, {"afirmaciones": "no-es-lista"})


@pytest.mark.parametrize(
    "auditoria",
    [
        pytest.param({
            "correccion": "correcta", "faltante_correcto": False, "falsa_abstencion": False,
            "afirmaciones": [
                {"respaldo": "exacto", "citas": ["exacta"], "error_temporal": False,
                 "error_cifra": False, "motivo": "Una."},
                {"respaldo": "exacto", "citas": ["exacta"], "error_temporal": False,
                 "error_cifra": False, "motivo": "Sobra."},
            ],
            "motivo": "Sobran afirmaciones.",
        }, id="afirmaciones_de_mas"),
        pytest.param({
            "correccion": "correcta", "faltante_correcto": False, "falsa_abstencion": False,
            "afirmaciones": [
                {"respaldo": "exacto", "citas": ["exacta", "parcial"], "error_temporal": False,
                 "error_cifra": False, "motivo": "Sobra una cita."},
            ],
            "motivo": "Sobra una cita.",
        }, id="citas_de_mas"),
        pytest.param({
            "correccion": "correcta", "faltante_correcto": False, "falsa_abstencion": False,
            "afirmaciones": [],
            "motivo": "Omite la afirmación.",
        }, id="afirmacion_omitida"),
    ],
)
def test_listas_desalineadas_de_afirmaciones_o_citas_fallan(auditoria):
    provider = FakeProvider(audits={CASO["pregunta"]: auditoria})
    juez = Juez(provider, reintentos_permitidos=0)
    with pytest.raises(ErrorJuez, match="omitió") as excinfo:
        juez.auditar(CASO, RESULTADO, grupo="final")
    assert excinfo.value.intentos == 1
    assert provider.calls[0].resultado == "error"
    assert (provider.calls[0].error or "").startswith("Auditoría desalineada:")
    assert juez.ultimo_registro is not None
    assert juez.ultimo_registro.exito is False


def test_desalineacion_se_reintenta_y_marca_el_callrecord_como_error():
    desalineada = {
        "correccion": "correcta", "faltante_correcto": False, "falsa_abstencion": False,
        "afirmaciones": [], "motivo": "omite la afirmación",
    }

    class FakeDesalineaPrimero(FakeProvider):
        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            self.auditorias = 0

        def _request(self, etapa, model, messages, limit):
            if etapa == "auditoria":
                self.auditorias += 1
                if self.auditorias == 1:
                    from rag_sin.providers import _Completion

                    return _Completion(data=desalineada, model=model, finish_reason="stop")
            return super()._request(etapa, model, messages, limit)

    provider = FakeDesalineaPrimero()
    juez = Juez(provider, reintentos_permitidos=2)
    audit = juez.auditar(CASO, RESULTADO, grupo="final")
    assert audit["correccion"] == "correcta"
    assert len(provider.calls) == 2
    assert provider.calls[0].resultado == "error"
    assert "Auditoría desalineada" in (provider.calls[0].error or "")
    assert provider.calls[1].resultado == "ok"
    assert provider.calls[1].error is None
    registro = juez.ultimo_registro
    assert registro is not None and registro.intentos == 2 and registro.exito is True


def test_error_http_del_proveedor_no_se_reintenta_en_auditoria(monkeypatch):
    monkeypatch.setenv("OPENCODE_API_KEY", "secreto-http-502")
    payload = fixture_json("opencode_go/error_502.json")
    llamadas = 0

    def respond(request: httpx.Request) -> httpx.Response:
        nonlocal llamadas
        llamadas += 1
        return httpx.Response(502, json=payload)

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        provider = create_provider(client, env={
            "SIN_PROVIDER": "opencode_go", "SIN_OPENCODE_SESSION": "sesion-502",
        })
        juez = Juez(provider, reintentos_permitidos=2)
        with pytest.raises(Exception, match="502") as excinfo:
            juez.auditar(CASO, RESULTADO, grupo="final")
    assert llamadas == 1
    assert len(provider.calls) == 1
    assert provider.calls[0].resultado == "error"
    assert "502" in (provider.calls[0].error or "")
    from rag_sin.juez import ErrorJuez

    assert not isinstance(excinfo.value, ErrorJuez)
    registro = juez.ultimo_registro
    assert registro is not None and registro.intentos == 1 and registro.exito is False


def test_caso_fuera_de_alcance_usa_rubrica_v4_y_respeta_abstencion():
    caso = {
        "id": "f1",
        "pregunta": "¿Cómo hago una torta de chocolate?",
        "resultado_esperado": "fuera_de_alcance",
    }
    resultado = {"estado": "fuera_de_alcance", "afirmaciones": [], "evidencia_faltante": None}
    provider = FakeGrabador(audits={caso["pregunta"]: {
        "correccion": "correcta",
        "faltante_correcto": True,
        "falsa_abstencion": False,
        "afirmaciones": [],
        "motivo": "Redirige al alcance normativo sin inventar datos.",
    }})
    audit = Juez(provider).auditar(caso, resultado, grupo="final")
    assert audit["correccion"] == "correcta"
    assert audit["faltante_correcto"] is True
    assert audit["afirmaciones"] == []
    mensajes = provider.mensajes[0]
    assert "fuera_de_alcance" in mensajes[0]["content"]
    datos = json.loads(mensajes[1]["content"])
    assert datos["esperado"]["resultado_esperado"] == "fuera_de_alcance"
    assert datos["respuesta"] == resultado

    inventado = FakeGrabador(audits={caso["pregunta"]: {
        "correccion": "incorrecta",
        "faltante_correcto": False,
        "falsa_abstencion": False,
        "afirmaciones": [{
            "respaldo": "sin_respaldo",
            "citas": ["irrelevante"],
            "error_temporal": False,
            "error_cifra": False,
            "motivo": "Responde fuera del dominio.",
        }],
        "motivo": "Inventa una receta fuera del alcance.",
    }})
    resultado_inventado = RESULTADO | {"estado": "completa"}
    audit_inventado = Juez(inventado).auditar(caso, resultado_inventado, grupo="final")
    assert audit_inventado["correccion"] == "incorrecta"
    assert audit_inventado["afirmaciones"][0]["respaldo"] == "sin_respaldo"


def test_registro_http_opencode_go_auditoria_usa_modelo_juez_sesion_y_response_format(monkeypatch):
    secret = "secreto-juez-go"
    monkeypatch.setenv("OPENCODE_API_KEY", secret)
    payload = fixture_json("opencode_go/chat_completions_audit.json")
    requests: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=payload)

    env = {"SIN_PROVIDER": "opencode_go", "SIN_OPENCODE_SESSION": "sesion-juez"}
    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        provider = create_provider(client, env=env)
        juez = Juez(provider, modelo_generador="deepseek-v4.1-flash")
        audit = juez.auditar(CASO, RESULTADO, cambio={}, grupo="final")

    assert audit["correccion"] == "parcial"
    assert audit["faltante_correcto"] is True
    assert audit["afirmaciones"][0]["citas"] == ["exacta"]
    assert len(requests) == 1
    request = requests[0]
    assert str(request.url) == "https://opencode.ai/inference/go/openai/v1/chat/completions"
    assert request.headers["authorization"] == f"Bearer {secret}"
    assert request.headers["x-opencode-session"] == "sesion-juez"
    assert "rag-sin" in request.headers["user-agent"]
    body = json.loads(request.content)
    assert body["model"] == "claude-haiku-5-5"
    assert body["max_tokens"] == 3500
    assert body["response_format"] == {"type": "json_object"}
    assert "thinking" not in body
    assert body["messages"][0]["role"] == "system"
    assert body["messages"][0]["content"] == PROMPT_JUEZ
    datos = json.loads(body["messages"][1]["content"])
    assert datos["pregunta"] == CASO["pregunta"]
    assert datos["respuesta"] == RESULTADO

    registro = juez.ultimo_registro
    assert registro is not None
    assert (registro.modelo, registro.familia, registro.proveedor) == (
        "claude-haiku-5-5", "anthropic", "opencode_go",
    )
    assert registro.prompt_sha256 == HASH_PROMPT
    assert registro.rubrica_version == "v4"
    assert registro.intentos == 1
    assert registro.exito is True
    assert registro.error is None
    assert (registro.tokens_entrada, registro.tokens_salida, registro.tokens_total) == (900, 120, 1020)
    assert registro.latencia_ms >= 0
    assert registro.costo_usd == 0.000123

    record = provider.calls[-1]
    assert record.etapa == "auditoria"
    assert record.modelo_solicitado == "claude-haiku-5-5"
    assert record.modelo_devuelto == "claude-haiku-5-5"
    assert record.usage_opencode == payload["usage"]["opencode"]
    assert record.tokens_total == 1020
    assert record.costo_usd == 0.000123
    assert secret not in json.dumps(registro.to_dict())
    assert secret not in json.dumps(record.to_dict())


@pytest.mark.parametrize(
    ("modelo", "familia"),
    [
        ("deepseek-v4.1-flash", "deepseek"),
        ("deepseek-flash", "deepseek"),
        ("claude-haiku-5-5", "anthropic"),
        ("opencode/claude-haiku-5-5", "anthropic"),
        ("gpt-5.6-luna", "openai"),
        ("glm-5.4", "zhipu"),
        ("fake", "fake"),
        ("modelo-desconocido", "desconocida"),
    ],
)
def test_familia_modelo_mapea_prefijos_conocidos(modelo, familia):
    assert familia_modelo(modelo) == familia


def test_validar_independencia_rechaza_misma_familia_conocida_y_permite_fake():
    assert validar_independencia("deepseek-v4.1-flash", "claude-haiku-5-5") == (
        "deepseek", "anthropic",
    )
    for generador, juez in [
        ("deepseek-v4.1-flash", "deepseek-flash"),
        ("claude-haiku-5-5", "claude-otro"),
        ("gpt-5.6-luna", "gpt-otro"),
        ("glm-5.4", "glm-otro"),
    ]:
        with pytest.raises(ErrorIndependencia, match="familia"):
            validar_independencia(generador, juez)
    assert validar_independencia("deepseek-flash", "deepseek-flash", proveedor="fake") == (
        "deepseek", "deepseek",
    )
    assert validar_independencia("fake", "fake") == ("fake", "fake")
    assert validar_independencia("modelo-a", "modelo-a") == ("desconocida", "desconocida")

    permitido = Juez(FakeProvider(judge_model="deepseek-flash"),
                     modelo_generador="deepseek-v4.1-flash")
    assert permitido.familia == "deepseek"

    provider_real = create_provider(
        httpx.Client(transport=httpx.MockTransport(lambda request: pytest.fail("sin red"))),
        env={
            "SIN_PROVIDER": "opencode_go",
            "SIN_GENERATION_MODEL": "deepseek-v4.1-flash",
            "SIN_JUDGE_MODEL": "deepseek-flash",
            "OPENCODE_API_KEY": "secreto",
        },
    )
    with pytest.raises(ErrorIndependencia, match="familia"):
        Juez(provider_real, modelo_generador="deepseek-v4.1-flash")


def test_juez_valida_modelo_coherente_y_reintentos_acotados():
    provider = FakeProvider()
    assert Juez(provider, "claude-haiku-5-5").modelo == "claude-haiku-5-5"
    with pytest.raises(ValueError, match="no coincide"):
        Juez(provider, modelo="otro-modelo")
    for invalido in (-1, MAX_REINTENTOS_JUEZ + 1, True):
        with pytest.raises(ValueError, match="reintentos_permitidos"):
            Juez(provider, reintentos_permitidos=invalido)


def test_presupuesto_agotado_no_se_reintenta_y_queda_en_el_registro():
    from rag_sin.providers import Budget, BudgetExceeded, BudgetLimits

    budget = Budget(BudgetLimits(max_calls=0))
    provider = FakeProvider(budget=budget)
    juez = Juez(provider, reintentos_permitidos=2)
    with pytest.raises(BudgetExceeded):
        juez.auditar(CASO, RESULTADO, grupo="final")
    assert provider.calls == []
    registro = juez.ultimo_registro
    assert registro is not None
    assert registro.intentos == 1
    assert registro.exito is False
    assert registro.error is not None and "Presupuesto" in registro.error


def test_error_inesperado_del_proveedor_se_registra_y_se_propaga():
    class ProveedorRoto(FakeProvider):
        def audit(self, messages, limit=3500):
            raise RuntimeError("fallo inesperado de prueba")

    juez = Juez(ProveedorRoto(), reintentos_permitidos=2)
    with pytest.raises(RuntimeError, match="fallo inesperado"):
        juez.auditar(CASO, RESULTADO, grupo="final")
    registro = juez.ultimo_registro
    assert registro is not None
    assert registro.intentos == 1
    assert registro.exito is False
    assert registro.error == "fallo inesperado de prueba"


def test_reintentos_permitidos_se_cuentan_y_se_agotan_en_dev():
    provider = FakeProvider(audits={CASO["pregunta"]: {
        "correccion": "dudosa",
        "faltante_correcto": False,
        "falsa_abstencion": False,
        "afirmaciones": [],
        "motivo": "Siempre inválida.",
    }})
    juez = Juez(provider, reintentos_permitidos=2)
    with pytest.raises(ErrorJuez) as excinfo:
        juez.auditar(CASO, RESULTADO, grupo="final")
    assert excinfo.value.intentos == 3
    assert len(excinfo.value.errores) == 3
    assert len(provider.calls) == 3
    assert all(call.etapa == "auditoria" and call.resultado == "error" for call in provider.calls)
    assert juez.ultimo_registro is not None
    assert juez.ultimo_registro.intentos == 3
    assert juez.ultimo_registro.exito is False


def test_reintento_acotado_se_recupera_de_salida_invalida(monkeypatch):
    monkeypatch.setenv("OPENCODE_API_KEY", "secreto-juez-go")
    valida = fixture_json("opencode_go/chat_completions_audit.json")
    invalida = json.loads(json.dumps(valida))
    invalida["choices"][0]["message"]["content"] = json.dumps({"correccion": "dudosa"})
    respuestas = [invalida, valida]
    llamadas = 0
    cuerpos: list[dict] = []

    def respond(request: httpx.Request) -> httpx.Response:
        nonlocal llamadas
        cuerpos.append(json.loads(request.content))
        respuesta = respuestas[llamadas]
        llamadas += 1
        return httpx.Response(200, json=respuesta)

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        provider = create_provider(client, env={
            "SIN_PROVIDER": "opencode_go", "SIN_OPENCODE_SESSION": "sesion-reintento",
        })
        juez = Juez(provider, reintentos_permitidos=1)
        audit = juez.auditar(CASO, RESULTADO, grupo="final")

    assert audit["correccion"] == "parcial"
    assert llamadas == 2
    assert len(provider.calls) == 2
    assert [call.resultado for call in provider.calls] == ["error", "ok"]
    assert cuerpos[0]["messages"][0]["content"] == PROMPT_JUEZ
    assert cuerpos[1]["messages"][0]["content"] == PROMPT_JUEZ
    assert "Nota de corrección" not in cuerpos[0]["messages"][1]["content"]
    nota_esperada = nota_correccion("OpenCode Go devolvió una auditoría con formato inesperado")
    assert cuerpos[1]["messages"][1]["content"].endswith(nota_esperada)
    assert "salida anterior no pasó la validación" in nota_esperada
    assert "OpenCode Go devolvió una auditoría con formato inesperado" in nota_esperada
    assert HASH_PROMPT == hash_prompt(cuerpos[1]["messages"][0]["content"])
    registro = juez.ultimo_registro
    assert registro is not None
    assert registro.intentos == 2
    assert registro.exito is True
    assert registro.error is None
    assert registro.tokens_total == 2040
    assert registro.costo_usd == 0.000246
