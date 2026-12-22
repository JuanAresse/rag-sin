"""Observabilidad con OpenTelemetry GenAI para rag-sin.

Instrumentación opt-in y de bajo acoplamiento: sin endpoint OTLP ni flag
``SIN_OTEL_ENABLED`` la instrumentación es no-op y no importa el SDK. Cuando
está activa emite spans con atributos de OpenTelemetry GenAI semantic
conventions v0.1.0 (release 21/11/2026, commit d0e74ba, dependiente de
semantic-conventions v1.45.0; schema URL
https://opentelemetry.io/schemas/semconv-genai-dev/0.1.0-dev) y extensiones
locales bajo ``rag_sin.*``.

Por defecto ningún atributo contiene pregunta, pasaje, respuesta ni claves:
solo IDs, conteos, filtros estructurados saneados, duraciones, tokens, modelos
y estados. La captura de contenido es opt-in explícita con
``SIN_OTEL_CAPTURE_CONTENT=1``.
"""
from __future__ import annotations

import json
import logging
import os
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as version_instalada
from typing import Any
from urllib.parse import unquote

logger = logging.getLogger("rag_sin.observabilidad")

SEMCONV_GENAI_VERSION = "0.1.0"
SEMCONV_GENAI_RELEASE_DATE = "2026-11-21"
SEMCONV_GENAI_COMMIT = "d0e74ba"
SEMCONV_VERSION = "1.45.0"
SCHEMA_URL = "https://opentelemetry.io/schemas/semconv-genai-dev/0.1.0-dev"
INSTRUMENTATION_NAME = "rag_sin"
SERVICE_NAME_DEFAULT = "rag-sin"
SERVICE_VERSION_DEFAULT = "0.1.0"
DEFAULT_PROTOCOL = "http/protobuf"

_PROTOCOLOS_VALIDOS = frozenset({"http/protobuf", "grpc"})
_VALORES_VERDAD = frozenset({"1", "true", "yes", "si", "on"})
_VALORES_FALSEDAD = frozenset({"0", "false", "no", "off"})
_PREFIJOS_FAMILIA = (
    ("deepseek", "deepseek"),
    ("claude", "anthropic"),
    ("gpt", "openai"),
    ("glm", "zhipu"),
    ("fake", "fake"),
)
_CLAVES_FILTRO_SEGURAS = frozenset({
    "norma_referencia", "norma_anio", "norma_version_hasta", "article",
    "kind", "document_id", "conclusion", "clausulas", "has_id",
})


@dataclass(frozen=True)
class OtelConfig:
    """Configuración resuelta de observabilidad a partir del entorno."""

    enabled: bool
    service_name: str
    service_version: str
    endpoint: str | None
    traces_endpoint: str | None
    protocol: str
    headers: dict[str, str]
    capture_content: bool

    def resource_attributes(self) -> dict[str, str]:
        return {
            "service.name": self.service_name,
            "service.version": self.service_version,
        }


@dataclass
class _Estado:
    activo: bool = False
    inicializado: bool = False
    config: OtelConfig | None = None
    tracer: Any = None
    provider: Any = None
    span_kind: Any = None
    status_cls: Any = None
    status_code: Any = None


_estado = _Estado()


def version_paquete() -> str:
    """Versión instalada de rag-sin o la versión por defecto del paquete."""
    try:
        return version_instalada("rag-sin")
    except PackageNotFoundError:
        return SERVICE_VERSION_DEFAULT


def _leer_booleano(valor: str, nombre: str) -> bool | None:
    texto = valor.strip().lower()
    if not texto:
        return None
    if texto in _VALORES_VERDAD:
        return True
    if texto in _VALORES_FALSEDAD:
        return False
    raise ValueError(f"{nombre} debe ser 1 o 0")


def _parsear_headers(valor: str) -> dict[str, str]:
    headers: dict[str, str] = {}
    for item in valor.split(","):
        item = item.strip()
        if not item or "=" not in item:
            continue
        clave, contenido = item.split("=", 1)
        clave = unquote(clave.strip())
        contenido = unquote(contenido.strip())
        if clave:
            headers[clave] = contenido
    return headers


def config_desde_entorno(env: Mapping[str, str] | None = None) -> OtelConfig:
    """Resuelve configuración estándar OTLP y flags propios de rag-sin."""
    source = os.environ if env is None else env
    traces_endpoint = source.get("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", "").strip() or None
    base_endpoint = source.get("OTEL_EXPORTER_OTLP_ENDPOINT", "").strip() or None
    endpoint = traces_endpoint or base_endpoint

    flag = _leer_booleano(source.get("SIN_OTEL_ENABLED", ""), "SIN_OTEL_ENABLED")
    enabled = flag if flag is not None else endpoint is not None

    protocolo = (
        source.get("OTEL_EXPORTER_OTLP_TRACES_PROTOCOL", "").strip().lower()
        or source.get("OTEL_EXPORTER_OTLP_PROTOCOL", "").strip().lower()
        or DEFAULT_PROTOCOL
    )
    if protocolo == "grpc/protobuf":
        protocolo = "grpc"
    if protocolo not in _PROTOCOLOS_VALIDOS:
        raise ValueError("OTEL_EXPORTER_OTLP_PROTOCOL debe ser http/protobuf o grpc")

    headers = _parsear_headers(
        source.get("OTEL_EXPORTER_OTLP_TRACES_HEADERS", "")
        or source.get("OTEL_EXPORTER_OTLP_HEADERS", "")
    )
    captura = _leer_booleano(
        source.get("SIN_OTEL_CAPTURE_CONTENT", ""), "SIN_OTEL_CAPTURE_CONTENT",
    )
    service_name = source.get("OTEL_SERVICE_NAME", "").strip() or SERVICE_NAME_DEFAULT
    service_version = (
        source.get("SIN_SERVICE_VERSION", "").strip()
        or source.get("SIN_EVAL_COMMIT", "").strip()
        or version_paquete()
    )
    return OtelConfig(
        enabled=enabled,
        service_name=service_name,
        service_version=service_version,
        endpoint=endpoint,
        traces_endpoint=traces_endpoint,
        protocol=protocolo,
        headers=headers,
        capture_content=bool(captura),
    )


def crear_exportador_otlp(config: OtelConfig) -> Any:
    """Crea un exportador OTLP de spans según protocolo (HTTP/protobuf o gRPC)."""
    if config.protocol == "grpc":
        from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import (
            OTLPSpanExporter as OTLPSpanExporterGrpc,
        )

        kwargs: dict[str, Any] = {}
        endpoint = config.traces_endpoint or config.endpoint
        if endpoint:
            kwargs["endpoint"] = endpoint
        if config.headers:
            kwargs["headers"] = tuple(config.headers.items())
        return OTLPSpanExporterGrpc(**kwargs)

    from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
        OTLPSpanExporter as OTLPSpanExporterHttp,
    )

    http_kwargs: dict[str, Any] = {}
    if config.traces_endpoint:
        http_kwargs["endpoint"] = config.traces_endpoint
    elif config.endpoint:
        http_kwargs["endpoint"] = config.endpoint.rstrip("/") + "/v1/traces"
    if config.headers:
        http_kwargs["headers"] = dict(config.headers)
    return OTLPSpanExporterHttp(**http_kwargs)


def _apagar_proveedor() -> None:
    provider = _estado.provider
    _estado.provider = None
    _estado.tracer = None
    if provider is not None:
        try:
            provider.shutdown()
        except Exception as exc:  # pragma: no cover - cierre defensivo del SDK
            logger.warning("No se pudo cerrar el proveedor OTel: %s", type(exc).__name__)


def configurar_otel(
    env: Mapping[str, str] | None = None,
    *,
    exporter: Any | None = None,
    exportar_otlp: bool | None = None,
    forzar: bool = False,
) -> bool:
    """Configura la instrumentación; devuelve True si queda activa.

    Sin endpoint OTLP, sin ``SIN_OTEL_ENABLED=1`` y sin exportador explícito
    deja el estado en no-op. Con ``exporter`` se usa un procesador síncrono
    (pensado para tests con exportador en memoria); el exportador OTLP real
    usa un procesador por lotes para no bloquear las consultas si el colector
    no está disponible.
    """
    global _estado
    config = config_desde_entorno(env)
    if exporter is None and not config.enabled and not forzar:
        _apagar_proveedor()
        _estado = _Estado(inicializado=True, config=config)
        return False
    try:
        if exporter is None and not (config.endpoint or config.traces_endpoint):
            if config.enabled or forzar:
                logger.warning(
                    "SIN_OTEL_ENABLED está activo pero no hay endpoint OTLP configurado; "
                    "observabilidad no-op"
                )
            _apagar_proveedor()
            _estado = _Estado(inicializado=True, config=config)
            return False
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor
        from opentelemetry.trace import SpanKind, Status, StatusCode
    except ImportError:
        logger.warning("OpenTelemetry SDK no disponible; instalar el extra [otel] para exportar trazas")
        _apagar_proveedor()
        _estado = _Estado(inicializado=True, config=config)
        return False

    provider = TracerProvider(resource=Resource.create(config.resource_attributes()))
    hay_exportador = False
    if exporter is not None:
        provider.add_span_processor(SimpleSpanProcessor(exporter))
        hay_exportador = True
    quiere_otlp = config.enabled if exportar_otlp is None else exportar_otlp
    if quiere_otlp and (config.enabled or forzar):
        try:
            exportador_otlp = crear_exportador_otlp(config)
        except Exception as exc:
            logger.warning(
                "No se pudo crear el exportador OTLP (%s); se continúa sin exportación",
                type(exc).__name__,
            )
            exportador_otlp = None
        if exportador_otlp is not None:
            provider.add_span_processor(BatchSpanProcessor(exportador_otlp))
            hay_exportador = True
    if exporter is None and not hay_exportador and not forzar:
        provider.shutdown()
        _apagar_proveedor()
        _estado = _Estado(inicializado=True, config=config)
        return False

    tracer = provider.get_tracer(INSTRUMENTATION_NAME, version_paquete(), SCHEMA_URL)
    _apagar_proveedor()
    _estado = _Estado(
        activo=True,
        inicializado=True,
        config=config,
        tracer=tracer,
        provider=provider,
        span_kind=SpanKind,
        status_cls=Status,
        status_code=StatusCode,
    )
    return True


def configurar_si_habilitado(env: Mapping[str, str] | None = None) -> bool:
    """Configura desde el entorno solo si hay endpoint o flag activo.

    Si el entorno no habilita la observabilidad no altera una configuración ya
    activa (por ejemplo, un exportador en memoria inyectado por tests).
    """
    try:
        config = config_desde_entorno(env)
    except ValueError as exc:
        logger.warning("Configuración OTel inválida (%s); se conserva el estado actual", type(exc).__name__)
        return _estado.activo
    if not config.enabled:
        return _estado.activo
    return configurar_otel(env)


def _asegurar_inicializado() -> None:
    global _estado
    if _estado.inicializado:
        return
    try:
        configurar_otel()
    except Exception as exc:
        logger.warning("Configuración OTel inválida (%s); observabilidad deshabilitada", type(exc).__name__)
        _estado = _Estado(inicializado=True)


def apagar_otel() -> None:
    """Cierra el proveedor y vuelve al estado no-op."""
    global _estado
    _apagar_proveedor()
    _estado = _Estado()


def forzar_flush(timeout_millis: int = 5000) -> None:
    """Fuerza el envío de spans pendientes sin propagar errores del colector."""
    provider = _estado.provider
    if provider is None:
        return
    try:
        provider.force_flush(timeout_millis)
    except Exception as exc:  # pragma: no cover - defensivo ante el SDK
        logger.warning("No se pudieron vaciar los spans pendientes: %s", type(exc).__name__)


def observabilidad_activa() -> bool:
    _asegurar_inicializado()
    return _estado.activo


def captura_contenido_activa() -> bool:
    _asegurar_inicializado()
    config = _estado.config
    return bool(_estado.activo and config is not None and config.capture_content)


def _limpiar_atributos(atributos: Mapping[str, Any] | None) -> dict[str, Any]:
    limpios: dict[str, Any] = {}
    for clave, valor in (atributos or {}).items():
        if valor is None:
            continue
        if isinstance(valor, (bool, int, float, str)):
            limpios[clave] = valor
        elif isinstance(valor, (list, tuple)):
            elementos = [item for item in valor if isinstance(item, (bool, int, float, str))]
            if len(elementos) == len(valor):
                limpios[clave] = list(elementos)
        else:
            limpios[clave] = json.dumps(valor, ensure_ascii=False, sort_keys=True, default=str)
    return limpios


def anotar_span(span: Any, atributos: Mapping[str, Any] | None = None, **extra: Any) -> None:
    """Agrega atributos a un span activo; si el span es None no hace nada."""
    if span is None:
        return
    datos: dict[str, Any] = {}
    if atributos:
        datos.update(atributos)
    datos.update(extra)
    for clave, valor in _limpiar_atributos(datos).items():
        span.set_attribute(clave, valor)


def marcar_error(span: Any, tipo: str) -> None:
    """Marca error.type y estado ERROR sin registrar el mensaje de la excepción."""
    if span is None:
        return
    span.set_attribute("error.type", tipo)
    if _estado.status_cls is not None and _estado.status_code is not None:
        span.set_status(_estado.status_cls(_estado.status_code.ERROR))


@contextmanager
def trazar(
    nombre: str,
    atributos: Mapping[str, Any] | None = None,
    *,
    tipo: str = "INTERNAL",
) -> Iterator[Any]:
    """Abre un span como hijo del actual; en modo no-op produce None."""
    _asegurar_inicializado()
    if not _estado.activo or _estado.tracer is None:
        yield None
        return
    span_kind = _estado.span_kind.CLIENT if tipo == "CLIENT" else _estado.span_kind.INTERNAL
    with _estado.tracer.start_as_current_span(
        nombre,
        kind=span_kind,
        attributes=_limpiar_atributos(atributos),
        record_exception=False,
        set_status_on_exception=False,
    ) as span:
        try:
            yield span
        except Exception as exc:
            marcar_error(span, type(exc).__name__)
            raise


def familia_de_modelo(modelo: str) -> str:
    """Familia de un nombre de modelo a partir de su prefijo conocido."""
    nombre = str(modelo).strip().lower()
    if "/" in nombre:
        nombre = nombre.rsplit("/", 1)[-1]
    for prefijo, familia in _PREFIJOS_FAMILIA:
        if nombre.startswith(prefijo):
            return familia
    return "desconocida"


def nombre_proveedor_genai(proveedor: str, modelo: str) -> str:
    """Valor de gen_ai.provider.name para el proveedor y modelo servido.

    El proveedor falso se documenta con el valor custom ``fake``. Para el
    resto, ``gen_ai.provider.name`` refleja la familia del modelo servido
    (``deepseek``, ``anthropic``, ``openai`` o ``zhipu``) aunque el gateway
    sea OpenCode Go; el adaptador real queda en ``rag_sin.provider.adapter``.
    """
    if proveedor == "fake":
        return "fake"
    familia = familia_de_modelo(modelo)
    return familia if familia != "desconocida" else proveedor


def _hash_corto(valor: Any) -> str:
    serializado = json.dumps(valor, ensure_ascii=False, sort_keys=True, default=str)
    return sha256(serializado.encode("utf-8")).hexdigest()[:16]


def _sanear_filtro(valor: Any, clave_padre: str | None = None) -> Any:
    if isinstance(valor, Mapping):
        clave_condicion = valor.get("key")
        resultado: dict[str, Any] = {}
        for clave, contenido in valor.items():
            if (
                clave == "match"
                and isinstance(contenido, Mapping)
                and clave_condicion not in _CLAVES_FILTRO_SEGURAS
            ):
                resultado[clave] = {"sha256": _hash_corto(dict(contenido))}
            elif clave in {"text", "query", "consulta"} and isinstance(contenido, str):
                resultado[clave] = {"sha256": _hash_corto(contenido)}
            else:
                resultado[clave] = _sanear_filtro(contenido, clave)
        return resultado
    if isinstance(valor, (list, tuple)):
        return [_sanear_filtro(item, clave_padre) for item in valor]
    if isinstance(valor, str) and len(valor) > 80:
        return {"sha256": _hash_corto(valor)}
    return valor


def resumen_filtro(filtro: Any) -> str | None:
    """Resumen JSON de filtros estructurados sin texto libre de consulta."""
    if filtro is None:
        return None
    if hasattr(filtro, "model_dump"):
        datos = filtro.model_dump(mode="json", exclude_none=True)
    elif isinstance(filtro, Mapping):
        datos = dict(filtro)
    else:
        return None
    if not datos:
        return None
    saneado = _sanear_filtro(datos)
    return json.dumps(saneado, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
