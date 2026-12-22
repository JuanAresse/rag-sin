"""Página estática de resultados generada desde los JSON publicados.

El módulo es puro y determinista: lee los JSON disponibles en ``docs/datos``
(holdout v4, corrida limpia v4, evaluación MCP y referencia histórica v3), el
análisis de calibración humana si existe y produce ``site/index.html``,
``site/style.css`` y ``site/datos.json``. La ausencia de un JSON se muestra
como «pendiente» sin romper; ningún número se escribe a mano y todo texto que
proviene de los JSON se escapa antes de entrar al HTML.
"""

from __future__ import annotations

import html
import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .estadistica import IntervaloConfianza
from .reporte import (
    NOMBRES_SECUNDARIAS_V4,
    formatear_intervalo,
    formatear_porcentaje,
    resumen_global,
    resumen_por_grupo,
)

ROOT = Path(__file__).resolve().parents[1]
DATOS_DIR = ROOT / "docs" / "datos"
SALIDA_DIR = ROOT / "site"
REPO_URL = "https://github.com/JuanAresse/rag-sin"
BLOB_URL = f"{REPO_URL}/blob/main"
TREE_URL = f"{REPO_URL}/tree/main"

HOLDOUT_V4 = "evaluacion-final-v4-sin.json"
LIMPIO_CANDIDATOS = (
    "evaluacion-limpia-confirmacion-v4-sin.json",
    "evaluacion-limpia-v4-sin.json",
)
MCP_ARCHIVO = "evaluacion-mcp-sin.json"
LEGACY_V3 = "evaluacion-final-v3-sin.json"
CALIBRACION_CANDIDATOS = (
    "docs/calibracion-humana-v4/analisis.json",
    "docs/datos/calibracion-humana-v4-sin.json",
    "docs/calibracion-humana-v4/analisis-v4.json",
)
WRITEUP_CANDIDATOS = (
    "docs/writeups/lo-que-aprendi-rompiendo-mi-eval.md",
    "docs/writeups/lo-que-aprendi-rompiendo-mi-eval-en.md",
)

ESQUEMA = "pagina-resultados-v4/1"
TITULO = "Resultados medidos — RAG del SIN"
DESCRIPCION = (
    "Resultados de evaluación reproducibles del asistente de normativa de Santa Fe "
    "(rag-sin), generados desde los JSON publicados en el repositorio."
)

ETIQUETAS_EN = {
    "holdout_v4": "Blind holdout v4",
    "limpio_v4": "Clean dev/regression run (open benchmark)",
}


# ---------------------------------------------------------------------------
# Lectura y normalización defensiva de JSON
# ---------------------------------------------------------------------------


def _leer_json_opcional(path: Path, descripcion: str) -> Any | None:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"No se pudo leer {descripcion} ({path}): {exc}") from exc


def _mapa(valor: Any) -> Mapping[str, Any]:
    return valor if isinstance(valor, Mapping) else {}


def _lista(valor: Any) -> list[Any]:
    return list(valor) if isinstance(valor, list) else []


def _texto_opcional(valor: Any) -> str | None:
    if isinstance(valor, str) and valor.strip():
        return valor
    return None


def _entero_opcional(valor: Any) -> int | None:
    if isinstance(valor, bool) or not isinstance(valor, int):
        return None
    return valor


def _numero_opcional(valor: Any) -> float | None:
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        return None
    return float(valor)


def _normalizar_intervalo(valor: Any, contexto: str) -> dict[str, float] | None:
    if valor is None:
        return None
    if not isinstance(valor, Mapping):
        raise ValueError(f"{contexto}: el intervalo debe ser un objeto JSON")
    inferior = _numero_opcional(valor.get("inferior"))
    superior = _numero_opcional(valor.get("superior"))
    if inferior is None or superior is None:
        raise ValueError(f"{contexto}: el intervalo requiere 'inferior' y 'superior' numéricos")
    if not 0.0 <= inferior <= superior <= 1.0:
        raise ValueError(f"{contexto}: el intervalo debe cumplir 0 <= inferior <= superior <= 1")
    return {"inferior": inferior, "superior": superior}


def _normalizar_proporcion(valor: Any, contexto: str) -> dict[str, Any] | None:
    if valor is None:
        return None
    if not isinstance(valor, Mapping):
        raise ValueError(f"{contexto}: la proporción debe ser un objeto JSON")
    n = valor.get("n")
    aciertos = valor.get("aciertos")
    if isinstance(n, bool) or not isinstance(n, int) or n < 0:
        raise ValueError(f"{contexto}: 'n' debe ser un entero >= 0")
    if isinstance(aciertos, bool) or not isinstance(aciertos, int) or not 0 <= aciertos <= n:
        raise ValueError(f"{contexto}: 'aciertos' debe ser un entero entre 0 y n")
    proporcion = _numero_opcional(valor.get("proporcion"))
    if valor.get("proporcion") is not None and proporcion is None:
        raise ValueError(f"{contexto}: 'proporcion' debe ser numérica o null")
    if proporcion is not None and not 0.0 <= proporcion <= 1.0:
        raise ValueError(f"{contexto}: 'proporcion' debe estar entre 0 y 1")
    if proporcion is None and n > 0:
        proporcion = aciertos / n
    intervalo = _normalizar_intervalo(valor.get("intervalo"), contexto)
    return {"n": n, "aciertos": aciertos, "proporcion": proporcion, "intervalo": intervalo}


def _normalizar_grupos(grupos: Any, contexto: str) -> dict[str, dict[str, Any]]:
    if grupos is None:
        return {}
    if not isinstance(grupos, Mapping):
        raise ValueError(f"{contexto}: debe ser un objeto JSON")
    normalizados: dict[str, dict[str, Any]] = {}
    for nombre, entrada in grupos.items():
        if not isinstance(entrada, Mapping):
            raise ValueError(f"{contexto}.{nombre}: cada grupo debe ser un objeto JSON")
        primaria = _normalizar_proporcion(entrada.get("primaria"), f"{contexto}.{nombre}.primaria")
        if primaria is None:
            raise ValueError(f"{contexto}.{nombre}: falta 'primaria'")
        normalizados[str(nombre)] = {"primaria": primaria}
    return normalizados


def _normalizar_modelo(valor: Any, fallback: Any = None) -> dict[str, Any] | None:
    if isinstance(valor, Mapping):
        modelo = _texto_opcional(valor.get("modelo")) or _texto_opcional(fallback)
        if modelo is None and not any(
            valor.get(campo) is not None
            for campo in ("familia", "proveedor", "prompt_sha256", "rubrica_version")
        ):
            return None
        return {
            "modelo": modelo,
            "familia": _texto_opcional(valor.get("familia")),
            "proveedor": _texto_opcional(valor.get("proveedor")),
            "prompt_sha256": _texto_opcional(valor.get("prompt_sha256")),
            "rubrica_version": _texto_opcional(valor.get("rubrica_version")),
        }
    modelo = _texto_opcional(fallback)
    if modelo is None:
        return None
    return {
        "modelo": modelo,
        "familia": None,
        "proveedor": None,
        "prompt_sha256": None,
        "rubrica_version": None,
    }


def _normalizar_escalares(valor: Any) -> dict[str, Any]:
    if not isinstance(valor, Mapping):
        return {}
    salida: dict[str, Any] = {}
    for clave in sorted(valor, key=str):
        item = valor[clave]
        if item is None or isinstance(item, (str, bool, int, float)):
            salida[str(clave)] = item
    return salida


def _normalizar_tokens(valor: Any) -> dict[str, Any] | None:
    if not isinstance(valor, Mapping):
        return None
    salida: dict[str, Any] = {}
    for etapa in ("generacion", "auditoria"):
        entrada = valor.get(etapa)
        if not isinstance(entrada, Mapping):
            continue
        salida[etapa] = {
            "llamadas": _entero_opcional(entrada.get("llamadas")),
            "tokens_entrada": _entero_opcional(entrada.get("tokens_entrada")),
            "tokens_salida": _entero_opcional(entrada.get("tokens_salida")),
            "tokens_total": _entero_opcional(entrada.get("tokens_total")),
            "promedio_por_caso": _numero_opcional(entrada.get("promedio_por_caso")),
        }
    return salida or None


def _normalizar_errores(valor: Any) -> list[dict[str, str]]:
    errores: list[dict[str, str]] = []
    for item in _lista(valor):
        if not isinstance(item, Mapping):
            continue
        errores.append({
            "id": str(item.get("id") if item.get("id") is not None else "—"),
            "etapa": str(item.get("etapa") if item.get("etapa") is not None else "—"),
            "clase": str(item.get("clase") if item.get("clase") is not None else "—"),
            "mensaje": str(item.get("mensaje") if item.get("mensaje") is not None else "—"),
        })
    return errores


def _normalizar_reporte_v4(datos: Any, archivo: str) -> dict[str, Any]:
    if not isinstance(datos, Mapping):
        raise ValueError(f"{archivo}: el reporte v4 debe ser un objeto JSON")
    resumen = datos.get("resumen")
    if not isinstance(resumen, Mapping):
        raise ValueError(f"{archivo}: el reporte v4 requiere un objeto 'resumen'")
    primaria = _normalizar_proporcion(resumen.get("primaria"), f"{archivo}.resumen.primaria")
    if primaria is None:
        raise ValueError(f"{archivo}: el reporte v4 requiere 'resumen.primaria'")
    secundarias_raw = _mapa(resumen.get("secundarias"))
    orden_secundarias = list(NOMBRES_SECUNDARIAS_V4) + sorted(
        set(secundarias_raw) - set(NOMBRES_SECUNDARIAS_V4)
    )
    secundarias: dict[str, dict[str, Any]] = {}
    for clave in orden_secundarias:
        if clave in secundarias_raw:
            normalizada = _normalizar_proporcion(
                secundarias_raw[clave], f"{archivo}.resumen.secundarias.{clave}"
            )
            if normalizada is not None:
                secundarias[clave] = normalizada

    tasa_raw = _mapa(resumen.get("tasa_error"))
    tasa_error = {
        "n": _entero_opcional(tasa_raw.get("n")),
        "eventos": _entero_opcional(tasa_raw.get("eventos")),
        "proporcion": _numero_opcional(tasa_raw.get("proporcion")),
        "intervalo": _normalizar_intervalo(
            tasa_raw.get("intervalo"), f"{archivo}.resumen.tasa_error"
        ),
    }
    latencia_raw = _mapa(resumen.get("latencia_api_ms"))
    latencia = {
        "n": _entero_opcional(latencia_raw.get("n")),
        "p50": _numero_opcional(latencia_raw.get("p50")),
        "p95": _numero_opcional(latencia_raw.get("p95")),
    }
    costo_raw = _mapa(resumen.get("costo"))
    costo = {
        "usd": _numero_opcional(costo_raw.get("usd")),
        "completo": costo_raw.get("completo") if isinstance(costo_raw.get("completo"), bool) else None,
        "cota_inferior": (
            costo_raw.get("cota_inferior")
            if isinstance(costo_raw.get("cota_inferior"), bool)
            else None
        ),
        "llamadas": _entero_opcional(costo_raw.get("llamadas")),
        "llamadas_sin_costo": _entero_opcional(costo_raw.get("llamadas_sin_costo")),
    }
    discrepancias_raw = _mapa(resumen.get("discrepancias_citas"))
    discrepancias = {
        "procedencia_incorrecta_total": _entero_opcional(
            discrepancias_raw.get("procedencia_incorrecta_total")
        ),
        "citas_incorrectas_indice_total": _entero_opcional(
            discrepancias_raw.get("citas_incorrectas_indice_total")
        ),
        "objetivo": _entero_opcional(discrepancias_raw.get("objetivo")),
    }
    llamadas_raw = _mapa(resumen.get("llamadas"))
    llamadas = {
        campo: _entero_opcional(llamadas_raw.get(campo))
        for campo in (
            "totales",
            "con_usage",
            "sin_usage",
            "con_costo",
            "sin_costo",
            "juez_intentos",
            "juez_reintentos",
            "juez_fallos",
        )
    }
    tarifas_raw = _mapa(datos.get("tarifas"))
    motivos = [str(motivo) for motivo in _lista(datos.get("motivos_degradada"))]
    return {
        "estado": "disponible",
        "archivo": archivo,
        "perfil": _texto_opcional(datos.get("perfil")),
        "primaria": primaria,
        "secundarias": secundarias,
        "por_grupo": _normalizar_grupos(datos.get("por_grupo"), f"{archivo}.por_grupo"),
        "por_categoria": _normalizar_grupos(datos.get("por_categoria"), f"{archivo}.por_categoria"),
        "por_resultado_esperado": _normalizar_grupos(
            datos.get("por_resultado_esperado"), f"{archivo}.por_resultado_esperado"
        ),
        "por_habilidad": _normalizar_grupos(datos.get("por_habilidad"), f"{archivo}.por_habilidad"),
        "condiciones": {
            "fecha_utc": _texto_opcional(datos.get("fecha_utc") or datos.get("inicio_utc")),
            "commit": _texto_opcional(datos.get("commit")),
            "commit_configuracion": _texto_opcional(datos.get("commit_configuracion")),
            "commit_corrida": _texto_opcional(datos.get("commit_corrida")),
            "proveedor": _texto_opcional(datos.get("proveedor")),
            "generador": _normalizar_modelo(datos.get("generador"), datos.get("modelo") or datos.get("generador")),
            "juez": _normalizar_modelo(datos.get("juez"), datos.get("auditor") or datos.get("juez")),
            "reintentos_juez": _entero_opcional(datos.get("reintentos_juez")),
            "workers": _entero_opcional(datos.get("workers")),
            "reanudaciones": _entero_opcional(datos.get("reanudaciones")),
            "coleccion": _texto_opcional(datos.get("coleccion")),
            "alias": _texto_opcional(datos.get("alias")),
            "revision_corpus": _texto_opcional(datos.get("revision_corpus")),
            "banco_sha256": _texto_opcional(datos.get("banco_sha256")),
            "preregistro_version": _entero_opcional(datos.get("preregistro_version")),
            "banco_n": _entero_opcional(datos.get("banco_n")),
            "version_banco": _entero_opcional(datos.get("version_banco")),
            "banco_expuesto": (
                datos.get("banco_expuesto") if isinstance(datos.get("banco_expuesto"), bool) else None
            ),
            "respondibles_expuestos": (
                datos.get("respondibles_expuestos")
                if isinstance(datos.get("respondibles_expuestos"), bool)
                else None
            ),
            "tarifas_fuente": _texto_opcional(tarifas_raw.get("fuente")),
            "tarifas_fecha": _texto_opcional(tarifas_raw.get("fecha")),
            "configuracion": _normalizar_escalares(datos.get("configuracion")),
        },
        "completa": datos.get("completa") if isinstance(datos.get("completa"), bool) else None,
        "degradada": bool(datos.get("degradada")),
        "motivos_degradada": motivos,
        "tasa_error": tasa_error,
        "latencia_api_ms": latencia,
        "tokens": _normalizar_tokens(resumen.get("tokens")),
        "costo": costo,
        "discrepancias_citas": discrepancias,
        "llamadas": llamadas,
        "errores": _normalizar_errores(datos.get("errores")),
    }


def _normalizar_proporcion_simple(valor: Any) -> dict[str, Any] | None:
    try:
        return _normalizar_proporcion(valor, "proporción")
    except ValueError:
        return None


def _evaluador_calibracion(calibracion: Mapping[str, Any]) -> str:
    valor = calibracion.get("evaluador")
    return valor.strip() if isinstance(valor, str) and valor.strip() else "no especificado"


def _evaluador_tipo_calibracion(calibracion: Mapping[str, Any]) -> str:
    valor = calibracion.get("evaluador_tipo")
    return valor if valor in ("persona", "agente_externo", "otro") else "otro"


def _evaluador_externo(calibracion: Mapping[str, Any]) -> bool:
    return _evaluador_tipo_calibracion(calibracion) == "agente_externo"


def _normalizar_calibracion(datos: Any, archivo: str) -> dict[str, Any]:
    if not isinstance(datos, Mapping):
        raise ValueError(f"{archivo}: el análisis de calibración debe ser un objeto JSON")
    resumen = datos.get("resumen")
    if not isinstance(resumen, Mapping):
        raise ValueError(f"{archivo}: el análisis de calibración requiere un objeto 'resumen'")
    kappa = _numero_opcional(resumen.get("kappa"))
    kappa_indefinido = resumen.get("kappa_indefinido")
    if not isinstance(kappa_indefinido, bool):
        kappa_indefinido = kappa is None
    desacuerdos = []
    for item in _lista(datos.get("desacuerdos")):
        if not isinstance(item, Mapping):
            continue
        desacuerdos.append({
            "id_ciego": str(item.get("id_ciego") if item.get("id_ciego") is not None else "—"),
            "veredicto_humano": str(
                item.get("veredicto_humano") if item.get("veredicto_humano") is not None else "—"
            ),
            "veredicto_juez": str(
                item.get("veredicto_juez") if item.get("veredicto_juez") is not None else "—"
            ),
            "resultado_esperado": str(
                item.get("resultado_esperado") if item.get("resultado_esperado") is not None else "—"
            ),
        })
    adjudicacion_raw = datos.get("adjudicacion")
    adjudicacion: dict[str, Any] | None = None
    if isinstance(adjudicacion_raw, Mapping):
        pendientes = adjudicacion_raw.get("pendientes")
        resumen_adj = _mapa(adjudicacion_raw.get("resumen_adjudicado"))
        adjudicacion = {
            "adjudicados": _entero_opcional(adjudicacion_raw.get("adjudicados")),
            "pendientes": len(pendientes) if isinstance(pendientes, list) else _entero_opcional(pendientes),
            "acuerdo_crudo": _numero_opcional(resumen_adj.get("acuerdo_crudo")),
            "kappa": _numero_opcional(resumen_adj.get("kappa")),
        }
    tipo_raw = datos.get("evaluador_tipo")
    return {
        "estado": "disponible",
        "archivo": archivo,
        "evaluador": _texto_opcional(datos.get("evaluador")),
        "evaluador_tipo": tipo_raw if tipo_raw in ("persona", "agente_externo", "otro") else "otro",
        "n": _entero_opcional(resumen.get("n")),
        "n_pares": _entero_opcional(resumen.get("n_pares")),
        "sin_juicio_juez": _entero_opcional(resumen.get("sin_juicio_juez")),
        "acuerdo_crudo": _numero_opcional(resumen.get("acuerdo_crudo")),
        "acuerdo_crudo_coincidencias": _entero_opcional(resumen.get("acuerdo_crudo_coincidencias")),
        "acuerdo_crudo_intervalo": _normalizar_intervalo(
            resumen.get("acuerdo_crudo_intervalo"), f"{archivo}.resumen.acuerdo_crudo_intervalo"
        ),
        "kappa": kappa,
        "kappa_indefinido": kappa_indefinido,
        "kappa_explicacion": _texto_opcional(resumen.get("kappa_explicacion")),
        "humano_correcta": _normalizar_proporcion_simple(resumen.get("humano_correcta")),
        "juez_correcta": _normalizar_proporcion_simple(resumen.get("juez_correcta")),
        "desacuerdos": desacuerdos,
        "adjudicacion": adjudicacion,
    }


_MCP_EXTRAS: tuple[tuple[str, str], ...] = (
    ("seleccion_herramienta", "Selección de herramienta"),
    ("precision_seleccion_herramienta", "Precisión de selección de herramienta"),
    ("validez_argumentos", "Validez de argumentos"),
    ("argumentos_validos", "Argumentos válidos"),
    ("errores", "Errores"),
    ("errores_protocolo", "Errores de protocolo"),
    ("errores_herramienta", "Errores de herramienta"),
    ("errores_modelo", "Errores de modelo"),
    ("llamadas", "Llamadas"),
    ("llamadas_promedio", "Llamadas promedio"),
    ("tokens_entrada", "Tokens de entrada"),
    ("tokens_salida", "Tokens de salida"),
    ("tokens_total", "Tokens totales"),
    ("latencia_p50_ms", "Latencia p50 (ms)"),
    ("latencia_p95_ms", "Latencia p95 (ms)"),
    ("costo_usd", "Costo (USD)"),
    ("costo_combinado_usd", "Costo combinado (USD)"),
)

_COSTOS_MCP = frozenset({"costo_usd", "costo_combinado_usd"})


def _normalizar_fila_mcp(
    nombre: str,
    entrada: Mapping[str, Any],
    resumen_extra: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    primaria: dict[str, Any] | None = None
    resumen = _mapa(entrada.get("resumen"))
    for candidato in (entrada.get("primaria"), resumen.get("primaria"), entrada.get("exito")):
        primaria = _normalizar_proporcion_simple(candidato)
        if primaria is not None:
            break
    if primaria is None:
        for clave in ("tasa_exito", "exito_tarea", "proporcion_exito", "proporcion"):
            valor = _numero_opcional(entrada.get(clave))
            if valor is None:
                continue
            n = next(
                (_entero_opcional(entrada.get(c)) for c in ("n", "casos", "tareas", "total")
                 if _entero_opcional(entrada.get(c)) is not None),
                None,
            )
            aciertos = next(
                (_entero_opcional(entrada.get(c)) for c in ("aciertos", "exitos", "tareas_exitosas")
                 if _entero_opcional(entrada.get(c)) is not None),
                None,
            )
            if n is not None and aciertos is None:
                aciertos = round(valor * n)
            if n is not None and aciertos is not None:
                primaria = {
                    "n": n,
                    "aciertos": aciertos,
                    "proporcion": None if n == 0 else aciertos / n,
                    "intervalo": None,
                }
            break
    extras: list[dict[str, Any]] = []
    for clave, etiqueta in _MCP_EXTRAS:
        if clave not in entrada:
            continue
        valor = entrada[clave]
        proporcion = _normalizar_proporcion_simple(valor)
        if proporcion is not None:
            extras.append({"clave": clave, "etiqueta": etiqueta, "tipo": "proporcion", "valor": proporcion})
        elif isinstance(valor, (str, bool, int, float)):
            tipo = "costo" if clave in _COSTOS_MCP and not isinstance(valor, bool) else "escalar"
            extras.append({"clave": clave, "etiqueta": etiqueta, "tipo": tipo, "valor": valor})
    if (
        "costo_combinado_usd" not in entrada
        and isinstance(resumen_extra, Mapping)
        and isinstance(resumen_extra.get("costo_combinado"), Mapping)
    ):
        usd_combinado = _numero_opcional(_mapa(resumen_extra.get("costo_combinado")).get("usd_total"))
        if usd_combinado is not None:
            extras.append({
                "clave": "costo_combinado_usd",
                "etiqueta": "Costo combinado (USD)",
                "tipo": "costo",
                "valor": usd_combinado,
            })
    return {"modelo": nombre, "primaria": primaria, "extras": extras}


def _normalizar_banco_mcp(valor: Any) -> dict[str, Any]:
    banco = _mapa(valor)
    categorias: dict[str, int] = {}
    for nombre, conteo in _mapa(banco.get("categorias")).items():
        entero = _entero_opcional(conteo)
        if entero is not None:
            categorias[str(nombre)] = entero
    normalizado = {
        "version": _texto_opcional(banco.get("version")),
        "n": _entero_opcional(banco.get("n")),
        "sha256": _texto_opcional(banco.get("sha256")),
        "categorias": categorias,
    }
    return normalizado if any(valor is not None for valor in normalizado.values()) or categorias else {}


def _normalizar_mcp(datos: Any, archivo: str) -> dict[str, Any]:
    if not isinstance(datos, Mapping):
        raise ValueError(f"{archivo}: la evaluación MCP debe ser un objeto JSON")
    condiciones: dict[str, Any] = {}
    for clave in ("fecha_utc", "commit", "proveedor", "estado"):
        valor = datos.get(clave)
        if isinstance(valor, (str, bool, int, float)):
            condiciones[clave] = valor
    candidatos: dict[str, Any] | None = None
    for clave in ("por_modelo", "modelos", "resultados_por_modelo"):
        valor = datos.get(clave)
        if isinstance(valor, Mapping) and any(isinstance(item, Mapping) for item in valor.values()):
            candidatos = dict(valor)
            break
    if candidatos is None:
        for clave in ("resultados", "modelos"):
            valor = datos.get(clave)
            if isinstance(valor, list) and any(isinstance(item, Mapping) for item in valor):
                candidatos = {}
                for indice, item in enumerate(valor):
                    if isinstance(item, Mapping):
                        nombre = (
                            _texto_opcional(item.get("modelo"))
                            or _texto_opcional(item.get("model"))
                            or _texto_opcional(item.get("nombre"))
                            or f"modelo-{indice + 1}"
                        )
                        candidatos[nombre] = item
                break
    if candidatos is None:
        resumen = _mapa(datos.get("resumen"))
        candidatos = {"Global": resumen} if resumen else {}
    resumenes_extra = {
        str(nombre): _mapa(entrada.get("resumen"))
        for nombre, entrada in _mapa(datos.get("modelos")).items()
        if isinstance(entrada, Mapping) and isinstance(entrada.get("resumen"), Mapping)
    }
    filas = [
        _normalizar_fila_mcp(str(nombre), entrada, resumenes_extra.get(str(nombre)))
        for nombre, entrada in candidatos.items()
        if isinstance(entrada, Mapping)
    ]
    if not filas:
        fila = _normalizar_fila_mcp("Global", datos)
        if fila["primaria"] is not None or fila["extras"]:
            filas.append(fila)
    return {
        "estado": "disponible",
        "archivo": archivo,
        "condiciones": condiciones,
        "banco": _normalizar_banco_mcp(datos.get("banco")),
        "filas": filas,
    }


def _normalizar_legacy_v3(datos: Any, archivo: str) -> dict[str, Any]:
    if not isinstance(datos, Mapping) or not isinstance(datos.get("casos"), list):
        raise ValueError(f"{archivo}: el reporte histórico v3 requiere una lista 'casos'")
    try:
        global_ = resumen_global(datos)
        grupos = resumen_por_grupo(datos)
    except ValueError as exc:
        raise ValueError(f"{archivo}: {exc}") from exc
    return {
        "estado": "disponible",
        "archivo": archivo,
        "primaria": _normalizar_proporcion({
            "n": global_.n,
            "aciertos": global_.aciertos,
            "proporcion": global_.proporcion,
            "intervalo": None if global_.intervalo is None else {
                "inferior": global_.intervalo.inferior,
                "superior": global_.intervalo.superior,
            },
        }, f"{archivo}.global"),
        "por_grupo": {
            nombre: {
                "primaria": _normalizar_proporcion({
                    "n": resumen.n,
                    "aciertos": resumen.aciertos,
                    "proporcion": resumen.proporcion,
                    "intervalo": None if resumen.intervalo is None else {
                        "inferior": resumen.intervalo.inferior,
                        "superior": resumen.intervalo.superior,
                    },
                }, f"{archivo}.{nombre}")
            }
            for nombre, resumen in grupos.items()
        },
    }


# ---------------------------------------------------------------------------
# Construcción del modelo de datos de la página
# ---------------------------------------------------------------------------


def _ruta_display(path: Path, raiz: Path) -> str:
    try:
        return path.resolve().relative_to(raiz.resolve()).as_posix()
    except ValueError:
        return path.name


def _enlace(etiqueta: str, url: str) -> dict[str, str]:
    return {"etiqueta": etiqueta, "url": url}


def _construir_enlaces(raiz: Path) -> list[dict[str, str]]:
    enlaces = [
        _enlace("Repositorio en GitHub", REPO_URL),
        _enlace("Informe v4 consolidado (Markdown)", f"{BLOB_URL}/docs/evaluacion-final-v4-sin.md"),
        _enlace(
            "Corrida limpia de confirmación (Markdown)",
            f"{BLOB_URL}/docs/evaluacion-limpia-confirmacion-v4-sin.md",
        ),
        _enlace(
            "Primera corrida limpia degradada (Markdown)",
            f"{BLOB_URL}/docs/evaluacion-limpia-v4-sin.md",
        ),
        _enlace("Evaluación de tool-use MCP (Markdown)", f"{BLOB_URL}/docs/evaluacion-mcp-sin.md"),
        _enlace("Bancos de evaluación abiertos", f"{BLOB_URL}/docs/evaluacion-bancos/README.md"),
        _enlace("Pre-registro holdout v4", f"{BLOB_URL}/docs/evaluacion-bancos/preregistro-v4.json"),
        _enlace("Guía de observabilidad", f"{BLOB_URL}/docs/observabilidad.md"),
        _enlace("Traza OTel de ejemplo (JSON)", f"{BLOB_URL}/docs/datos/traza-ejemplo-v4-sin.json"),
        _enlace("Traza OTel de ejemplo (PNG)", f"{BLOB_URL}/docs/traza-ejemplo-v4-sin.png"),
    ]
    for ruta in WRITEUP_CANDIDATOS:
        if (raiz / ruta).is_file():
            etiqueta = "Write-up (resumen EN)" if ruta.endswith("-en.md") else "Write-up (ES)"
            enlaces.append(_enlace(etiqueta, f"{BLOB_URL}/{ruta}"))
    if (raiz / "docs" / "release-notes-v4.0.0.md").is_file():
        enlaces.append(
            _enlace("Notas de release v4.0.0", f"{BLOB_URL}/docs/release-notes-v4.0.0.md")
        )
    if (raiz / "docs" / "calibracion-humana.md").is_file():
        enlaces.append(_enlace("Calibración con evaluador externo (guía)", f"{BLOB_URL}/docs/calibracion-humana.md"))
    return enlaces


def _seccion_pendiente(clave: str, titulo: str, descripcion: str, archivo: str, mensaje: str) -> dict[str, Any]:
    return {
        "clave": clave,
        "titulo": titulo,
        "descripcion": descripcion,
        "estado": "pendiente",
        "archivo": archivo,
        "mensaje": mensaje,
    }


def _construir_limites(
    reportes: Sequence[Mapping[str, Any]],
    calibracion: Mapping[str, Any],
    mcp: Mapping[str, Any],
) -> list[str]:
    limites = [
        (
            "Muestras pequeñas: los intervalos de confianza de Wilson al 95 % son amplios "
            "y los resultados no son concluyentes."
        ),
        (
            "El holdout v4 es un banco ciego de corrida única; tras la corrida se publica como "
            "benchmark abierto y cualquier medición posterior sobre él es una comparación expuesta."
        ),
        (
            "Los controles deterministas de procedencia de pasajes y de correspondencia exacta de "
            "citas con el índice se informan separados del juez semántico."
        ),
        (
            "El juez semántico es un modelo de otra familia con rúbrica propia; un error final del "
            "proveedor o del juez cuenta como error del caso y marca la corrida como degradada."
        ),
        (
            "El costo se informa como «no disponible» o como cota inferior cuando faltan llamadas "
            "con costo; nunca se estima a ciegas."
        ),
        (
            "Los bancos v1, v2 y v3 son un benchmark abierto de dev/regresión; la corrida v3 usó "
            "auto-juicio del mismo modelo y condiciones degradadas, por lo que se muestra solo como "
            "referencia histórica."
        ),
    ]
    reintentos = []
    for reporte in reportes:
        if reporte.get("estado") != "disponible":
            continue
        valor = _mapa(reporte.get("condiciones")).get("reintentos_juez")
        if isinstance(valor, int) and not isinstance(valor, bool):
            reintentos.append(valor)
    if reintentos:
        maximo = max(reintentos)
        if maximo > 0:
            limites.append(
                f"El juez puede reintentarse hasta {maximo} vez/veces por caso y solo ante salida "
                "inválida o desalineada; la respuesta evaluada nunca se regenera."
            )
        else:
            limites.append(
                "El juez se configura sin reintentos en la corrida publicada; la respuesta evaluada "
                "nunca se regenera."
            )
    if any(
        reporte.get("estado") == "disponible"
        and _mapa(reporte.get("condiciones")).get("proveedor") == "fake"
        for reporte in reportes
    ):
        limites.append(
            "Hay una corrida con proveedor falso determinista (sin red ni claves): no mide el "
            "rendimiento real de modelos."
        )
    if calibracion.get("estado") == "disponible":
        evaluador = _evaluador_calibracion(calibracion)
        tipo = _evaluador_tipo_calibracion(calibracion)
        if tipo == "agente_externo":
            nota = " (agente externo; no una persona)"
        elif tipo == "persona":
            nota = " (persona)"
        else:
            nota = ""
        limites.append(
            f"La calibración proviene de un evaluador ciego registrado como «{evaluador}»{nota}: la muestra "
            "es estratificada y no aleatoria simple, y un solo evaluador no permite estimar variabilidad "
            "inter-evaluador."
        )
    else:
        limites.append(
            "La calibración del juez con evaluador externo (muestra ciega de 40 respuestas del holdout) "
            "está pendiente (#23): todavía no hay acuerdo crudo ni κ juez–evaluador publicados."
        )
    if mcp.get("estado") == "pendiente":
        limites.append("La evaluación de tool-use del MCP todavía no está publicada.")
    return limites


def construir_datos_pagina(
    datos_dir: Path | str | None = None,
    *,
    calibracion_path: Path | str | None = None,
    mcp_path: Path | str | None = None,
    raiz: Path | str | None = None,
) -> dict[str, Any]:
    """Construye el diccionario determinista que alimenta HTML y ``datos.json``."""

    raiz_path = Path(raiz) if raiz is not None else ROOT
    datos_path = Path(datos_dir) if datos_dir is not None else raiz_path / "docs" / "datos"

    holdout_path = datos_path / HOLDOUT_V4
    datos_holdout = _leer_json_opcional(holdout_path, "el reporte del holdout v4")
    if datos_holdout is None:
        reporte_holdout = _seccion_pendiente(
            "holdout_v4",
            "Holdout ciego v4",
            "Corrida única pre-registrada sobre el banco holdout ciego v4: casos nuevos "
            "anotados contra la instantánea cerrada antes de correr.",
            _ruta_display(holdout_path, raiz_path),
            "Pendiente: la corrida única del holdout v4 todavía no está publicada.",
        )
    else:
        reporte_holdout = {
            "clave": "holdout_v4",
            "titulo": "Holdout ciego v4",
            "descripcion": (
                "Corrida única pre-registrada sobre el banco holdout ciego v4: casos nuevos "
                "anotados contra la instantánea cerrada antes de correr. El banco se publica "
                "después de la corrida como benchmark abierto."
            ),
            **_normalizar_reporte_v4(datos_holdout, _ruta_display(holdout_path, raiz_path)),
        }

    limpio_path = next(
        (datos_path / nombre for nombre in LIMPIO_CANDIDATOS if (datos_path / nombre).is_file()),
        datos_path / LIMPIO_CANDIDATOS[0],
    )
    datos_limpio = _leer_json_opcional(limpio_path, "el reporte de la corrida limpia v4")
    if datos_limpio is None:
        reporte_limpio = _seccion_pendiente(
            "limpio_v4",
            "Corrida limpia dev/regresión",
            "Corrida en condiciones normales sobre el banco abierto de dev/regresión "
            "(regresiones históricas, respondibles v2 e insuficiencias v3).",
            _ruta_display(limpio_path, raiz_path),
            "Pendiente: la corrida limpia v4 todavía no está publicada.",
        )
    else:
        reporte_limpio = {
            "clave": "limpio_v4",
            "titulo": "Corrida limpia dev/regresión",
            "descripcion": (
                "Corrida del perfil limpio sobre el banco abierto de dev/regresión "
                "(regresiones históricas, respondibles v2 e insuficiencias v3). "
                "Es una comparación expuesta, no un holdout ciego; si terminó degradada, "
                "sus cifras no se presentan como condiciones normales."
            ),
            **_normalizar_reporte_v4(datos_limpio, _ruta_display(limpio_path, raiz_path)),
        }

    mcp_destino = Path(mcp_path) if mcp_path is not None else datos_path / MCP_ARCHIVO
    datos_mcp = _leer_json_opcional(mcp_destino, "la evaluación MCP")
    if datos_mcp is None:
        evaluacion_mcp: dict[str, Any] = {
            "estado": "pendiente",
            "archivo": _ruta_display(mcp_destino, raiz_path),
            "mensaje": "Pendiente de evaluación MCP (#24).",
        }
    else:
        evaluacion_mcp = _normalizar_mcp(datos_mcp, _ruta_display(mcp_destino, raiz_path))

    if calibracion_path is not None:
        calibracion_destino = Path(calibracion_path)
    else:
        calibracion_destino = next(
            (raiz_path / ruta for ruta in CALIBRACION_CANDIDATOS if (raiz_path / ruta).is_file()),
            raiz_path / CALIBRACION_CANDIDATOS[0],
        )
    datos_calibracion = _leer_json_opcional(calibracion_destino, "el análisis de calibración humana")
    if datos_calibracion is None:
        calibracion: dict[str, Any] = {
            "estado": "pendiente",
            "archivo": _ruta_display(calibracion_destino, raiz_path),
            "mensaje": "Pendiente de calibración con evaluador externo (#23).",
        }
    else:
        calibracion = _normalizar_calibracion(
            datos_calibracion, _ruta_display(calibracion_destino, raiz_path)
        )

    legacy_path = datos_path / LEGACY_V3
    datos_legacy = _leer_json_opcional(legacy_path, "el reporte histórico v3")
    if datos_legacy is None:
        legacy: dict[str, Any] = {
            "estado": "pendiente",
            "archivo": _ruta_display(legacy_path, raiz_path),
            "mensaje": "Pendiente: no se encontró el reporte histórico v3.",
        }
    else:
        legacy = _normalizar_legacy_v3(datos_legacy, _ruta_display(legacy_path, raiz_path))

    reportes = [reporte_holdout, reporte_limpio]
    return {
        "esquema": ESQUEMA,
        "titulo": TITULO,
        "descripcion": DESCRIPCION,
        "generado_por": "rag_sin.pagina",
        "enlaces": _construir_enlaces(raiz_path),
        "reportes": reportes,
        "calibracion": calibracion,
        "mcp": evaluacion_mcp,
        "legacy_v3": legacy,
        "limites": _construir_limites(reportes, calibracion, evaluacion_mcp),
    }


# ---------------------------------------------------------------------------
# Formato y render HTML
# ---------------------------------------------------------------------------


def _esc(valor: Any) -> str:
    return html.escape(str(valor), quote=True)


def _es_url_segura(url: str) -> bool:
    return url.startswith(("https://", "http://", "#"))


def _enlace_html(etiqueta: str, url: str) -> str:
    if not _es_url_segura(url):
        return _esc(etiqueta)
    return f'<a href="{_esc(url)}">{_esc(etiqueta)}</a>'


def _formatear_entero(valor: Any) -> str:
    if isinstance(valor, bool) or not isinstance(valor, int):
        return "—"
    return f"{valor:,}".replace(",", ".")


def _formatear_decimal(valor: Any, decimales: int = 1) -> str:
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        return "—"
    texto = f"{float(valor):,.{decimales}f}"
    return texto.replace(",", "_").replace(".", ",").replace("_", ".")


def _formatear_pct(valor: Any) -> str:
    numero = _numero_opcional(valor)
    return formatear_porcentaje(numero)


def _formatear_intervalo_dict(intervalo: Any) -> str:
    if not isinstance(intervalo, Mapping):
        return "—"
    inferior = _numero_opcional(intervalo.get("inferior"))
    superior = _numero_opcional(intervalo.get("superior"))
    if inferior is None or superior is None:
        return "—"
    return formatear_intervalo(IntervaloConfianza(inferior, superior))


def _formatear_ms(valor: Any) -> str:
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        return "—"
    return f"{_formatear_decimal(valor, 1)} ms"


def _formatear_costo(costo: Any) -> str:
    datos = _mapa(costo)
    usd = _numero_opcional(datos.get("usd"))
    llamadas = _entero_opcional(datos.get("llamadas"))
    if usd is None or llamadas == 0:
        return "no disponible"
    monto = f"USD {_formatear_decimal(usd, 6)}"
    if datos.get("completo") is True:
        return f"{monto} (completo)"
    sin_costo = _entero_opcional(datos.get("llamadas_sin_costo"))
    detalle = f"faltan costos en {sin_costo} llamada(s)" if sin_costo is not None else "costo incompleto"
    return f"{monto} como cota inferior ({detalle})"


def _celdas_proporcion(proporcion: Mapping[str, Any]) -> tuple[str, str, str, str]:
    return (
        _esc(_formatear_entero(proporcion.get("n"))),
        _esc(_formatear_entero(proporcion.get("aciertos"))),
        _esc(_formatear_pct(proporcion.get("proporcion"))),
        _esc(_formatear_intervalo_dict(proporcion.get("intervalo"))),
    )


def _tabla_proporciones(
    filas: Sequence[tuple[str, Mapping[str, Any] | None]],
    columna: str = "Ámbito",
    *,
    encabezado_aciertos: str = "Aciertos",
) -> str:
    partes = [
        '<div class="tabla-scroll"><table>',
        "<thead><tr>",
        f'<th scope="col">{_esc(columna)}</th>',
        '<th scope="col" class="num">N</th>',
        f'<th scope="col" class="num">{_esc(encabezado_aciertos)}</th>',
        '<th scope="col" class="num">Proporción</th>',
        '<th scope="col" class="num">IC 95 % (Wilson)</th>',
        "</tr></thead>",
        "<tbody>",
    ]
    for nombre, proporcion in filas:
        datos = _mapa(proporcion)
        n, aciertos, prop, intervalo = _celdas_proporcion(datos)
        partes.append(
            f'<tr><th scope="row">{_esc(nombre)}</th><td class="num">{n}</td>'
            f'<td class="num">{aciertos}</td><td class="num">{prop}</td>'
            f'<td class="num">{intervalo}</td></tr>'
        )
    partes.extend(["</tbody>", "</table></div>"])
    return "".join(partes)


def _tabla_generica(cabeceras: Sequence[str], filas: Iterable[Sequence[str]]) -> str:
    partes = ['<div class="tabla-scroll"><table>', "<thead><tr>"]
    for indice, cabecera in enumerate(cabeceras):
        clase = ' class="num"' if indice > 0 and cabecera in {"N", "Aciertos"} else ""
        partes.append(f'<th scope="col"{clase}>{_esc(cabecera)}</th>')
    partes.extend(["</tr></thead>", "<tbody>"])
    for fila in filas:
        celdas = []
        for indice, celda in enumerate(fila):
            if indice == 0:
                celdas.append(f'<th scope="row">{_esc(celda)}</th>')
            else:
                celdas.append(f"<td>{_esc(celda)}</td>")
        partes.append("<tr>" + "".join(celdas) + "</tr>")
    partes.extend(["</tbody>", "</table></div>"])
    return "".join(partes)


def _bloque_modelo(etiqueta: str, modelo: Any) -> str:
    datos = _mapa(modelo)
    if not datos:
        return ""
    nombre = _texto_opcional(datos.get("modelo")) or "—"
    detalles: list[str] = []
    if datos.get("familia"):
        detalles.append(f"familia {datos.get('familia')}")
    if datos.get("rubrica_version"):
        detalles.append(f"rúbrica {datos.get('rubrica_version')}")
    if datos.get("proveedor"):
        detalles.append(f"proveedor {datos.get('proveedor')}")
    texto = _esc(nombre)
    if detalles:
        texto += " (" + _esc("; ".join(str(d) for d in detalles)) + ")"
    return f"<dt>{_esc(etiqueta)}</dt><dd>{texto}</dd>"


def _render_condiciones(reporte: Mapping[str, Any]) -> str:
    condiciones = _mapa(reporte.get("condiciones"))
    filas: list[str] = []
    fecha = condiciones.get("fecha_utc")
    if fecha:
        filas.append(f"<dt>Fecha UTC</dt><dd>{_esc(fecha)}</dd>")
    commit_config = condiciones.get("commit_configuracion")
    commit_corrida = condiciones.get("commit_corrida") or condiciones.get("commit")
    if commit_config or commit_corrida:
        if commit_config:
            filas.append(f"<dt>Commit de configuración</dt><dd><code>{_esc(commit_config)}</code></dd>")
        if commit_corrida:
            filas.append(f"<dt>Commit de corrida</dt><dd><code>{_esc(commit_corrida)}</code></dd>")
    elif condiciones.get("commit"):
        filas.append(f"<dt>Commit</dt><dd><code>{_esc(condiciones.get('commit'))}</code></dd>")
    proveedor = condiciones.get("proveedor")
    if proveedor:
        filas.append(f"<dt>Proveedor</dt><dd>{_esc(proveedor)}</dd>")
    filas.append(_bloque_modelo("Generador", condiciones.get("generador")))
    filas.append(_bloque_modelo("Juez", condiciones.get("juez")))
    reintentos = condiciones.get("reintentos_juez")
    if reintentos is not None:
        filas.append(f"<dt>Reintentos del juez</dt><dd>{_esc(_formatear_entero(reintentos))}</dd>")
    workers = condiciones.get("workers")
    if workers is not None:
        filas.append(f"<dt>Workers</dt><dd>{_esc(_formatear_entero(workers))}</dd>")
    reanudaciones = condiciones.get("reanudaciones")
    if reanudaciones is not None:
        filas.append(f"<dt>Reanudaciones</dt><dd>{_esc(_formatear_entero(reanudaciones))}</dd>")
    coleccion = condiciones.get("coleccion")
    if coleccion:
        filas.append(f"<dt>Colección</dt><dd><code>{_esc(coleccion)}</code></dd>")
    revision = condiciones.get("revision_corpus")
    if revision:
        filas.append(f"<dt>Revisión de corpus</dt><dd><code>{_esc(revision)}</code></dd>")
    if condiciones.get("banco_sha256"):
        filas.append(
            f"<dt>SHA-256 del banco</dt><dd><code class=\"hash\">{_esc(condiciones.get('banco_sha256'))}</code></dd>"
        )
    if condiciones.get("preregistro_version") is not None:
        filas.append(
            f"<dt>Versión del pre-registro</dt><dd>{_esc(_formatear_entero(condiciones.get('preregistro_version')))}</dd>"
        )
    if condiciones.get("banco_n") is not None:
        filas.append(f"<dt>Casos del banco</dt><dd>{_esc(_formatear_entero(condiciones.get('banco_n')))}</dd>")
    if condiciones.get("version_banco") is not None:
        filas.append(
            f"<dt>Versión de banco</dt><dd>{_esc(_formatear_entero(condiciones.get('version_banco')))}</dd>"
        )
    for campo, etiqueta in (
        ("banco_expuesto", "Banco expuesto"),
        ("respondibles_expuestos", "Respondibles expuestos"),
    ):
        if isinstance(condiciones.get(campo), bool):
            filas.append(f"<dt>{etiqueta}</dt><dd>{'sí' if condiciones[campo] else 'no'}</dd>")
    if condiciones.get("tarifas_fuente") or condiciones.get("tarifas_fecha"):
        fuente = condiciones.get("tarifas_fuente") or "—"
        fecha_tarifa = condiciones.get("tarifas_fecha") or "—"
        filas.append(f"<dt>Tarifas</dt><dd>{_esc(fuente)} ({_esc(fecha_tarifa)})</dd>")
    configuracion = _mapa(condiciones.get("configuracion"))
    if configuracion:
        texto = ", ".join(f"{clave}={valor}" for clave, valor in configuracion.items())
        filas.append(f"<dt>Configuración</dt><dd><code>{_esc(texto)}</code></dd>")
    contenido = "".join(fila for fila in filas if fila)
    return f'<dl class="condiciones">{contenido}</dl>'


def _render_operativa(reporte: Mapping[str, Any]) -> str:
    tasa = _mapa(reporte.get("tasa_error"))
    latencia = _mapa(reporte.get("latencia_api_ms"))
    costo = _mapa(reporte.get("costo"))
    tokens = _mapa(reporte.get("tokens"))
    discrepancias = _mapa(reporte.get("discrepancias_citas"))
    llamadas = _mapa(reporte.get("llamadas"))
    filas: list[str] = []

    eventos = tasa.get("eventos")
    n_tasa = tasa.get("n")
    if _entero_opcional(eventos) is not None and _entero_opcional(n_tasa) is not None:
        texto_tasa = (
            f"{_formatear_entero(eventos)}/{_formatear_entero(n_tasa)} "
            f"({_formatear_pct(tasa.get('proporcion'))}"
        )
        if tasa.get("intervalo"):
            texto_tasa += f"; IC 95 % {_formatear_intervalo_dict(tasa.get('intervalo'))}"
        texto_tasa += ")"
        filas.append(f"<dt>Tasa de error</dt><dd>{_esc(texto_tasa)}</dd>")
    p50 = latencia.get("p50")
    p95 = latencia.get("p95")
    if _numero_opcional(p50) is not None or _numero_opcional(p95) is not None:
        texto_latencia = (
            f"p50 = {_formatear_ms(p50)}; p95 = {_formatear_ms(p95)}"
            f"; n = {_formatear_entero(latencia.get('n'))} (HTTP 200)"
        )
        filas.append(f"<dt>Latencia API</dt><dd>{_esc(texto_latencia)}</dd>")
    else:
        filas.append("<dt>Latencia API</dt><dd>no disponible</dd>")
    for etapa, etiqueta in (("generacion", "Tokens de generación"), ("auditoria", "Tokens de auditoría")):
        datos_tokens = _mapa(tokens.get(etapa))
        if datos_tokens:
            texto_tokens = (
                f"total = {_formatear_entero(datos_tokens.get('tokens_total'))}; "
                f"entrada = {_formatear_entero(datos_tokens.get('tokens_entrada'))}; "
                f"salida = {_formatear_entero(datos_tokens.get('tokens_salida'))}; "
                f"llamadas = {_formatear_entero(datos_tokens.get('llamadas'))}"
            )
            filas.append(f"<dt>{etiqueta}</dt><dd>{_esc(texto_tokens)}</dd>")
    filas.append(f"<dt>Costo</dt><dd>{_esc(_formatear_costo(costo))}</dd>")
    if any(
        _entero_opcional(discrepancias.get(campo)) is not None
        for campo in ("procedencia_incorrecta_total", "citas_incorrectas_indice_total")
    ):
        texto_discrepancias = (
            f"procedencia incorrecta = {_formatear_entero(discrepancias.get('procedencia_incorrecta_total'))}; "
            f"citas incorrectas contra el índice = "
            f"{_formatear_entero(discrepancias.get('citas_incorrectas_indice_total'))}"
        )
        objetivo = _entero_opcional(discrepancias.get("objetivo"))
        if objetivo is not None:
            texto_discrepancias += f" (objetivo {_formatear_entero(objetivo)})"
        filas.append(f"<dt>Discrepancias de citas</dt><dd>{_esc(texto_discrepancias)}</dd>")
    if _entero_opcional(llamadas.get("totales")) is not None:
        texto_llamadas = (
            f"totales = {_formatear_entero(llamadas.get('totales'))}; "
            f"con usage = {_formatear_entero(llamadas.get('con_usage'))}; "
            f"sin usage = {_formatear_entero(llamadas.get('sin_usage'))}; "
            f"sin costo = {_formatear_entero(llamadas.get('sin_costo'))}"
        )
        filas.append(f"<dt>Llamadas</dt><dd>{_esc(texto_llamadas)}</dd>")
    if _entero_opcional(llamadas.get("juez_intentos")) is not None:
        texto_juez = (
            f"intentos = {_formatear_entero(llamadas.get('juez_intentos'))}; "
            f"reintentos = {_formatear_entero(llamadas.get('juez_reintentos'))}; "
            f"fallos = {_formatear_entero(llamadas.get('juez_fallos'))}"
        )
        filas.append(f"<dt>Juez (intentos)</dt><dd>{_esc(texto_juez)}</dd>")
    return f'<dl class="operativa">{"".join(filas)}</dl>'


def _render_desgloses(reporte: Mapping[str, Any]) -> str:
    bloques: list[str] = []
    desgloses = (
        ("por_grupo", "Por grupo"),
        ("por_categoria", "Por categoría SIN"),
        ("por_resultado_esperado", "Por resultado esperado"),
        ("por_habilidad", "Por habilidad"),
    )
    for clave, titulo in desgloses:
        grupos = _mapa(reporte.get(clave))
        if not grupos:
            continue
        filas = [
            (nombre, _mapa(entrada).get("primaria"))
            for nombre, entrada in grupos.items()
        ]
        bloques.append(
            f'<h4>{_esc(titulo)}</h4>'
            + _tabla_proporciones(filas, columna=titulo.removeprefix("Por "))
        )
    return "".join(bloques)


def _render_errores(reporte: Mapping[str, Any]) -> str:
    errores = _lista(reporte.get("errores"))
    if not errores:
        return "<p>Sin errores por caso.</p>"
    filas = [
        [
            str(error.get("id", "—")),
            str(error.get("etapa", "—")),
            str(error.get("clase", "—")),
            str(error.get("mensaje", "—")),
        ]
        for error in errores
        if isinstance(error, Mapping)
    ]
    return _tabla_generica(["ID", "Etapa", "Clase", "Mensaje"], filas)


def _render_reporte(reporte: Mapping[str, Any]) -> str:
    clave = str(reporte.get("clave", "reporte"))
    titulo = str(reporte.get("titulo", clave))
    descripcion = str(reporte.get("descripcion", ""))
    archivo = str(reporte.get("archivo", ""))
    partes = [f'<section id="{_esc(clave)}" class="reporte">', f"<h2>{_esc(titulo)}"]
    if reporte.get("estado") == "pendiente":
        partes.append('<span class="badge badge-pendiente">pendiente</span></h2>')
        partes.append(f'<p class="descripcion">{_esc(descripcion)}</p>')
        partes.append(f'<p class="pendiente">{_esc(reporte.get("mensaje", "Pendiente."))}</p>')
        if archivo:
            partes.append(f'<p class="fuente">Archivo esperado: <code>{_esc(archivo)}</code></p>')
        partes.append("</section>")
        return "".join(partes)
    degradada = bool(reporte.get("degradada"))
    if degradada:
        partes.append('<span class="badge badge-degradada">degradada</span></h2>')
    else:
        partes.append('<span class="badge badge-valida">válida</span></h2>')
    partes.append(f'<p class="descripcion">{_esc(descripcion)}</p>')
    url_json = f"{BLOB_URL}/{archivo}"
    fuente = f'<p class="fuente">Fuente: <a href="{_esc(url_json)}"><code>{_esc(archivo)}</code></a></p>'
    partes.append(fuente)
    if degradada:
        motivos = [str(motivo) for motivo in _lista(reporte.get("motivos_degradada"))]
        detalle = "; ".join(motivos) if motivos else "sin motivos registrados"
        partes.append(
            f'<p class="aviso aviso-degradada">Corrida degradada: {_esc(detalle)}.</p>'
        )
    partes.append("<h3>Condiciones</h3>")
    partes.append(_render_condiciones(reporte))
    partes.append("<h3>Resultado global (métrica primaria)</h3>")
    partes.append(
        _tabla_proporciones(
            [("Global (juez independiente: correcta / N)", _mapa(reporte.get("primaria")))],
            columna="Ámbito",
        )
    )
    secundarias = _mapa(reporte.get("secundarias"))
    if secundarias:
        filas = [
            (NOMBRES_SECUNDARIAS_V4.get(clave, clave), proporcion)
            for clave, proporcion in secundarias.items()
        ]
        partes.append("<h3>Métricas secundarias</h3>")
        partes.append(_tabla_proporciones(filas, columna="Métrica secundaria"))
    partes.append("<h3>Desgloses</h3>")
    desgloses = _render_desgloses(reporte)
    partes.append(desgloses or "<p>Sin desgloses publicados.</p>")
    partes.append("<h3>Latencia, tokens, costo y errores</h3>")
    partes.append(_render_operativa(reporte))
    partes.append("<h4>Errores por caso</h4>")
    partes.append(_render_errores(reporte))
    partes.append("</section>")
    return "".join(partes)


def _render_calibracion(calibracion: Mapping[str, Any]) -> str:
    if calibracion.get("estado") == "pendiente":
        titulo = "Calibración ciega (evaluador externo)"
    else:
        evaluador = _evaluador_calibracion(calibracion)
        tipo = _evaluador_tipo_calibracion(calibracion)
        if tipo == "agente_externo":
            titulo = "Calibración ciega con agente externo (no humana)"
        elif tipo == "persona":
            titulo = f"Calibración humana ciega ({evaluador})"
        else:
            titulo = f"Calibración ciega ({evaluador})"
    partes = ['<section id="calibracion-humana" class="reporte">', f"<h2>{_esc(titulo)}"]
    if calibracion.get("estado") == "pendiente":
        partes.append('<span class="badge badge-pendiente">pendiente</span></h2>')
        partes.append(
            f'<p class="pendiente">{_esc(calibracion.get("mensaje", "Pendiente de calibración con evaluador externo (#23)."))}</p>'
        )
        partes.append(
            "<p class=\"descripcion\">La calibración ciega compara el veredicto del juez "
            "independiente con un evaluador ciego que califica una muestra estratificada de respuestas "
            "del holdout sin ver el juicio automático.</p>"
        )
        partes.append("</section>")
        return "".join(partes)
    partes.append('<span class="badge badge-valida">disponible</span></h2>')
    archivo = str(calibracion.get("archivo", ""))
    url_json = f"{BLOB_URL}/{archivo}"
    partes.append(
        f'<p class="fuente">Fuente: <a href="{_esc(url_json)}">'
        f"<code>{_esc(archivo)}</code></a></p>"
    )
    n = _entero_opcional(calibracion.get("n"))
    n_pares = _entero_opcional(calibracion.get("n_pares"))
    coincidencias = _entero_opcional(calibracion.get("acuerdo_crudo_coincidencias"))
    acuerdo = _numero_opcional(calibracion.get("acuerdo_crudo"))
    filas: list[tuple[str, str]] = []
    if n is not None:
        filas.append(("Respuestas calificadas por el evaluador (N)", _formatear_entero(n)))
    if n_pares is not None:
        filas.append(("Pares con veredicto del juez", _formatear_entero(n_pares)))
    if acuerdo is not None:
        texto_acuerdo = _formatear_pct(acuerdo)
        if coincidencias is not None and n_pares is not None:
            texto_acuerdo += f" ({_formatear_entero(coincidencias)}/{_formatear_entero(n_pares)})"
        filas.append(("Acuerdo crudo", texto_acuerdo))
    if calibracion.get("acuerdo_crudo_intervalo"):
        filas.append((
            "IC 95 % del acuerdo crudo (Wilson)",
            _formatear_intervalo_dict(calibracion.get("acuerdo_crudo_intervalo")),
        ))
    kappa = _numero_opcional(calibracion.get("kappa"))
    if calibracion.get("kappa_indefinido") or kappa is None:
        filas.append(("κ de Cohen (3 clases, no ponderado)", "indefinido"))
    else:
        filas.append(("κ de Cohen (3 clases, no ponderado)", _formatear_decimal(kappa, 3)))
    filas.append(("Desacuerdos", _formatear_entero(len(_lista(calibracion.get("desacuerdos"))))))
    adjudicacion = _mapa(calibracion.get("adjudicacion"))
    if adjudicacion:
        texto_adj = (
            f"adjudicados = {_formatear_entero(adjudicacion.get('adjudicados'))}; "
            f"pendientes = {_formatear_entero(adjudicacion.get('pendientes'))}"
        )
        if adjudicacion.get("acuerdo_crudo") is not None:
            texto_adj += f"; acuerdo adjudicado = {_formatear_pct(adjudicacion.get('acuerdo_crudo'))}"
        if adjudicacion.get("kappa") is not None:
            texto_adj += f"; κ adjudicado = {_formatear_decimal(adjudicacion.get('kappa'), 3)}"
        filas.append(("Adjudicación", texto_adj))
    partes.append('<dl class="operativa">')
    for etiqueta, valor in filas:
        partes.append(f"<dt>{_esc(etiqueta)}</dt><dd>{_esc(valor)}</dd>")
    partes.append("</dl>")
    if calibracion.get("kappa_indefinido") and calibracion.get("kappa_explicacion"):
        partes.append(f'<p class="aviso">{_esc(calibracion.get("kappa_explicacion"))}</p>')
    desacuerdos = _lista(calibracion.get("desacuerdos"))
    if desacuerdos:
        partes.append("<h3>Desacuerdos</h3>")
        partes.append(
            _tabla_generica(
                ["ID ciego", "Veredicto del evaluador", "Veredicto del juez", "Resultado esperado"],
                [
                    [
                        str(item.get("id_ciego", "—")),
                        str(item.get("veredicto_humano", "—")),
                        str(item.get("veredicto_juez", "—")),
                        str(item.get("resultado_esperado", "—")),
                    ]
                    for item in desacuerdos
                    if isinstance(item, Mapping)
                ],
            )
        )
    partes.append("</section>")
    return "".join(partes)


def _valor_extra_html(extra: Mapping[str, Any]) -> str:
    if extra.get("tipo") == "proporcion":
        proporcion = _mapa(extra.get("valor"))
        n, aciertos, prop, intervalo = _celdas_proporcion(proporcion)
        return f"{aciertos}/{n} ({prop}; IC 95 % {intervalo})"
    valor = extra.get("valor")
    if extra.get("tipo") == "costo":
        numero = _numero_opcional(valor)
        return f"USD {_formatear_decimal(numero, 6)}" if numero is not None else "no disponible"
    if isinstance(valor, bool):
        return "sí" if valor else "no"
    if isinstance(valor, float):
        return _formatear_decimal(valor, 3)
    if isinstance(valor, int):
        return _formatear_entero(valor)
    return str(valor) if valor is not None else "—"


def _render_mcp(mcp: Mapping[str, Any]) -> str:
    partes = ['<section id="evaluacion-mcp" class="reporte">', "<h2>Evaluación de tool-use del MCP"]
    if mcp.get("estado") == "pendiente":
        partes.append('<span class="badge badge-pendiente">pendiente</span></h2>')
        partes.append(
            f'<p class="pendiente">{_esc(mcp.get("mensaje", "Pendiente de evaluación MCP (#24)."))}</p>'
        )
        partes.append(
            "<p class=\"descripcion\">La evaluación de tool-use mide selección de herramienta, "
            "validez de argumentos, éxito de tarea, errores, llamadas, tokens, latencia y costo "
            "de `rag-sin-mcp` frente a modelos configurados.</p>"
        )
        partes.append("</section>")
        return "".join(partes)
    partes.append('<span class="badge badge-info">disponible</span></h2>')
    archivo = str(mcp.get("archivo", ""))
    url_json = f"{BLOB_URL}/{archivo}"
    partes.append(
        f'<p class="fuente">Fuente: <a href="{_esc(url_json)}">'
        f"<code>{_esc(archivo)}</code></a></p>"
    )
    condiciones = _mapa(mcp.get("condiciones"))
    if condiciones:
        partes.append('<dl class="condiciones">')
        etiquetas = {"fecha_utc": "Fecha UTC", "commit": "Commit", "proveedor": "Proveedor", "estado": "Estado"}
        for clave, valor in condiciones.items():
            partes.append(
                f"<dt>{_esc(etiquetas.get(str(clave), str(clave)))}</dt><dd>{_esc(valor)}</dd>"
            )
        partes.append("</dl>")
    banco = _mapa(mcp.get("banco"))
    if banco:
        filas_banco: list[tuple[str, str]] = []
        version = _texto_opcional(banco.get("version")) or "—"
        n_banco = _entero_opcional(banco.get("n"))
        texto_banco = version if n_banco is None else f"{version} — {_formatear_entero(n_banco)} tareas"
        filas_banco.append(("Banco de tareas", texto_banco))
        categorias = _mapa(banco.get("categorias"))
        if categorias:
            texto_categorias = "; ".join(
                f"{nombre}: {_formatear_entero(conteo)}" for nombre, conteo in categorias.items()
            )
            filas_banco.append(("Categorías", texto_categorias))
        if banco.get("sha256"):
            filas_banco.append(("SHA-256 del banco", str(banco.get("sha256"))))
        partes.append('<dl class="condiciones">')
        for etiqueta, valor in filas_banco:
            partes.append(f"<dt>{_esc(etiqueta)}</dt><dd>{_esc(valor)}</dd>")
        partes.append("</dl>")
    filas = [fila for fila in _lista(mcp.get("filas")) if isinstance(fila, Mapping)]
    if not filas:
        partes.append(
            "<p>Hay un JSON de evaluación MCP publicado, pero no se reconocieron métricas por modelo; "
            "consultá el JSON enlazado.</p>"
        )
    for fila in filas:
        partes.append(f"<h3>{_esc(fila.get('modelo', '—'))}</h3>")
        primaria = fila.get("primaria")
        if isinstance(primaria, Mapping):
            partes.append(
                _tabla_proporciones(
                    [("Éxito de tarea (primaria)", primaria)],
                    columna="Métrica",
                    encabezado_aciertos="Aciertos / éxitos",
                )
            )
        extras = [extra for extra in _lista(fila.get("extras")) if isinstance(extra, Mapping)]
        if extras:
            partes.append('<ul class="metricas-extra">')
            for extra in extras:
                partes.append(
                    f"<li><strong>{_esc(extra.get('etiqueta', extra.get('clave', '—')))}:</strong> "
                    f"{_esc(_valor_extra_html(extra))}</li>"
                )
            partes.append("</ul>")
    partes.append("</section>")
    return "".join(partes)


def _render_legacy(legacy: Mapping[str, Any]) -> str:
    partes = ['<section id="referencia-v3" class="reporte">', "<h2>Referencia histórica: evaluación v3"]
    if legacy.get("estado") == "pendiente":
        partes.append('<span class="badge badge-pendiente">pendiente</span></h2>')
        partes.append(f'<p class="pendiente">{_esc(legacy.get("mensaje", "Pendiente."))}</p>')
        partes.append("</section>")
        return "".join(partes)
    partes.append('<span class="badge badge-historico">benchmark abierto dev/regresión</span></h2>')
    archivo = str(legacy.get("archivo", ""))
    url_json = f"{BLOB_URL}/{archivo}"
    partes.append(
        '<p class="descripcion">La evaluación v3 usó DeepSeek Flash como generador y auditor '
        "(auto-juicio) y sufrió condiciones degradadas del proveedor. Se conserva como "
        "referencia histórica de dev/regresión y no como resultado vigente ni holdout ciego.</p>"
    )
    partes.append(
        f'<p class="fuente">Fuente: <a href="{_esc(url_json)}">'
        f"<code>{_esc(archivo)}</code></a></p>"
    )
    partes.append(
        _tabla_proporciones([("Global (v3 histórico)", legacy.get("primaria"))], columna="Ámbito")
    )
    grupos = _mapa(legacy.get("por_grupo"))
    if grupos:
        partes.append("<h3>Por grupo (dev/regresión)</h3>")
        partes.append(
            _tabla_proporciones(
                [(nombre, _mapa(entrada).get("primaria")) for nombre, entrada in grupos.items()],
                columna="Grupo",
            )
        )
    partes.append("</section>")
    return "".join(partes)


def _en_pct(valor: Any) -> str:
    numero = _numero_opcional(valor)
    if numero is None:
        return "—"
    return f"{numero * 100:.1f}%"


def _en_intervalo(intervalo: Any) -> str:
    datos = _mapa(intervalo)
    inferior = _numero_opcional(datos.get("inferior"))
    superior = _numero_opcional(datos.get("superior"))
    if inferior is None or superior is None:
        return "—"
    return f"{inferior * 100:.1f}%–{superior * 100:.1f}%"


def _render_english_summary(datos: Mapping[str, Any]) -> str:
    items: list[str] = [
        "This static page is generated from the published JSON reports of rag-sin "
        "(Santa Fe regulatory RAG); no number is typed by hand.",
    ]
    for reporte in _lista(datos.get("reportes")):
        if not isinstance(reporte, Mapping):
            continue
        etiqueta = ETIQUETAS_EN.get(str(reporte.get("clave")), str(reporte.get("titulo", "Report")))
        if reporte.get("estado") != "disponible":
            items.append(f"{etiqueta}: pending publication.")
            continue
        primaria = _mapa(reporte.get("primaria"))
        estado = "degraded" if reporte.get("degradada") else "valid"
        items.append(
            f"{etiqueta}: {primaria.get('aciertos', '—')}/{primaria.get('n', '—')} correct "
            f"({_en_pct(primaria.get('proporcion'))}, 95% Wilson CI "
            f"{_en_intervalo(primaria.get('intervalo'))}); run status: {estado}."
        )
    calibracion = _mapa(datos.get("calibracion"))
    if calibracion.get("estado") == "disponible":
        kappa = _numero_opcional(calibracion.get("kappa"))
        kappa_texto = "undefined" if calibracion.get("kappa_indefinido") or kappa is None else f"{kappa:.3f}"
        evaluador = _evaluador_calibracion(calibracion)
        tipo = _evaluador_tipo_calibracion(calibracion)
        if tipo == "agente_externo":
            etiqueta = f"Blind calibration with an external agent (not human, #23; evaluator: {evaluador})"
        elif tipo == "persona":
            etiqueta = f"Human calibration (#23; evaluator: {evaluador})"
        else:
            etiqueta = f"Blind calibration (#23; evaluator: {evaluador})"
        items.append(
            f"{etiqueta}: raw agreement {_en_pct(calibracion.get('acuerdo_crudo'))}, "
            f"Cohen's κ = {kappa_texto}, N = {calibracion.get('n', '—')} "
            f"({calibracion.get('n_pares', '—')} paired judgments)."
        )
    else:
        items.append("Blind calibration with an external evaluator: pending (#23).")
    mcp = _mapa(datos.get("mcp"))
    items.append(
        "MCP tool-use evaluation: available." if mcp.get("estado") == "disponible"
        else "MCP tool-use evaluation: pending."
    )
    items.append(
        "Limits: small samples make Wilson intervals wide; the v4 holdout bank is published as an "
        "open benchmark after its single pre-registered run; the semantic judge is a separate model "
        "family with bounded retries; deterministic citation checks are reported separately."
    )
    cuerpo = "".join(f"<li>{_esc(item)}</li>" for item in items)
    return (
        '<section id="english-summary" lang="en" class="reporte resumen-en">'
        "<h2>English summary</h2>"
        f"<ul>{cuerpo}</ul>"
        "</section>"
    )


def renderizar_html(datos: Mapping[str, Any]) -> str:
    """Renderiza el HTML completo y escapado de la página de resultados."""

    enlaces = [enlace for enlace in _lista(datos.get("enlaces")) if isinstance(enlace, Mapping)]
    nav = "".join(
        f"<li>{_enlace_html(str(enlace.get('etiqueta', '')), str(enlace.get('url', '')))}</li>"
        for enlace in enlaces
    )
    secciones = [
        _render_reporte(reporte)
        for reporte in _lista(datos.get("reportes"))
        if isinstance(reporte, Mapping)
    ]
    secciones.append(_render_calibracion(_mapa(datos.get("calibracion"))))
    secciones.append(_render_mcp(_mapa(datos.get("mcp"))))
    secciones.append(_render_legacy(_mapa(datos.get("legacy_v3"))))
    limites = "".join(f"<li>{_esc(limite)}</li>" for limite in _lista(datos.get("limites")))
    secciones.append(
        '<section id="limites" class="reporte"><h2>Límites y lectura honesta</h2>'
        f"<ul>{limites}</ul></section>"
    )
    secciones.append(_render_english_summary(datos))
    titulo = _esc(datos.get("titulo", TITULO))
    descripcion = _esc(datos.get("descripcion", DESCRIPCION))
    return "".join([
        "<!DOCTYPE html>",
        '<html lang="es">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{titulo}</title>",
        f'<meta name="description" content="{descripcion}">',
        '<link rel="stylesheet" href="style.css">',
        "</head>",
        "<body>",
        '<header class="hero">',
        '<p class="sobretitulo">rag-sin · evaluación v4</p>',
        f"<h1>{titulo}</h1>",
        f"<p class=\"intro\">{descripcion}</p>",
        f'<nav aria-label="Enlaces"><ul class="enlaces">{nav}</ul></nav>',
        "</header>",
        "<main>",
        '<section class="reporte" id="que-es"><h2>Qué es esta página</h2>'
        "<p>Esta página resume las evaluaciones publicadas del asistente de normativa de Santa Fe "
        "(rag-sin). Cada tabla, intervalo de confianza, costo y condición se genera desde los "
        "archivos JSON del repositorio con <code>rag_sin.pagina</code>; si una evaluación todavía "
        "no está publicada, se muestra como pendiente. El holdout ciego v4 fue pre-registrado "
        "antes de su corrida única y su banco se publica como benchmark abierto después de "
        "correrlo.</p></section>",
        *secciones,
        "</main>",
        '<footer><p>Generado por <code>rag_sin.pagina</code> desde JSON · '
        f'{_enlace_html("Repositorio rag-sin", REPO_URL)} · sin claves ni datos personales.</p></footer>',
        "</body>",
        "</html>",
        "",
    ])


CSS = """\
:root {
  color-scheme: light dark;
  --fondo: #f5f7fb;
  --superficie: #ffffff;
  --texto: #18202c;
  --tenue: #556275;
  --borde: #d9e0ea;
  --acento: #1d4f91;
  --acento-suave: #e6eef9;
  --ok: #1c6b48;
  --ok-fondo: #dff3e8;
  --alerta: #8a3b12;
  --alerta-fondo: #fde9d8;
  --info: #3c4f8a;
  --info-fondo: #e6e9f8;
  --historico: #5b4a7a;
  --historico-fondo: #ede7f6;
  --codigo-fondo: #eef1f6;
}
@media (prefers-color-scheme: dark) {
  :root {
    --fondo: #10151d;
    --superficie: #171e29;
    --texto: #e7edf5;
    --tenue: #a6b3c4;
    --borde: #2b3647;
    --acento: #8db8f0;
    --acento-suave: #1d2c42;
    --ok: #8be0b4;
    --ok-fondo: #153327;
    --alerta: #f4b183;
    --alerta-fondo: #3a2517;
    --info: #b3c1f5;
    --info-fondo: #222b49;
    --historico: #d2c2ef;
    --historico-fondo: #2c2340;
    --codigo-fondo: #1f2937;
  }
}
* { box-sizing: border-box; }
body {
  margin: 0;
  font-family: system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
  line-height: 1.55;
  color: var(--texto);
  background: var(--fondo);
}
.hero {
  padding: 2.4rem 1.25rem 1.8rem;
  background: linear-gradient(135deg, var(--acento-suave), var(--superficie));
  border-bottom: 1px solid var(--borde);
}
.hero > * { max-width: 1080px; margin-left: auto; margin-right: auto; }
.sobretitulo { margin: 0 0 .3rem; text-transform: uppercase; letter-spacing: .08em; font-size: .78rem; color: var(--tenue); font-weight: 700; }
h1 { margin: 0 0 .6rem; font-size: clamp(1.7rem, 3.6vw, 2.4rem); line-height: 1.15; }
.intro { margin: 0 0 1rem; max-width: 78ch; color: var(--tenue); }
.enlaces { list-style: none; padding: 0; margin: .8rem auto 0; display: flex; flex-wrap: wrap; gap: .45rem .9rem; font-size: .9rem; }
main { max-width: 1080px; margin: 0 auto; padding: 1.2rem 1.25rem 2.5rem; }
.reporte { background: var(--superficie); border: 1px solid var(--borde); border-radius: 12px; padding: 1.15rem 1.25rem; margin: 1.1rem 0; }
.reporte h2 { margin: 0 0 .4rem; font-size: 1.3rem; display: flex; flex-wrap: wrap; align-items: center; gap: .55rem; }
.reporte h3 { margin: 1.35rem 0 .45rem; font-size: 1.02rem; }
.reporte h4 { margin: 1rem 0 .35rem; font-size: .95rem; color: var(--tenue); }
.descripcion { color: var(--tenue); margin: .2rem 0 .6rem; max-width: 85ch; }
.fuente { font-size: .86rem; color: var(--tenue); margin: .2rem 0 .7rem; word-break: break-word; }
.pendiente { background: var(--info-fondo); color: var(--info); padding: .6rem .75rem; border-radius: 8px; border: 1px solid var(--borde); }
.aviso { background: var(--info-fondo); color: var(--info); padding: .55rem .7rem; border-radius: 8px; }
.aviso-degradada { background: var(--alerta-fondo); color: var(--alerta); }
.badge { display: inline-block; font-size: .72rem; font-weight: 700; padding: .12rem .5rem; border-radius: 999px; letter-spacing: .02em; text-transform: uppercase; }
.badge-valida { background: var(--ok-fondo); color: var(--ok); }
.badge-degradada { background: var(--alerta-fondo); color: var(--alerta); }
.badge-pendiente { background: var(--info-fondo); color: var(--info); }
.badge-info { background: var(--acento-suave); color: var(--acento); }
.badge-historico { background: var(--historico-fondo); color: var(--historico); }
dl.condiciones, dl.operativa { display: grid; grid-template-columns: minmax(12rem, 18rem) 1fr; gap: .3rem .9rem; margin: .4rem 0 .8rem; font-size: .92rem; }
dl dt { color: var(--tenue); font-weight: 600; }
dl dd { margin: 0; min-width: 0; overflow-wrap: anywhere; }
code { font-family: ui-monospace, SFMono-Regular, Consolas, "Liberation Mono", monospace; font-size: .86em; background: var(--codigo-fondo); padding: .08em .3em; border-radius: 4px; }
code.hash { word-break: break-all; }
a { color: var(--acento); text-underline-offset: 2px; }
.tabla-scroll { overflow-x: auto; margin: .4rem 0 .9rem; }
table { border-collapse: collapse; width: 100%; font-size: .9rem; }
caption { text-align: left; font-weight: 600; padding-bottom: .3rem; }
th, td { border-bottom: 1px solid var(--borde); padding: .42rem .55rem; text-align: left; vertical-align: top; }
thead th { font-size: .78rem; text-transform: uppercase; letter-spacing: .03em; color: var(--tenue); white-space: nowrap; }
tbody th { font-weight: 600; }
th.num, td.num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
tbody tr:nth-child(even) { background: color-mix(in srgb, var(--fondo) 55%, transparent); }
.metricas-extra { margin: .3rem 0 .9rem; padding-left: 1.2rem; font-size: .9rem; }
.resumen-en { border-style: dashed; }
footer { max-width: 1080px; margin: 0 auto; padding: 0 1.25rem 2.2rem; color: var(--tenue); font-size: .84rem; }
@media (max-width: 640px) {
  dl.condiciones, dl.operativa { grid-template-columns: 1fr; gap: .1rem; }
  dl dt { margin-top: .45rem; }
  .reporte { padding: 1rem; }
}
@media print {
  .hero { background: none; }
  .reporte { break-inside: avoid; }
}
"""


def renderizar_css() -> str:
    """Devuelve la hoja de estilos autocontenida de la página."""

    return CSS


def renderizar_datos_json(datos: Mapping[str, Any]) -> str:
    """Serializa el modelo de datos de forma determinista (UTF-8, orden estable)."""

    return json.dumps(datos, ensure_ascii=False, indent=2) + "\n"


@dataclass(frozen=True)
class SitioGenerado:
    """Resultado de generar la página: datos y rutas escritas."""

    datos: dict[str, Any]
    archivos: dict[str, Path]


def escribir_sitio(datos: Mapping[str, Any], salida_dir: Path | str) -> dict[str, Path]:
    """Escribe ``index.html``, ``style.css`` y ``datos.json`` con saltos LF."""

    destino = Path(salida_dir)
    destino.mkdir(parents=True, exist_ok=True)
    archivos = {
        "index": destino / "index.html",
        "css": destino / "style.css",
        "datos": destino / "datos.json",
    }
    archivos["index"].write_bytes(renderizar_html(datos).encode("utf-8"))
    archivos["css"].write_bytes(renderizar_css().encode("utf-8"))
    archivos["datos"].write_bytes(renderizar_datos_json(datos).encode("utf-8"))
    return archivos


def generar_pagina(
    *,
    datos_dir: Path | str | None = None,
    calibracion_path: Path | str | None = None,
    mcp_path: Path | str | None = None,
    salida_dir: Path | str | None = None,
    raiz: Path | str | None = None,
) -> SitioGenerado:
    """Construye y escribe la página estática completa desde los JSON disponibles."""

    raiz_path = Path(raiz) if raiz is not None else ROOT
    datos = construir_datos_pagina(
        datos_dir if datos_dir is not None else raiz_path / "docs" / "datos",
        calibracion_path=calibracion_path,
        mcp_path=mcp_path,
        raiz=raiz_path,
    )
    destino = Path(salida_dir) if salida_dir is not None else raiz_path / "site"
    archivos = escribir_sitio(datos, destino)
    return SitioGenerado(datos=datos, archivos=archivos)
