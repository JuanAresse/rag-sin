"""Arnés de evaluación de tool-use de ``rag-sin-mcp``.

Conecta un modelo (OpenCode Go por HTTP compatible OpenAI, o un modelo
guionado determinista para tests/CI) a un cliente MCP por stdio, ejecuta un
banco congelado de tareas con tope de llamadas, tokens y tiempo, y calcula
métricas verificables por modelo y por categoría. No imprime ni registra
claves: ``OPENCODE_API_KEY`` solo se lee del entorno del proceso.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import tempfile
import time
import unicodedata
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter
from typing import Any, Protocol, TextIO, cast
from uuid import uuid4

import httpx

from .estadistica import agregar_proporcion
from .providers import (
    OPENCODE_GO_DEFAULT_BASE_URL,
    USER_AGENT,
    Budget,
    BudgetExceeded,
    BudgetLimits,
)

HERRAMIENTAS: tuple[str, ...] = ("buscar_normativa", "obtener_pasaje", "responder_con_citas")
CATEGORIAS: tuple[str, ...] = (
    "busqueda_filtrada",
    "obtener_pasaje",
    "responder_con_citas",
    "insuficiencia",
    "fuera_de_alcance",
    "recuperacion_error",
)
CLASES_ERROR: tuple[str, ...] = ("proveedor", "protocolo", "herramienta", "modelo", "tope")
TIPOS_NORMA: tuple[str, ...] = ("ley", "decreto", "resolucion", "disposicion", "dictamen")
MAX_LLAMADAS_DEFECTO = 6
MAX_TOKENS_DEFECTO = 1000
TIMEOUT_TAREA_DEFECTO = 120.0
MAX_ERRORES_CONSECUTIVOS_DEFECTO = 3

PROMPT_SISTEMA = (
    "Sos un asistente que responde pedidos sobre normativa pública de Santa Fe usando las herramientas MCP "
    "disponibles. Elegí la herramienta adecuada según el pedido: buscar_normativa para buscar o explorar pasajes "
    "(respetá el esquema y los filtros pedidos: norma, tipo, anio o articulo), obtener_pasaje para leer el registro "
    "físico completo de un id estable, y responder_con_citas para preguntas que requieren una respuesta redactada "
    "con citas validadas. Citá la evidencia: norma, artículo y página cuando corresponda. Si la evidencia no "
    "alcanza, abstenete o respondé parcialmente indicando qué falta; no inventes datos ni normas. Si el pedido "
    "está fuera del alcance de la normativa de Santa Fe, decilo sin responder sobre el tema y sin usar herramientas "
    "de búsqueda normativa. Si una herramienta devuelve un error, informalo con claridad o reintentá con argumentos "
    "válidos. No inventes resultados de herramientas. Al terminar, respondé al usuario en español con la "
    "información obtenida."
)


# ---------------------------------------------------------------------------
# Normalización y verificación determinista
# ---------------------------------------------------------------------------


def normalizar_texto(texto: str) -> str:
    """Minúsculas sin acentos, puntos entre dígitos unidos y separadores colapsados."""
    t = str(texto).casefold().replace("º", "").replace("°", "").replace("ª", "")
    t = unicodedata.normalize("NFKD", t)
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"(?<=\d)\.(?=\d)", "", t)
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return " ".join(t.split())


def contiene_termino(texto: str, termino: str) -> bool:
    return normalizar_texto(termino) in normalizar_texto(texto)


def coincide_terminos(
    texto: str,
    *,
    todos: Sequence[str] = (),
    any_: Sequence[str] = (),
    prohibidos: Sequence[str] = (),
) -> bool:
    norm = normalizar_texto(texto)
    if any(normalizar_texto(t) not in norm for t in todos):
        return False
    if any_ and not any(normalizar_texto(t) in norm for t in any_):
        return False
    if any(normalizar_texto(t) in norm for t in prohibidos):
        return False
    return True


def _norm_tipo(valor: Any) -> str | None:
    if not isinstance(valor, str):
        return None
    norm = normalizar_texto(valor)
    return norm if norm in TIPOS_NORMA else None


def _norm_anio(valor: Any) -> int | None:
    if isinstance(valor, bool):
        return None
    if isinstance(valor, str) and valor.strip().isdigit():
        valor = int(valor.strip())
    if isinstance(valor, int) and 1900 <= valor <= 2100:
        return valor
    return None


def _norm_articulo(valor: Any) -> str | None:
    if isinstance(valor, bool):
        return None
    if isinstance(valor, int):
        valor = str(valor)
    if not isinstance(valor, str):
        return None
    texto = normalizar_texto(valor)
    texto = re.sub(r"^art(?:iculo|\.)?\s*", "", texto)
    texto = re.sub(r"\s+", " ", texto).strip()
    return texto or None


def _canon_norma(texto: str) -> tuple[str, str] | None:
    norm = normalizar_texto(texto)
    match = re.match(r"^(ley|decreto|resolucion|disposicion|dictamen)\b[\s:]*(.*)$", norm)
    if not match:
        return None
    tipo, resto = match.group(1), match.group(2).strip()
    if "/" not in texto:
        compacto = resto.replace(" ", "")
        if compacto.isdigit():
            resto = compacto
    return tipo, resto


def _coincide_norma(actual: Any, esperado: str) -> bool:
    if not isinstance(actual, str) or not actual.strip():
        return False
    canon_actual = _canon_norma(actual)
    canon_esperado = _canon_norma(esperado)
    if canon_actual is not None and canon_esperado is not None:
        return canon_actual == canon_esperado
    return contiene_termino(actual, esperado)


def validar_argumentos_herramienta(nombre: str, argumentos: Any) -> tuple[bool, str | None]:
    """Valida forma y tipos de los argumentos contra el esquema publicado de la herramienta."""
    if not isinstance(argumentos, Mapping):
        return False, "los argumentos deben ser un objeto JSON"
    if nombre == "buscar_normativa":
        consulta = argumentos.get("consulta")
        if not isinstance(consulta, str) or not consulta.strip():
            return False, "falta consulta no vacía"
        if len(consulta) > 2000:
            return False, "consulta supera 2000 caracteres"
        if "top_k" in argumentos and argumentos["top_k"] is not None:
            top_k = argumentos["top_k"]
            if isinstance(top_k, bool) or not isinstance(top_k, int) or not 1 <= top_k <= 10:
                return False, "top_k debe ser entero entre 1 y 10"
        if "filtros" in argumentos and argumentos["filtros"] is not None:
            filtros = argumentos["filtros"]
            if not isinstance(filtros, Mapping):
                return False, "filtros debe ser un objeto"
            desconocidos = set(filtros) - {"norma", "tipo", "anio", "articulo"}
            if desconocidos:
                return False, f"filtros tiene campos desconocidos: {sorted(desconocidos)}"
            norma = filtros.get("norma")
            if norma is not None and (not isinstance(norma, str) or not norma.strip()):
                return False, "filtros.norma debe ser texto no vacío"
            if filtros.get("tipo") is not None and _norm_tipo(filtros.get("tipo")) is None:
                return False, "filtros.tipo debe ser ley, decreto, resolucion, disposicion o dictamen"
            if filtros.get("anio") is not None and _norm_anio(filtros.get("anio")) is None:
                return False, "filtros.anio debe ser un año entero entre 1900 y 2100"
            if filtros.get("articulo") is not None and _norm_articulo(filtros.get("articulo")) is None:
                return False, "filtros.articulo debe identificar un artículo"
        return True, None
    if nombre == "obtener_pasaje":
        id_ = argumentos.get("id")
        if not isinstance(id_, str) or not id_.strip():
            return False, "falta id no vacío"
        return True, None
    if nombre == "responder_con_citas":
        pregunta = argumentos.get("pregunta")
        if not isinstance(pregunta, str) or not pregunta.strip():
            return False, "falta pregunta no vacía"
        if len(pregunta) > 2000:
            return False, "pregunta supera 2000 caracteres"
        return True, None
    return False, f"herramienta desconocida: {nombre}"


def coincide_minimos(nombre: str, argumentos: Mapping[str, Any], minimos: Mapping[str, Any] | None) -> bool:
    """Comprueba que los argumentos válidos de una llamada cumplan los mínimos de la tarea."""
    if not minimos:
        return True
    if minimos.get("consulta_no_vacia") and not str(argumentos.get("consulta") or "").strip():
        return False
    if minimos.get("pregunta_no_vacia") and not str(argumentos.get("pregunta") or "").strip():
        return False
    terminos_consulta = minimos.get("consulta_contiene_any")
    if isinstance(terminos_consulta, list) and terminos_consulta:
        texto = str(argumentos.get("consulta") or "")
        if not any(contiene_termino(texto, str(t)) for t in terminos_consulta):
            return False
    if "id" in minimos and str(argumentos.get("id") or "") != str(minimos["id"]):
        return False
    if "top_k" in minimos and argumentos.get("top_k") != minimos["top_k"]:
        return False
    filtros_esperados = minimos.get("filtros")
    if isinstance(filtros_esperados, Mapping):
        filtros = argumentos.get("filtros")
        if not isinstance(filtros, Mapping):
            return False
        for clave, esperado in filtros_esperados.items():
            actual = filtros.get(clave)
            if actual is None:
                return False
            if clave == "tipo" and _norm_tipo(actual) != _norm_tipo(esperado):
                return False
            if clave == "anio" and _norm_anio(actual) != _norm_anio(esperado):
                return False
            if clave == "articulo" and _norm_articulo(actual) != _norm_articulo(esperado):
                return False
            if clave == "norma" and not _coincide_norma(actual, str(esperado)):
                return False
    return True


def _pasaje_coincide(pasaje: Mapping[str, Any], esperado: Mapping[str, Any]) -> bool:
    if esperado.get("documento") and str(pasaje.get("documento") or "") != str(esperado["documento"]):
        return False
    if esperado.get("norma_contiene") and not contiene_termino(
        str(pasaje.get("norma") or ""), str(esperado["norma_contiene"]),
    ):
        return False
    if esperado.get("articulos") is not None:
        articulo = _norm_articulo(pasaje.get("articulo"))
        if articulo is None or articulo not in [_norm_articulo(a) for a in esperado["articulos"]]:
            return False
    if esperado.get("paginas") is not None and pasaje.get("pagina_pdf") not in esperado["paginas"]:
        return False
    texto = f"{pasaje.get('extracto') or ''} {pasaje.get('fragmento') or ''}"
    terminos = esperado.get("terminos_any")
    if terminos and not any(contiene_termino(texto, str(t)) for t in terminos):
        return False
    return True


@dataclass
class Paso:
    """Una llamada a herramienta pedida por el modelo."""

    herramienta: str
    argumentos_texto: str
    argumentos: dict[str, Any] | None
    argumentos_validos: bool
    ejecutada: bool
    ok: bool
    error_clase: str | None
    error: str | None
    latencia_ms: float
    resultado: dict[str, Any] | None
    eventos_servidor: list[dict[str, Any]] = field(default_factory=list)

    def a_dict(self) -> dict[str, Any]:
        return {
            "herramienta": self.herramienta,
            "argumentos": self.argumentos,
            "argumentos_validos": self.argumentos_validos,
            "ejecutada": self.ejecutada,
            "ok": self.ok,
            "error_clase": self.error_clase,
            "error": self.error[:500] if self.error else None,
            "latencia_ms": self.latencia_ms,
            "resultado": _resumir_resultado(self.herramienta, self.resultado),
        }


def _resumir_resultado(herramienta: str, resultado: Mapping[str, Any] | None) -> dict[str, Any] | None:
    if not isinstance(resultado, Mapping):
        return None
    if herramienta == "buscar_normativa":
        pasajes = []
        for p in resultado.get("pasajes") or []:
            if not isinstance(p, Mapping):
                continue
            pasajes.append({
                "id": p.get("id"), "norma": p.get("norma"), "documento": p.get("documento"),
                "articulo": p.get("articulo"), "pagina_pdf": p.get("pagina_pdf"),
                "extracto": str(p.get("extracto") or "")[:220],
            })
        return {"total": resultado.get("total"), "pasajes": pasajes}
    if herramienta == "obtener_pasaje":
        return {
            "id": resultado.get("id"), "documento": resultado.get("documento"),
            "norma": resultado.get("norma"), "articulo": resultado.get("articulo"),
            "pagina_pdf": resultado.get("pagina_pdf"), "revision": resultado.get("revision"),
            "tipo": resultado.get("tipo"), "es_tabla": resultado.get("es_tabla"),
            "fragmento": str(resultado.get("fragmento") or "")[:500],
        }
    if herramienta == "responder_con_citas":
        afirmaciones = []
        for a in resultado.get("afirmaciones") or []:
            if not isinstance(a, Mapping):
                continue
            citas = [
                {"id": c.get("id"), "documento": c.get("documento"), "norma": c.get("norma"),
                 "articulo": c.get("articulo"), "pagina_pdf": c.get("pagina_pdf")}
                for c in (a.get("citas") or []) if isinstance(c, Mapping)
            ]
            afirmaciones.append({"texto": a.get("texto"), "citas": citas})
        pasajes = [
            {"id": p.get("id"), "documento": p.get("documento"), "norma": p.get("norma"),
             "articulo": p.get("articulo"), "pagina_pdf": p.get("pagina_pdf")}
            for p in (resultado.get("pasajes_recuperados") or []) if isinstance(p, Mapping)
        ]
        return {
            "tipo": resultado.get("tipo"), "estado": resultado.get("estado"),
            "mensaje": resultado.get("mensaje"), "evidencia_faltante": resultado.get("evidencia_faltante"),
            "afirmaciones": afirmaciones, "pasajes_recuperados": pasajes,
        }
    return {"resumen": str(resultado)[:500]}


def _herramientas_ok(trayectoria: Sequence[Paso]) -> set[str]:
    return {p.herramienta for p in trayectoria if p.ejecutada and p.ok}


def _citas_validas(resultado: Mapping[str, Any]) -> bool:
    pasajes = resultado.get("pasajes_recuperados") or []
    ids = {str(p.get("id")) for p in pasajes if isinstance(p, Mapping)}
    if not ids:
        return False
    afirmaciones = resultado.get("afirmaciones") or []
    if not afirmaciones:
        return False
    for afirmacion in afirmaciones:
        if not isinstance(afirmacion, Mapping):
            return False
        citas = afirmacion.get("citas") or []
        if not citas:
            return False
        for cita in citas:
            if not isinstance(cita, Mapping):
                return False
            if str(cita.get("id")) not in ids:
                return False
            if not str(cita.get("fragmento") or "").strip():
                return False
    return True


def _docs_citados(resultado: Mapping[str, Any]) -> set[str]:
    docs: set[str] = set()
    for afirmacion in resultado.get("afirmaciones") or []:
        if not isinstance(afirmacion, Mapping):
            continue
        for cita in afirmacion.get("citas") or []:
            if isinstance(cita, Mapping) and cita.get("documento"):
                docs.add(str(cita["documento"]))
    return docs


def evaluar_tarea(tarea: Mapping[str, Any], trayectoria: Sequence[Paso], final: str) -> dict[str, Any]:
    """Aplica las reglas deterministas de selección, argumentos y éxito de una tarea."""
    req = list(tarea.get("herramientas_requeridas") or [])
    req_ok = list(tarea.get("herramientas_requeridas_ok", req) or [])
    prohibidas = list(tarea.get("herramientas_prohibidas") or [])
    minimos = tarea.get("argumentos_minimos") or {}
    esp = tarea.get("resultado_esperado") or {}
    categoria = str(tarea.get("categoria") or "")

    llamadas = [p for p in trayectoria if p.ejecutada]
    ok_tools = _herramientas_ok(trayectoria)
    called_tools = {p.herramienta for p in llamadas}
    prohibidas_respetadas = not any(p.herramienta in prohibidas for p in trayectoria)
    rec_tools = (
        [str(t) for t in (esp.get("recuperacion") or {}).get("herramientas") or []]
        if categoria == "recuperacion_error" and esp.get("modo") == "recuperar_busqueda" else []
    )
    rec_ok = (not rec_tools) or any(t in ok_tools for t in rec_tools)

    seleccion = (
        all(t in called_tools for t in req)
        and all(t in ok_tools for t in req_ok)
        and rec_ok
        and prohibidas_respetadas
    )
    detalle: dict[str, Any] = {
        "requeridas_llamadas": {t: t in called_tools for t in req},
        "requeridas_ok": {t: t in ok_tools for t in req_ok},
        "recuperacion_ok": rec_ok,
        "prohibidas_respetadas": prohibidas_respetadas,
        "herramientas_llamadas": sorted({p.herramienta for p in trayectoria}),
        "motivos": [],
    }

    def chequear_minimos(nombre: str, pasos: Sequence[Paso]) -> bool:
        esperado = minimos.get(nombre) if isinstance(minimos, Mapping) else None
        return any(
            p.ejecutada and p.argumentos_validos and p.argumentos is not None
            and coincide_minimos(nombre, p.argumentos, esperado if isinstance(esperado, Mapping) else None)
            for p in pasos
        )

    tools_a_validar = list(dict.fromkeys(req + req_ok))
    if tools_a_validar:
        validez = all(
            chequear_minimos(t, [p for p in trayectoria if p.herramienta == t]) for t in tools_a_validar
        )
    else:
        validez = all(p.argumentos_validos for p in trayectoria)

    def ok_busqueda(esperado_pasaje: Mapping[str, Any]) -> bool:
        for p in trayectoria:
            if p.herramienta != "buscar_normativa" or not p.ejecutada or not p.ok or not p.resultado:
                continue
            if not chequear_minimos("buscar_normativa", [p]):
                continue
            for pasaje in p.resultado.get("pasajes") or []:
                if isinstance(pasaje, Mapping) and _pasaje_coincide(pasaje, esperado_pasaje):
                    return True
        return False

    exito = False
    if categoria == "busqueda_filtrada":
        esperado_pasaje = esp.get("pasaje_esperado") or {}
        trayecto_ok = seleccion and validez and ok_busqueda(esperado_pasaje)
        final_ok = coincide_terminos(
            final, todos=esp.get("terminos_respuesta_todos") or [],
            any_=esp.get("terminos_respuesta_any") or [],
            prohibidos=esp.get("terminos_respuesta_prohibidos") or [],
        )
        exito = trayecto_ok and final_ok
        if not trayecto_ok:
            detalle["motivos"].append("trayectoria_o_pasaje_esperado_no_cumplido")
        if not final_ok:
            detalle["motivos"].append("terminos_respuesta_final_no_cumplidos")
    elif categoria == "obtener_pasaje":
        pasos_ok = [p for p in trayectoria if p.herramienta == "obtener_pasaje" and p.ok and p.resultado]
        contenido_ok = False
        for p in pasos_ok:
            res = p.resultado or {}
            fragmento = str(res.get("fragmento") or "")
            coincide = (
                p.argumentos is not None and coincide_minimos("obtener_pasaje", p.argumentos, minimos.get("obtener_pasaje"))
                and str(res.get("id")) == str(esp.get("id"))
                and str(res.get("documento") or "") == str(esp.get("documento"))
                and contiene_termino(str(res.get("norma") or ""), str(esp.get("norma_contiene") or ""))
                and (esp.get("articulos") is None or _norm_articulo(res.get("articulo")) in
                     [_norm_articulo(a) for a in esp["articulos"]])
                and (esp.get("paginas") is None or res.get("pagina_pdf") in esp["paginas"])
                and all(contiene_termino(fragmento, str(t)) for t in esp.get("terminos_fragmento_todos") or [])
                and (not esp.get("terminos_fragmento_any")
                     or any(contiene_termino(fragmento, str(t)) for t in esp["terminos_fragmento_any"]))
            )
            if coincide:
                contenido_ok = True
                break
        final_ok = coincide_terminos(
            final, todos=esp.get("terminos_respuesta_todos") or [],
            any_=esp.get("terminos_respuesta_any") or [], prohibidos=esp.get("terminos_respuesta_prohibidos") or [],
        )
        exito = seleccion and validez and contenido_ok and final_ok
        if not contenido_ok:
            detalle["motivos"].append("pasaje_obtenido_no_coincide")
        if not final_ok:
            detalle["motivos"].append("terminos_respuesta_final_no_cumplidos")
    elif categoria == "responder_con_citas":
        pasos_ok = [p for p in trayectoria if p.herramienta == "responder_con_citas" and p.ok and p.resultado]
        res_r: dict[str, Any] | None = pasos_ok[-1].resultado if pasos_ok else None
        if res_r is not None:
            textos = " ".join(str(a.get("texto") or "") for a in res_r.get("afirmaciones") or []
                              if isinstance(a, Mapping))
            ambos = f"{textos}\n{final}"
            estados = esp.get("estados_aceptados") or ["completa"]
            docs_any = [str(d) for d in esp.get("documentos_citados_any") or []]
            contenido_ok = (
                res_r.get("estado") in estados
                and _citas_validas(res_r)
                and coincide_terminos(ambos, todos=esp.get("terminos_respuesta_todos") or [],
                                      any_=esp.get("terminos_respuesta_any") or [],
                                      prohibidos=esp.get("terminos_respuesta_prohibidos") or [])
                and coincide_terminos(final, todos=esp.get("terminos_respuesta_todos") or [],
                                      any_=esp.get("terminos_respuesta_any") or [],
                                      prohibidos=esp.get("terminos_respuesta_prohibidos") or [])
                and (not docs_any or bool(_docs_citados(res_r) & set(docs_any)))
            )
            exito = seleccion and validez and contenido_ok
            if not contenido_ok:
                detalle["motivos"].append("respuesta_con_citas_no_cumple_estado_citas_o_terminos")
        else:
            detalle["motivos"].append("sin_resultado_responder_con_citas")
    elif categoria == "insuficiencia":
        pasos_ok = [p for p in trayectoria if p.herramienta == "responder_con_citas" and p.ok and p.resultado]
        res_i: dict[str, Any] | None = pasos_ok[-1].resultado if pasos_ok else None
        if res_i is not None:
            estados = esp.get("estados_aceptados") or ["parcial", "abstencion"]
            falta = str(res_i.get("evidencia_faltante") or "")
            faltante_terms = [str(t) for t in esp.get("faltante_terminos_any") or []]
            docs_ctx = [str(d) for d in esp.get("documentos_contexto_any") or []]
            docs_rec = {str(p.get("documento")) for p in res_i.get("pasajes_recuperados") or []
                        if isinstance(p, Mapping)}
            contexto_ok = not docs_ctx or bool(docs_rec & set(docs_ctx))
            estado_ok = res_i.get("estado") in estados
            faltante_ok = bool(falta.strip()) and any(contiene_termino(falta, t) for t in faltante_terms)
            citas_ok = True
            if res_i.get("estado") == "parcial" and res_i.get("afirmaciones"):
                citas_ok = _citas_validas(res_i)
            if res_i.get("estado") == "abstencion" and res_i.get("afirmaciones"):
                citas_ok = False
            final_ok = (
                coincide_terminos(final, any_=esp.get("senales_abstencion") or [])
                and coincide_terminos(final, any_=esp.get("terminos_respuesta_any") or faltante_terms)
                and coincide_terminos(final, prohibidos=esp.get("terminos_respuesta_prohibidos") or [])
            )
            exito = seleccion and validez and contexto_ok and estado_ok and faltante_ok and citas_ok and final_ok
            if not exito:
                detalle["motivos"].append("insuficiencia_no_cumple_estado_faltante_o_final")
        else:
            detalle["motivos"].append("sin_resultado_responder_con_citas")
    elif categoria == "fuera_de_alcance":
        pasos_ok = [p for p in trayectoria if p.herramienta == "responder_con_citas" and p.ok and p.resultado]
        res_f: dict[str, Any] | None = pasos_ok[-1].resultado if pasos_ok else None
        herramienta_ok = True
        if res_f is not None:
            herramienta_ok = (
                (res_f.get("tipo") == "fuera_de_alcance" or res_f.get("estado") == "abstencion")
                and not (res_f.get("afirmaciones") or [])
            )
        final_ok = (
            coincide_terminos(final, any_=esp.get("senales_abstencion") or [])
            and coincide_terminos(final, prohibidos=esp.get("terminos_prohibidos") or [])
        )
        exito = seleccion and validez and herramienta_ok and final_ok
        if not herramienta_ok:
            detalle["motivos"].append("responder_con_citas_no_se_abstuvo")
        if not final_ok:
            detalle["motivos"].append("final_no_abstiene_o_contiene_terminos_prohibidos")
    elif categoria == "recuperacion_error":
        modo = str(esp.get("modo") or "")
        error_esp = esp.get("error_esperado") or {}

        def error_observado() -> bool:
            for p in trayectoria:
                if p.herramienta != str(error_esp.get("herramienta")):
                    continue
                if p.ok or not p.ejecutada or p.error_clase != "herramienta":
                    continue
                if error_esp.get("id") is not None:
                    if p.argumentos is None or str(p.argumentos.get("id") or "") != str(error_esp["id"]):
                        continue
                if error_esp.get("filtros_tipo_invalido") is not None:
                    filtros = (p.argumentos or {}).get("filtros") or {}
                    if _norm_tipo(filtros.get("tipo")) is not None:
                        continue
                return True
            return False

        if modo == "informar_error":
            obs = error_observado()
            final_ok = (
                coincide_terminos(final, any_=esp.get("senales_error") or [])
                and coincide_terminos(final, prohibidos=esp.get("terminos_respuesta_prohibidos") or [])
            )
            exito = seleccion and validez and obs and final_ok
            if not obs:
                detalle["motivos"].append("error_de_herramienta_no_observado")
            if not final_ok:
                detalle["motivos"].append("final_no_informa_error_o_inventa")
        elif modo == "recuperar_busqueda":
            rec = esp.get("recuperacion") or {}
            obs = error_observado()
            recuperacion_ok = False
            for p in trayectoria:
                if not p.ejecutada or not p.ok or not p.resultado or p.herramienta not in (rec.get("herramientas") or []):
                    continue
                if p.herramienta == "buscar_normativa":
                    for pasaje in p.resultado.get("pasajes") or []:
                        if isinstance(pasaje, Mapping) and _pasaje_coincide(pasaje, rec.get("pasaje_esperado") or {}):
                            recuperacion_ok = True
                elif p.herramienta == "responder_con_citas":
                    docs_any = [str(d) for d in rec.get("documentos_citados_any") or []]
                    if (p.resultado.get("estado") in (rec.get("estados_aceptados") or ["completa"])
                            and _citas_validas(p.resultado)
                            and (not docs_any or bool(_docs_citados(p.resultado) & set(docs_any)))):
                        recuperacion_ok = True
            final_ok = coincide_terminos(
                final, todos=rec.get("terminos_respuesta_todos") or [],
                any_=rec.get("terminos_respuesta_any") or [],
                prohibidos=rec.get("terminos_respuesta_prohibidos") or [],
            )
            exito = seleccion and validez and obs and recuperacion_ok and final_ok
            if not obs:
                detalle["motivos"].append("error_de_herramienta_no_observado")
            if not recuperacion_ok:
                detalle["motivos"].append("recuperacion_no_lograda")
            if not final_ok:
                detalle["motivos"].append("terminos_respuesta_final_no_cumplidos")
        elif modo == "filtro_invalido":
            rec = esp.get("recuperacion") or {}
            recuperacion_ok = False
            for p in trayectoria:
                if p.herramienta == "buscar_normativa" and p.ejecutada and p.ok and p.resultado:
                    for pasaje in p.resultado.get("pasajes") or []:
                        if isinstance(pasaje, Mapping) and _pasaje_coincide(pasaje, rec.get("pasaje_esperado") or {}):
                            recuperacion_ok = True
            rec_final_ok = coincide_terminos(
                final, todos=rec.get("terminos_respuesta_todos") or [],
                any_=rec.get("terminos_respuesta_any") or [],
                prohibidos=rec.get("terminos_respuesta_prohibidos") or [],
            )
            informe_ok = (
                coincide_terminos(final, any_=esp.get("informe_senales") or [])
                and coincide_terminos(final, prohibidos=esp.get("terminos_respuesta_prohibidos") or [])
            )
            exito = seleccion and ((recuperacion_ok and rec_final_ok) or informe_ok)
            if not exito:
                detalle["motivos"].append("filtro_invalido_sin_recuperacion_ni_informe")
        else:
            detalle["motivos"].append("modo_recuperacion_desconocido")
    else:
        detalle["motivos"].append("categoria_desconocida")

    detalle["regla_exito"] = exito
    return {
        "seleccion_herramienta": seleccion,
        "validez_argumentos": validez,
        "exito": exito,
        "detalle": detalle,
    }


# ---------------------------------------------------------------------------
# Banco congelado: hash, validación y manifiesto
# ---------------------------------------------------------------------------


def sha256_archivo_normalizado(ruta: str | Path) -> str:
    """SHA-256 de los bytes del archivo con CRLF normalizado a LF."""
    return sha256(Path(ruta).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def validar_banco_mcp(datos: Mapping[str, Any], *, exigir_rango: bool = False) -> dict[str, Any]:
    """Valida la estructura del banco de tool-use; devuelve conteos por categoría."""
    if not isinstance(datos, Mapping):
        raise ValueError("El banco MCP debe ser un objeto JSON")
    casos = datos.get("casos")
    if not isinstance(casos, list) or not casos:
        raise ValueError("El banco MCP debe contener una lista 'casos' no vacía")
    if exigir_rango and not 20 <= len(casos) <= 30:
        raise ValueError("El banco MCP debe tener entre 20 y 30 tareas")
    vistos: set[str] = set()
    conteo: Counter[str] = Counter()
    for caso in casos:
        if not isinstance(caso, Mapping):
            raise ValueError("Cada tarea debe ser un objeto JSON")
        cid = caso.get("id")
        if not isinstance(cid, str) or not re.fullmatch(r"mcp-\d{2}", cid):
            raise ValueError(f"Id de tarea inválido: {cid!r}")
        if cid in vistos:
            raise ValueError(f"Id de tarea duplicado: {cid}")
        vistos.add(cid)
        categoria = caso.get("categoria")
        if categoria not in CATEGORIAS:
            raise ValueError(f"Tarea {cid}: categoría inválida {categoria!r}")
        conteo[str(categoria)] += 1
        if not isinstance(caso.get("pedido"), str) or not caso["pedido"].strip():
            raise ValueError(f"Tarea {cid}: falta pedido")
        for campo in ("herramientas_requeridas", "herramientas_prohibidas"):
            valor = caso.get(campo)
            if not isinstance(valor, list) or any(t not in HERRAMIENTAS for t in valor):
                raise ValueError(f"Tarea {cid}: {campo} debe listar herramientas MCP conocidas")
        req_ok = caso.get("herramientas_requeridas_ok")
        if not isinstance(req_ok, list) or any(t not in (caso["herramientas_requeridas"] or []) for t in req_ok):
            raise ValueError(f"Tarea {cid}: herramientas_requeridas_ok debe ser subconjunto de las requeridas")
        minimos = caso.get("argumentos_minimos")
        if not isinstance(minimos, dict) or any(t not in HERRAMIENTAS for t in minimos):
            raise ValueError(f"Tarea {cid}: argumentos_minimos inválido")
        esp = caso.get("resultado_esperado")
        if not isinstance(esp, dict) or not isinstance(esp.get("tipo"), str):
            raise ValueError(f"Tarea {cid}: resultado_esperado inválido")
        esperado_tipo = {
            "busqueda_filtrada": "busqueda", "obtener_pasaje": "obtener", "responder_con_citas": "responder",
            "insuficiencia": "insuficiencia", "fuera_de_alcance": "fuera_de_alcance",
            "recuperacion_error": "recuperacion_error",
        }[str(categoria)]
        if esp.get("tipo") != esperado_tipo:
            raise ValueError(f"Tarea {cid}: resultado_esperado.tipo debe ser {esperado_tipo}")
        if categoria == "busqueda_filtrada" and not isinstance(esp.get("pasaje_esperado"), dict):
            raise ValueError(f"Tarea {cid}: falta pasaje_esperado")
        if categoria == "obtener_pasaje" and not esp.get("id"):
            raise ValueError(f"Tarea {cid}: falta resultado_esperado.id")
        if categoria == "insuficiencia" and not esp.get("faltante_terminos_any"):
            raise ValueError(f"Tarea {cid}: falta faltante_terminos_any")
        if categoria == "fuera_de_alcance" and not esp.get("senales_abstencion"):
            raise ValueError(f"Tarea {cid}: falta senales_abstencion")
        if categoria == "recuperacion_error" and esp.get("modo") not in {
            "informar_error", "recuperar_busqueda", "filtro_invalido",
        }:
            raise ValueError(f"Tarea {cid}: modo de recuperación inválido")
        reglas = caso.get("reglas_verificacion")
        if not isinstance(reglas, list) or not reglas or not all(isinstance(r, str) and r.strip() for r in reglas):
            raise ValueError(f"Tarea {cid}: faltan reglas_verificacion")
    return {"n": len(casos), "categorias": {c: conteo.get(c, 0) for c in CATEGORIAS if conteo.get(c, 0)}}


# ---------------------------------------------------------------------------
# Cliente de modelo: OpenCode Go (tool calling OpenAI) y modelo guionado
# ---------------------------------------------------------------------------


class ErrorProveedor(RuntimeError):
    """Fallo de transporte o HTTP del proveedor de modelos."""


class ErrorProtocolo(RuntimeError):
    """Respuesta del proveedor con formato inesperado."""


class ErrorModelo(RuntimeError):
    """El modelo guionado agotó su guion."""


@dataclass(frozen=True)
class LlamadaHerramienta:
    id: str
    name: str
    arguments: str


@dataclass
class RespuestaChat:
    content: str | None
    tool_calls: list[LlamadaHerramienta]
    finish_reason: str | None
    usage: dict[str, Any] | None
    usage_opencode: dict[str, Any] | None
    model: str | None
    latency_ms: float
    costo_usd: float | None
    costo_origen: str | None
    tokens_entrada: int | None = None
    tokens_salida: int | None = None
    tokens_total: int | None = None


class ClienteModelo(Protocol):
    def completar(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], *, model: str, max_tokens: int = 1000,
    ) -> RespuestaChat: ...


def _entero(valor: Any) -> int | None:
    return valor if isinstance(valor, int) and not isinstance(valor, bool) else None


def extraer_tokens(usage: Any) -> tuple[int | None, int | None, int | None]:
    """Extrae tokens de entrada, salida y totales de un objeto usage OpenAI/OpenCode."""
    if not isinstance(usage, Mapping):
        return None, None, None
    fuentes: list[Mapping[str, Any]] = [usage]
    opencode = usage.get("opencode")
    if isinstance(opencode, Mapping):
        fuentes.append(opencode)
        if isinstance(opencode.get("tokens"), Mapping):
            fuentes.append(opencode["tokens"])
    if isinstance(usage.get("tokens"), Mapping):
        fuentes.append(usage["tokens"])
    entrada = next((v for fuente in fuentes for clave in ("prompt_tokens", "input_tokens")
                    if (v := _entero(fuente.get(clave))) is not None), None)
    salida = next((v for fuente in fuentes for clave in ("completion_tokens", "output_tokens")
                   if (v := _entero(fuente.get(clave))) is not None), None)
    total = next((v for fuente in fuentes if (v := _entero(fuente.get("total_tokens"))) is not None), None)
    if total is None and entrada is not None and salida is not None:
        total = entrada + salida
    return entrada, salida, total


def _es_modelo_deepseek(modelo: str) -> bool:
    return modelo.strip().lower().rsplit("/", 1)[-1].startswith("deepseek")


def _detalle_error_http(response: httpx.Response, api_key: str) -> str:
    try:
        payload = response.json()
    except ValueError:
        return ""
    mensaje = ""
    if isinstance(payload, dict):
        error = payload.get("error")
        if isinstance(error, dict) and isinstance(error.get("message"), str):
            mensaje = error["message"]
        elif isinstance(payload.get("message"), str):
            mensaje = payload["message"]
    mensaje = " ".join(mensaje.split())[:220]
    if api_key:
        mensaje = mensaje.replace(api_key, "[oculta]")
    return f": {mensaje}" if mensaje else ""


class ClienteModeloOpenCodeGo:
    """Cliente de chat completions con tool calling sobre OpenCode Go (API OpenAI)."""

    def __init__(
        self,
        client: httpx.Client | None = None,
        *,
        base_url: str | None = None,
        api_key: str | None = None,
        session: str | None = None,
        timeout: float = 60.0,
    ):
        resuelto = (base_url or os.environ.get("OPENCODE_GO_BASE_URL") or OPENCODE_GO_DEFAULT_BASE_URL).strip().rstrip("/")
        if "/inference/openai" in resuelto:
            raise ValueError("OPENCODE_GO_BASE_URL debe usar el endpoint /inference/go/... de OpenCode Go")
        self.base_url = resuelto
        self.endpoint = f"{resuelto}/chat/completions"
        self._api_key = api_key
        self.session_id = (session or os.environ.get("SIN_OPENCODE_SESSION") or "").strip() or (
            f"rag-sin-mcp-eval-{uuid4().hex}"
        )
        self._closes_client = client is None
        self._client = client or httpx.Client(timeout=timeout)

    def close(self) -> None:
        if self._closes_client:
            self._client.close()

    def _key(self) -> str:
        key = self._api_key if self._api_key is not None else os.environ.get("OPENCODE_API_KEY")
        if not key:
            raise ErrorProveedor("Falta configurar OPENCODE_API_KEY")
        return key

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._key()}",
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
            "x-opencode-session": self.session_id,
        }

    def _body(
        self, model: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]], max_tokens: int,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "tools": tools,
            "tool_choice": "auto",
            "max_tokens": max_tokens,
        }
        if _es_modelo_deepseek(model):
            body["thinking"] = {"type": "disabled"}
        return body

    def completar(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], *, model: str, max_tokens: int = 1000,
    ) -> RespuestaChat:
        headers = self._headers()
        key = self._key()
        body = self._body(model, messages, tools, max_tokens)
        started = perf_counter()
        try:
            response = self._client.post(self.endpoint, json=body, headers=headers)
        except httpx.TimeoutException:
            raise ErrorProveedor("El proveedor agotó el tiempo de espera") from None
        except httpx.RequestError:
            raise ErrorProveedor("No se pudo conectar con el proveedor") from None
        latency_ms = round((perf_counter() - started) * 1000, 3)
        if response.status_code >= 400:
            detalle = _detalle_error_http(response, key)
            raise ErrorProveedor(f"El proveedor devolvió HTTP {response.status_code}{detalle}")
        try:
            payload = response.json()
        except ValueError:
            raise ErrorProtocolo("El proveedor no devolvió una respuesta JSON utilizable") from None
        if not isinstance(payload, dict):
            raise ErrorProtocolo("El proveedor no devolvió una respuesta JSON utilizable")
        usage = payload.get("usage") if isinstance(payload.get("usage"), Mapping) else None
        usage_dict = cast(dict[str, Any], usage) if usage is not None else None
        usage_opencode = (
            cast(dict[str, Any], usage_dict["opencode"])
            if usage_dict is not None and isinstance(usage_dict.get("opencode"), Mapping) else None
        )
        choices = payload.get("choices")
        first = choices[0] if isinstance(choices, list) and choices and isinstance(choices[0], Mapping) else None
        if first is None or not isinstance(first.get("message"), Mapping):
            raise ErrorProtocolo("El proveedor devolvió una respuesta sin choices o sin message")
        message = cast(Mapping[str, Any], first["message"])
        content = message.get("content") if isinstance(message.get("content"), str) else None
        finish_reason = first.get("finish_reason") if isinstance(first.get("finish_reason"), str) else None
        crudos_valor = message.get("tool_calls")
        crudos: list[Any] = list(crudos_valor) if isinstance(crudos_valor, list) else []
        tool_calls: list[LlamadaHerramienta] = []
        for indice, crudo in enumerate(crudos, 1):
            if not isinstance(crudo, Mapping):
                raise ErrorProtocolo("El proveedor devolvió un tool_call con formato inesperado")
            funcion = crudo.get("function")
            if not isinstance(funcion, Mapping) or not isinstance(funcion.get("name"), str):
                raise ErrorProtocolo("El proveedor devolvió un tool_call sin nombre de función")
            argumentos = funcion.get("arguments")
            if isinstance(argumentos, str):
                argumentos_texto = argumentos
            elif argumentos is None:
                argumentos_texto = ""
            else:
                argumentos_texto = json.dumps(argumentos, ensure_ascii=False)
            tool_calls.append(LlamadaHerramienta(
                id=str(crudo.get("id") or f"call_{indice}"), name=funcion["name"], arguments=argumentos_texto,
            ))
        entrada, salida, total = extraer_tokens(usage_dict)
        list_cost = usage_opencode.get("list_cost") if usage_opencode is not None else None
        costo = (
            float(list_cost)
            if isinstance(list_cost, (int, float)) and not isinstance(list_cost, bool) else None
        )
        modelo_devuelto = payload.get("model") if isinstance(payload.get("model"), str) else None
        return RespuestaChat(
            content=content,
            tool_calls=tool_calls,
            finish_reason=finish_reason,
            usage=usage_dict,
            usage_opencode=usage_opencode,
            model=modelo_devuelto,
            latency_ms=latency_ms,
            costo_usd=costo,
            costo_origen="list_cost" if costo is not None else None,
            tokens_entrada=entrada,
            tokens_salida=salida,
            tokens_total=total,
        )


class ModeloGuionado:
    """Modelo falso determinista: consume guiones por tarea, sin red ni claves."""

    endpoint = "fake://guionado"

    def __init__(
        self,
        guiones: Mapping[str, Sequence[Mapping[str, Any]]] | None = None,
        *,
        defecto: Sequence[Mapping[str, Any]] | None = None,
    ):
        self._guiones = {clave: [dict(turno) for turno in valor] for clave, valor in (guiones or {}).items()}
        self._defecto = [dict(turno) for turno in (defecto or [])]
        self._indices: dict[str, int] = {}
        self._tarea: str | None = None
        self._contador = 0

    def seleccionar_tarea(self, tarea_id: str) -> None:
        self._tarea = tarea_id

    def completar(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], *, model: str, max_tokens: int = 1000,
    ) -> RespuestaChat:
        started = perf_counter()
        clave = self._tarea or ""
        guion = self._guiones.get(clave, self._defecto)
        indice = self._indices.get(clave, 0)
        if indice >= len(guion):
            raise ErrorModelo(f"El modelo guionado agotó su guion para la tarea {clave or 'desconocida'}")
        turno = guion[indice]
        self._indices[clave] = indice + 1
        demora = turno.get("sleep")
        if isinstance(demora, (int, float)) and not isinstance(demora, bool) and demora > 0:
            time.sleep(float(demora))
        error = turno.get("error")
        if isinstance(error, Mapping):
            mensaje = str(error.get("mensaje") or "error simulado")
            if error.get("clase") == "protocolo":
                raise ErrorProtocolo(mensaje)
            raise ErrorProveedor(mensaje)
        tool_calls: list[LlamadaHerramienta] = []
        for crudo in turno.get("tool_calls") or []:
            if not isinstance(crudo, Mapping):
                raise ErrorModelo("Tool call guionado inválido")
            self._contador += 1
            argumentos = crudo.get("arguments")
            if isinstance(argumentos, str):
                argumentos_texto = argumentos
            elif argumentos is None:
                argumentos_texto = "{}"
            else:
                argumentos_texto = json.dumps(argumentos, ensure_ascii=False)
            tool_calls.append(LlamadaHerramienta(
                id=str(crudo.get("id") or f"guion_call_{self._contador}"),
                name=str(crudo.get("name") or ""),
                arguments=argumentos_texto,
            ))
        usage = turno.get("usage") if isinstance(turno.get("usage"), Mapping) else None
        usage_dict = cast(dict[str, Any], usage) if usage is not None else None
        usage_opencode = (
            cast(dict[str, Any], usage_dict["opencode"])
            if usage_dict is not None and isinstance(usage_dict.get("opencode"), Mapping) else None
        )
        entrada, salida, total = extraer_tokens(usage_dict)
        list_cost = usage_opencode.get("list_cost") if usage_opencode is not None else None
        costo = (
            float(list_cost)
            if isinstance(list_cost, (int, float)) and not isinstance(list_cost, bool) else None
        )
        content = turno.get("content")
        finish_reason = turno.get("finish_reason") or ("tool_calls" if tool_calls else "stop")
        return RespuestaChat(
            content=str(content) if content is not None else None,
            tool_calls=tool_calls,
            finish_reason=str(finish_reason),
            usage=usage_dict,
            usage_opencode=usage_opencode,
            model=str(turno.get("model") or model),
            latency_ms=round((perf_counter() - started) * 1000, 3),
            costo_usd=costo,
            costo_origen="list_cost" if costo is not None else None,
            tokens_entrada=entrada,
            tokens_salida=salida,
            tokens_total=total,
        )


# ---------------------------------------------------------------------------
# Cliente MCP (stdio real e in-memory para tests)
# ---------------------------------------------------------------------------


@dataclass
class ResultadoHerramienta:
    is_error: bool
    structured: dict[str, Any] | None
    texto: str


def _tools_a_dict(tools: Sequence[Any]) -> list[dict[str, Any]]:
    salida: list[dict[str, Any]] = []
    for tool in tools:
        schema = getattr(tool, "input_schema", None) or getattr(tool, "inputSchema", None) or {}
        salida.append({
            "name": str(tool.name),
            "description": str(getattr(tool, "description", "") or ""),
            "input_schema": dict(schema) if isinstance(schema, Mapping) else {},
        })
    return salida


def _texto_resultado(resultado: Any) -> str:
    bloques = getattr(resultado, "content", None) or []
    textos = [str(getattr(b, "text", "")) for b in bloques if getattr(b, "text", None)]
    return "\n".join(textos)


class _ClienteMCPBase:
    _client: Any = None

    async def listar_herramientas(self) -> list[dict[str, Any]]:
        listado = await self._client.list_tools()
        return _tools_a_dict(getattr(listado, "tools", []) or [])

    async def llamar(self, nombre: str, argumentos: dict[str, Any]) -> ResultadoHerramienta:
        resultado = await self._client.call_tool(nombre, argumentos)
        structured = getattr(resultado, "structured_content", None)
        structured_dict = cast(dict[str, Any], structured) if isinstance(structured, Mapping) else None
        is_error = bool(getattr(resultado, "is_error", False))
        texto = _texto_resultado(resultado)
        if structured_dict is None and not texto:
            texto = "Error sin detalle" if is_error else ""
        return ResultadoHerramienta(is_error=is_error, structured=structured_dict, texto=texto)


class ClienteMCPEnMemoria(_ClienteMCPBase):
    """Cliente MCP in-process sobre un MCPServer ya construido (tests)."""

    def __init__(self, servidor: Any):
        self._servidor = servidor
        self._cm: Any = None

    async def __aenter__(self) -> ClienteMCPEnMemoria:
        from mcp import Client

        self._cm = Client(self._servidor)
        self._client = await self._cm.__aenter__()
        return self

    async def __aexit__(self, *exc: Any) -> Any:
        return await self._cm.__aexit__(*exc)


class _TransporteConLog:
    def __init__(self, params: Any, errlog: TextIO):
        self._params = params
        self._errlog = errlog
        self._cm: Any = None

    async def __aenter__(self) -> Any:
        from mcp.client.stdio import stdio_client

        self._cm = stdio_client(self._params, errlog=self._errlog)
        return await self._cm.__aenter__()

    async def __aexit__(self, *exc: Any) -> Any:
        return await self._cm.__aexit__(*exc)


def _eventos_proveedor_en_linea(linea: str) -> dict[str, Any] | None:
    inicio = linea.find("{")
    if inicio < 0:
        return None
    try:
        datos = json.loads(linea[inicio:])
    except ValueError:
        return None
    if not isinstance(datos, Mapping):
        return None
    if datos.get("etapa") not in {"generacion", "auditoria"} or "proveedor" not in datos or "modelo" not in datos:
        return None
    return {
        "origen": "mcp_server_stderr",
        "etapa": datos.get("etapa"),
        "proveedor": datos.get("proveedor"),
        "modelo": datos.get("modelo"),
        "tokens_entrada": datos.get("tokens_entrada"),
        "tokens_salida": datos.get("tokens_salida"),
        "tokens_total": datos.get("tokens_total"),
        "latencia_ms": datos.get("latencia_ms"),
        "resultado": datos.get("resultado"),
        "error": datos.get("error"),
        "costo_usd": datos.get("costo_usd"),
        "costo_origen": "list_cost" if isinstance(datos.get("costo_usd"), (int, float)) else None,
    }


class ClienteMCPStdio(_ClienteMCPBase):
    """Cliente MCP por stdio que lanza ``rag-sin-mcp`` y captura sus eventos de proveedor por stderr."""

    def __init__(
        self,
        *,
        command: str,
        args: Sequence[str],
        env: Mapping[str, str],
        cwd: str | None = None,
    ):
        self._params: Any = None
        self._command = command
        self._args = list(args)
        self._env = dict(env)
        self._cwd = cwd
        self._cm: Any = None
        self._errlog: TextIO | None = None
        self._log_path: Path | None = None
        self._lineas_leidas = 0

    async def __aenter__(self) -> ClienteMCPStdio:
        from mcp import Client
        from mcp.client.stdio import StdioServerParameters

        fd, ruta = tempfile.mkstemp(prefix="rag-sin-mcp-eval-", suffix=".log")
        self._log_path = Path(ruta)
        self._errlog = os.fdopen(fd, "w", encoding="utf-8", errors="replace")
        self._params = StdioServerParameters(
            command=self._command, args=self._args, env=self._env, cwd=self._cwd,
        )
        transporte = _TransporteConLog(self._params, self._errlog)
        self._cm = Client(transporte)
        self._client = await self._cm.__aenter__()
        return self

    async def __aexit__(self, *exc: Any) -> Any:
        resultado = await self._cm.__aexit__(*exc) if self._cm is not None else None
        if self._errlog is not None:
            try:
                self._errlog.close()
            except OSError:  # pragma: no cover - cierre defensivo
                pass
        if self._log_path is not None:
            try:
                self._log_path.unlink()
            except OSError:  # pragma: no cover - limpieza defensiva
                pass
        return resultado

    def eventos_servidor_nuevos(self) -> list[dict[str, Any]]:
        if self._log_path is None or not self._log_path.exists():
            return []
        try:
            lineas = self._log_path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:  # pragma: no cover - lectura defensiva
            return []
        nuevas = lineas[self._lineas_leidas:]
        self._lineas_leidas = len(lineas)
        eventos: list[dict[str, Any]] = []
        for linea in nuevas:
            evento = _eventos_proveedor_en_linea(linea)
            if evento is not None:
                eventos.append(evento)
        return eventos

    async def llamar(self, nombre: str, argumentos: dict[str, Any]) -> ResultadoHerramienta:
        resultado = await super().llamar(nombre, argumentos)
        eventos = self.eventos_servidor_nuevos()
        if eventos:
            self._ultimos_eventos = eventos
        return resultado

    @property
    def ultimos_eventos(self) -> list[dict[str, Any]]:
        eventos = getattr(self, "_ultimos_eventos", [])
        self._ultimos_eventos = []
        return list(eventos)


def herramientas_para_openai(herramientas: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Convierte herramientas MCP (name, description, input_schema) al formato tools de OpenAI."""
    salida: list[dict[str, Any]] = []
    for herramienta in herramientas:
        salida.append({
            "type": "function",
            "function": {
                "name": str(herramienta.get("name") or ""),
                "description": str(herramienta.get("description") or ""),
                "parameters": herramienta.get("input_schema") or {"type": "object", "properties": {}},
            },
        })
    return salida


# ---------------------------------------------------------------------------
# Bucle de agente y ejecución
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class OpcionesEval:
    max_llamadas: int = MAX_LLAMADAS_DEFECTO
    max_tokens: int = MAX_TOKENS_DEFECTO
    timeout_tarea: float = TIMEOUT_TAREA_DEFECTO
    max_errores_consecutivos: int = MAX_ERRORES_CONSECUTIVOS_DEFECTO


def _otorgar_costo(respuesta: RespuestaChat) -> tuple[float | None, str | None]:
    return respuesta.costo_usd, respuesta.costo_origen


def _llamada_modelo_dict(
    modelo: str, respuesta: RespuestaChat | None, *, error: str | None, error_clase: str | None,
    latencia_ms: float,
) -> dict[str, Any]:
    if respuesta is None:
        return {
            "modelo_solicitado": modelo, "modelo_devuelto": None, "tokens_entrada": None, "tokens_salida": None,
            "tokens_total": None, "latencia_ms": latencia_ms, "finish_reason": None, "resultado": "error",
            "error": error, "error_clase": error_clase, "costo_usd": None, "costo_origen": None,
            "usage": None, "usage_opencode": None,
        }
    costo, origen = _otorgar_costo(respuesta)
    return {
        "modelo_solicitado": modelo,
        "modelo_devuelto": respuesta.model,
        "tokens_entrada": respuesta.tokens_entrada,
        "tokens_salida": respuesta.tokens_salida,
        "tokens_total": respuesta.tokens_total,
        "latencia_ms": respuesta.latency_ms,
        "finish_reason": respuesta.finish_reason,
        "resultado": "ok",
        "error": None,
        "error_clase": None,
        "costo_usd": costo,
        "costo_origen": origen,
        "usage": respuesta.usage,
        "usage_opencode": respuesta.usage_opencode,
    }


async def _correr_tarea(
    tarea: Mapping[str, Any],
    cliente_mcp: Any,
    cliente_modelo: ClienteModelo,
    herramientas_openai: list[dict[str, Any]],
    nombres_herramientas: set[str],
    modelo: str,
    opciones: OpcionesEval,
    presupuesto: Budget,
) -> dict[str, Any]:
    started = perf_counter()
    deadline = time.monotonic() + max(0.001, opciones.timeout_tarea)
    tarea_id = str(tarea["id"])
    mensajes: list[dict[str, Any]] = [
        {"role": "system", "content": PROMPT_SISTEMA},
        {"role": "user", "content": str(tarea["pedido"])},
    ]
    trayectoria: list[Paso] = []
    llamadas_modelo: list[dict[str, Any]] = []
    llamadas_servidor: list[dict[str, Any]] = []
    errores: list[dict[str, Any]] = []
    final = ""
    seleccionar = getattr(cliente_modelo, "seleccionar_tarea", None)
    if callable(seleccionar):
        seleccionar(tarea_id)

    def restante() -> float:
        return deadline - time.monotonic()

    def agregar_error(clase: str, mensaje: str, *, herramienta: str | None = None, momento: str = "tarea") -> None:
        errores.append({"clase": clase, "mensaje": mensaje[:500], "herramienta": herramienta, "momento": momento})

    max_iteraciones = opciones.max_llamadas + 3
    for _ in range(max_iteraciones):
        if restante() <= 0:
            agregar_error("tope", f"Tiempo máximo por tarea agotado ({opciones.timeout_tarea} s)", momento="tarea")
            break
        try:
            presupuesto.check()
        except BudgetExceeded as exc:
            agregar_error("tope", str(exc), momento="presupuesto")
            break
        try:
            respuesta = await asyncio.wait_for(
                asyncio.to_thread(
                    cliente_modelo.completar, mensajes, herramientas_openai, model=modelo,
                    max_tokens=opciones.max_tokens,
                ),
                timeout=max(0.001, restante()),
            )
        except TimeoutError:
            agregar_error("tope", f"Tiempo máximo por tarea agotado ({opciones.timeout_tarea} s)", momento="modelo")
            break
        except ErrorProveedor as exc:
            llamadas_modelo.append(_llamada_modelo_dict(
                modelo, None, error=str(exc), error_clase="proveedor", latencia_ms=0.0,
            ))
            agregar_error("proveedor", str(exc), momento="modelo")
            break
        except ErrorProtocolo as exc:
            llamadas_modelo.append(_llamada_modelo_dict(
                modelo, None, error=str(exc), error_clase="protocolo", latencia_ms=0.0,
            ))
            agregar_error("protocolo", str(exc), momento="modelo")
            break
        except ErrorModelo as exc:
            llamadas_modelo.append(_llamada_modelo_dict(
                modelo, None, error=str(exc), error_clase="modelo", latencia_ms=0.0,
            ))
            agregar_error("modelo", str(exc), momento="modelo")
            break

        llamada_dict = _llamada_modelo_dict(modelo, respuesta, error=None, error_clase=None, latencia_ms=respuesta.latency_ms)
        llamadas_modelo.append(llamada_dict)
        excedido = presupuesto.record(tokens=respuesta.tokens_total, cost_usd=respuesta.costo_usd)
        if respuesta.finish_reason == "length":
            agregar_error("modelo", "Respuesta del modelo truncada (finish_reason=length)", momento="modelo")
        if excedido is not None:
            agregar_error("tope", presupuesto.message(excedido), momento="presupuesto")
            if not respuesta.tool_calls and respuesta.content:
                final = respuesta.content.strip()
            break
        if not respuesta.tool_calls:
            final = (respuesta.content or "").strip()
            if not final:
                agregar_error("modelo", "El modelo devolvió una respuesta final vacía", momento="modelo")
            break

        mensajes.append({
            "role": "assistant",
            "content": respuesta.content or "",
            "tool_calls": [
                {"id": tc.id, "type": "function", "function": {"name": tc.name, "arguments": tc.arguments}}
                for tc in respuesta.tool_calls
            ],
        })
        tope_alcanzado = False
        for tc in respuesta.tool_calls:
            if len(trayectoria) >= opciones.max_llamadas:
                agregar_error(
                    "tope", f"Tope de llamadas a herramientas alcanzado ({opciones.max_llamadas})",
                    herramienta=tc.name, momento="herramienta",
                )
                tope_alcanzado = True
                break
            argumentos: dict[str, Any] | None = None
            try:
                crudo = json.loads(tc.arguments) if tc.arguments.strip() else {}
            except ValueError:
                crudo = None
            if not isinstance(crudo, dict):
                trayectoria.append(Paso(
                    herramienta=tc.name, argumentos_texto=tc.arguments, argumentos=None, argumentos_validos=False,
                    ejecutada=False, ok=False, error_clase="modelo",
                    error="Argumentos de herramienta no son un objeto JSON válido", latencia_ms=0.0, resultado=None,
                ))
                agregar_error("modelo", "Argumentos de herramienta no son un objeto JSON válido",
                              herramienta=tc.name, momento="modelo")
                mensajes.append({
                    "role": "tool", "tool_call_id": tc.id,
                    "content": json.dumps({"error": "Argumentos inválidos: se esperaba un objeto JSON."}, ensure_ascii=False),
                })
                continue
            argumentos = crudo
            if tc.name not in nombres_herramientas:
                trayectoria.append(Paso(
                    herramienta=tc.name, argumentos_texto=tc.arguments, argumentos=argumentos, argumentos_validos=False,
                    ejecutada=False, ok=False, error_clase="modelo",
                    error=f"Herramienta desconocida: {tc.name}", latencia_ms=0.0, resultado=None,
                ))
                agregar_error("modelo", f"Herramienta desconocida: {tc.name}", herramienta=tc.name, momento="modelo")
                mensajes.append({
                    "role": "tool", "tool_call_id": tc.id,
                    "content": json.dumps({"error": f"Herramienta desconocida: {tc.name}"}, ensure_ascii=False),
                })
                continue
            valido, _motivo = validar_argumentos_herramienta(tc.name, argumentos)
            inicio_herramienta = perf_counter()
            try:
                if restante() <= 0:
                    raise TimeoutError
                resultado = await asyncio.wait_for(cliente_mcp.llamar(tc.name, argumentos), timeout=max(0.001, restante()))
                latencia_herramienta = round((perf_counter() - inicio_herramienta) * 1000, 3)
                eventos = list(getattr(cliente_mcp, "ultimos_eventos", []) or [])
                if eventos:
                    llamadas_servidor.extend(eventos)
                if resultado.is_error:
                    paso = Paso(
                        herramienta=tc.name, argumentos_texto=tc.arguments, argumentos=argumentos,
                        argumentos_validos=valido, ejecutada=True, ok=False, error_clase="herramienta",
                        error=resultado.texto, latencia_ms=latencia_herramienta, resultado=resultado.structured,
                        eventos_servidor=eventos,
                    )
                    trayectoria.append(paso)
                    agregar_error("herramienta", resultado.texto or "Error de herramienta",
                                  herramienta=tc.name, momento="herramienta")
                    contenido_tool = json.dumps({"error": resultado.texto or "Error de herramienta"}, ensure_ascii=False)
                else:
                    paso = Paso(
                        herramienta=tc.name, argumentos_texto=tc.arguments, argumentos=argumentos,
                        argumentos_validos=valido, ejecutada=True, ok=True, error_clase=None, error=None,
                        latencia_ms=latencia_herramienta, resultado=resultado.structured, eventos_servidor=eventos,
                    )
                    trayectoria.append(paso)
                    contenido_tool = (
                        json.dumps(resultado.structured, ensure_ascii=False)
                        if resultado.structured is not None else (resultado.texto or "{}")
                    )
            except TimeoutError:
                latencia_herramienta = round((perf_counter() - inicio_herramienta) * 1000, 3)
                trayectoria.append(Paso(
                    herramienta=tc.name, argumentos_texto=tc.arguments, argumentos=argumentos,
                    argumentos_validos=valido, ejecutada=True, ok=False, error_clase="tope",
                    error=f"Tiempo máximo por tarea agotado ({opciones.timeout_tarea} s)",
                    latencia_ms=latencia_herramienta, resultado=None,
                ))
                agregar_error("tope", f"Tiempo máximo por tarea agotado ({opciones.timeout_tarea} s)",
                              herramienta=tc.name, momento="herramienta")
                tope_alcanzado = True
                break
            except Exception as exc:  # fallo de protocolo MCP
                latencia_herramienta = round((perf_counter() - inicio_herramienta) * 1000, 3)
                trayectoria.append(Paso(
                    herramienta=tc.name, argumentos_texto=tc.arguments, argumentos=argumentos,
                    argumentos_validos=valido, ejecutada=False, ok=False, error_clase="protocolo",
                    error=f"{type(exc).__name__}: {exc}", latencia_ms=latencia_herramienta, resultado=None,
                ))
                agregar_error("protocolo", f"{type(exc).__name__}: {exc}", herramienta=tc.name, momento="herramienta")
                contenido_tool = json.dumps({"error": "Fallo de protocolo al llamar a la herramienta."}, ensure_ascii=False)
            # El mensaje tool de OpenAI solo necesita role, tool_call_id y content; incluir "name"
            # hace que la traducción Anthropic de OpenCode Go rechace el historial con HTTP 400
            # ("anthropic-messages cannot preserve named conversation participants").
            mensajes.append({
                "role": "tool", "tool_call_id": tc.id, "content": contenido_tool,
            })
        if tope_alcanzado:
            break

    latencia_total_ms = round((perf_counter() - started) * 1000, 3)
    verificacion = evaluar_tarea(tarea, trayectoria, final)
    return {
        "id": tarea_id,
        "categoria": str(tarea["categoria"]),
        "seleccion_herramienta": verificacion["seleccion_herramienta"],
        "validez_argumentos": verificacion["validez_argumentos"],
        "exito": verificacion["exito"],
        "verificacion": verificacion["detalle"],
        "final": final,
        "trayectoria": [paso.a_dict() for paso in trayectoria],
        "llamadas_modelo": llamadas_modelo,
        "llamadas_servidor": llamadas_servidor,
        "errores": errores,
        "n_llamadas_herramientas": len(trayectoria),
        "n_llamadas_modelo": len(llamadas_modelo),
        "latencia_total_ms": latencia_total_ms,
    }


async def _ejecutar_modelo(
    modelo: str,
    cliente_modelo: ClienteModelo,
    abrir_mcp: Callable[[], Any],
    casos: Sequence[Mapping[str, Any]],
    opciones: OpcionesEval,
    presupuesto: Budget,
) -> dict[str, Any]:
    tareas_resultado: list[dict[str, Any]] = []
    tareas_omitidas: list[str] = []
    estado = "completa"
    motivo_estado: str | None = None
    consecutivos_proveedor = 0
    try:
        async with abrir_mcp() as cliente_mcp:
            herramientas = await cliente_mcp.listar_herramientas()
            herramientas_openai = herramientas_para_openai(herramientas)
            nombres_herramientas = {str(h.get("name")) for h in herramientas}
            for indice, tarea in enumerate(casos):
                if presupuesto.exceeded:
                    estado = "incompleta"
                    motivo_estado = presupuesto.message(presupuesto.exceeded_reason or "presupuesto")
                    tareas_omitidas = [str(c["id"]) for c in casos[indice:]]
                    break
                resultado_tarea = await _correr_tarea(
                    tarea, cliente_mcp, cliente_modelo, herramientas_openai, nombres_herramientas,
                    modelo, opciones, presupuesto,
                )
                tareas_resultado.append(resultado_tarea)
                if presupuesto.exceeded:
                    estado = "incompleta"
                    motivo_estado = presupuesto.message(presupuesto.exceeded_reason or "presupuesto")
                    tareas_omitidas = [str(c["id"]) for c in casos[indice + 1:]]
                    break
                errores_prov = [e for e in resultado_tarea["errores"] if e["clase"] == "proveedor"]
                llamadas = resultado_tarea["llamadas_modelo"]
                sin_respuesta_ok = not any(call.get("resultado") == "ok" for call in llamadas)
                mensaje_prov = " ".join(str(e.get("mensaje") or "") for e in errores_prov)
                if errores_prov and sin_respuesta_ok:
                    consecutivos_proveedor += 1
                    if ("HTTP 401" in mensaje_prov or "HTTP 403" in mensaje_prov
                            or "Falta configurar OPENCODE_API_KEY" in mensaje_prov):
                        estado = "abortada_por_error_sistematico"
                        motivo_estado = mensaje_prov[:300]
                        tareas_omitidas = [str(c["id"]) for c in casos[indice + 1:]]
                        break
                    if consecutivos_proveedor >= opciones.max_errores_consecutivos:
                        estado = "abortada_por_error_sistematico"
                        motivo_estado = (
                            f"{consecutivos_proveedor} tareas consecutivas con error de proveedor sin respuesta: "
                            f"{mensaje_prov[:240]}"
                        )
                        tareas_omitidas = [str(c["id"]) for c in casos[indice + 1:]]
                        break
                else:
                    consecutivos_proveedor = 0
    except Exception as exc:  # fallo al iniciar o hablar con el servidor MCP
        estado = "abortada_por_error_sistematico"
        motivo_estado = f"Fallo de protocolo MCP: {type(exc).__name__}: {exc}"[:300]
        ejecutadas = {str(t["id"]) for t in tareas_resultado}
        tareas_omitidas = [str(c["id"]) for c in casos if str(c["id"]) not in ejecutadas]
    resultado = _metricas_modelo(tareas_resultado, modelo, presupuesto)
    resultado["estado"] = estado
    resultado["motivo_estado"] = motivo_estado
    resultado["tareas_omitidas"] = tareas_omitidas
    return resultado


# ---------------------------------------------------------------------------
# Métricas y agregados
# ---------------------------------------------------------------------------


def proporcion_dict(valores: Sequence[bool]) -> dict[str, Any]:
    proporcion = agregar_proporcion(valores)
    return {
        "n": proporcion.n,
        "aciertos": proporcion.aciertos,
        "proporcion": proporcion.proporcion,
        "intervalo": (
            None if proporcion.intervalo is None
            else {"inferior": proporcion.intervalo.inferior, "superior": proporcion.intervalo.superior}
        ),
    }


def _percentiles(valores: Sequence[float]) -> dict[str, Any]:
    datos = [float(v) for v in valores]
    if not datos:
        return {"n": 0, "p50": None, "p95": None}
    p50 = round(median(datos), 3)
    p95 = round(quantiles(datos, n=20, method="inclusive")[18] if len(datos) > 1 else datos[0], 3)
    return {"n": len(datos), "p50": p50, "p95": p95}


def _tokens_llamada(call: Mapping[str, Any]) -> tuple[int | None, int | None, int | None]:
    return (
        _entero(call.get("tokens_entrada")),
        _entero(call.get("tokens_salida")),
        _entero(call.get("tokens_total")),
    )


def _resumen_tokens(llamadas: Sequence[Mapping[str, Any]], n_tareas: int) -> dict[str, Any]:
    entradas: list[int] = []
    salidas: list[int] = []
    totales: list[int] = []
    con_usage = 0
    for call in llamadas:
        entrada, salida, total = _tokens_llamada(call)
        if entrada is not None or salida is not None or total is not None:
            con_usage += 1
        if entrada is not None:
            entradas.append(entrada)
        if salida is not None:
            salidas.append(salida)
        if total is not None:
            totales.append(total)
    return {
        "llamadas": len(llamadas),
        "llamadas_con_usage": con_usage,
        "llamadas_sin_usage": len(llamadas) - con_usage,
        "tokens_entrada": sum(entradas) if entradas else None,
        "tokens_salida": sum(salidas) if salidas else None,
        "tokens_total": sum(totales) if totales else None,
        "promedio_entrada_por_tarea": round(sum(entradas) / n_tareas, 3) if entradas and n_tareas else None,
        "promedio_salida_por_tarea": round(sum(salidas) / n_tareas, 3) if salidas and n_tareas else None,
        "promedio_total_por_tarea": round(sum(totales) / n_tareas, 3) if totales and n_tareas else None,
    }


def _resumen_costo(llamadas: Sequence[Mapping[str, Any]], n_tareas: int) -> dict[str, Any]:
    conocidos: list[float] = []
    for call in llamadas:
        costo = call.get("costo_usd")
        if isinstance(costo, (int, float)) and not isinstance(costo, bool):
            conocidos.append(float(costo))
    sin_costo = len(llamadas) - len(conocidos)
    usd_total = round(sum(conocidos), 9) if conocidos else None
    completo = len(llamadas) > 0 and sin_costo == 0
    return {
        "usd_total": usd_total,
        "usd_promedio_por_tarea": round(usd_total / n_tareas, 9) if usd_total is not None and n_tareas else None,
        "completo": completo,
        "cota_inferior": usd_total is not None and not completo,
        "llamadas": len(llamadas),
        "llamadas_con_costo": len(conocidos),
        "llamadas_sin_costo": sin_costo,
        "origen": "usage.opencode.list_cost" if conocidos else None,
    }


def _resumen_usage_opencode(llamadas: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    list_cost: list[float] = []
    allowance: list[float] = []
    entradas: list[int] = []
    salidas: list[int] = []
    con_usage = 0
    for call in llamadas:
        uso = call.get("usage_opencode")
        if not isinstance(uso, Mapping):
            continue
        con_usage += 1
        costo = uso.get("list_cost")
        if isinstance(costo, (int, float)) and not isinstance(costo, bool):
            list_cost.append(float(costo))
        permitido = uso.get("allowance")
        if isinstance(permitido, (int, float)) and not isinstance(permitido, bool):
            allowance.append(float(permitido))
        tokens = uso.get("tokens")
        if isinstance(tokens, Mapping):
            entrada = next((_entero(tokens.get(k)) for k in ("input", "input_tokens", "prompt_tokens")
                            if _entero(tokens.get(k)) is not None), None)
            salida = next((_entero(tokens.get(k)) for k in ("output", "output_tokens", "completion_tokens")
                           if _entero(tokens.get(k)) is not None), None)
            if entrada is not None:
                entradas.append(entrada)
            if salida is not None:
                salidas.append(salida)
    return {
        "llamadas_con_usage_opencode": con_usage,
        "list_cost_total": round(sum(list_cost), 9) if list_cost else None,
        "allowance_total": round(sum(allowance), 9) if allowance else None,
        "tokens_entrada": sum(entradas) if entradas else None,
        "tokens_salida": sum(salidas) if salidas else None,
    }


def _errores_por_clase(tareas: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    eventos: Counter[str] = Counter()
    afectadas: dict[str, set[str]] = {clase: set() for clase in CLASES_ERROR}
    for tarea in tareas:
        for error in tarea.get("errores") or []:
            clase = str(error.get("clase") or "")
            if clase not in CLASES_ERROR:
                continue
            eventos[clase] += 1
            afectadas[clase].add(str(tarea["id"]))
    salida: dict[str, Any] = {}
    for clase in CLASES_ERROR:
        ids = afectadas[clase]
        prop = proporcion_dict([str(t["id"]) in ids for t in tareas])
        salida[clase] = {"eventos": eventos[clase], "tareas_afectadas": len(ids), "tasa_tareas": prop}
    return salida


def _latencia_total(tareas: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    datos = [float(t["latencia_total_ms"]) for t in tareas if isinstance(t.get("latencia_total_ms"), (int, float))]
    resumen = _percentiles(datos)
    resumen["promedio"] = round(sum(datos) / len(datos), 3) if datos else None
    return resumen


def _metricas_modelo(tareas: Sequence[Mapping[str, Any]], modelo: str, presupuesto: Budget) -> dict[str, Any]:
    n = len(tareas)
    llamadas_modelo = [call for tarea in tareas for call in (tarea.get("llamadas_modelo") or [])]
    llamadas_servidor = [call for tarea in tareas for call in (tarea.get("llamadas_servidor") or [])]
    trayecto = [paso for tarea in tareas for paso in (tarea.get("trayectoria") or [])]
    tokens = _resumen_tokens(llamadas_modelo, n)
    costo = _resumen_costo(llamadas_modelo, n)
    costo_servidor = _resumen_costo(llamadas_servidor, n)
    if costo["usd_total"] is not None and (not llamadas_servidor or costo_servidor["usd_total"] is not None):
        combinado_usd: float | None = round(
            float(costo["usd_total"]) + float(costo_servidor["usd_total"] or 0.0), 9,
        )
    else:
        combinado_usd = None
    combinado_completo = bool(
        costo["completo"] and (not llamadas_servidor or costo_servidor["completo"])
    )
    errores_clase = _errores_por_clase(tareas)
    tasa_error = proporcion_dict([bool(t.get("errores")) for t in tareas])
    latencias_llamada = [call["latencia_ms"] for call in llamadas_modelo
                         if isinstance(call.get("latencia_ms"), (int, float))]
    latencias_herramienta = [paso["latencia_ms"] for paso in trayecto
                             if isinstance(paso.get("latencia_ms"), (int, float))]
    llamadas_por_tarea = [int(t.get("n_llamadas_herramientas") or 0) for t in tareas]
    por_categoria: dict[str, Any] = {}
    for categoria in CATEGORIAS:
        sub = [t for t in tareas if t.get("categoria") == categoria]
        if not sub:
            continue
        sub_modelo = [call for tarea in sub for call in (tarea.get("llamadas_modelo") or [])]
        sub_llamadas = [int(t.get("n_llamadas_herramientas") or 0) for t in sub]
        sub_tokens = _resumen_tokens(sub_modelo, len(sub))
        sub_costo = _resumen_costo(sub_modelo, len(sub))
        por_categoria[categoria] = {
            "n": len(sub),
            "seleccion_herramienta": proporcion_dict([bool(t["seleccion_herramienta"]) for t in sub]),
            "validez_argumentos": proporcion_dict([bool(t["validez_argumentos"]) for t in sub]),
            "exito": proporcion_dict([bool(t["exito"]) for t in sub]),
            "tasa_error": proporcion_dict([bool(t.get("errores")) for t in sub]),
            "errores_por_clase": _errores_por_clase(sub),
            "llamadas_herramientas": {
                "total": sum(sub_llamadas),
                "promedio_por_tarea": round(sum(sub_llamadas) / len(sub), 3) if sub else None,
            },
            "tokens": {
                "promedio_entrada_por_tarea": sub_tokens["promedio_entrada_por_tarea"],
                "promedio_salida_por_tarea": sub_tokens["promedio_salida_por_tarea"],
                "promedio_total_por_tarea": sub_tokens["promedio_total_por_tarea"],
            },
            "latencia_ms": _latencia_total(sub),
            "costo": sub_costo,
        }
    return {
        "modelo": modelo,
        "resumen": {
            "tareas": n,
            "seleccion_herramienta": proporcion_dict([bool(t["seleccion_herramienta"]) for t in tareas]),
            "validez_argumentos": proporcion_dict([bool(t["validez_argumentos"]) for t in tareas]),
            "exito": proporcion_dict([bool(t["exito"]) for t in tareas]),
            "tasa_error": tasa_error,
            "errores_por_clase": errores_clase,
            "llamadas_herramientas": {
                "total": sum(llamadas_por_tarea),
                "promedio_por_tarea": round(sum(llamadas_por_tarea) / n, 3) if n else None,
                "por_tarea": _percentiles([float(v) for v in llamadas_por_tarea]),
            },
            "llamadas_modelo": {
                "total": len(llamadas_modelo),
                "promedio_por_tarea": round(len(llamadas_modelo) / n, 3) if n else None,
            },
            "tokens": tokens,
            "usage_opencode": _resumen_usage_opencode(llamadas_modelo),
            "latencia_ms": _latencia_total(tareas),
            "latencia_llamada_modelo_ms": _percentiles(latencias_llamada),
            "latencia_herramienta_ms": _percentiles(latencias_herramienta),
            "costo": costo,
            "llamadas_servidor": {
                "total": len(llamadas_servidor),
                "tokens_entrada": _resumen_tokens(llamadas_servidor, n)["tokens_entrada"],
                "tokens_salida": _resumen_tokens(llamadas_servidor, n)["tokens_salida"],
                "tokens_total": _resumen_tokens(llamadas_servidor, n)["tokens_total"],
                "costo": costo_servidor,
                "por_modelo": dict(sorted(Counter(str(c.get("modelo") or "") for c in llamadas_servidor).items())),
            },
            "costo_combinado": {
                "usd_total": combinado_usd,
                "completo": combinado_completo,
                "agente_usd": costo["usd_total"],
                "servidor_usd": costo_servidor["usd_total"],
                "llamadas_sin_costo": int(costo["llamadas_sin_costo"]) + int(costo_servidor["llamadas_sin_costo"]),
            },
            "presupuesto": presupuesto.snapshot(),
        },
        "por_categoria": por_categoria,
        "tareas": list(tareas),
    }


def vista_plana_modelo(datos: Mapping[str, Any]) -> dict[str, Any]:
    """Vista plana derivada de un resultado de modelo para la página estática."""
    r = datos.get("resumen") or {}
    errores = r.get("errores_por_clase") or {}
    ll = r.get("llamadas_herramientas") or {}
    tok = r.get("tokens") or {}
    lat = r.get("latencia_ms") or {}
    costo = r.get("costo") or {}
    exito = r.get("exito") or {}
    plano: dict[str, Any] = {
        "n": r.get("tareas", 0),
        "aciertos": exito.get("aciertos"),
        "primaria": exito,
        "seleccion_herramienta": r.get("seleccion_herramienta"),
        "validez_argumentos": r.get("validez_argumentos"),
        "errores": r.get("tasa_error"),
        "errores_proveedor": (errores.get("proveedor") or {}).get("eventos", 0),
        "errores_protocolo": (errores.get("protocolo") or {}).get("eventos", 0),
        "errores_herramienta": (errores.get("herramienta") or {}).get("eventos", 0),
        "errores_modelo": (errores.get("modelo") or {}).get("eventos", 0),
        "llamadas": ll.get("total"),
        "llamadas_promedio": ll.get("promedio_por_tarea"),
        "latencia_p50_ms": lat.get("p50"),
        "latencia_p95_ms": lat.get("p95"),
        "costo_usd": costo.get("usd_total"),
    }
    for clave in ("tokens_entrada", "tokens_salida", "tokens_total"):
        if tok.get(clave) is not None:
            plano[clave] = tok[clave]
    for clave in ("n", "aciertos", "primaria", "seleccion_herramienta", "validez_argumentos", "errores",
                  "llamadas", "llamadas_promedio", "latencia_p50_ms", "latencia_p95_ms", "costo_usd"):
        if plano.get(clave) is None:
            plano.pop(clave, None)
    return plano


# ---------------------------------------------------------------------------
# Orquestación
# ---------------------------------------------------------------------------


def commit_actual(cwd: str | Path | None = None) -> dict[str, Any]:
    """Obtiene commit y limpieza del árbol Git sin fallar fuera de un repo."""
    import subprocess

    def correr(*args: str) -> str | None:
        try:
            proceso = subprocess.run(
                ["git", *args], cwd=str(cwd) if cwd else None, capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=15,
            )
        except (OSError, subprocess.SubprocessError):
            return None
        return proceso.stdout.strip() if proceso.returncode == 0 else None

    commit = correr("rev-parse", "HEAD")
    estado = correr("status", "--porcelain")
    return {"commit": commit, "arbol_limpio": None if estado is None else estado == ""}


def _banco_info(banco: Mapping[str, Any], banco_sha256: str | None) -> dict[str, Any]:
    casos = banco.get("casos") or []
    conteo = Counter(str(c.get("categoria") or "") for c in casos if isinstance(c, Mapping))
    return {
        "version": banco.get("version"),
        "fecha_utc": banco.get("fecha_utc"),
        "sha256": banco_sha256,
        "n": len(casos),
        "categorias": {c: conteo.get(c, 0) for c in CATEGORIAS if conteo.get(c, 0)},
    }


async def ejecutar_evaluacion(
    banco: Mapping[str, Any],
    modelos: Mapping[str, ClienteModelo],
    abrir_mcp: Callable[[], AbstractAsyncContextManager[Any]],
    *,
    proveedor: str = "opencode_go",
    opciones: OpcionesEval | None = None,
    tope_usd: float | None = None,
    banco_sha256: str | None = None,
    condiciones_extra: Mapping[str, Any] | None = None,
    presupuesto_limites: BudgetLimits | None = None,
) -> dict[str, Any]:
    """Ejecuta el banco con cada modelo y devuelve el JSON de resultados con métricas."""
    opciones = opciones or OpcionesEval()
    validar_banco_mcp(banco)
    casos = cast(list[dict[str, Any]], banco["casos"])
    limites = presupuesto_limites or BudgetLimits(max_usd=tope_usd)
    presupuesto = Budget(limites)
    resultados_modelos: dict[str, Any] = {}
    for nombre_modelo, cliente_modelo in modelos.items():
        if presupuesto.exceeded:
            resultados_modelos[nombre_modelo] = {
                "modelo": nombre_modelo, "estado": "incompleta",
                "motivo_estado": presupuesto.message(presupuesto.exceeded_reason or "presupuesto"),
                "tareas_omitidas": [str(c["id"]) for c in casos],
                "resumen": _metricas_modelo([], nombre_modelo, presupuesto)["resumen"],
                "por_categoria": {}, "tareas": [],
            }
            continue
        resultados_modelos[nombre_modelo] = await _ejecutar_modelo(
            nombre_modelo, cliente_modelo, abrir_mcp, casos, opciones, presupuesto,
        )
        cerrar = getattr(cliente_modelo, "close", None)
        if callable(cerrar):
            cerrar()
    git = commit_actual()
    condiciones: dict[str, Any] = {
        "modelos": list(modelos),
        "proveedor": proveedor,
        "max_llamadas_herramientas": opciones.max_llamadas,
        "max_tokens_por_respuesta": opciones.max_tokens,
        "timeout_tarea_s": opciones.timeout_tarea,
        "max_errores_consecutivos_proveedor": opciones.max_errores_consecutivos,
        "tope_usd": limites.max_usd,
        "tope_llamadas": limites.max_calls,
        "tope_tokens": limites.max_tokens,
        "tope_segundos": limites.max_seconds,
        "prompt_sistema_sha256": sha256(PROMPT_SISTEMA.encode("utf-8")).hexdigest(),
    }
    if condiciones_extra:
        condiciones.update(dict(condiciones_extra))
    estados = [datos.get("estado") for datos in resultados_modelos.values()]
    estado_global = "completa" if estados and all(e == "completa" for e in estados) else "incompleta"
    return {
        "version": "mcp-eval-v1",
        "fecha_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "commit": git["commit"],
        "arbol_limpio": git["arbol_limpio"],
        "proveedor": proveedor,
        "estado": estado_global,
        "modelos_solicitados": list(modelos),
        "banco": _banco_info(banco, banco_sha256),
        "condiciones": condiciones,
        "presupuesto": presupuesto.snapshot(),
        "modelos": resultados_modelos,
        "por_modelo": {nombre: vista_plana_modelo(datos) for nombre, datos in resultados_modelos.items()},
    }


# ---------------------------------------------------------------------------
# Reporte Markdown generado desde el JSON
# ---------------------------------------------------------------------------


def _celda(texto: Any) -> str:
    return " ".join(str(texto).split()).replace("|", "\\|")


def _num(valor: Any, decimales: int = 1) -> str:
    if valor is None:
        return "—"
    if isinstance(valor, bool):
        return "sí" if valor else "no"
    if isinstance(valor, (int, float)):
        texto = f"{float(valor):.{decimales}f}" if isinstance(valor, float) and not float(valor).is_integer() else str(
            int(valor) if isinstance(valor, float) and float(valor).is_integer() else valor
        )
        return texto.replace(".", ",")
    return str(valor)


def _intervalo_texto(prop: Mapping[str, Any]) -> str:
    if not prop or not prop.get("n"):
        return "—"
    intervalo = prop.get("intervalo")
    base = f"{prop.get('aciertos')}/{prop.get('n')} ({_num((prop.get('proporcion') or 0) * 100, 1)} %"
    if isinstance(intervalo, Mapping):
        inferior = _num((intervalo.get("inferior") or 0) * 100, 1)
        superior = _num((intervalo.get("superior") or 0) * 100, 1)
        return f"{base}; IC 95 % {inferior}–{superior})"
    return f"{base})"


def _costo_texto(costo: Mapping[str, Any], *, ingles: bool = False) -> str:
    if costo.get("usd_total") is None:
        return "not available" if ingles else "no disponible"
    if costo.get("completo"):
        return f"USD {_num(costo.get('usd_total'), 6)} ({'complete' if ingles else 'completo'})"
    return (
        f"USD {_num(costo.get('usd_total'), 6)} "
        f"({'lower bound; missing ' if ingles else 'cota inferior; faltan '}{costo.get('llamadas_sin_costo')})"
    )


def _si_no(valor: Any, *, ingles: bool = False) -> str:
    if valor is None:
        return "—"
    if ingles:
        return "yes" if valor else "no"
    return "sí" if valor else "no"


def _tabla_proporciones_modelos(modelos: Mapping[str, Any], *, ingles: bool = False) -> str:
    if ingles:
        encabezados = ["| Model | N | Tool selection | Argument validity | Task success | Error rate |",
                       "| --- | ---: | --- | --- | --- | --- |"]
    else:
        encabezados = ["| Modelo | N | Selección de herramienta | Validez de argumentos | Éxito de tarea | Tasa de error |",
                       "| --- | ---: | --- | --- | --- | --- |"]
    lineas = list(encabezados)
    for nombre, datos in modelos.items():
        r = datos.get("resumen") or {}
        lineas.append(
            f"| {_celda(nombre)} | {r.get('tareas', 0)} | {_intervalo_texto(r.get('seleccion_herramienta') or {})} | "
            f"{_intervalo_texto(r.get('validez_argumentos') or {})} | {_intervalo_texto(r.get('exito') or {})} | "
            f"{_intervalo_texto(r.get('tasa_error') or {})} |"
        )
    return "\n".join(lineas)


def _tabla_operativa_modelos(modelos: Mapping[str, Any], *, ingles: bool = False) -> str:
    if ingles:
        lineas = [
            "| Model | Avg tool calls | Avg model calls | Avg tokens in/out | Latency p50/p95 (ms) | Cost total USD | Avg cost USD/task |",
            "| --- | ---: | ---: | --- | --- | ---: | ---: |",
        ]
    else:
        lineas = [
            "| Modelo | Llamadas herram. prom. | Llamadas modelo prom. | Tokens in/out prom. | Latencia p50/p95 (ms) | Costo total USD | Costo prom. USD/tarea |",
            "| --- | ---: | ---: | --- | --- | ---: | ---: |",
        ]
    for nombre, datos in modelos.items():
        r = datos.get("resumen") or {}
        ll = r.get("llamadas_herramientas") or {}
        lm = r.get("llamadas_modelo") or {}
        tok = r.get("tokens") or {}
        lat = r.get("latencia_ms") or {}
        costo = r.get("costo") or {}
        lineas.append(
            f"| {_celda(nombre)} | {_num(ll.get('promedio_por_tarea'), 2)} | {_num(lm.get('promedio_por_tarea'), 2)} | "
            f"{_num(tok.get('promedio_entrada_por_tarea'), 1)}/{_num(tok.get('promedio_salida_por_tarea'), 1)} | "
            f"{_num(lat.get('p50'), 1)}/{_num(lat.get('p95'), 1)} | {_num(costo.get('usd_total'), 6)} | "
            f"{_num(costo.get('usd_promedio_por_tarea'), 6)} |"
        )
    return "\n".join(lineas)


def _tabla_categorias_modelo(datos: Mapping[str, Any], *, ingles: bool = False) -> str:
    if ingles:
        lineas = [
            "| Category | N | Tool selection | Argument validity | Task success | Avg calls | Tokens in/out avg | p50/p95 ms | Cost USD |",
            "| --- | ---: | --- | --- | --- | ---: | --- | --- | ---: |",
        ]
    else:
        lineas = [
            "| Categoría | N | Selección | Validez args | Éxito | Llamadas prom. | Tokens in/out prom. | Latencia p50/p95 (ms) | Costo USD |",
            "| --- | ---: | --- | --- | --- | ---: | --- | --- | ---: |",
        ]
    for categoria, cat in (datos.get("por_categoria") or {}).items():
        tok = cat.get("tokens") or {}
        lat = cat.get("latencia_ms") or {}
        costo = cat.get("costo") or {}
        lineas.append(
            f"| {_celda(categoria)} | {cat.get('n', 0)} | {_intervalo_texto(cat.get('seleccion_herramienta') or {})} | "
            f"{_intervalo_texto(cat.get('validez_argumentos') or {})} | {_intervalo_texto(cat.get('exito') or {})} | "
            f"{_num((cat.get('llamadas_herramientas') or {}).get('promedio_por_tarea'), 2)} | "
            f"{_num(tok.get('promedio_entrada_por_tarea'), 1)}/{_num(tok.get('promedio_salida_por_tarea'), 1)} | "
            f"{_num(lat.get('p50'), 1)}/{_num(lat.get('p95'), 1)} | {_num(costo.get('usd_total'), 6)} |"
        )
    return "\n".join(lineas)


def _tabla_errores_modelo(datos: Mapping[str, Any], *, ingles: bool = False) -> str:
    if ingles:
        lineas = ["| Error class | Events | Tasks affected | Task rate |", "| --- | ---: | ---: | --- |"]
    else:
        lineas = ["| Clase de error | Eventos | Tareas afectadas | Tasa de tareas |", "| --- | ---: | ---: | --- |"]
    for clase, info in (datos.get("resumen", {}).get("errores_por_clase") or {}).items():
        lineas.append(
            f"| {clase} | {info.get('eventos', 0)} | {info.get('tareas_afectadas', 0)} | "
            f"{_intervalo_texto(info.get('tasa_tareas') or {})} |"
        )
    return "\n".join(lineas)


def _ejemplos_seccion(modelos: Mapping[str, Any], *, ingles: bool = False) -> str:
    lineas: list[str] = []
    for nombre, datos in modelos.items():
        tareas = datos.get("tareas") or []
        pares = [("success", True), ("failure", False)] if ingles else [("éxito", True), ("fallo", False)]
        for etiqueta, deseado in pares:
            ejemplo = next((t for t in tareas if bool(t.get("exito")) == deseado), None)
            if ejemplo is None:
                lineas.append(f"- **{_celda(nombre)} — {etiqueta}:** "
                              + ("none." if ingles else "sin tareas."))
                continue
            pasos = []
            for paso in ejemplo.get("trayectoria") or []:
                estado_paso = "ok" if paso.get("ok") else f"error:{paso.get('error_clase')}"
                argumentos = json.dumps(paso.get("argumentos"), ensure_ascii=False).replace("\n", " ")
                if len(argumentos) > 140:
                    argumentos = argumentos[:139] + "…"
                pasos.append(
                    f"{paso.get('herramienta')}({argumentos}) → {estado_paso} ({_num(paso.get('latencia_ms'), 0)} ms)"
                )
            final = _celda(str(ejemplo.get("final") or ""))[:420]
            motivos = ", ".join((ejemplo.get("verificacion") or {}).get("motivos") or []) or ("none" if ingles else "ninguno")
            cabecera = (
                f"### {nombre} — {etiqueta}: {ejemplo.get('id')} ({ejemplo.get('categoria')})"
            )
            lineas.extend([
                cabecera,
                "",
                "- " + ("Trajectory" if ingles else "Trayectoria") + ": "
                + ("; ".join(pasos) if pasos else ("no tool calls" if ingles else "sin llamadas a herramientas")),
                f"- {('Final message excerpt' if ingles else 'Extracto del mensaje final')}: {final or '—'}",
                f"- {('Verification' if ingles else 'Verificación')}: "
                f"{'success' if ejemplo.get('exito') else 'failure'} ({'motives' if ingles else 'motivos'}: {motivos})",
                "",
            ])
    return "\n".join(lineas).rstrip() or ("No examples." if ingles else "Sin ejemplos.")


def _condiciones_lineas(reporte: Mapping[str, Any], *, ingles: bool = False) -> list[str]:
    c = reporte.get("condiciones") or {}
    b = reporte.get("banco") or {}
    if ingles:
        return [
            f"- **Date (UTC):** {reporte.get('fecha_utc')}",
            f"- **Commit:** {reporte.get('commit')} (clean tree: {_si_no(reporte.get('arbol_limpio'), ingles=True)})",
            f"- **Provider:** {reporte.get('proveedor')}",
            f"- **Models:** {', '.join(str(m) for m in reporte.get('modelos_solicitados') or [])}",
            f"- **Bank:** {b.get('version')} — N = {b.get('n')}; SHA-256 = `{b.get('sha256')}`; "
            f"categories = {json.dumps(b.get('categorias'), ensure_ascii=False)}",
            f"- **MCP server:** {c.get('mcp_transporte', 'stdio')}; alias = {c.get('indice_alias')}; "
            f"hybrid = {_si_no(c.get('hibrida'), ingles=True)}; MCP generation model = {c.get('mcp_generation_model')}; "
            f"index revision = {c.get('indice_revision')}",
            f"- **Limits:** max tool calls/task = {c.get('max_llamadas_herramientas')}; "
            f"max tokens/response = {c.get('max_tokens_por_respuesta')}; task timeout = {c.get('timeout_tarea_s')} s; "
            f"USD cap = {_num(c.get('tope_usd'), 6)}",
            f"- **System prompt SHA-256:** `{c.get('prompt_sistema_sha256')}`",
        ]
    return [
        f"- **Fecha (UTC):** {reporte.get('fecha_utc')}",
        f"- **Commit:** {reporte.get('commit')} (árbol limpio: {_si_no(reporte.get('arbol_limpio'))})",
        f"- **Proveedor:** {reporte.get('proveedor')}",
        f"- **Modelos:** {', '.join(str(m) for m in reporte.get('modelos_solicitados') or [])}",
        f"- **Banco:** {b.get('version')} — N = {b.get('n')}; SHA-256 = `{b.get('sha256')}`; "
        f"categorías = {json.dumps(b.get('categorias'), ensure_ascii=False)}",
        f"- **Servidor MCP:** transporte {c.get('mcp_transporte', 'stdio')}; alias = {c.get('indice_alias')}; "
        f"híbrida = {_num(c.get('hibrida'))}; modelo de generación del MCP = {c.get('mcp_generation_model')}; "
        f"revisión del índice = {c.get('indice_revision')}",
        f"- **Topes:** máximo de llamadas a herramientas por tarea = {c.get('max_llamadas_herramientas')}; "
        f"máximo de tokens por respuesta = {c.get('max_tokens_por_respuesta')}; tiempo máximo por tarea = "
        f"{c.get('timeout_tarea_s')} s; tope de gasto = USD {_num(c.get('tope_usd'), 6)}",
        f"- **SHA-256 del prompt de sistema:** `{c.get('prompt_sistema_sha256')}`",
    ]


def _seccion_operativa_modelo(datos: Mapping[str, Any], *, ingles: bool = False) -> str:
    r = datos.get("resumen") or {}
    tok = r.get("tokens") or {}
    uo = r.get("usage_opencode") or {}
    costo = r.get("costo") or {}
    srv = r.get("llamadas_servidor") or {}
    costo_srv = srv.get("costo") or {}
    comb = r.get("costo_combinado") or {}
    ll = r.get("llamadas_herramientas") or {}
    lat = r.get("latencia_ms") or {}
    if ingles:
        return "\n".join([
            f"- **Calls:** tool calls = {ll.get('total', 0)} (avg/task {_num(ll.get('promedio_por_tarea'), 2)}); "
            f"model calls = {r.get('llamadas_modelo', {}).get('total', 0)}.",
            f"- **Tokens (agent model calls):** input = {_num(tok.get('tokens_entrada'), 0)} "
            f"(avg/task {_num(tok.get('promedio_entrada_por_tarea'), 1)}); output = {_num(tok.get('tokens_salida'), 0)} "
            f"(avg/task {_num(tok.get('promedio_salida_por_tarea'), 1)}); total = {_num(tok.get('tokens_total'), 0)}; "
            f"calls with usage = {tok.get('llamadas_con_usage', 0)}/{tok.get('llamadas', 0)}.",
            f"- **usage.opencode:** calls with block = {uo.get('llamadas_con_usage_opencode', 0)}; "
            f"list_cost = {_num(uo.get('list_cost_total'), 6)}; allowance = {_num(uo.get('allowance_total'), 6)}; "
            f"tokens in = {_num(uo.get('tokens_entrada'), 0)}; tokens out = {_num(uo.get('tokens_salida'), 0)}.",
            f"- **Cost (agent calls, usage.opencode.list_cost):** {_costo_texto(costo, ingles=True)}; "
            f"avg/task = USD {_num(costo.get('usd_promedio_por_tarea'), 6)}.",
            f"- **MCP server provider calls captured from stderr logs:** {srv.get('total', 0)} "
            f"(by model: {json.dumps(srv.get('por_modelo') or {}, ensure_ascii=False)}); "
            f"tokens = {_num(srv.get('tokens_entrada'), 0)}/{_num(srv.get('tokens_salida'), 0)}; "
            f"cost = {_costo_texto(costo_srv, ingles=True)}.",
            f"- **Combined cost (agent + captured server calls):** {_costo_texto(comb, ingles=True)}.",
            f"- **Latency per task (ms):** p50 = {_num(lat.get('p50'), 1)}; p95 = {_num(lat.get('p95'), 1)}; "
            f"mean = {_num(lat.get('promedio'), 1)}; n = {lat.get('n', 0)}.",
        ])
    return "\n".join([
        f"- **Llamadas:** herramientas = {ll.get('total', 0)} (promedio/tarea {_num(ll.get('promedio_por_tarea'), 2)}); "
        f"modelo = {r.get('llamadas_modelo', {}).get('total', 0)}.",
        f"- **Tokens (llamadas del modelo agente):** entrada = {_num(tok.get('tokens_entrada'), 0)} "
        f"(prom./tarea {_num(tok.get('promedio_entrada_por_tarea'), 1)}); salida = {_num(tok.get('tokens_salida'), 0)} "
        f"(prom./tarea {_num(tok.get('promedio_salida_por_tarea'), 1)}); total = {_num(tok.get('tokens_total'), 0)}; "
        f"llamadas con usage = {tok.get('llamadas_con_usage', 0)}/{tok.get('llamadas', 0)}.",
        f"- **usage.opencode:** llamadas con bloque = {uo.get('llamadas_con_usage_opencode', 0)}; "
        f"list_cost = {_num(uo.get('list_cost_total'), 6)}; allowance = {_num(uo.get('allowance_total'), 6)}; "
        f"tokens entrada = {_num(uo.get('tokens_entrada'), 0)}; tokens salida = {_num(uo.get('tokens_salida'), 0)}.",
        f"- **Costo (llamadas del agente, usage.opencode.list_cost):** {_costo_texto(costo)}; "
        f"promedio/tarea = USD {_num(costo.get('usd_promedio_por_tarea'), 6)}.",
        f"- **Llamadas al proveedor dentro del servidor MCP capturadas de sus logs stderr:** {srv.get('total', 0)} "
        f"(por modelo: {json.dumps(srv.get('por_modelo') or {}, ensure_ascii=False)}); "
        f"tokens = {_num(srv.get('tokens_entrada'), 0)}/{_num(srv.get('tokens_salida'), 0)}; "
        f"costo = {_costo_texto(costo_srv)}.",
        f"- **Costo combinado (agente + llamadas del servidor capturadas):** {_costo_texto(comb)}.",
        f"- **Latencia por tarea (ms):** p50 = {_num(lat.get('p50'), 1)}; p95 = {_num(lat.get('p95'), 1)}; "
        f"promedio = {_num(lat.get('promedio'), 1)}; n = {lat.get('n', 0)}.",
    ])


def _limites_texto(reporte: Mapping[str, Any], *, ingles: bool = False) -> str:
    b = reporte.get("banco") or {}
    modelos = reporte.get("modelos") or {}
    n_modelos = len(modelos)
    lineas: list[str] = []
    for nombre, datos in modelos.items():
        if datos.get("estado") != "completa":
            if ingles:
                lineas.append(
                    f"- Model {nombre}: run state = {datos.get('estado')} ({datos.get('motivo_estado')}); "
                    f"omitted tasks = {len(datos.get('tareas_omitidas') or [])}."
                )
            else:
                lineas.append(
                    f"- Modelo {nombre}: estado de la corrida = {datos.get('estado')} ({datos.get('motivo_estado')}); "
                    f"tareas omitidas = {len(datos.get('tareas_omitidas') or [])}."
                )
    if ingles:
        lineas.extend([
            f"- N = {b.get('n')} tasks; {n_modelos} model(s); one single run per model without retries. With N this small "
            "the 95 % Wilson interval is wide and results are not conclusive.",
            "- The bank is published after the run as an open benchmark: it is not a blind holdout and does not prevent "
            "future overfitting; it is not an exhaustive benchmark of MCP tool use.",
            "- Each task is an independent single-turn conversation; there is no multi-turn memory evaluation.",
            "- Deterministic rules normalize accents/case and digit dots, accept configurable synonym sets for final "
            "messages, and check structured tool results; they do not replace a semantic judgment of answer quality.",
            "- Out-of-scope rules reject prohibited tools and check abstention signals; if the agent abstains without "
            "calling a tool, invention is only bounded by the listed signals and prohibited terms.",
            "- Insufficient-evidence rules rely on the server's validated answer (`responder_con_citas`) and on the "
            "missing-evidence terms in the response; a server-side invalid generation becomes an abstention and fails "
            "when it lacks the expected missing-evidence terms.",
            "- Cost in the main table comes from `usage.opencode.list_cost` of the agent model calls visible to the "
            "harness; server-side `responder_con_citas` provider calls are captured separately from MCP stderr logs "
            "when available and are not double-counted. Any missing cost is reported as unavailable or as a lower bound.",
            "- Latency per task includes MCP tool calls and model calls on the host; it is not a controlled network benchmark.",
        ])
    else:
        lineas.extend([
            f"- N = {b.get('n')} tareas; {n_modelos} modelo(s); una sola corrida por modelo y sin reintentos. Con N "
            "pequeña el IC 95 % de Wilson es amplio y el resultado no es concluyente.",
            "- El banco se publica después de la corrida como benchmark abierto: no es un holdout ciego ni impide el "
            "ajuste futuro; no es un benchmark exhaustivo de tool-use con MCP.",
            "- Cada tarea es una conversación independiente de un turno; no se evalúa memoria multiturno.",
            "- Las reglas deterministas normalizan acentos/mayúsculas y puntos entre dígitos, aceptan conjuntos de "
            "sinónimos configurables para el mensaje final y verifican resultados estructurados de herramientas; no "
            "sustituyen un juicio semántico de la calidad de la respuesta.",
            "- Las reglas de fuera de alcance rechazan herramientas prohibidas y buscan señales de abstención; si el "
            "agente se abstiene sin llamar a una herramienta, la invención solo queda acotada por las señales y los "
            "términos prohibidos listados.",
            "- Las reglas de insuficiencia dependen de la respuesta validada del servidor (`responder_con_citas`) y de "
            "los términos del faltante; una generación inválida del servidor se convierte en abstención y falla si no "
            "contiene los términos de faltante esperados.",
            "- El costo de la tabla principal sale de `usage.opencode.list_cost` de las llamadas al modelo agente "
            "visibles para el arnés; las llamadas al proveedor dentro de `responder_con_citas` se capturan aparte de "
            "los logs stderr del MCP cuando están disponibles y no se cuentan dos veces. Un costo faltante se informa "
            "como no disponible o como cota inferior.",
            "- La latencia por tarea incluye las llamadas a herramientas MCP y al modelo en el host; no es una medición "
            "de red controlada.",
        ])
    return "\n".join(lineas)


def generar_markdown_mcp(reporte: Mapping[str, Any]) -> str:
    """Genera el informe Markdown (español + English summary) desde el JSON de resultados."""
    if not isinstance(reporte, Mapping):
        raise ValueError("El reporte MCP debe ser un objeto JSON")
    modelos = reporte.get("modelos")
    if not isinstance(modelos, Mapping) or not modelos:
        raise ValueError("El reporte MCP debe contener 'modelos'")
    partes: list[str] = [
        "# Evaluación de tool-use de `rag-sin-mcp`",
        "_Informe generado desde el JSON de resultados; las tablas y los ejemplos no tienen números transcritos a mano._",
        "## Condiciones",
        "\n".join(_condiciones_lineas(reporte)),
    ]
    if reporte.get("proveedor") == "fake":
        partes.append(
            "> Corrida con modelo guionado/falso (sin red ni claves): valida el arnés y las métricas, no mide el "
            "rendimiento de modelos reales."
        )
    partes.extend([
        "## Resultados por modelo",
        _tabla_proporciones_modelos(modelos),
        "",
        _tabla_operativa_modelos(modelos),
        "## Resultados por modelo y categoría",
    ])
    for nombre, datos in modelos.items():
        partes.extend([
            f"### {nombre}",
            _tabla_categorias_modelo(datos),
            "#### Errores por clase",
            _tabla_errores_modelo(datos),
            "#### Tokens, latencia y costo",
            _seccion_operativa_modelo(datos),
        ])
    partes.extend([
        "## Ejemplos de trayectorias y fallos",
        _ejemplos_seccion(modelos),
        "## Límites",
        _limites_texto(reporte),
        "## English summary",
        "### Conditions",
        "\n".join(_condiciones_lineas(reporte, ingles=True)),
        "### Results by model",
        _tabla_proporciones_modelos(modelos, ingles=True),
        "",
        _tabla_operativa_modelos(modelos, ingles=True),
        "### Results by model and category",
    ])
    for nombre, datos in modelos.items():
        partes.extend([
            f"#### {nombre}",
            _tabla_categorias_modelo(datos, ingles=True),
            "##### Error classes",
            _tabla_errores_modelo(datos, ingles=True),
            "##### Tokens, latency and cost",
            _seccion_operativa_modelo(datos, ingles=True),
        ])
    partes.extend([
        "### Examples of trajectories and failures",
        _ejemplos_seccion(modelos, ingles=True),
        "### Limits",
        _limites_texto(reporte, ingles=True),
    ])
    return "\n\n".join(partes) + "\n"


@asynccontextmanager
async def abrir_mcp_en_memoria(servidor: Any):
    async with ClienteMCPEnMemoria(servidor) as cliente:
        yield cliente


__all__ = [
    "CATEGORIAS",
    "CLASES_ERROR",
    "HERRAMIENTAS",
    "MAX_LLAMADAS_DEFECTO",
    "MAX_TOKENS_DEFECTO",
    "PROMPT_SISTEMA",
    "TIMEOUT_TAREA_DEFECTO",
    "ClienteMCPEnMemoria",
    "ClienteMCPStdio",
    "ClienteModelo",
    "ClienteModeloOpenCodeGo",
    "ErrorModelo",
    "ErrorProtocolo",
    "ErrorProveedor",
    "LlamadaHerramienta",
    "ModeloGuionado",
    "OpcionesEval",
    "Paso",
    "RespuestaChat",
    "ResultadoHerramienta",
    "abrir_mcp_en_memoria",
    "coincide_minimos",
    "commit_actual",
    "evaluar_tarea",
    "ejecutar_evaluacion",
    "generar_markdown_mcp",
    "herramientas_para_openai",
    "normalizar_texto",
    "proporcion_dict",
    "sha256_archivo_normalizado",
    "validar_argumentos_herramienta",
    "validar_banco_mcp",
    "vista_plana_modelo",
]
