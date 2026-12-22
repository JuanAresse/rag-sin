import json
import logging
import threading
from contextlib import closing
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient

from rag_sin import api
from rag_sin.api import create_app
from rag_sin.corpus import Passage
from rag_sin.demo import (
    DEMO_MAX_CONSULTAS_DEFECTO,
    DEMO_MAX_TOKENS_SALIDA_DEFECTO,
    DEMO_PERIODO_SEGUNDOS_DEFECTO,
    MENSAJE_LIMITE_DEMO,
    DemoConfig,
    LimiteConsultasDemo,
)
from rag_sin.index import Index
from rag_sin.providers import (
    DEFAULT_OUTPUT_TOKENS,
    FakeProvider,
    create_provider,
    timeout_proveedor,
)
from rag_sin.servicio import OUT_OF_SCOPE


def test_config_demo_apagado_por_defecto():
    config = DemoConfig.from_env({})
    assert config.activo is False
    assert config.max_consultas == DEMO_MAX_CONSULTAS_DEFECTO == 200
    assert config.periodo_segundos == DEMO_PERIODO_SEGUNDOS_DEFECTO == 86400
    assert config.max_tokens_salida == DEMO_MAX_TOKENS_SALIDA_DEFECTO == 900
    assert DemoConfig.from_env({"SIN_DEMO_MODE": "off"}).activo is False
    assert DemoConfig.from_env({"SIN_DEMO_MODE": "  OFF  "}).activo is False


def test_config_demo_readonly_acepta_topes_configurables():
    config = DemoConfig.from_env({
        "SIN_DEMO_MODE": "readonly",
        "SIN_DEMO_MAX_CONSULTAS": "7",
        "SIN_DEMO_PERIODO_SEGUNDOS": "3600",
        "SIN_DEMO_MAX_TOKENS_SALIDA": "450",
    })
    assert config.activo is True
    assert (config.max_consultas, config.periodo_segundos, config.max_tokens_salida) == (7, 3600, 450)


@pytest.mark.parametrize("valor", ["readwrite", "demo", "read-only", "1"])
def test_config_demo_rechaza_modo_invalido(valor):
    with pytest.raises(ValueError, match="SIN_DEMO_MODE"):
        DemoConfig.from_env({"SIN_DEMO_MODE": valor})


def test_config_demo_readonly_usa_defaults_si_faltan_topas():
    config = DemoConfig.from_env({"SIN_DEMO_MODE": "readonly"})
    assert config.activo is True
    assert (config.max_consultas, config.periodo_segundos, config.max_tokens_salida) == (
        DEMO_MAX_CONSULTAS_DEFECTO, DEMO_PERIODO_SEGUNDOS_DEFECTO, DEMO_MAX_TOKENS_SALIDA_DEFECTO,
    )


@pytest.mark.parametrize(("variable", "valor"), [
    ("SIN_DEMO_MAX_CONSULTAS", "0"),
    ("SIN_DEMO_MAX_CONSULTAS", "-3"),
    ("SIN_DEMO_MAX_CONSULTAS", "muchas"),
    ("SIN_DEMO_MAX_CONSULTAS", "1.5"),
    ("SIN_DEMO_PERIODO_SEGUNDOS", "0"),
    ("SIN_DEMO_PERIODO_SEGUNDOS", "-10"),
    ("SIN_DEMO_PERIODO_SEGUNDOS", "inf"),
    ("SIN_DEMO_PERIODO_SEGUNDOS", "nan"),
    ("SIN_DEMO_PERIODO_SEGUNDOS", "siempre"),
    ("SIN_DEMO_MAX_TOKENS_SALIDA", "0"),
    ("SIN_DEMO_MAX_TOKENS_SALIDA", "abc"),
])
def test_config_demo_rechaza_topas_invalidos(variable, valor):
    with pytest.raises(ValueError, match=variable):
        DemoConfig.from_env({"SIN_DEMO_MODE": "readonly", variable: valor})


# --- Proveedor: tope de tokens de salida y timeout -------------------------

FIXTURES = Path(__file__).parent / "fixtures"
EVIDENCIA = [{"id": "P1", "norma": "Ley 1", "pagina_pdf": 1, "fragmento": "Texto."}]
DEMO_VARS = (
    "SIN_DEMO_MODE",
    "SIN_DEMO_MAX_CONSULTAS",
    "SIN_DEMO_PERIODO_SEGUNDOS",
    "SIN_DEMO_MAX_TOKENS_SALIDA",
    "SIN_MODEL_TIMEOUT_SEGUNDOS",
)


def fixture_json(relative: str) -> dict:
    return json.loads((FIXTURES / relative).read_text(encoding="utf-8"))


def limpiar_demo(monkeypatch) -> None:
    for variable in DEMO_VARS:
        monkeypatch.delenv(variable, raising=False)


@pytest.fixture
def index_memoria():
    with closing(QdrantClient(":memory:")) as db:
        index = Index(db)
        index.publish([Passage(
            "14500", "Ley 14.500", "rev", "1", 1, "https://example.org/14500#page=1",
            "Artículo 1. Créase el juzgado de Gobernador Crespo.",
        )])
        yield index


def test_timeout_proveedor_configurable_y_validado():
    assert timeout_proveedor({}) == 120.0
    assert timeout_proveedor({"SIN_MODEL_TIMEOUT_SEGUNDOS": "7.5"}) == 7.5
    for valor in ("0", "-1", "nan", "inf", "siempre"):
        with pytest.raises(ValueError, match="SIN_MODEL_TIMEOUT_SEGUNDOS"):
            timeout_proveedor({"SIN_MODEL_TIMEOUT_SEGUNDOS": valor})
    provider = create_provider(env={
        "SIN_PROVIDER": "opencode_go",
        "OPENCODE_API_KEY": "dummy",
        "SIN_MODEL_TIMEOUT_SEGUNDOS": "9.5",
    })
    try:
        assert provider.client.timeout.read == 9.5
        assert provider.client.timeout.connect == 9.5
    finally:
        provider.close()


@pytest.mark.parametrize(("proveedor", "fixture", "variable_clave"), [
    ("opencode_go", "opencode_go/chat_completions.json", "OPENCODE_API_KEY"),
    ("deepseek", "deepseek/chat_completions.json", "DEEPSEEK_API_KEY"),
])
def test_answer_acepta_tope_de_tokens_y_lo_propaga_al_proveedor(proveedor, fixture, variable_clave):
    payload = fixture_json(fixture)
    cuerpos = []

    def respond(request: httpx.Request) -> httpx.Response:
        cuerpos.append(json.loads(request.content))
        return httpx.Response(200, json=payload)

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        provider = create_provider(client, env={"SIN_PROVIDER": proveedor, variable_clave: "dummy"})
        provider.answer("¿Uno?", EVIDENCIA, limit=321)
        provider.answer("¿Dos?", EVIDENCIA)
        with pytest.raises(ValueError, match="limit"):
            provider.answer("¿Tres?", EVIDENCIA, limit=0)

    assert cuerpos[0]["max_tokens"] == 321
    assert cuerpos[1]["max_tokens"] == DEFAULT_OUTPUT_TOKENS == 2000


def test_demo_apagado_por_defecto_no_limita_consultas(monkeypatch, index_memoria):
    limpiar_demo(monkeypatch)
    monkeypatch.setenv("SIN_DEMO_MAX_CONSULTAS", "1")
    llamadas = []

    def answer(question, evidence):
        llamadas.append(question)
        return {"estado": "completa", "afirmaciones": [
            {"texto": "El juzgado está en Gobernador Crespo.", "evidencias": [evidence[0]["id"]]},
        ]}

    with TestClient(create_app(index_memoria, answer)) as client:
        for _ in range(3):
            respuesta = client.post("/consultas", json={
                "pregunta": "¿Dónde está el juzgado de Gobernador Crespo?",
            })
            assert respuesta.status_code == 200, respuesta.text
    assert len(llamadas) == 3


def test_demo_readonly_cuenta_consultas_y_devuelve_429_sin_llamar_al_proveedor(monkeypatch, index_memoria):
    limpiar_demo(monkeypatch)
    monkeypatch.setenv("SIN_DEMO_MODE", "readonly")
    monkeypatch.setenv("SIN_DEMO_MAX_CONSULTAS", "2")
    monkeypatch.setenv("SIN_DEMO_PERIODO_SEGUNDOS", "60")
    ahora = [0.0]
    llamadas = []

    def answer(question, evidence):
        llamadas.append(question)
        return {"estado": "completa", "afirmaciones": [
            {"texto": "El juzgado está en Gobernador Crespo.", "evidencias": [evidence[0]["id"]]},
        ]}

    with TestClient(create_app(index_memoria, answer, demo_clock=lambda: ahora[0])) as client:
        inventario = client.post("/consultas", json={"pregunta": "¿Qué documentos hay disponibles en el índice?"})
        assert inventario.status_code == 200
        assert inventario.json()["tipo"] == "inventario"
        assert llamadas == []

        primera = client.post("/consultas", json={"pregunta": "¿Dónde está el juzgado de Gobernador Crespo?"})
        assert primera.status_code == 200, primera.text
        assert len(llamadas) == 1

        bloqueada = client.post("/consultas", json={"pregunta": "¿Dónde está el juzgado de Gobernador Crespo?"})
        assert bloqueada.status_code == 429
        assert bloqueada.json() == {"detail": MENSAJE_LIMITE_DEMO}
        assert bloqueada.headers["Retry-After"] == "60"
        assert len(llamadas) == 1

        ahora[0] = 59.5
        bloqueada_tarde = client.post("/consultas", json={"pregunta": "¿Dónde está el juzgado?"})
        assert bloqueada_tarde.status_code == 429
        assert bloqueada_tarde.headers["Retry-After"] == "1"
        assert len(llamadas) == 1

        ahora[0] = 60.0
        tras_reset = client.post("/consultas", json={"pregunta": "¿Dónde está el juzgado de Gobernador Crespo?"})
        assert tras_reset.status_code == 200, tras_reset.text
        assert len(llamadas) == 2


def test_demo_cuenta_fuera_de_alcance_y_no_habilita_escrituras(monkeypatch, index_memoria):
    limpiar_demo(monkeypatch)
    monkeypatch.setenv("SIN_DEMO_MODE", "readonly")
    monkeypatch.setenv("SIN_DEMO_MAX_CONSULTAS", "1")
    monkeypatch.setenv("SIN_DEMO_PERIODO_SEGUNDOS", "60")
    llamadas = []

    def answer(*_):
        llamadas.append(1)
        return {}

    with TestClient(create_app(index_memoria, answer, demo_clock=lambda: 0.0)) as client:
        fuera = client.post("/consultas", json={"pregunta": "¿Quién ganó el Mundial de 2022?"})
        assert fuera.status_code == 200
        result = fuera.json()
        assert result["tipo"] == "fuera_de_alcance"
        assert result["mensaje"] == OUT_OF_SCOPE
        assert result["estado"] == "abstencion"
        assert llamadas == []

        bloqueada = client.post("/consultas", json={"pregunta": "¿Qué documentos hay disponibles en el índice?"})
        assert bloqueada.status_code == 429
        assert bloqueada.json() == {"detail": MENSAJE_LIMITE_DEMO}

        assert llamadas == []
        assert client.put("/consultas", json={"pregunta": "x"}).status_code == 405
        assert client.delete("/consultas").status_code == 405
        assert client.post("/escritura", json={"dato": "x"}).status_code == 404


@pytest.mark.parametrize(("entorno", "patron"), [
    ({"SIN_DEMO_MODE": "readwrite"}, "SIN_DEMO_MODE"),
    ({"SIN_DEMO_MODE": "readonly", "SIN_DEMO_MAX_CONSULTAS": "0"}, "SIN_DEMO_MAX_CONSULTAS"),
    ({"SIN_DEMO_MODE": "off", "SIN_DEMO_PERIODO_SEGUNDOS": "-5"}, "SIN_DEMO_PERIODO_SEGUNDOS"),
    ({"SIN_DEMO_MODE": "readonly", "SIN_DEMO_MAX_TOKENS_SALIDA": "nada"}, "SIN_DEMO_MAX_TOKENS_SALIDA"),
    ({"SIN_MODEL_TIMEOUT_SEGUNDOS": "0"}, "SIN_MODEL_TIMEOUT_SEGUNDOS"),
])
def test_api_falla_al_arrancar_con_configuracion_invalida(monkeypatch, index_memoria, entorno, patron):
    limpiar_demo(monkeypatch)
    for variable, valor in entorno.items():
        monkeypatch.setenv(variable, valor)
    with pytest.raises(ValueError, match=patron):
        with TestClient(create_app(index_memoria, lambda *_: {})):
            pass


def test_api_configura_timeout_del_cliente_del_proveedor(monkeypatch, index_memoria):
    limpiar_demo(monkeypatch)
    capturado = {}
    monkeypatch.setenv("SIN_PROVIDER", "fake")
    monkeypatch.setenv("SIN_MODEL_TIMEOUT_SEGUNDOS", "7.5")

    def crear_proveedor_falso(session):
        capturado["connect"] = session.timeout.connect
        capturado["read"] = session.timeout.read
        return FakeProvider()

    monkeypatch.setattr(api, "create_provider", crear_proveedor_falso)
    monkeypatch.setattr(api, "find_spec", lambda _: None, raising=False)
    with closing(QdrantClient(":memory:")) as db:
        index = Index(db)
        index.publish([Passage(
            "1", "Ley 1", "rev", "1", 1, "https://example.org/1#page=1", "Texto.",
        )])
        monkeypatch.setattr(api, "qdrant_client", lambda: db)
        with TestClient(api.create_app()) as client:
            respuesta = client.post("/consultas", json={"pregunta": "¿Qué documentos hay disponibles?"})
            assert respuesta.status_code == 200
    assert capturado == {"connect": 7.5, "read": 7.5}


def test_demo_propaga_tope_de_tokens_en_el_pipeline_y_off_mantiene_2000(monkeypatch):
    limpiar_demo(monkeypatch)
    payload = fixture_json("opencode_go/chat_completions.json")
    cuerpos = []

    def post_falso(self, url, **kwargs):
        cuerpos.append(kwargs["json"])
        return httpx.Response(200, json=payload)

    monkeypatch.setattr(httpx.Client, "post", post_falso)
    monkeypatch.setenv("SIN_PROVIDER", "opencode_go")
    monkeypatch.setenv("OPENCODE_API_KEY", "dummy")
    monkeypatch.setattr(api, "find_spec", lambda _: None, raising=False)
    with closing(QdrantClient(":memory:")) as db:
        index = Index(db)
        index.publish([Passage(
            "14500", "Ley 14.500", "rev", "1", 1, "https://example.org/14500#page=1",
            "Artículo 1. Créase el juzgado de Gobernador Crespo.",
        )])
        monkeypatch.setattr(api, "qdrant_client", lambda: db)

        monkeypatch.setenv("SIN_DEMO_MODE", "readonly")
        monkeypatch.setenv("SIN_DEMO_MAX_CONSULTAS", "10")
        monkeypatch.setenv("SIN_DEMO_MAX_TOKENS_SALIDA", "333")
        with TestClient(api.create_app()) as client:
            con_demo = client.post("/consultas", json={"pregunta": "¿Dónde está el juzgado de Gobernador Crespo?"})
        assert con_demo.status_code == 200, con_demo.text
        assert cuerpos[0]["max_tokens"] == 333

    with closing(QdrantClient(":memory:")) as db:
        index = Index(db)
        index.publish([Passage(
            "14500", "Ley 14.500", "rev", "1", 1, "https://example.org/14500#page=1",
            "Artículo 1. Créase el juzgado de Gobernador Crespo.",
        )])
        monkeypatch.setattr(api, "qdrant_client", lambda: db)

        monkeypatch.setenv("SIN_DEMO_MODE", "off")
        monkeypatch.delenv("SIN_DEMO_MAX_TOKENS_SALIDA", raising=False)
        with TestClient(api.create_app()) as client:
            sin_demo = client.post("/consultas", json={"pregunta": "¿Dónde está el juzgado de Gobernador Crespo?"})
        assert sin_demo.status_code == 200, sin_demo.text
        assert cuerpos[1]["max_tokens"] == 2000


def test_demo_inventario_funciona_sin_clave(monkeypatch):
    limpiar_demo(monkeypatch)
    for variable in ("OPENCODE_API_KEY", "DEEPSEEK_API_KEY", "SIN_PROVIDER"):
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.setenv("SIN_DEMO_MODE", "readonly")
    monkeypatch.setattr(api, "find_spec", lambda _: None, raising=False)
    monkeypatch.setattr(httpx.Client, "post", lambda *a, **k: pytest.fail("no debe llamar al proveedor"))
    with closing(QdrantClient(":memory:")) as db:
        index = Index(db)
        index.publish([Passage(
            "14500", "Ley 14.500", "rev", "1", 1, "https://example.org/14500#page=1",
            "Artículo 1. Créase el juzgado de Gobernador Crespo.",
        )])
        monkeypatch.setattr(api, "qdrant_client", lambda: db)
        with TestClient(api.create_app()) as client:
            primera = client.post("/consultas", json={"pregunta": "¿Qué documentos hay disponibles en el índice?"})
            segunda = client.post("/consultas", json={"pregunta": "¿Qué documentos hay disponibles en el índice?"})
    assert primera.status_code == 200
    assert len(primera.json()["documentos"]) == 1
    assert segunda.status_code == 200


def test_demo_no_filtra_clave_ni_trazas_en_respuestas_ni_logs(monkeypatch, caplog):
    limpiar_demo(monkeypatch)
    secreto = "secreto-demo-no-filtrar-123"
    monkeypatch.setattr(httpx.Client, "post", lambda self, url, **kwargs: httpx.Response(500, json={"error": "fallo"}))
    monkeypatch.setenv("SIN_PROVIDER", "opencode_go")
    monkeypatch.setenv("OPENCODE_API_KEY", secreto)
    monkeypatch.setenv("SIN_DEMO_MODE", "readonly")
    monkeypatch.setenv("SIN_DEMO_MAX_CONSULTAS", "1")
    monkeypatch.setenv("SIN_DEMO_PERIODO_SEGUNDOS", "60")
    monkeypatch.setattr(api, "find_spec", lambda _: None, raising=False)
    caplog.set_level(logging.INFO)
    with closing(QdrantClient(":memory:")) as db:
        index = Index(db)
        index.publish([Passage(
            "14500", "Ley 14.500", "rev", "1", 1, "https://example.org/14500#page=1",
            "Artículo 1. Créase el juzgado de Gobernador Crespo.",
        )])
        monkeypatch.setattr(api, "qdrant_client", lambda: db)
        with TestClient(api.create_app()) as client:
            fallo = client.post("/consultas", json={"pregunta": "¿Dónde está el juzgado de Gobernador Crespo?"})
            limite = client.post("/consultas", json={"pregunta": "¿Dónde está el juzgado de Gobernador Crespo?"})
    assert fallo.status_code == 502
    assert fallo.json() == {"detail": "OpenCode Go devolvió HTTP 500"}
    assert secreto not in fallo.text
    assert "Traceback" not in fallo.text
    assert limite.status_code == 429
    assert limite.json() == {"detail": MENSAJE_LIMITE_DEMO}
    assert limite.headers["Retry-After"] == "60"
    assert secreto not in limite.text
    assert secreto not in caplog.text
    assert "Traceback" not in caplog.text


def test_limite_consultas_ventana_fija_y_reset_con_reloj_inyectado():
    ahora = [100.0]
    limite = LimiteConsultasDemo(2, 60, clock=lambda: ahora[0])

    assert limite.consumir().permitido is True
    assert limite.consumir().permitido is True
    rechazo = limite.consumir()
    assert rechazo.permitido is False
    assert rechazo.espera_segundos == 60
    assert MENSAJE_LIMITE_DEMO == "Se alcanzó el límite de consultas de la demo; probá más tarde."

    ahora[0] = 159.2
    rechazo_tardio = limite.consumir()
    assert rechazo_tardio.permitido is False
    assert rechazo_tardio.espera_segundos == 1

    ahora[0] = 160.0
    assert limite.consumir().permitido is True
    assert limite.consumir().permitido is True
    assert limite.consumir().permitido is False


def test_limite_consultas_es_thread_safe():
    limite = LimiteConsultasDemo(25, 60, clock=lambda: 50.0)
    barrera = threading.Barrier(40)
    resultados = []
    candado = threading.Lock()

    def tarea():
        barrera.wait()
        permitido = limite.consumir().permitido
        with candado:
            resultados.append(permitido)

    hilos = [threading.Thread(target=tarea) for _ in range(40)]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join()
    assert len(resultados) == 40
    assert sum(resultados) == 25
