"""Servicio de consulta compartido por la API FastAPI y el servidor MCP.

Expone tres operaciones de solo lectura sobre el índice publicado y mantiene el
mismo pipeline explícito y el mismo contrato de citas validadas que usa la API.
No depende de FastAPI ni de MCP.
"""
from __future__ import annotations

import inspect
import json
import os
import re
from collections.abc import Callable, Mapping
from importlib.util import find_spec
from typing import Any, Literal, TypedDict, cast

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from qdrant_client import QdrantClient, models

from .answer_support import clarify_tax_scope, relevant_evidence, unspecified_tax_scope
from .dense import DenseIndex
from .domain_rules import NORM_NUMBER, NORM_YEAR
from .index import (
    ALIAS,
    Index,
    IndexEmpty,
    IndexUnavailable,
    main_reference,
    norm_references,
    published_collection,
)
from .observabilidad import (
    anotar_span,
    captura_contenido_activa,
    marcar_error,
    trazar,
)
from .providers import DEFAULT_OUTPUT_TOKENS, create_provider, timeout_proveedor
from .query_analysis import _plain_text, _reference, _reference_year
from .routing import (
    LEGAL,
    PAGE_COUNT,
    SCANNED,
    UNSCANNED,
    clearly_outside,
    inventory_request,
    normalized_question,
)
from .telemetry import measure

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

TOP_K_DEFAULT = 5
TOP_K_MAX = 10
EXTRACTO_MAX = 600
CONSULTA_MAX = 2000

TIPOS_NORMA: tuple[str, ...] = ("ley", "decreto", "resolucion", "disposicion", "dictamen")
TipoNorma = Literal["ley", "decreto", "resolucion", "disposicion", "dictamen"]
Answer = Callable[[str, list[dict[str, Any]]], dict[str, Any]]

CANONICA = re.compile(r"(ley|decreto|resolucion|disposicion|dictamen):(\d+)")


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


class FiltrosBusqueda(BaseModel):
    """Filtros opcionales por metadatos del payload de los pasajes."""

    model_config = ConfigDict(extra="forbid")

    norma: str | None = Field(
        default=None,
        description="Referencia de norma (p. ej. 'Ley 14.500', 'Decreto 233/2024') o texto de su título.",
    )
    tipo: TipoNorma | None = Field(
        default=None,
        description="Tipo de norma: ley, decreto, resolucion, disposicion o dictamen.",
    )
    anio: int | None = Field(
        default=None,
        description="Año de la norma cuando está registrado en los metadatos del índice.",
    )
    articulo: str | None = Field(
        default=None,
        description="Número de artículo, por ejemplo '5', '5 bis' o 'artículo 5'.",
    )

    @field_validator("norma")
    @classmethod
    def _norma_no_vacia(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("norma no puede estar vacío")
        return value

    @field_validator("tipo", mode="before")
    @classmethod
    def _tipo_valido(cls, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, str):
            normalizado = _plain_text(value).strip()
            if normalizado in TIPOS_NORMA:
                return normalizado
        raise ValueError("tipo debe ser ley, decreto, resolucion, disposicion o dictamen")

    @field_validator("anio", mode="before")
    @classmethod
    def _anio_valido(cls, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, str) and value.strip().isdigit():
            value = int(value.strip())
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("anio debe ser un año entero, por ejemplo 2025")
        if not 1900 <= value <= 2100:
            raise ValueError("anio debe estar entre 1900 y 2100")
        return value

    @field_validator("articulo", mode="before")
    @classmethod
    def _articulo_normalizado(cls, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, int) and not isinstance(value, bool):
            value = str(value)
        if not isinstance(value, str):
            raise ValueError("articulo debe ser el número de artículo, por ejemplo '5' o '5 bis'")
        return _normalizar_articulo(value)

    def activos(self) -> bool:
        return any(value is not None for value in (self.norma, self.tipo, self.anio, self.articulo))


class PasajeCompacto(BaseModel):
    id: str = Field(description="Identificador estable del pasaje en la revisión publicada.")
    norma: str = Field(description="Título de la norma del pasaje.")
    documento: str = Field(description="Identificador del documento en el SIN.")
    articulo: str | None = Field(description="Artículo inferido, si el pasaje lo identifica.")
    pagina_pdf: int = Field(description="Página física del PDF original.")
    extracto: str = Field(description=f"Texto acotado a {EXTRACTO_MAX} caracteres, con elipsis si se truncó.")
    url: str = Field(description="URL oficial de la fuente con la página física.")
    score: float | None = Field(default=None, description="Puntaje de recuperación si el índice lo informa.")


class ResultadoBusqueda(BaseModel):
    pasajes: list[PasajeCompacto]
    total: int


class Pasaje(BaseModel):
    id: str = Field(description="Identificador estable del pasaje en la revisión publicada.")
    documento: str = Field(description="Identificador del documento en el SIN.")
    norma: str = Field(description="Título de la norma.")
    revision: str = Field(description="Revisión física del índice a la que pertenece el pasaje.")
    articulo: str | None = Field(description="Artículo inferido, si el pasaje lo identifica.")
    pagina_pdf: int = Field(description="Página física del PDF original.")
    url: str = Field(description="URL oficial de la fuente con la página física.")
    fragmento: str = Field(description="Texto completo del pasaje.")
    tipo: str = Field(description="Tipo de pasaje: articulo, tabla o adjunto.")
    es_tabla: bool = Field(description="Verdadero si el pasaje proviene de una tabla.")
    continuacion: bool = Field(default=False, description="Verdadero si el pasaje continúa un artículo de otra página.")
    pagina_inicio_articulo: int | None = Field(default=None, description="Página donde inicia el artículo.")
    norma_referencia: str | None = Field(default=None, description="Referencia canónica de la norma.")
    norma_anio: int | None = Field(default=None, description="Año registrado de la norma.")
    metadatos: dict[str, Any] = Field(
        default_factory=dict,
        description="Metadatos adicionales del payload (incluye metadatos de tabla si existen).",
    )


class PasajeNoEncontrado(LookupError):
    """No existe un pasaje con el identificador solicitado."""


class Estado(TypedDict, total=False):
    pregunta: str
    evidence: list[dict]
    index_missing: bool
    result: dict


def _normalizar_articulo(valor: str) -> str:
    texto = _plain_text(valor).strip()
    texto = re.sub(r"^art(?:iculo|\.)?\s*", "", texto)
    texto = re.sub(r"[\sº°ª]+$", "", texto)
    texto = re.sub(r"\s+", " ", texto)
    if not texto:
        raise ValueError("articulo no puede estar vacío")
    return texto


def _validar_consulta(consulta: str) -> str:
    if not isinstance(consulta, str) or not consulta.strip():
        raise ValueError("La consulta está vacía")
    texto = consulta.strip()
    if len(texto) > CONSULTA_MAX:
        raise ValueError(f"La consulta supera los {CONSULTA_MAX} caracteres")
    return texto


def _validar_top_k(top_k: int) -> int:
    if isinstance(top_k, bool) or not isinstance(top_k, int) or not 1 <= top_k <= TOP_K_MAX:
        raise ValueError(f"top_k debe ser un entero entre 1 y {TOP_K_MAX}")
    return top_k


def _coercionar_filtros(filtros: FiltrosBusqueda | Mapping[str, Any] | None) -> FiltrosBusqueda:
    if filtros is None:
        return FiltrosBusqueda()
    if isinstance(filtros, FiltrosBusqueda):
        return filtros
    if isinstance(filtros, Mapping):
        try:
            return FiltrosBusqueda.model_validate(dict(filtros))
        except ValidationError as exc:
            detalles = "; ".join(
                f"{'.'.join(str(parte) for parte in error['loc']) or 'filtros'}: {error['msg']}"
                for error in exc.errors()
            )
            raise ValueError(f"Filtros inválidos: {detalles}") from None
    raise ValueError("filtros debe ser un objeto con norma, tipo, anio o articulo")


def _referencia_canonica(norma: str) -> tuple[list[str], int | None] | None:
    texto = norma.strip()
    directa = CANONICA.fullmatch(_plain_text(texto))
    if directa:
        numero = directa[2].lstrip("0") or "0"
        return [f"{directa[1]}:{numero}"], None
    matches = list(NORM_NUMBER.finditer(texto))
    if len(matches) != 1:
        return None
    match = matches[0]
    resto = match.end()
    year = None
    if year_match := NORM_YEAR.match(texto, resto):
        year = int(year_match[1])
        resto = year_match.end()
    if texto[:match.start()].strip() or texto[resto:].strip():
        return None
    return [_reference(match)], year


def _filtro_qdrant(filtros: FiltrosBusqueda) -> models.Filter | None:
    condiciones: list[Any] = []
    if filtros.tipo is not None:
        condiciones.append(models.FieldCondition(key="norma_referencia", match=models.MatchText(text=filtros.tipo)))
    if filtros.articulo is not None:
        condiciones.append(models.FieldCondition(key="article", match=models.MatchValue(value=filtros.articulo)))
    if filtros.anio is not None:
        condiciones.append(models.FieldCondition(key="norma_anio", match=models.MatchValue(value=filtros.anio)))
    if filtros.norma is not None:
        canonica = _referencia_canonica(filtros.norma)
        if canonica is not None:
            refs, year = canonica
            coincidencia: models.Match = (
                models.MatchValue(value=refs[0]) if len(refs) == 1 else models.MatchAny(any=refs)
            )
            condiciones.append(models.FieldCondition(key="norma_referencia", match=coincidencia))
            if year is not None:
                anios = [1900 + year, 2000 + year] if year < 100 else [year]
                condiciones.append(models.FieldCondition(
                    key="norma_anio", match=models.MatchAny(any=anios) if len(anios) > 1 else models.MatchValue(value=anios[0]),
                ))
    return models.Filter(must=condiciones) if condiciones else None


def _fila_titulo(row: Mapping[str, Any]) -> str:
    return str(row.get("title") or row.get("norma") or "")


def _fila_referencia(row: Mapping[str, Any]) -> str | None:
    referencia = row.get("norma_referencia")
    if isinstance(referencia, str) and referencia:
        return referencia
    return main_reference(_fila_titulo(row))


def _fila_tipo(row: Mapping[str, Any]) -> str | None:
    referencia = _fila_referencia(row)
    if referencia and ":" in referencia:
        return referencia.split(":", 1)[0]
    titulo = _plain_text(_fila_titulo(row))
    return next((tipo for tipo in TIPOS_NORMA if re.match(rf"{tipo}\b", titulo)), None)


def _fila_anio(row: Mapping[str, Any]) -> int | None:
    anio = row.get("norma_anio")
    if isinstance(anio, int) and not isinstance(anio, bool):
        return anio
    referencia = _fila_referencia(row)
    if referencia:
        return _reference_year(_fila_titulo(row), referencia)
    return None


def _coincide_norma(row: Mapping[str, Any], norma: str) -> bool:
    titulo = " ".join(_plain_text(_fila_titulo(row)).split())
    aguja = " ".join(_plain_text(norma).split())
    if aguja and aguja in titulo:
        return True
    canonica = _referencia_canonica(norma)
    if canonica is None:
        return False
    refs, year = canonica
    if _fila_referencia(row) not in refs:
        return False
    if year is None:
        return True
    anio_fila = _fila_anio(row)
    if anio_fila is None:
        return False
    return anio_fila % 100 == year if year < 100 else anio_fila == year


def _coincide(row: Mapping[str, Any], filtros: FiltrosBusqueda) -> bool:
    if filtros.tipo is not None and _fila_tipo(row) != filtros.tipo:
        return False
    if filtros.anio is not None and _fila_anio(row) != filtros.anio:
        return False
    if filtros.articulo is not None:
        articulo = row.get("article")
        if not isinstance(articulo, str) or _normalizar_articulo(articulo) != filtros.articulo:
            return False
    if filtros.norma is not None and not _coincide_norma(row, filtros.norma):
        return False
    return True


def _extracto(texto: str, limite: int = EXTRACTO_MAX) -> str:
    compacto = " ".join(texto.split())
    if len(compacto) <= limite:
        return compacto
    return compacto[:limite - 1].rstrip() + "…"


def _fila_a_compacto(row: Mapping[str, Any]) -> PasajeCompacto:
    score = row.get("score")
    score_valor = float(score) if isinstance(score, (int, float)) and not isinstance(score, bool) else None
    return PasajeCompacto(
        id=str(row["id"]),
        norma=_fila_titulo(row),
        documento=str(row.get("document_id") or row.get("documento") or ""),
        articulo=row.get("article"),
        pagina_pdf=int(row.get("page") or row.get("pagina_pdf") or 0),
        extracto=_extracto(str(row.get("text") or row.get("fragmento") or "")),
        url=str(row.get("url") or ""),
        score=score_valor,
    )


CAMPOS_FISICOS = {
    "id", "document_id", "title", "revision", "article", "page", "url", "text", "kind",
    "continuation", "article_start_page", "norma_referencia", "norma_anio",
}


def _fila_a_pasaje(row: Mapping[str, Any]) -> Pasaje:
    if "text" not in row:
        raise IndexUnavailable("El registro del pasaje no contiene texto")
    metadatos = {
        str(key): value for key, value in row.items()
        if key not in CAMPOS_FISICOS and value is not None
    }
    return Pasaje(
        id=str(row["id"]),
        documento=str(row.get("document_id") or ""),
        norma=str(row.get("title") or ""),
        revision=str(row.get("revision") or ""),
        articulo=row.get("article"),
        pagina_pdf=int(row.get("page") or 0),
        url=str(row.get("url") or ""),
        fragmento=str(row["text"]),
        tipo=str(row.get("kind") or "articulo"),
        es_tabla=row.get("kind") == "tabla",
        continuacion=bool(row.get("continuation", False)),
        pagina_inicio_articulo=row.get("article_start_page"),
        norma_referencia=row.get("norma_referencia"),
        norma_anio=row.get("norma_anio"),
        metadatos=metadatos,
    )


def _abstain(reason: str) -> RespuestaModelo:
    return RespuestaModelo(estado="abstencion", afirmaciones=[], evidencia_faltante=reason)


def _public_missing_evidence(reason: str, cited: dict[str, Cita]) -> str:
    def public_reference(match: re.Match[str]) -> str:
        citation = cited.get(match.group())
        return f"{citation.norma}, p. {citation.pagina_pdf}" if citation else "una referencia sin verificar"

    text = PARENTHETICAL_LABELS.sub("", reason)
    return STANDALONE_LABEL.sub(public_reference, text).strip() or "Falta evidencia verificable."


def _contar_citas_recibidas(data: Any, supported: dict[str, Cita]) -> tuple[int, int, int]:
    afirmaciones = data.get("afirmaciones") if isinstance(data, dict) else None
    if not isinstance(afirmaciones, list):
        return 0, 0, 0
    validas = 0
    rechazadas = 0
    for claim in afirmaciones:
        evidencias = claim.get("evidencias") if isinstance(claim, dict) else None
        if not isinstance(evidencias, list):
            continue
        for evidencia in evidencias:
            if isinstance(evidencia, str) and evidencia in supported:
                validas += 1
            else:
                rechazadas += 1
    return len(afirmaciones), validas, rechazadas


def _validated(data: dict, supported: dict[str, Cita]) -> RespuestaModelo:
    recibidas, validas, rechazadas = _contar_citas_recibidas(data, supported)
    with trazar("rag_sin.validation", {
        "rag_sin.validation.afirmaciones_recibidas": recibidas,
        "rag_sin.validation.citas_validadas": validas,
        "rag_sin.validation.citas_rechazadas": rechazadas,
    }) as span:
        invalida = False
        try:
            response = RespuestaModelo.model_validate(data)
            if any(
                not claim.texto.strip() or not set(claim.evidencias) <= supported.keys()
                for claim in response.afirmaciones
            ):
                raise ValueError
            missing = (response.evidencia_faltante or "").strip()
            if response.estado == "parcial" and not response.afirmaciones and missing:
                response = _abstain(missing)
            elif response.estado == "fuera_de_alcance" and not response.afirmaciones:
                pass
            elif response.estado == "fuera_de_alcance" or (response.estado == "abstencion") != (not response.afirmaciones):
                raise ValueError
            elif response.estado != "completa" and not (response.evidencia_faltante or "").strip():
                raise ValueError
        except (ValidationError, TypeError, ValueError):
            invalida = True
            response = _abstain("Falta evidencia verificable que respalde una respuesta a esta consulta.")
        citas_aceptadas = sum(len(claim.evidencias) for claim in response.afirmaciones)
        anotar_span(span, {
            "rag_sin.validation.afirmaciones_aceptadas": len(response.afirmaciones),
            "rag_sin.validation.citas_reemplazadas": citas_aceptadas,
            "rag_sin.validation.salida_invalida_abstencion": invalida,
            "rag_sin.validation.estado": response.estado,
        })
        if invalida:
            marcar_error(span, "invalid_output")
        return response


def _invocador_answer(
    answer: Callable[..., dict[str, Any]], limite: int,
) -> Callable[[str, list[dict[str, Any]]], dict[str, Any]]:
    """Llama a ``answer`` con el tope de tokens si la firma lo admite.

    Mantiene compatibilidad con callables de dos argumentos (API pública previa)
    y propaga ``limit`` a ``ModelProvider.answer`` y adaptadores.
    """
    try:
        parametros = list(inspect.signature(answer).parameters.values())
    except (TypeError, ValueError):
        return lambda question, evidence: answer(question, evidence)
    posicionales = [
        parametro for parametro in parametros
        if parametro.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
    ]
    if any(parametro.kind is inspect.Parameter.VAR_POSITIONAL for parametro in parametros) or len(posicionales) >= 3:
        return lambda question, evidence: answer(question, evidence, limite)
    if any(
        parametro.name == "limit" and parametro.kind is inspect.Parameter.KEYWORD_ONLY
        for parametro in parametros
    ) or any(parametro.kind is inspect.Parameter.VAR_KEYWORD for parametro in parametros):
        return lambda question, evidence: answer(question, evidence, limit=limite)
    return lambda question, evidence: answer(question, evidence)


def build_query_pipeline(
    index: Any, answer: Answer, *, limite_salida: int = DEFAULT_OUTPUT_TOKENS,
):
    if isinstance(limite_salida, bool) or not isinstance(limite_salida, int) or limite_salida < 1:
        raise ValueError("limite_salida debe ser un entero positivo")
    invocar_answer = _invocador_answer(answer, limite_salida)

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
            with trazar("gen_ai.retrieval", {
                "gen_ai.operation.name": "retrieval",
                "gen_ai.retrieval.top_k": TOP_K_DEFAULT,
            }) as span:
                if span is not None and captura_contenido_activa():
                    anotar_span(span, {"gen_ai.retrieval.query.text": state["pregunta"]})
                with measure("recuperar"):
                    evidence = (index.search_multistage(state["pregunta"], limit=TOP_K_DEFAULT)
                                if isinstance(index, Index) else index.search(state["pregunta"]))
                anotar_span(span, {"rag_sin.retrieval.resultados": len(evidence)})
                return {"evidence": evidence}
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
                response = _validated(invocar_answer(state["pregunta"], model_input), cited)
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
            estado=cast(Literal["completa", "parcial", "abstencion"], response.estado),
            evidencia_faltante=missing,
            pasajes_recuperados=list(cited.values()),
            afirmaciones=[
                Afirmacion(texto=claim.texto, citas=relevant_evidence(
                    claim.texto, [cited[key] for key in dict.fromkeys(claim.evidencias)],
                ))
                for claim in response.afirmaciones
            ],
        )
        return {"result": result.model_dump()}

    class QueryPipeline:
        def invoke(self, state: Estado) -> Estado:
            target = route(state)
            if target == "inventario":
                return inventory(state)
            if target == "redirigir":
                return redirect(state)
            return compose(state | retrieve(state))

    return QueryPipeline()


def answer_desde_entorno(session: httpx.Client) -> Answer:
    """Crea el proveedor conmutable según el entorno y devuelve su generador de respuestas."""
    return cast(Answer, create_provider(session).answer)


def qdrant_client() -> QdrantClient:
    if url := os.environ.get("SIN_QDRANT_URL"):
        return QdrantClient(url=url, api_key=os.environ.get("SIN_QDRANT_API_KEY"))
    return QdrantClient(path=os.environ.get("SIN_QDRANT_PATH", ".data/sin-qdrant"))


def crear_indice(client: QdrantClient, alias: str | None = None, *,
                 fastembed_instalado: bool | None = None) -> tuple[Index, bool]:
    alias = alias or os.environ.get("SIN_INDEX_ALIAS", ALIAS)
    mode = os.environ.get("SIN_HYBRID_SEARCH")
    disponible = find_spec("fastembed") is not None if fastembed_instalado is None else fastembed_instalado
    automatic = mode is None and disponible
    prepared = automatic and DenseIndex.is_prepared(client, published_collection(client, alias))
    dense = DenseIndex.local(client, allow_sparse_fallback=automatic) if prepared or mode == "1" else None
    return Index(client, alias=alias, dense=dense), dense is not None


class ServicioConsulta:
    """Operaciones de solo lectura sobre el índice publicado."""

    def __init__(
        self,
        index: Any,
        answer: Answer | None = None,
        *,
        max_tokens_salida: int = DEFAULT_OUTPUT_TOKENS,
    ):
        if isinstance(max_tokens_salida, bool) or not isinstance(max_tokens_salida, int) or max_tokens_salida < 1:
            raise ValueError("max_tokens_salida debe ser un entero positivo")
        self.index = index
        self._answer = answer
        self.max_tokens_salida = max_tokens_salida
        self._provider_session: httpx.Client | None = None
        self._pipeline = build_query_pipeline(index, self._generar, limite_salida=max_tokens_salida)

    @property
    def pipeline(self):
        return self._pipeline

    def _generar(
        self, question: str, evidence: list[dict[str, Any]], limit: int = DEFAULT_OUTPUT_TOKENS,
    ) -> dict[str, Any]:
        if self._answer is None:
            if self._provider_session is None:
                self._provider_session = httpx.Client(timeout=timeout_proveedor())
            self._answer = answer_desde_entorno(self._provider_session)
        return _invocador_answer(self._answer, limit)(question, evidence)

    def _recuperar(self, consulta: str, limite: int, filtro: models.Filter | None) -> list[dict[str, Any]]:
        if isinstance(self.index, Index):
            return list(self.index.search_multistage(consulta, limit=limite, filtro=filtro))
        return list(self.index.search(consulta))

    def buscar_normativa(
        self,
        consulta: str,
        filtros: FiltrosBusqueda | Mapping[str, Any] | None = None,
        top_k: int = TOP_K_DEFAULT,
    ) -> list[PasajeCompacto]:
        """Busca pasajes compactos con recuperación léxica/híbrida y filtros de metadatos."""
        texto = _validar_consulta(consulta)
        limite = _validar_top_k(top_k)
        filtros_validados = _coercionar_filtros(filtros)
        filtro_qdrant = _filtro_qdrant(filtros_validados)
        con_filtros = filtros_validados.activos()
        filtros_resumen = (
            json.dumps(filtros_validados.model_dump(exclude_none=True), ensure_ascii=False, sort_keys=True)
            if con_filtros else None
        )
        limite_recuperacion = min(max(limite * 4, 20), 40) if con_filtros else limite
        with trazar("invoke_agent rag-sin", {
            "gen_ai.operation.name": "invoke_agent",
            "gen_ai.agent.name": "rag-sin",
            "rag_sin.operation.name": "buscar_normativa",
        }) as raiz:
            if raiz is not None and captura_contenido_activa():
                anotar_span(raiz, {"rag_sin.content.consulta": texto})
            with trazar("gen_ai.retrieval", {
                "gen_ai.operation.name": "retrieval",
                "gen_ai.retrieval.top_k": limite,
                "rag_sin.retrieval.filtros": filtros_resumen,
            }) as span:
                if span is not None and captura_contenido_activa():
                    anotar_span(span, {"gen_ai.retrieval.query.text": texto})
                with measure("recuperar"):
                    filas = self._recuperar(texto, limite_recuperacion, filtro_qdrant)
                if con_filtros:
                    filas = [fila for fila in filas if _coincide(fila, filtros_validados)]
                pasajes = [_fila_a_compacto(fila) for fila in filas[:limite]]
                anotar_span(span, {
                    "rag_sin.retrieval.candidatos": len(filas),
                    "rag_sin.retrieval.resultados": len(pasajes),
                })
            anotar_span(raiz, {"rag_sin.result.pasajes": len(pasajes)})
            return pasajes

    def obtener_pasaje(self, id: str) -> Pasaje:
        """Devuelve el registro físico completo de un pasaje o falla explícitamente."""
        if not isinstance(id, str) or not id.strip():
            raise ValueError("El id del pasaje no puede estar vacío")
        identificador = id.strip()
        get_passage = getattr(self.index, "get_passage", None)
        if not callable(get_passage):
            raise IndexUnavailable("El índice no permite obtener pasajes individuales")
        fila = get_passage(identificador)
        if fila is None:
            raise PasajeNoEncontrado(f"No existe un pasaje con id {identificador!r} en la revisión publicada.")
        return _fila_a_pasaje(fila)

    def responder_con_citas(self, pregunta: str) -> Resultado:
        """Ejecuta el pipeline completo de la API con citas validadas y abstención."""
        texto = _validar_consulta(pregunta)
        with trazar("invoke_agent rag-sin", {
            "gen_ai.operation.name": "invoke_agent",
            "gen_ai.agent.name": "rag-sin",
            "rag_sin.operation.name": "responder_con_citas",
        }) as span:
            if span is not None and captura_contenido_activa():
                anotar_span(span, {"rag_sin.content.pregunta": texto})
            resultado = Resultado.model_validate(self._pipeline.invoke({"pregunta": texto})["result"])
            anotar_span(span, {
                "rag_sin.result.estado": resultado.estado,
                "rag_sin.result.afirmaciones": len(resultado.afirmaciones),
                "rag_sin.result.pasajes_recuperados": len(resultado.pasajes_recuperados),
            })
            if span is not None and captura_contenido_activa():
                anotar_span(span, {
                    "rag_sin.content.respuesta": json.dumps(
                        resultado.model_dump(), ensure_ascii=False, sort_keys=True,
                    ),
                })
            return resultado
