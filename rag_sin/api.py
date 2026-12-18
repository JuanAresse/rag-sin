from __future__ import annotations

from contextlib import asynccontextmanager
from importlib.util import find_spec
from pathlib import Path
import os
import re
from typing import Literal, TypedDict

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
import httpx
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field, ValidationError, field_validator
from qdrant_client import QdrantClient

from .answer_support import clarify_tax_scope, relevant_evidence, unspecified_tax_scope
from .dense import DenseIndex, DenseUnavailable
from .index import ALIAS, Index, IndexEmpty, IndexUnavailable, main_reference, norm_references, published_collection
from .providers import ProviderError, Providers
from .routing import LEGAL, PAGE_COUNT, SCANNED, UNSCANNED, clearly_outside, inventory_request, normalized_question
from .telemetry import event, measure

OUT_OF_SCOPE = "No puedo responder eso. Haceme una pregunta sobre la documentación."

PASSAGE_LABEL = r"P[1-9]\d*"
PASSAGE_LIST = rf"{PASSAGE_LABEL}(?:\s*[,;]\s*{PASSAGE_LABEL})*"
PARENTHETICAL_LABELS = re.compile(
    rf"[ \t]*(?:\(\s*{PASSAGE_LIST}\s*\)|\[\s*{PASSAGE_LIST}\s*\])", re.I
)
LABEL_NEIGHBOR = r"[\w/‐‑‒–—―-]"
STANDALONE_LABEL = re.compile(
    rf"(?<!{LABEL_NEIGHBOR})(?<!\w\.){PASSAGE_LABEL}(?!{LABEL_NEIGHBOR}|\.\w)"
)


class Consulta(BaseModel):
    pregunta: str = Field(min_length=1, max_length=2000)

    @field_validator("pregunta")
    @classmethod
    def nonblank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("La consulta está vacía")
        return value


class AfirmacionModelo(BaseModel):
    texto: str = Field(min_length=1)
    evidencias: list[str] = Field(min_length=1)


class RespuestaModelo(BaseModel):
    estado: Literal["completa", "parcial", "abstencion", "fuera_de_alcance"]
    afirmaciones: list[AfirmacionModelo]
    evidencia_faltante: str | None = None


class Cita(BaseModel):
    id: str
    documento: str
    norma: str
    revision: str
    articulo: str | None
    pagina_pdf: int
    url: str
    fragmento: str


class Afirmacion(BaseModel):
    texto: str
    citas: list[Cita]


class DocumentoDisponible(BaseModel):
    documento: str
    titulo: str
    revision: str
    url: str
    paginas_pdf_total: int | None
    paginas_procesadas: list[int]
    paginas_escaneadas: list[int]
    paginas_sin_clasificar: list[int]


class Resultado(BaseModel):
    tipo: Literal["normativa", "inventario", "fuera_de_alcance"] = "normativa"
    mensaje: str | None = None
    documentos: list[DocumentoDisponible] = Field(default_factory=list)
    estado: Literal["completa", "parcial", "abstencion"]
    afirmaciones: list[Afirmacion]
    evidencia_faltante: str | None
    pasajes_recuperados: list[Cita]


class Estado(TypedDict, total=False):
    pregunta: str
    evidence: list[dict]
    index_missing: bool
    result: dict


def _abstain(reason: str) -> RespuestaModelo:
    return RespuestaModelo(estado="abstencion", afirmaciones=[], evidencia_faltante=reason)



def _public_missing_evidence(reason: str, cited: dict[str, Cita]) -> str:
    def public_reference(match: re.Match[str]) -> str:
        citation = cited.get(match.group())
        return f"{citation.norma}, p. {citation.pagina_pdf}" if citation else "una referencia sin verificar"

    text = PARENTHETICAL_LABELS.sub("", reason)
    return STANDALONE_LABEL.sub(public_reference, text).strip() or "Falta evidencia verificable."


def _validated(data: dict, supported: dict[str, Cita]) -> RespuestaModelo:
    try:
        response = RespuestaModelo.model_validate(data)
        if any(
            not claim.texto.strip() or not set(claim.evidencias) <= supported.keys()
            for claim in response.afirmaciones
        ):
            raise ValueError
        if response.estado == "parcial" and not response.afirmaciones and (response.evidencia_faltante or "").strip():
            return _abstain(response.evidencia_faltante.strip())
        if response.estado == "fuera_de_alcance" and not response.afirmaciones:
            return response
        if response.estado == "fuera_de_alcance" or (response.estado == "abstencion") != (not response.afirmaciones):
            raise ValueError
        if response.estado != "completa" and not (response.evidencia_faltante or "").strip():
            raise ValueError
        return response
    except (ValidationError, TypeError, ValueError):
        return _abstain("Falta evidencia verificable que respalde una respuesta a esta consulta.")


def build_graph(index: Index, answer):
    def redirect(_state: Estado) -> Estado:
        return {"result": Resultado(
            tipo="fuera_de_alcance", mensaje=OUT_OF_SCOPE, estado="abstencion", afirmaciones=[],
            evidencia_faltante=None, pasajes_recuperados=[],
        ).model_dump()}

    def inventory(state: Estado) -> Estado:
        index_documents = [DocumentoDisponible.model_validate(item) for item in index.documents()]
        question = normalized_question(state["pregunta"])
        references = norm_references(state["pregunta"])
        documents = [
            item for item in index_documents
            if not references or main_reference(item.titulo) in references
        ]
        without_scans = bool(UNSCANNED.search(question))
        only_scanned = bool(SCANNED.search(question))
        page_count = bool(PAGE_COUNT.match(question))
        qualifier = ""
        if without_scans and not page_count:
            documents = [
                item for item in documents
                if not item.paginas_escaneadas and not item.paginas_sin_clasificar
            ]
            qualifier = " sin escaneos detectados en sus páginas procesadas"
        elif only_scanned and not page_count:
            documents = [item for item in documents if item.paginas_escaneadas]
            qualifier = " con páginas escaneadas"
        if documents and page_count:
            total = sum(len(item.paginas_procesadas) for item in documents)
            scans = sum(len(item.paginas_escaneadas) for item in documents)
            unknown = sum(len(item.paginas_sin_clasificar) for item in documents)
            pages, label = total, "procesadas"
            if without_scans:
                pages, label = total - scans - unknown, "clasificadas como digitales"
            elif only_scanned:
                pages, label = scans, "con escaneo detectado"
            noun = "página" if pages == 1 else "páginas"
            message = f"Encontré {pages} {noun} {label}."
            if only_scanned and unknown:
                message += f" Páginas procesadas sin clasificar: {unknown}."
        elif documents:
            noun = "documento" if len(documents) == 1 else "documentos"
            message = f"Encontré {len(documents)} {noun}{qualifier} en el índice actual."
        elif not index_documents:
            message = "El índice actual aún no tiene documentos disponibles."
        elif references:
            message = "No encontré documentos que coincidan con esa consulta en el índice actual."
        else:
            message = f"No pude confirmar documentos{qualifier} en el índice actual."
        if documents:
            message += "\n\n" + "\n".join(f"- {item.titulo}" for item in documents)
        return {"result": Resultado(
            tipo="inventario", mensaje=message, documentos=documents, estado="completa", afirmaciones=[],
            evidencia_faltante=None, pasajes_recuperados=[],
        ).model_dump()}

    def route(state: Estado) -> str:
        question = normalized_question(state["pregunta"])
        if inventory_request(question):
            return "inventario"
        if clearly_outside(question):
            return "redirigir"
        return "recuperar"

    def retrieve(state: Estado) -> Estado:
        try:
            with measure("recuperar"):
                return {"evidence": (index.search_multistage(state["pregunta"])
                                     if isinstance(index, Index) else index.search(state["pregunta"]))}
        except IndexEmpty:
            if LEGAL.search(normalized_question(state["pregunta"])):
                raise
            return {"evidence": [], "index_missing": True}

    def compose(state: Estado) -> Estado:
        cited = {}
        for position, evidence in enumerate(state["evidence"], 1):
            id_ = f"P{position}"
            cited[id_] = Cita(
                id=evidence["id"], documento=evidence["document_id"], norma=evidence["title"],
                revision=evidence["revision"], articulo=evidence["article"], pagina_pdf=evidence["page"],
                url=evidence["url"], fragmento=evidence["text"],
            )
        question = normalized_question(state["pregunta"])
        if cited or (question and not LEGAL.search(question)):
            model_input = [
                citation.model_dump(exclude={"revision", "url"}) | {"id": key}
                for key, citation in cited.items()
            ]
            with measure("generar"):
                response = _validated(answer(state["pregunta"], model_input), cited)
        else:
            response = _abstain("Falta una fuente del lote con evidencia pertinente a la consulta.")
        if response.estado == "fuera_de_alcance":
            return redirect(state)
        if state.get("index_missing"):
            raise IndexEmpty("Todavía no hay un índice judicial publicado")
        if response.estado == "parcial" and unspecified_tax_scope(state["pregunta"]):
            # An applicable rate cannot be individualized from examples of other
            # activities. The question asks for the rate, not those examples.
            response = _abstain("Falta individualizar el supuesto tributario consultado.")
        missing = response.evidencia_faltante
        if response.estado in {"parcial", "abstencion"} and missing:
            missing = _public_missing_evidence(clarify_tax_scope(state["pregunta"], missing), cited)
        result = Resultado(
            estado=response.estado, evidencia_faltante=missing,
            pasajes_recuperados=list(cited.values()),
            afirmaciones=[
                Afirmacion(texto=claim.texto, citas=relevant_evidence(
                    claim.texto, [cited[key] for key in dict.fromkeys(claim.evidencias)],
                ))
                for claim in response.afirmaciones
            ],
        )
        return {"result": result.model_dump()}

    graph = StateGraph(Estado)
    graph.add_node("recuperar", retrieve)
    graph.add_node("responder", compose)
    graph.add_node("redirigir", redirect)
    graph.add_node("inventario", inventory)
    graph.add_conditional_edges(START, route, {
        "recuperar": "recuperar", "redirigir": "redirigir", "inventario": "inventario",
    })
    graph.add_edge("redirigir", END)
    graph.add_edge("inventario", END)
    graph.add_edge("recuperar", "responder")
    graph.add_edge("responder", END)
    return graph.compile()


def create_app(index: Index | None = None, answer=None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application: FastAPI):
        if index is not None and answer is not None:
            application.state.graph = build_graph(index, answer)
            yield
            return
        with httpx.Client(timeout=120) as session:
            providers = Providers(session)
            client = qdrant_client()
            try:
                alias = os.environ.get("SIN_INDEX_ALIAS", ALIAS)
                mode = os.environ.get("SIN_HYBRID_SEARCH")
                automatic = mode is None and find_spec("fastembed") is not None
                prepared = automatic and DenseIndex.is_prepared(client, published_collection(client, alias))
                dense = DenseIndex.local(client, allow_sparse_fallback=automatic) if prepared or mode == "1" else None
                index_adapter = Index(client, alias=alias, dense=dense)
                event("arranque", revision=published_collection(client, alias), hibrida=dense is not None)
                application.state.graph = build_graph(index_adapter, providers.answer)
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
    def query(body: Consulta, request: Request) -> dict:
        try:
            with measure("consulta"):
                result = request.app.state.graph.invoke({"pregunta": body.pregunta})["result"]
            event("resultado", estado=result["estado"], pasajes=len(result["pasajes_recuperados"]))
            return result
        except (IndexUnavailable, DenseUnavailable) as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ProviderError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    return api


def qdrant_client() -> QdrantClient:
    if url := os.environ.get("SIN_QDRANT_URL"):
        return QdrantClient(url=url, api_key=os.environ.get("SIN_QDRANT_API_KEY"))
    return QdrantClient(path=os.environ.get("SIN_QDRANT_PATH", ".data/sin-qdrant"))


app = create_app()
