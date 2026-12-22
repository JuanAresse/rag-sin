"""Pruebas de la instrumentación OpenTelemetry GenAI (opt-in, sin red)."""

from __future__ import annotations

import json
from contextlib import closing
from pathlib import Path
from typing import Any

import httpx
import pytest

pytest.importorskip("opentelemetry.sdk.trace.export.in_memory_span_exporter")

from fastapi.testclient import TestClient
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from qdrant_client import QdrantClient

from rag_sin import observabilidad
from rag_sin.api import create_app
from rag_sin.corpus import Passage
from rag_sin.dense import DenseIndex
from rag_sin.index import Index
from rag_sin.juez import Juez
from rag_sin.providers import FakeProvider, ProviderError, create_provider
from rag_sin.servicio import ServicioConsulta

FIXTURES = Path(__file__).parent / "fixtures"

PREGUNTA = "¿Dónde funciona el juzgado de Gobernador Crespo?"
TEXTO_RESPUESTA = "El juzgado funciona en Gobernador Crespo."
TEXTO_PASAJE = "Artículo 2. El juzgado funcionará en la sede de Gobernador Crespo."
PASAJES = [
    Passage("14500", "Ley 14.500", "rev-ley", "1", 1, "https://example.org/14500#page=1",
            "Artículo 1. Créase el juzgado de Gobernador Crespo en el distrito judicial."),
    Passage("14500", "Ley 14.500", "rev-ley", "2", 2, "https://example.org/14500#page=2",
            TEXTO_PASAJE),
    Passage("233-2024", "Decreto 233/2024", "rev-dec", "1", 1, "https://example.org/233#page=1",
            "Artículo 1. Reglaméntase la habilitación del juzgado de Gobernador Crespo."),
    Passage("25-2020", "Resolución 25/2020", "rev-res", "3", 4, "https://example.org/25#page=4",
            "Planilla anexa. Juzgado de paz | Total | 1.200.000", kind="tabla"),
]

CASO_JUEZ = {
    "id": "c1",
    "pregunta": "¿Cuándo abre el registro?",
    "resultado_esperado": "respuesta_con_evidencia",
}
RESULTADO_JUEZ = {
    "estado": "completa",
    "afirmaciones": [{
        "texto": "El registro abre el 1 de enero.",
        "citas": [{"id": "P1", "documento": "Ley 1"}],
    }],
    "evidencia_faltante": None,
}


def fixture_json(relative: str) -> dict[str, Any]:
    return json.loads((FIXTURES / relative).read_text(encoding="utf-8"))


def embed_sintetico(textos):
    for texto in textos:
        relacionado = "Gobernador Crespo" in texto or "juzgado" in texto
        yield [1.0, 0.0] if relacionado else [0.0, 1.0]


def crear_indice(client: QdrantClient, *, con_densa: bool = True) -> Index:
    index = Index(client)
    index.publish(PASAJES)
    if not con_densa:
        return index
    dense = DenseIndex(client, embed_sintetico, size=2)
    dense.prepare(index.alias)
    return Index(client, dense=dense)


def respuesta_valida() -> dict[str, Any]:
    return {
        "estado": "completa",
        "afirmaciones": [{"texto": TEXTO_RESPUESTA, "evidencias": ["P1"]}],
        "evidencia_faltante": None,
    }


def crear_servicio(index: Index, *, usage: dict[str, Any] | None = None) -> tuple[FakeProvider, ServicioConsulta]:
    provider = FakeProvider(
        responses={PREGUNTA: respuesta_valida()},
        usage=usage if usage is not None else {
            "prompt_tokens": 120, "completion_tokens": 30, "total_tokens": 150,
        },
    )
    return provider, ServicioConsulta(index, answer=provider.answer)


def atributos(span) -> dict[str, Any]:
    return dict(span.attributes or {})


def por_nombre(spans) -> dict[str, list]:
    agrupados: dict[str, list] = {}
    for span in spans:
        agrupados.setdefault(span.name, []).append(span)
    return agrupados


def padre_id(span):
    return span.parent.span_id if span.parent is not None else None


@pytest.fixture(autouse=True)
def _entorno_otel_limpio(monkeypatch):
    for nombre in (
        "SIN_OTEL_ENABLED", "SIN_OTEL_CAPTURE_CONTENT", "OTEL_EXPORTER_OTLP_ENDPOINT",
        "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", "OTEL_EXPORTER_OTLP_PROTOCOL",
        "OTEL_EXPORTER_OTLP_TRACES_PROTOCOL", "OTEL_EXPORTER_OTLP_HEADERS",
        "OTEL_EXPORTER_OTLP_TRACES_HEADERS", "OTEL_SERVICE_NAME", "SIN_SERVICE_VERSION",
        "SIN_EVAL_COMMIT",
    ):
        monkeypatch.delenv(nombre, raising=False)
    observabilidad.apagar_otel()
    yield
    observabilidad.apagar_otel()


@pytest.fixture
def exportador():
    memoria = InMemorySpanExporter()
    observabilidad.configurar_otel(env={}, exporter=memoria)
    return memoria


def test_config_estandar_activa_con_endpoint_o_flag_y_respeta_prioridades():
    base = observabilidad.config_desde_entorno({})
    assert base.enabled is False
    assert base.protocol == "http/protobuf"
    assert base.service_name == "rag-sin"
    assert base.service_version
    assert base.capture_content is False

    config = observabilidad.config_desde_entorno({
        "OTEL_EXPORTER_OTLP_ENDPOINT": "http://127.0.0.1:4318",
        "OTEL_EXPORTER_OTLP_PROTOCOL": "grpc",
        "OTEL_EXPORTER_OTLP_HEADERS": "authorization=Bearer%20token,x-tenant=rag",
        "OTEL_SERVICE_NAME": "rag-sin-test",
        "SIN_SERVICE_VERSION": "abc123",
        "SIN_OTEL_CAPTURE_CONTENT": "1",
    })
    assert config.enabled is True
    assert config.endpoint == "http://127.0.0.1:4318"
    assert config.protocol == "grpc"
    assert config.headers == {"authorization": "Bearer token", "x-tenant": "rag"}
    assert config.service_name == "rag-sin-test"
    assert config.service_version == "abc123"
    assert config.capture_content is True

    especifica = observabilidad.config_desde_entorno({
        "OTEL_EXPORTER_OTLP_ENDPOINT": "http://base:4318",
        "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT": "http://traces:4318/v1/traces",
        "OTEL_EXPORTER_OTLP_TRACES_PROTOCOL": "grpc",
        "OTEL_EXPORTER_OTLP_TRACES_HEADERS": "x-token=secreto",
    })
    assert especifica.endpoint == "http://traces:4318/v1/traces"
    assert especifica.traces_endpoint == "http://traces:4318/v1/traces"
    assert especifica.protocol == "grpc"
    assert especifica.headers == {"x-token": "secreto"}

    assert observabilidad.config_desde_entorno({"SIN_OTEL_ENABLED": "1"}).enabled is True
    assert observabilidad.config_desde_entorno({
        "OTEL_EXPORTER_OTLP_ENDPOINT": "http://127.0.0.1:4318",
        "SIN_OTEL_ENABLED": "0",
    }).enabled is False
    assert observabilidad.config_desde_entorno({"SIN_SERVICE_VERSION": "v1"}).service_version == "v1"
    assert observabilidad.config_desde_entorno({"SIN_EVAL_COMMIT": "deadbeef"}).service_version == "deadbeef"
    with pytest.raises(ValueError, match="OTEL_EXPORTER_OTLP_PROTOCOL"):
        observabilidad.config_desde_entorno({"OTEL_EXPORTER_OTLP_PROTOCOL": "http/json"})


def test_exportador_otlp_http_y_grpc_se_construyen_sin_red():
    http = observabilidad.crear_exportador_otlp(observabilidad.config_desde_entorno({
        "OTEL_EXPORTER_OTLP_ENDPOINT": "http://127.0.0.1:4318/",
    }))
    grpc = observabilidad.crear_exportador_otlp(observabilidad.config_desde_entorno({
        "OTEL_EXPORTER_OTLP_ENDPOINT": "http://127.0.0.1:4317",
        "OTEL_EXPORTER_OTLP_PROTOCOL": "grpc",
    }))
    assert http is not None and grpc is not None
    http.shutdown()
    grpc.shutdown()


def test_sin_endpoint_ni_flag_la_instrumentacion_es_noop():
    assert observabilidad.observabilidad_activa() is False
    with observabilidad.trazar("prueba") as span:
        assert span is None
    assert observabilidad.configurar_otel(env={}) is False
    assert observabilidad.observabilidad_activa() is False
    with closing(QdrantClient(":memory:")) as client:
        index = crear_indice(client, con_densa=False)
        _, servicio = crear_servicio(index)
        resultado = servicio.responder_con_citas(PREGUNTA)
    assert resultado.estado == "completa"


def test_flag_otel_sin_endpoint_es_noop_real_con_aviso(monkeypatch, caplog):
    llamadas = []
    monkeypatch.setattr(
        observabilidad, "crear_exportador_otlp",
        lambda config: llamadas.append(config) or pytest.fail("no debe crear exportador por defecto"),
    )
    with caplog.at_level("WARNING", logger="rag_sin.observabilidad"):
        assert observabilidad.configurar_otel(
            env={"SIN_OTEL_ENABLED": "1"}, exportar_otlp=True,
        ) is False
    assert llamadas == []
    assert observabilidad.observabilidad_activa() is False
    assert "no-op" in caplog.text
    with observabilidad.trazar("prueba") as span:
        assert span is None


def test_recurso_usa_service_name_y_service_version_configurables():
    memoria = InMemorySpanExporter()
    assert observabilidad.configurar_otel(
        env={"OTEL_SERVICE_NAME": "rag-sin-custom", "SIN_SERVICE_VERSION": "abc123"},
        exporter=memoria,
    ) is True
    with observabilidad.trazar("prueba") as span:
        assert span is not None
    span = memoria.get_finished_spans()[0]
    assert span.resource.attributes["service.name"] == "rag-sin-custom"
    assert span.resource.attributes["service.version"] == "abc123"
    assert span.instrumentation_scope.schema_url == observabilidad.SCHEMA_URL
    assert span.instrumentation_scope.version == observabilidad.SERVICE_VERSION_DEFAULT
    assert observabilidad.SEMCONV_GENAI_VERSION == "0.1.0"
    assert observabilidad.SEMCONV_GENAI_RELEASE_DATE == "2026-11-21"
    assert observabilidad.SEMCONV_GENAI_COMMIT == "d0e74ba"
    assert observabilidad.SEMCONV_VERSION == "1.45.0"


def test_consulta_al_servicio_emite_arbol_genai_completo_sin_contenido(exportador):
    with closing(QdrantClient(":memory:")) as client:
        index = crear_indice(client)
        _, servicio = crear_servicio(index)
        resultado = servicio.responder_con_citas(PREGUNTA)

    assert resultado.estado == "completa"
    spans = list(exportador.get_finished_spans())
    nombres = por_nombre(spans)

    raiz = next(span for span in nombres["invoke_agent rag-sin"] if padre_id(span) is None)
    assert raiz.resource.attributes["service.name"] == "rag-sin"
    assert raiz.resource.attributes["service.version"]
    assert raiz.instrumentation_scope.schema_url == observabilidad.SCHEMA_URL
    assert raiz.kind.name == "INTERNAL"
    attrs_raiz = atributos(raiz)
    assert attrs_raiz["gen_ai.operation.name"] == "invoke_agent"
    assert attrs_raiz["gen_ai.agent.name"] == "rag-sin"
    assert attrs_raiz["rag_sin.operation.name"] == "responder_con_citas"
    assert attrs_raiz["rag_sin.result.estado"] == "completa"
    assert attrs_raiz["rag_sin.result.afirmaciones"] == 1
    assert raiz.end_time >= raiz.start_time

    recuperacion = nombres["gen_ai.retrieval"][0]
    assert padre_id(recuperacion) == raiz.context.span_id
    assert recuperacion.kind.name == "INTERNAL"
    attrs_rec = atributos(recuperacion)
    assert attrs_rec["gen_ai.operation.name"] == "retrieval"
    assert attrs_rec["gen_ai.retrieval.top_k"] == 5
    assert attrs_rec["rag_sin.retrieval.resultados"] == len(resultado.pasajes_recuperados)

    for nombre in (
        "rag_sin.retrieval.lexical", "rag_sin.retrieval.dense",
        "rag_sin.retrieval.fusion", "rag_sin.retrieval.rerank",
    ):
        hijos = [span for span in nombres[nombre] if padre_id(span) == recuperacion.context.span_id]
        assert hijos, f"falta el span hijo {nombre} bajo gen_ai.retrieval"

    lexical = nombres["rag_sin.retrieval.lexical"][0]
    assert atributos(lexical)["rag_sin.retrieval.candidatos"] >= 1
    assert atributos(lexical)["rag_sin.retrieval.limite"] >= 1
    dense = nombres["rag_sin.retrieval.dense"][0]
    assert atributos(dense)["rag_sin.retrieval.resultados"] >= 1
    fusion = nombres["rag_sin.retrieval.fusion"][0]
    assert atributos(fusion)["rag_sin.retrieval.estrategia"] == "rrf"
    assert atributos(fusion)["rag_sin.retrieval.rrf_k"] > 0
    assert atributos(fusion)["rag_sin.retrieval.resultados"] >= 1
    rerank = nombres["rag_sin.retrieval.rerank"][0]
    assert atributos(rerank)["rag_sin.retrieval.candidatos"] >= atributos(rerank)["rag_sin.retrieval.resultados"] >= 1

    generacion = nombres["chat deepseek-v4.1-flash"][0]
    assert padre_id(generacion) == raiz.context.span_id
    assert generacion.kind.name == "CLIENT"
    attrs_gen = atributos(generacion)
    assert attrs_gen["gen_ai.operation.name"] == "chat"
    assert attrs_gen["gen_ai.provider.name"] == "fake"
    assert attrs_gen["gen_ai.request.model"] == "deepseek-v4.1-flash"
    assert attrs_gen["gen_ai.response.model"] == "deepseek-v4.1-flash"
    assert attrs_gen["gen_ai.usage.input_tokens"] == 120
    assert attrs_gen["gen_ai.usage.output_tokens"] == 30
    assert list(attrs_gen["gen_ai.response.finish_reasons"]) == ["stop"]
    assert attrs_gen["gen_ai.output.type"] == "json"
    assert attrs_gen["rag_sin.call.etapa"] == "generacion"
    assert attrs_gen["rag_sin.provider.adapter"] == "fake"
    assert "error.type" not in attrs_gen

    validacion = nombres["rag_sin.validation"][0]
    assert padre_id(validacion) == raiz.context.span_id
    attrs_val = atributos(validacion)
    assert attrs_val["rag_sin.validation.afirmaciones_recibidas"] == 1
    assert attrs_val["rag_sin.validation.afirmaciones_aceptadas"] == 1
    assert attrs_val["rag_sin.validation.citas_validadas"] == 1
    assert attrs_val["rag_sin.validation.citas_reemplazadas"] == 1
    assert attrs_val["rag_sin.validation.citas_rechazadas"] == 0
    assert attrs_val["rag_sin.validation.salida_invalida_abstencion"] is False
    assert attrs_val["rag_sin.validation.estado"] == "completa"
    assert "error.type" not in attrs_val

    serializado = json.dumps(
        [atributos(span) for span in spans], ensure_ascii=False, default=str,
    )
    for prohibido in (PREGUNTA, TEXTO_PASAJE, TEXTO_RESPUESTA, "Falta evidencia"):
        assert prohibido not in serializado


def test_api_emite_traza_y_valida_citas_invalidas(exportador):
    provider = FakeProvider(
        responses={PREGUNTA: {
            "estado": "completa",
            "afirmaciones": [{"texto": "Afirmación sin respaldo.", "evidencias": ["P99"]}],
        }},
        usage={"prompt_tokens": 80, "completion_tokens": 20, "total_tokens": 100},
    )
    with closing(QdrantClient(":memory:")) as client:
        index = crear_indice(client, con_densa=False)
        with TestClient(create_app(index, provider.answer)) as api:
            respuesta = api.post("/consultas", json={"pregunta": PREGUNTA})
    assert respuesta.status_code == 200
    assert respuesta.json()["estado"] == "abstencion"

    spans = list(exportador.get_finished_spans())
    nombres = por_nombre(spans)
    raiz = next(span for span in nombres["invoke_agent rag-sin"] if padre_id(span) is None)
    assert padre_id(nombres["chat deepseek-v4.1-flash"][0]) == raiz.context.span_id
    validacion = nombres["rag_sin.validation"][0]
    attrs_val = atributos(validacion)
    assert attrs_val["rag_sin.validation.afirmaciones_recibidas"] == 1
    assert attrs_val["rag_sin.validation.afirmaciones_aceptadas"] == 0
    assert attrs_val["rag_sin.validation.citas_validadas"] == 0
    assert attrs_val["rag_sin.validation.citas_reemplazadas"] == 0
    assert attrs_val["rag_sin.validation.citas_rechazadas"] == 1
    assert attrs_val["rag_sin.validation.salida_invalida_abstencion"] is True
    assert attrs_val["rag_sin.validation.estado"] == "abstencion"
    assert attrs_val["error.type"] == "invalid_output"
    assert validacion.status.status_code.name == "ERROR"
    assert "rag_sin.retrieval.dense" not in nombres
    assert "rag_sin.retrieval.fusion" not in nombres


def test_consulta_estructurada_no_emite_spans_dense_ni_fusion(exportador):
    with closing(QdrantClient(":memory:")) as client:
        index = crear_indice(client, con_densa=True)
        _, servicio = crear_servicio(index)
        servicio.responder_con_citas("¿Qué dispone el artículo 1 de la Ley 14.500?")

    nombres = por_nombre(exportador.get_finished_spans())
    assert "rag_sin.retrieval.lexical" in nombres
    assert "rag_sin.retrieval.rerank" in nombres
    assert "rag_sin.retrieval.dense" not in nombres
    assert "rag_sin.retrieval.fusion" not in nombres


def test_buscar_normativa_emite_recuperacion_con_top_k_y_filtros(exportador):
    with closing(QdrantClient(":memory:")) as client:
        index = crear_indice(client, con_densa=False)
        _, servicio = crear_servicio(index)
        pasajes = servicio.buscar_normativa(PREGUNTA, filtros={"tipo": "decreto"}, top_k=2)

    spans = list(exportador.get_finished_spans())
    nombres = por_nombre(spans)
    raiz = next(span for span in nombres["invoke_agent rag-sin"] if padre_id(span) is None)
    assert atributos(raiz)["rag_sin.operation.name"] == "buscar_normativa"
    recuperacion = nombres["gen_ai.retrieval"][0]
    assert padre_id(recuperacion) == raiz.context.span_id
    attrs_rec = atributos(recuperacion)
    assert attrs_rec["gen_ai.operation.name"] == "retrieval"
    assert attrs_rec["gen_ai.retrieval.top_k"] == 2
    assert attrs_rec["rag_sin.retrieval.resultados"] == len(pasajes)
    filtros = attrs_rec["rag_sin.retrieval.filtros"]
    assert "decreto" in filtros
    serializado = json.dumps([atributos(span) for span in spans], ensure_ascii=False, default=str)
    assert PREGUNTA not in serializado
    assert "juzgado Gobernador Crespo" not in serializado


def test_captura_de_contenido_es_opt_in(exportador):
    memoria = InMemorySpanExporter()
    observabilidad.configurar_otel(env={"SIN_OTEL_CAPTURE_CONTENT": "1"}, exporter=memoria)
    with closing(QdrantClient(":memory:")) as client:
        index = crear_indice(client, con_densa=False)
        _, servicio = crear_servicio(index)
        servicio.responder_con_citas(PREGUNTA)

    spans = list(memoria.get_finished_spans())
    nombres = por_nombre(spans)
    raiz = next(span for span in nombres["invoke_agent rag-sin"] if padre_id(span) is None)
    attrs_raiz = atributos(raiz)
    assert attrs_raiz["rag_sin.content.pregunta"] == PREGUNTA
    respuesta = json.loads(attrs_raiz["rag_sin.content.respuesta"])
    assert respuesta["afirmaciones"][0]["texto"] == TEXTO_RESPUESTA
    fragmentos = {cita["fragmento"] for cita in respuesta["afirmaciones"][0]["citas"]}
    assert fragmentos
    assert fragmentos <= {pasaje["fragmento"] for pasaje in respuesta["pasajes_recuperados"]}
    recuperacion = nombres["gen_ai.retrieval"][0]
    assert atributos(recuperacion)["gen_ai.retrieval.query.text"] == PREGUNTA


def test_resumen_filtro_sanea_texto_libre_y_conserva_filtros_estructurados():
    from qdrant_client import models

    filtro = models.Filter(must=[
        models.FieldCondition(key="article", match=models.MatchValue(value="5")),
        models.FieldCondition(key="text", match=models.MatchText(text="consulta secreta de prueba")),
        models.FieldCondition(key="entidades", match=models.MatchAny(any=["Organismo Secreto"])),
    ])
    resumen = observabilidad.resumen_filtro(filtro)
    assert resumen is not None
    assert '"article"' in resumen
    assert '"value":"5"' in resumen
    assert "consulta secreta" not in resumen
    assert "Organismo Secreto" not in resumen
    assert "sha256" in resumen
    assert observabilidad.resumen_filtro(None) is None


def test_proveedor_name_refleja_la_familia_servida_y_no_filtra_claves(exportador):
    secreto = "secreto-otel-go"
    payload = fixture_json("opencode_go/chat_completions.json")
    with httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200, json=payload))) as client:
        provider = create_provider(client, env={
            "SIN_PROVIDER": "opencode_go",
            "OPENCODE_API_KEY": secreto,
            "SIN_OPENCODE_SESSION": "sesion-otel",
        })
        provider.answer(PREGUNTA, [{
            "id": "P1", "norma": "Ley 1", "pagina_pdf": 1, "fragmento": "Se autoriza la ejecución de la obra.",
        }])

    span = next(s for s in exportador.get_finished_spans() if s.name.startswith("chat "))
    attrs = atributos(span)
    assert span.name == "chat deepseek-v4.1-flash"
    assert attrs["gen_ai.operation.name"] == "chat"
    assert attrs["gen_ai.provider.name"] == "deepseek"
    assert attrs["gen_ai.request.model"] == "deepseek-v4.1-flash"
    assert attrs["gen_ai.response.model"] == "deepseek-v4.1-flash"
    assert attrs["gen_ai.usage.input_tokens"] == 1200
    assert attrs["gen_ai.usage.output_tokens"] == 180
    assert list(attrs["gen_ai.response.finish_reasons"]) == ["stop"]
    assert attrs["gen_ai.output.type"] == "json"
    assert attrs["rag_sin.provider.adapter"] == "opencode_go"
    assert secreto not in json.dumps(attrs, ensure_ascii=False, default=str)


def test_juez_emite_inferencia_anthropic_con_modelo_tokens_y_latencia(exportador):
    secreto = "secreto-juez-otel"
    payload = fixture_json("opencode_go/chat_completions_audit.json")
    with httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200, json=payload))) as client:
        provider = create_provider(client, env={
            "SIN_PROVIDER": "opencode_go",
            "OPENCODE_API_KEY": secreto,
            "SIN_OPENCODE_SESSION": "sesion-juez-otel",
        })
        juez = Juez(provider, modelo_generador="deepseek-v4.1-flash")
        audit = juez.auditar(CASO_JUEZ, RESULTADO_JUEZ, grupo="final")

    assert audit["correccion"] == "parcial"
    spans = list(exportador.get_finished_spans())
    assert len(spans) == 1
    span = spans[0]
    attrs = atributos(span)
    assert span.name == "chat claude-haiku-5-5"
    assert span.kind.name == "CLIENT"
    assert attrs["gen_ai.operation.name"] == "chat"
    assert attrs["gen_ai.provider.name"] == "anthropic"
    assert attrs["gen_ai.request.model"] == "claude-haiku-5-5"
    assert attrs["gen_ai.response.model"] == "claude-haiku-5-5"
    assert attrs["gen_ai.usage.input_tokens"] == 900
    assert attrs["gen_ai.usage.output_tokens"] == 120
    assert list(attrs["gen_ai.response.finish_reasons"]) == ["stop"]
    assert attrs["gen_ai.output.type"] == "json"
    assert attrs["rag_sin.call.etapa"] == "auditoria"
    assert attrs["rag_sin.provider.adapter"] == "opencode_go"
    assert "error.type" not in attrs
    assert span.end_time > span.start_time
    assert secreto not in json.dumps(attrs, ensure_ascii=False, default=str)


def test_juez_con_proveedor_falso_emite_span_de_auditoria(exportador):
    provider = FakeProvider(usage={"prompt_tokens": 50, "completion_tokens": 10, "total_tokens": 60})
    juez = Juez(provider, modelo_generador="deepseek-v4.1-flash")
    juez.auditar(CASO_JUEZ, RESULTADO_JUEZ, grupo="final")

    span = next(s for s in exportador.get_finished_spans() if s.name == "chat claude-haiku-5-5")
    attrs = atributos(span)
    assert attrs["gen_ai.provider.name"] == "fake"
    assert attrs["gen_ai.request.model"] == "claude-haiku-5-5"
    assert attrs["gen_ai.usage.input_tokens"] == 50
    assert attrs["gen_ai.usage.output_tokens"] == 10
    assert attrs["rag_sin.call.etapa"] == "auditoria"


def test_fallo_de_proveedor_marca_error_type_en_el_span_de_inferencia(exportador):
    class ProveedorRoto(FakeProvider):
        def _request(self, etapa, model, messages, limit):
            raise ProviderError("fallo simulado de proveedor")

    with closing(QdrantClient(":memory:")) as client:
        index = crear_indice(client, con_densa=False)
        provider = ProveedorRoto()
        servicio = ServicioConsulta(index, answer=provider.answer)
        with pytest.raises(ProviderError, match="fallo simulado"):
            servicio.responder_con_citas(PREGUNTA)

    spans = list(exportador.get_finished_spans())
    generacion = next(span for span in spans if span.name.startswith("chat "))
    assert atributos(generacion)["error.type"] == "ProviderError"
    assert generacion.status.status_code.name == "ERROR"
    raiz = next(span for span in spans if span.name == "invoke_agent rag-sin")
    assert atributos(raiz)["error.type"] == "ProviderError"


def test_auditoria_invalida_marca_error_type_en_el_span_del_juez(exportador):
    provider = FakeProvider(audits={CASO_JUEZ["pregunta"]: {
        "correccion": "dudosa",
        "faltante_correcto": False,
        "falsa_abstencion": False,
        "afirmaciones": [],
        "motivo": "Esquema inválido.",
    }})
    juez = Juez(provider, reintentos_permitidos=0)
    with pytest.raises(Exception, match="auditoría"):
        juez.auditar(CASO_JUEZ, RESULTADO_JUEZ, grupo="final")
    span = next(s for s in exportador.get_finished_spans() if s.name.startswith("chat "))
    assert atributos(span)["error.type"] == "ErrorFormatoSalida"
    assert span.status.status_code.name == "ERROR"


def test_script_de_traza_ejemplo_es_reproducible_y_sanitizado(tmp_path):
    from scripts import traza_ejemplo_sin

    ruta_json = tmp_path / "traza-ejemplo.json"
    ruta_png = tmp_path / "traza-ejemplo.png"
    datos = traza_ejemplo_sin.generar_salida(ruta_json=ruta_json, ruta_png=ruta_png)

    assert ruta_json.exists()
    assert ruta_png.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    texto = ruta_json.read_text(encoding="utf-8")
    nombres = {span["nombre"] for span in datos["spans"]}
    assert {
        "invoke_agent rag-sin", "gen_ai.retrieval", "rag_sin.retrieval.lexical",
        "rag_sin.retrieval.dense", "rag_sin.retrieval.fusion", "rag_sin.retrieval.rerank",
        "rag_sin.validation", "chat deepseek-v4.1-flash", "chat claude-haiku-5-5",
    } <= nombres
    assert datos["semconv_genai"]["version"] == "0.1.0"
    assert datos["semconv_genai"]["schema_url"] == observabilidad.SCHEMA_URL
    assert datos["recurso"]["service.name"] == "rag-sin"
    version = datos["recurso"]["service.version"]
    assert version and len(version) == 40 and all(c in "0123456789abcdef" for c in version)
    datos_version = traza_ejemplo_sin.generar_salida(
        ruta_json=tmp_path / "traza-version.json",
        ruta_png=tmp_path / "traza-version.png",
        service_version="commit-fijo",
    )
    assert datos_version["recurso"]["service.version"] == "commit-fijo"
    for span in datos["spans"]:
        assert {"id", "padre", "traza", "nombre", "clase", "duracion_ms", "estado", "atributos"} <= set(span)
        assert span["duracion_ms"] >= 0
    for prohibido in (traza_ejemplo_sin.PREGUNTA, traza_ejemplo_sin.TEXTO_RESPUESTA, traza_ejemplo_sin.TEXTO_PASAJE):
        assert prohibido not in texto
    assert not observabilidad.observabilidad_activa()
