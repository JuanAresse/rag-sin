"""Servidor MCP de rag-sin: adaptador delgado sobre el servicio de consulta."""
from __future__ import annotations

import argparse
import logging
import os
import sys
from importlib.metadata import PackageNotFoundError, version
from typing import Annotated

import httpx
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from .dense import DenseUnavailable
from .index import IndexEmpty, IndexUnavailable
from .providers import ProviderError, timeout_proveedor
from .servicio import (
    EXTRACTO_MAX,
    TOP_K_DEFAULT,
    TOP_K_MAX,
    FiltrosBusqueda,
    Pasaje,
    PasajeNoEncontrado,
    Resultado,
    ResultadoBusqueda,
    ServicioConsulta,
    answer_desde_entorno,
    crear_indice,
    qdrant_client,
)

logger = logging.getLogger("rag_sin.mcp")

DESCRIPCION_BUSCAR = (
    "Buscá pasajes de normativa pública de Santa Fe (leyes, decretos, resoluciones, disposiciones y dictámenes) "
    "por texto libre y filtros opcionales. Usala primero para explorar, verificar qué dice una norma o cuando "
    "necesites evidencia sin redactar una respuesta. Devuelve hasta top_k pasajes compactos (5 por defecto, "
    "máximo 10) con id estable, norma, documento, artículo, página física del PDF, extracto acotado a "
    f"{EXTRACTO_MAX} caracteres, URL oficial y score si está disponible. Usá obtener_pasaje con el id para leer "
    "el texto completo. Filtros opcionales: norma (referencia como 'Ley 14.500' o texto del título), tipo "
    "(ley|decreto|resolucion|disposicion|dictamen), anio (año registrado en los metadatos de la norma) y articulo "
    "(por ejemplo '5' o '5 bis'). No requiere clave de proveedor."
)

DESCRIPCION_OBTENER = (
    "Recuperá el registro físico completo de un pasaje por su id estable, devuelto por buscar_normativa o "
    "responder_con_citas. Usala para leer el texto completo antes de responder o para verificar una cita. "
    "Devuelve documento, norma, revisión, artículo, página física, URL, fragmento completo, tipo de pasaje "
    "(articulo, tabla o adjunto), marca de tabla y metadatos adicionales del payload (incluidos metadatos de "
    "tabla si existen). Si el id no existe devuelve un error accionable. No requiere clave de proveedor."
)

DESCRIPCION_RESPONDER = (
    "Generá una respuesta en español con citas validadas sobre la normativa de Santa Fe. Usala cuando el usuario "
    "haga una pregunta normativa o jurídica y necesites una respuesta redactada con evidencia rastreable. Devuelve "
    "estado (completa, parcial, abstencion o fuera_de_alcance), afirmaciones con citas completas (id, norma, "
    "artículo, página, URL y fragmento), evidencia_faltante y pasajes_recuperados; si la evidencia no alcanza se "
    "abstiene o responde parcialmente indicando el faltante, y si la consulta está fuera de alcance la redirige. "
    "Las citas se validan contra los pasajes recuperados y el registro físico del índice. Límite: pregunta de "
    "hasta 2000 caracteres y presupuesto de hasta 5 pasajes. Usa el proveedor configurado por entorno: "
    "SIN_PROVIDER=fake (determinista, sin clave), deepseek con DEEPSEEK_API_KEY, u opencode_go con OPENCODE_API_KEY; "
    "si SIN_PROVIDER está vacío se elige opencode_go, deepseek o fake según la clave presente."
)

INSTRUCCIONES = (
    "Servidor MCP de solo lectura para consultar normativa pública de Santa Fe (SIN) con evidencia rastreable. "
    "Usá buscar_normativa para explorar pasajes con filtros, obtener_pasaje para leer el registro físico completo "
    "de un id y responder_con_citas para obtener una respuesta con citas validadas o una abstención con faltante."
)

_ERRORES_CONOCIDOS = (
    ValueError,
    PasajeNoEncontrado,
    IndexEmpty,
    IndexUnavailable,
    DenseUnavailable,
    ProviderError,
)


def _version() -> str:
    try:
        return version("rag-sin")
    except PackageNotFoundError:
        return "0.1.0"


def _tool_error(exc: BaseException, *, accion: str) -> ToolError:
    if isinstance(exc, ValueError):
        return ToolError(str(exc))
    if isinstance(exc, PasajeNoEncontrado):
        return ToolError(f"{exc} Usá buscar_normativa para obtener un id válido de la revisión publicada.")
    if isinstance(exc, IndexEmpty):
        return ToolError(
            "El índice no tiene una revisión publicada. Configurá SIN_QDRANT_URL o SIN_QDRANT_PATH, verificá "
            "SIN_INDEX_ALIAS y ejecutá la inicialización del índice antes de consultar."
        )
    if isinstance(exc, IndexUnavailable):
        return ToolError(
            f"El índice no está disponible para {accion}: {exc}. Verificá SIN_INDEX_ALIAS y la revisión publicada."
        )
    if isinstance(exc, DenseUnavailable):
        return ToolError(
            f"La búsqueda híbrida no está disponible: {exc}. Configurá SIN_HYBRID_SEARCH=0 para usar búsqueda "
            "léxica o prepará la colección densa de la revisión publicada."
        )
    if isinstance(exc, ProviderError):
        return ToolError(
            f"No se pudo generar la respuesta: {exc}. Configurá SIN_PROVIDER=fake para demo/tests sin clave, "
            "SIN_PROVIDER=deepseek con DEEPSEEK_API_KEY, o SIN_PROVIDER=opencode_go con OPENCODE_API_KEY "
            "(con SIN_PROVIDER vacío se elige según la clave presente). "
            "buscar_normativa y obtener_pasaje funcionan sin clave."
        )
    return ToolError(f"No se pudo completar la operación: {accion}.")


def crear_servidor(servicio: ServicioConsulta) -> MCPServer:
    """Construye el servidor MCP registrando las tres herramientas sobre el servicio."""
    servidor = MCPServer(
        name="rag-sin-mcp",
        instructions=INSTRUCCIONES,
        version=_version(),
        log_level=None,
    )
    solo_lectura = ToolAnnotations(
        read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False,
    )
    solo_lectura_con_proveedor = ToolAnnotations(
        read_only_hint=True, destructive_hint=False, idempotent_hint=False, open_world_hint=True,
    )

    @servidor.tool(name="buscar_normativa", description=DESCRIPCION_BUSCAR, annotations=solo_lectura)
    def buscar_normativa(
        consulta: Annotated[str, Field(
            min_length=1, max_length=2000,
            description="Consulta en español sobre la normativa (texto libre, hasta 2000 caracteres).",
        )],
        filtros: Annotated[FiltrosBusqueda | None, Field(
            description="Filtros opcionales por norma, tipo, anio o articulo.",
        )] = None,
        top_k: Annotated[int, Field(
            ge=1, le=TOP_K_MAX,
            description=f"Cantidad máxima de pasajes (1 a {TOP_K_MAX}; por defecto {TOP_K_DEFAULT}).",
        )] = TOP_K_DEFAULT,
    ) -> ResultadoBusqueda:
        try:
            pasajes = servicio.buscar_normativa(consulta, filtros=filtros, top_k=top_k)
        except _ERRORES_CONOCIDOS as exc:
            raise _tool_error(exc, accion="la búsqueda") from None
        except Exception as exc:
            logger.error("Error inesperado en buscar_normativa: %s", type(exc).__name__)
            raise ToolError(
                "Error interno al buscar normativa. Verificá la configuración del índice "
                "(SIN_QDRANT_URL o SIN_QDRANT_PATH, SIN_INDEX_ALIAS) y reintentá."
            ) from None
        return ResultadoBusqueda(pasajes=pasajes, total=len(pasajes))

    @servidor.tool(name="obtener_pasaje", description=DESCRIPCION_OBTENER, annotations=solo_lectura)
    def obtener_pasaje(
        id: Annotated[str, Field(
            min_length=1,
            description="Id estable del pasaje devuelto por buscar_normativa o responder_con_citas.",
        )],
    ) -> Pasaje:
        try:
            return servicio.obtener_pasaje(id)
        except _ERRORES_CONOCIDOS as exc:
            raise _tool_error(exc, accion="obtener el pasaje") from None
        except Exception as exc:
            logger.error("Error inesperado en obtener_pasaje: %s", type(exc).__name__)
            raise ToolError(
                "Error interno al obtener el pasaje. Verificá la configuración del índice y el id recibido."
            ) from None

    @servidor.tool(name="responder_con_citas", description=DESCRIPCION_RESPONDER,
                   annotations=solo_lectura_con_proveedor)
    def responder_con_citas(
        pregunta: Annotated[str, Field(
            min_length=1, max_length=2000,
            description="Pregunta en español sobre normativa de Santa Fe (hasta 2000 caracteres).",
        )],
    ) -> Resultado:
        try:
            return servicio.responder_con_citas(pregunta)
        except _ERRORES_CONOCIDOS as exc:
            raise _tool_error(exc, accion="responder con citas") from None
        except Exception as exc:
            logger.error("Error inesperado en responder_con_citas: %s", type(exc).__name__)
            raise ToolError(
                "Error interno al responder con citas. Verificá la configuración del índice y del proveedor "
                "(SIN_PROVIDER, DEEPSEEK_API_KEY) y reintentá."
            ) from None

    return servidor


def configurar_logging() -> None:
    """Envía todos los logs a stderr para no contaminar el transporte stdio."""
    root = logging.getLogger()
    if not any(
        isinstance(handler, logging.StreamHandler) and getattr(handler, "stream", None) is sys.stderr
        for handler in root.handlers
    ):
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
        root.addHandler(handler)
    if root.level == logging.NOTSET or root.level > logging.INFO:
        root.setLevel(logging.INFO)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rag-sin-mcp",
        description="Servidor MCP de solo lectura para el RAG del SIN de Santa Fe.",
    )
    parser.add_argument(
        "--transport",
        default=os.environ.get("SIN_MCP_TRANSPORT", "stdio").strip().lower() or "stdio",
        help="Transporte MCP: stdio (por defecto) o streamable-http (HTTP interno opcional).",
    )
    parser.add_argument(
        "--host",
        default=os.environ.get("SIN_MCP_HOST", "127.0.0.1"),
        help="Host para streamable-http (por defecto 127.0.0.1).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("SIN_MCP_PORT", "8000")),
        help="Puerto para streamable-http (por defecto 8000).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.transport not in {"stdio", "streamable-http"}:
        parser.error("--transport debe ser stdio o streamable-http")
    configurar_logging()
    client = None
    session = None
    try:
        session = httpx.Client(timeout=timeout_proveedor())
        client = qdrant_client()
        index_adapter, hibrida = crear_indice(client)
        logger.info("Arranque rag-sin-mcp: transporte=%s alias=%s hibrida=%s",
                    args.transport, index_adapter.alias, hibrida)
        servicio = ServicioConsulta(index_adapter, answer=answer_desde_entorno(session))
        servidor = crear_servidor(servicio)
        if args.transport == "stdio":
            servidor.run(transport="stdio")
        else:
            logger.info("Escuchando streamable-http en %s:%s/mcp", args.host, args.port)
            servidor.run(transport="streamable-http", host=args.host, port=args.port)
        return 0
    except KeyboardInterrupt:
        return 0
    except Exception as exc:
        logger.error("No se pudo iniciar rag-sin-mcp: %s", exc)
        print(f"rag-sin-mcp: no se pudo iniciar: {exc}", file=sys.stderr)
        return 1
    finally:
        if client is not None:
            client.close()
        if session is not None:
            session.close()


if __name__ == "__main__":
    raise SystemExit(main())
