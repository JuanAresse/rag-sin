from __future__ import annotations

import os
import time
from collections.abc import Callable
from contextlib import asynccontextmanager
from importlib.util import find_spec
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .demo import MENSAJE_LIMITE_DEMO, DemoConfig, LimiteConsultasDemo
from .dense import DenseIndex, DenseUnavailable  # noqa: F401 (DenseIndex: compatibilidad de monkeypatch)
from .index import ALIAS, Index, IndexUnavailable, published_collection
from .observabilidad import configurar_si_habilitado
from .providers import (  # noqa: F401 (compatibilidad)
    DEFAULT_OUTPUT_TOKENS,
    ProviderError,
    Providers,
    create_provider,
    timeout_proveedor,
)
from .servicio import OUT_OF_SCOPE as OUT_OF_SCOPE
from .servicio import Afirmacion as Afirmacion
from .servicio import AfirmacionModelo as AfirmacionModelo
from .servicio import Cita as Cita
from .servicio import Consulta as Consulta
from .servicio import DocumentoDisponible as DocumentoDisponible
from .servicio import RespuestaModelo as RespuestaModelo
from .servicio import Resultado as Resultado
from .servicio import (
    ServicioConsulta,
    crear_indice,
)
from .servicio import build_query_pipeline as build_query_pipeline
from .servicio import qdrant_client as qdrant_client
from .telemetry import event, measure


def create_app(
    index: Index | None = None,
    answer=None,
    *,
    demo_clock: Callable[[], float] | None = None,
    demo_config: DemoConfig | None = None,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application: FastAPI):
        configurar_si_habilitado()
        config_demo = demo_config or DemoConfig.from_env()
        timeout = timeout_proveedor()
        application.state.demo_config = config_demo
        application.state.provider_timeout = timeout
        application.state.demo_limit = (
            LimiteConsultasDemo(
                config_demo.max_consultas,
                config_demo.periodo_segundos,
                clock=demo_clock or time.monotonic,
            )
            if config_demo.activo
            else None
        )
        limite_salida = config_demo.max_tokens_salida if config_demo.activo else DEFAULT_OUTPUT_TOKENS
        if index is not None and answer is not None:
            service = ServicioConsulta(index, answer=answer, max_tokens_salida=limite_salida)
            application.state.service = service
            application.state.query = service.pipeline
            yield
            return
        with httpx.Client(timeout=timeout) as session:
            provider = create_provider(session)
            application.state.provider = provider
            client = qdrant_client()
            try:
                alias = os.environ.get("SIN_INDEX_ALIAS", ALIAS)
                index_adapter, hibrida = crear_indice(
                    client, fastembed_instalado=find_spec("fastembed") is not None,
                )
                event("arranque", revision=published_collection(client, alias), hibrida=hibrida)
                service = ServicioConsulta(
                    index_adapter, answer=provider.answer, max_tokens_salida=limite_salida,
                )
                application.state.service = service
                application.state.query = service.pipeline
                yield
            finally:
                client.close()

    api = FastAPI(title="RAG del SIN de Santa Fe", lifespan=lifespan)
    web = Path(__file__).with_name("web")
    api.mount("/web", StaticFiles(directory=web), name="web")

    @api.get("/", include_in_schema=False)
    def homepage() -> FileResponse:
        return FileResponse(web / "index.html")

    @api.get("/salud")
    def health() -> dict:
        return {"estado": "disponible"}

    @api.post("/consultas", response_model=Resultado)
    def query(body: Consulta, request: Request) -> Resultado:
        limite = getattr(request.app.state, "demo_limit", None)
        if limite is not None:
            decision = limite.consumir()
            if not decision.permitido:
                event("demo_limite", reintento_segundos=decision.espera_segundos)
                raise HTTPException(
                    status_code=429,
                    detail=MENSAJE_LIMITE_DEMO,
                    headers={"Retry-After": str(decision.espera_segundos)},
                )
        try:
            with measure("consulta"):
                result = request.app.state.service.responder_con_citas(body.pregunta)
            event("resultado", estado=result.estado, pasajes=len(result.pasajes_recuperados))
            return result
        except (IndexUnavailable, DenseUnavailable) as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ProviderError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    return api


app = create_app()
