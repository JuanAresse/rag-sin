"""Orquestador reproducible de evaluación y página para rag-sin v4.

Subcomandos:
    reproducir     verificación offline de bancos v1-v3, pre-registro v4,
                   consistencia de los JSON publicados, regeneración/verificación
                   de los 4 informes Markdown y de site/ desde los JSON
    verify         las mismas verificaciones sin escribir archivos; falla con
                   diff claro si un informe Markdown o site/ difiere de lo generado
    fake           dry-run completo con proveedor falso sobre un banco holdout
                   v4 sintético en una carpeta temporal o ignorada (.data/)
    run            corrida real con OpenCode Go (requiere OPENCODE_API_KEY)
    page           regenera la página estática desde los JSON publicados
    run-compose    entrada del servicio `eval` de Compose (lee SIN_EVAL_*)
    calibracion-generar / calibracion-analizar
                   delegan en scripts/calibracion_humana_sin.py si existe (#22)

Sin red ni claves en `reproducir`, `verify`, `page` y `fake`. Los errores de
uso o verificación salen por stderr con código 2.
"""
from __future__ import annotations

import argparse
import difflib
import gzip
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rag_sin import informes, pagina  # noqa: E402
from rag_sin.evaluacion_v4 import (  # noqa: E402
    TARIFAS_VERIFICADAS,
    hashes_bancos_previos,
    sha256_normalizado,
)
from rag_sin.juez import (  # noqa: E402
    HASH_PROMPT,
    MAX_REINTENTOS_JUEZ,
    REINTENTOS_V4,
    RUBRICA_VERSION,
    hash_prompt,
)
from rag_sin.providers import (  # noqa: E402
    ANSWER_PROMPT,
    DEFAULT_GO_GENERATION_MODEL,
    DEFAULT_JUDGE_MODEL,
    ProviderConfig,
)
from rag_sin.reporte import generar_markdown_v4, resumen_global  # noqa: E402
from scripts import verificar_bancos_evaluacion_sin as verificador  # noqa: E402

COLECCION = "sin_judicial_fc6504b8a67a5cc9311bce2c"
HEX64 = re.compile(r"^[0-9a-f]{64}$")
HEX40 = re.compile(r"^[0-9a-fA-F]{40}$")
COMMIT_SINTETICO = "1" * 40
RATES_SINTETICOS = (0.003, 0.15, 0.6)
PASSAGE_TEXT = (
    "La ley sintética v4 establece el texto sintético de la cláusula sintética sobre "
    "ley decreto resolución disposición dictamen y la constancia ausente de categoría."
)
MSJ_PENDIENTE_CLAVE = (
    "pendiente de clave OpenCode Go: definí OPENCODE_API_KEY y SIN_PROVIDER=opencode_go "
    "en el entorno (no se imprime ni se versiona) o usá `make eval-fake` para el dry-run sin clave."
)
SALIDAS_COMPOSE = {
    "final-v3": "/eval-out/evaluacion-final-v3.json",
    "holdout-v4": "/eval-out/holdout-v4.json",
    "limpio": "/eval-out/evaluacion-limpia-v4.json",
}
MODOS_COMPOSE = {
    "final-v3": "final-v3",
    "final": "final-v3",
    "v3": "final-v3",
    "legacy": "final-v3",
    "holdout-v4": "holdout-v4",
    "holdout": "holdout-v4",
    "holdout_v4": "holdout-v4",
    "limpio": "limpio",
    "clean": "limpio",
}
CATEGORIAS_SIN = ("ley", "decreto", "resolución", "disposición", "dictamen")
RESULTADOS_V4 = ("respuesta_con_evidencia", "evidencia_insuficiente", "fuera_de_alcance")


class ErrorEval(ValueError):
    """Error de uso, entorno o verificación del orquestador."""


# ---------------------------------------------------------------------------
# Verificación offline de bancos, pre-registro y reportes publicados
# ---------------------------------------------------------------------------


def _leer_json(path: Path, descripcion: str) -> Any:
    if not path.is_file():
        raise ErrorEval(f"Falta {descripcion}: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ErrorEval(f"No se pudo leer {descripcion} ({path}): {exc}") from exc


def _texto_requerido(datos: Mapping[str, Any], campo: str, contexto: str) -> str:
    valor = datos.get(campo)
    if not isinstance(valor, str) or not valor.strip():
        raise ErrorEval(f"{contexto}: '{campo}' debe ser un texto no vacío")
    return valor


def _entero_requerido(datos: Mapping[str, Any], campo: str, contexto: str, minimo: int = 0) -> int:
    valor = datos.get(campo)
    if isinstance(valor, bool) or not isinstance(valor, int) or valor < minimo:
        raise ErrorEval(f"{contexto}: '{campo}' debe ser un entero >= {minimo}")
    return valor


def _validar_fecha_utc(valor: Any, contexto: str) -> None:
    if not isinstance(valor, str) or not valor.strip():
        raise ErrorEval(f"{contexto}: 'fecha_utc' debe ser una fecha ISO con zona horaria")
    try:
        momento = datetime.fromisoformat(valor.strip().replace("Z", "+00:00"))
    except ValueError:
        raise ErrorEval(f"{contexto}: 'fecha_utc' inválida") from None
    if momento.tzinfo is None:
        raise ErrorEval(f"{contexto}: 'fecha_utc' debe incluir zona horaria")


def verificar_preregistro_publicado(root: Path | str = ROOT) -> dict[str, Any]:
    """Verifica offline el pre-registro v4 publicado sin necesitar el banco privado.

    Comprueba formato, composición y estratos internos, hashes de bancos
    previos y de la instantánea, prompts/modelos/colección congelados y que
    exista el resumen Markdown hermano. No exige árbol Git limpio.
    """

    raiz = Path(root)
    bancos = raiz / "docs" / "evaluacion-bancos"
    ruta_json = bancos / "preregistro-v4.json"
    ruta_md = bancos / "preregistro-v4.md"
    preregistro = _leer_json(ruta_json, "el pre-registro v4 publicado")
    if not isinstance(preregistro, Mapping):
        raise ErrorEval("El pre-registro v4 debe ser un objeto JSON")
    contexto = "preregistro-v4.json"
    _entero_requerido(preregistro, "version", contexto, 1)
    _validar_fecha_utc(preregistro.get("fecha_utc"), contexto)
    banco_sha = _texto_requerido(preregistro, "banco_sha256", contexto)
    if not HEX64.fullmatch(banco_sha):
        raise ErrorEval(f"{contexto}: 'banco_sha256' debe tener 64 hex minúsculas")
    n = _entero_requerido(preregistro, "n", contexto, 1)
    if not 54 <= n <= 60:
        raise ErrorEval(f"{contexto}: 'n' debe estar entre 54 y 60 para el holdout v4; es {n}")
    estratos = preregistro.get("estratos")
    if not isinstance(estratos, Mapping) or set(estratos) != {"por_categoria_resultado", "por_habilidad"}:
        raise ErrorEval(f"{contexto}: 'estratos' requiere por_categoria_resultado y por_habilidad")
    por_categoria = estratos.get("por_categoria_resultado")
    por_habilidad = estratos.get("por_habilidad")
    if not isinstance(por_categoria, Mapping) or not isinstance(por_habilidad, Mapping):
        raise ErrorEval(f"{contexto}: los estratos deben ser objetos JSON")
    if not por_habilidad:
        raise ErrorEval(f"{contexto}: 'estratos.por_habilidad' no puede estar vacío")
    conteos: Counter[tuple[str, str]] = Counter()
    for clave, valor in por_categoria.items():
        if not isinstance(clave, str) or "|" not in clave:
            raise ErrorEval(f"{contexto}: estrato inválido {clave!r}")
        categoria, resultado = clave.split("|", 1)
        if resultado not in RESULTADOS_V4 or categoria not in (*CATEGORIAS_SIN, "fuera_de_alcance"):
            raise ErrorEval(f"{contexto}: estrato inválido {clave!r}")
        if isinstance(valor, bool) or not isinstance(valor, int) or valor < 0:
            raise ErrorEval(f"{contexto}: conteo inválido en estrato {clave!r}")
        conteos[(categoria, resultado)] = valor
    if sum(conteos.values()) != n:
        raise ErrorEval(f"{contexto}: la suma de estratos por categoría y resultado no coincide con n={n}")
    respondibles = sum(conteos[(categoria, "respuesta_con_evidencia")] for categoria in CATEGORIAS_SIN)
    insuficiencias = sum(conteos[(categoria, "evidencia_insuficiente")] for categoria in CATEGORIAS_SIN)
    fuera = sum(conteos[(cat, "fuera_de_alcance")] for cat in (*CATEGORIAS_SIN, "fuera_de_alcance"))
    if conteos[("fuera_de_alcance", "respuesta_con_evidencia")] or conteos[
        ("fuera_de_alcance", "evidencia_insuficiente")
    ] or any(conteos[(categoria, "fuera_de_alcance")] for categoria in CATEGORIAS_SIN):
        raise ErrorEval(f"{contexto}: combinación de categoría y resultado inconsistente en estratos")
    if respondibles < 30 or insuficiencias < 16 or fuera < 6:
        raise ErrorEval(
            f"{contexto}: composición insuficiente (respondibles={respondibles}, "
            f"insuficiencias={insuficiencias}, fuera_de_alcance={fuera})"
        )
    for categoria in CATEGORIAS_SIN:
        if conteos[(categoria, "respuesta_con_evidencia")] < 6:
            raise ErrorEval(f"{contexto}: se requieren al menos 6 respondibles de {categoria}")
        if conteos[(categoria, "evidencia_insuficiente")] < 3:
            raise ErrorEval(f"{contexto}: se requieren al menos 3 insuficiencias de {categoria}")
    for clave, valor in por_habilidad.items():
        if not isinstance(clave, str) or not clave.strip():
            raise ErrorEval(f"{contexto}: habilidad inválida en estratos")
        if isinstance(valor, bool) or not isinstance(valor, int) or valor < 0:
            raise ErrorEval(f"{contexto}: conteo inválido para la habilidad {clave!r}")

    registro_path = raiz / "docs" / "datos" / "registro-evaluacion-desarrollo-sin.json"
    manifiesto_path = bancos / "manifiesto-v3.json"
    snapshot_path = raiz / "docs" / "datos" / "corpus-cierre-sin.json.gz"
    registro = _leer_json(registro_path, "el registro de desarrollo")
    manifiesto = _leer_json(manifiesto_path, "el manifiesto v3")
    if not isinstance(registro, Mapping) or not isinstance(manifiesto, Mapping):
        raise ErrorEval("El registro de desarrollo y el manifiesto v3 deben ser objetos JSON")
    if sha256_normalizado(registro_path) != manifiesto.get("sha256_registro_desarrollo"):
        raise ErrorEval("El registro de desarrollo no coincide con el manifiesto v3")
    if not snapshot_path.is_file():
        raise ErrorEval(f"Falta la instantánea documental: {snapshot_path}")
    if hashlib.sha256(snapshot_path.read_bytes()).hexdigest() != manifiesto.get("sha256_instantanea"):
        raise ErrorEval("La instantánea documental no coincide con el manifiesto v3")
    if _texto_requerido(preregistro, "revision_corpus", contexto) != registro.get("revision_corpus"):
        raise ErrorEval(f"{contexto}: 'revision_corpus' no coincide con el registro de desarrollo")
    if _texto_requerido(preregistro, "sha256_instantanea", contexto) != manifiesto.get("sha256_instantanea"):
        raise ErrorEval(f"{contexto}: 'sha256_instantanea' no coincide con el manifiesto v3")
    commit = _texto_requerido(preregistro, "commit", contexto)
    if not HEX40.fullmatch(commit):
        raise ErrorEval(f"{contexto}: 'commit' debe tener 40 hex")
    if _texto_requerido(preregistro, "coleccion", contexto) != COLECCION:
        raise ErrorEval(f"{contexto}: 'coleccion' no coincide con la colección física congelada")
    if _texto_requerido(preregistro, "proveedor", contexto) != "opencode_go":
        raise ErrorEval(f"{contexto}: 'proveedor' debe ser opencode_go")
    modelos = preregistro.get("modelos")
    if not isinstance(modelos, Mapping):
        raise ErrorEval(f"{contexto}: falta 'modelos'")
    if modelos.get("generador") != DEFAULT_GO_GENERATION_MODEL:
        raise ErrorEval(f"{contexto}: el modelo generador no coincide con el evaluador")
    if modelos.get("juez") != DEFAULT_JUDGE_MODEL:
        raise ErrorEval(f"{contexto}: el modelo juez no coincide con el evaluador")
    prompts = preregistro.get("prompts")
    if not isinstance(prompts, Mapping):
        raise ErrorEval(f"{contexto}: falta 'prompts'")
    if prompts.get("generador_sha256") != hash_prompt(ANSWER_PROMPT):
        raise ErrorEval(f"{contexto}: el hash del prompt del generador no coincide con el código")
    if prompts.get("juez_sha256") != HASH_PROMPT:
        raise ErrorEval(f"{contexto}: el hash del prompt del juez no coincide con el código")
    if prompts.get("juez_rubrica_version") != RUBRICA_VERSION:
        raise ErrorEval(f"{contexto}: la versión de rúbrica no coincide con el código")
    configuracion = preregistro.get("configuracion")
    if not isinstance(configuracion, Mapping):
        raise ErrorEval(f"{contexto}: falta 'configuracion'")
    if configuracion.get("presupuesto_pasajes") != 5 or configuracion.get("max_busquedas") != 4:
        raise ErrorEval(f"{contexto}: la configuración congelada no coincide con el evaluador")
    if configuracion.get("hibrida") is not True:
        raise ErrorEval(f"{contexto}: 'configuracion.hibrida' debe ser true")
    if "reintentos_juez" in configuracion and configuracion.get("reintentos_juez") != REINTENTOS_V4:
        raise ErrorEval(
            f"{contexto}: 'configuracion.reintentos_juez' debe coincidir con el evaluador ({REINTENTOS_V4})"
        )
    tarifas = preregistro.get("tarifas")
    if not isinstance(tarifas, Mapping) or not isinstance(tarifas.get("fuente"), str) or not tarifas["fuente"].strip():
        raise ErrorEval(f"{contexto}: 'tarifas' requiere fuente")
    if not isinstance(tarifas.get("fecha"), str) or not tarifas["fecha"].strip():
        raise ErrorEval(f"{contexto}: 'tarifas' requiere fecha")
    modelos_tarifas = tarifas.get("modelos")
    if not isinstance(modelos_tarifas, Mapping) or set(modelos_tarifas) != set(TARIFAS_VERIFICADAS):
        raise ErrorEval(f"{contexto}: 'tarifas.modelos' debe declarar las tarifas efectivas")
    for modelo, esperada in TARIFAS_VERIFICADAS.items():
        declarada = modelos_tarifas.get(modelo)
        if not isinstance(declarada, Mapping):
            raise ErrorEval(f"{contexto}: tarifa inválida para {modelo}")
        for campo, valor in esperada.items():
            if declarada.get(campo) != valor:
                raise ErrorEval(f"{contexto}: tarifa de {modelo} no coincide con la verificada")
    metricas = preregistro.get("metricas")
    if not isinstance(metricas, Mapping):
        raise ErrorEval(f"{contexto}: falta 'metricas'")
    _texto_requerido(metricas, "primaria", f"{contexto}.metricas")
    secundarias = metricas.get("secundarias")
    if not isinstance(secundarias, list) or not secundarias or not all(
        isinstance(item, str) and item.strip() for item in secundarias
    ):
        raise ErrorEval(f"{contexto}: 'metricas.secundarias' debe ser una lista no vacía")
    declarados = preregistro.get("bancos_previos_sha256")
    actuales = hashes_bancos_previos(raiz)
    if not isinstance(declarados, Mapping) or set(declarados) != set(actuales):
        raise ErrorEval(f"{contexto}: 'bancos_previos_sha256' debe declarar exactamente los bancos previos")
    for nombre, huella in actuales.items():
        if declarados.get(nombre) != huella:
            raise ErrorEval(f"{contexto}: el hash de {nombre} no coincide con el archivo del repositorio")
    _texto_requerido(preregistro, "declaracion_ceguera", contexto)
    if not ruta_md.is_file() or not ruta_md.read_text(encoding="utf-8").strip():
        raise ErrorEval(f"Falta el resumen Markdown del pre-registro: {ruta_md}")
    return {
        "version": preregistro["version"],
        "n": n,
        "respondibles": respondibles,
        "insuficiencias": insuficiencias,
        "fuera_de_alcance": fuera,
        "commit": commit,
        "banco_sha256": banco_sha,
    }


BANCOS_V4_PUBLICADOS = (
    "banco-final-v4.json",
    "banco-holdout-v4.json",
    "banco-v4.json",
)


def verificar_banco_v4_publicado_si_existe(root: Path | str = ROOT) -> str:
    """Si el banco holdout v4 ya se publicó tras la corrida única, lo verifica offline."""

    raiz = Path(root)
    bancos = raiz / "docs" / "evaluacion-bancos"
    ruta = next((bancos / nombre for nombre in BANCOS_V4_PUBLICADOS if (bancos / nombre).is_file()), None)
    if ruta is None:
        return (
            "Banco holdout v4 publicado: todavía no está en docs/evaluacion-bancos "
            "(permanece privado hasta después de la corrida única)."
        )
    preregistro = _leer_json(bancos / "preregistro-v4.json", "el pre-registro v4 publicado")
    if not isinstance(preregistro, Mapping):
        raise ErrorEval("El pre-registro v4 debe ser un objeto JSON")
    if sha256_normalizado(ruta) != preregistro.get("banco_sha256"):
        raise ErrorEval(
            f"{ruta.relative_to(raiz).as_posix()}: el SHA-256 no coincide con el pre-registro v4"
        )
    banco, resumen = verificador.verificar_banco_v4(ruta)
    if len(banco["casos"]) != preregistro.get("n"):
        raise ErrorEval(f"{ruta.relative_to(raiz).as_posix()}: n no coincide con el pre-registro v4")
    if resumen["estratos"] != preregistro.get("estratos"):
        raise ErrorEval(f"{ruta.relative_to(raiz).as_posix()}: los estratos no coinciden con el pre-registro v4")
    return (
        f"Banco holdout v4 publicado verificado: {ruta.relative_to(raiz).as_posix()} "
        f"({resumen['total']} casos; SHA-256 y estratos coinciden con el pre-registro)."
    )


def _verificar_proporcion_v4(datos: Any, contexto: str) -> tuple[int, int]:
    if not isinstance(datos, Mapping):
        raise ErrorEval(f"{contexto}: la proporción debe ser un objeto JSON")
    n = datos.get("n")
    aciertos = datos.get("aciertos")
    if isinstance(n, bool) or not isinstance(n, int) or n < 0:
        raise ErrorEval(f"{contexto}: 'n' debe ser un entero >= 0")
    if isinstance(aciertos, bool) or not isinstance(aciertos, int) or not 0 <= aciertos <= n:
        raise ErrorEval(f"{contexto}: 'aciertos' debe estar entre 0 y n")
    return n, aciertos


def _suma_primarias(grupos: Any, contexto: str) -> int | None:
    if not isinstance(grupos, Mapping):
        return None
    total = 0
    for nombre, entrada in grupos.items():
        if not isinstance(entrada, Mapping):
            raise ErrorEval(f"{contexto}.{nombre}: cada grupo debe ser un objeto JSON")
        n, _ = _verificar_proporcion_v4(entrada.get("primaria"), f"{contexto}.{nombre}.primaria")
        total += n
    return total


def verificar_consistencia_reporte_v4(datos: Any, nombre: str) -> None:
    """Comprueba invariantes internas de un reporte v4 publicado."""

    if not isinstance(datos, Mapping):
        raise ErrorEval(f"{nombre}: el reporte v4 debe ser un objeto JSON")
    resumen = datos.get("resumen")
    if not isinstance(resumen, Mapping):
        raise ErrorEval(f"{nombre}: falta el objeto 'resumen'")
    casos = datos.get("casos")
    if not isinstance(casos, list):
        raise ErrorEval(f"{nombre}: falta la lista 'casos'")
    n, aciertos = _verificar_proporcion_v4(resumen.get("primaria"), f"{nombre}.resumen.primaria")
    if n != len(casos):
        raise ErrorEval(f"{nombre}: resumen.primaria.n={n} no coincide con len(casos)={len(casos)}")
    if isinstance(resumen.get("casos"), int) and not isinstance(resumen.get("casos"), bool):
        if resumen["casos"] != n:
            raise ErrorEval(f"{nombre}: resumen.casos no coincide con resumen.primaria.n")
    correccion = resumen.get("correccion")
    if isinstance(correccion, Mapping) and isinstance(correccion.get("correcta"), int):
        if correccion["correcta"] != aciertos:
            raise ErrorEval(f"{nombre}: resumen.correccion.correcta no coincide con primaria.aciertos")
    for campo in ("por_grupo", "por_resultado_esperado"):
        total = _suma_primarias(datos.get(campo), f"{nombre}.{campo}")
        if total is not None and total != n:
            raise ErrorEval(f"{nombre}: la suma de {campo}.primaria.n={total} no coincide con N={n}")
    total_categorias = _suma_primarias(datos.get("por_categoria"), f"{nombre}.por_categoria")
    # En la corrida limpia sobre dev/regresión las 80 regresiones históricas no
    # tienen categoría SIN; por eso la suma por categoría puede ser menor que N.
    if total_categorias is not None and total_categorias > n:
        raise ErrorEval(
            f"{nombre}: la suma de por_categoria.primaria.n={total_categorias} supera N={n}"
        )
    if "por_habilidad" in datos and not isinstance(datos.get("por_habilidad"), Mapping):
        raise ErrorEval(f"{nombre}: 'por_habilidad' debe ser un objeto JSON")
    _suma_primarias(datos.get("por_habilidad"), f"{nombre}.por_habilidad")
    errores = datos.get("errores")
    if not isinstance(errores, list):
        raise ErrorEval(f"{nombre}: 'errores' debe ser una lista")
    if isinstance(resumen.get("errores"), int) and not isinstance(resumen.get("errores"), bool):
        if resumen["errores"] != len(errores):
            raise ErrorEval(f"{nombre}: resumen.errores no coincide con len(errores)")
    degradada = datos.get("degradada")
    motivos = datos.get("motivos_degradada")
    if not isinstance(degradada, bool):
        raise ErrorEval(f"{nombre}: 'degradada' debe ser booleano")
    if not isinstance(motivos, list):
        raise ErrorEval(f"{nombre}: 'motivos_degradada' debe ser una lista")
    if degradada != bool(motivos):
        raise ErrorEval(f"{nombre}: 'degradada' no es coherente con 'motivos_degradada'")
    if "completa" in datos and not isinstance(datos.get("completa"), bool):
        raise ErrorEval(f"{nombre}: 'completa' debe ser booleano")


def verificar_reporte_legacy_v3(datos: Any, nombre: str) -> None:
    """Comprueba que el resumen guardado del reporte histórico v3 sea coherente."""

    if not isinstance(datos, Mapping) or not isinstance(datos.get("casos"), list):
        raise ErrorEval(f"{nombre}: el reporte histórico v3 requiere una lista 'casos'")
    resumen = datos.get("resumen")
    if not isinstance(resumen, Mapping):
        raise ErrorEval(f"{nombre}: el reporte histórico v3 requiere 'resumen'")
    try:
        global_ = resumen_global(datos)
    except ValueError as exc:
        raise ErrorEval(f"{nombre}: {exc}") from exc
    if isinstance(resumen.get("casos"), int) and not isinstance(resumen.get("casos"), bool):
        if resumen["casos"] != global_.n:
            raise ErrorEval(f"{nombre}: resumen.casos no coincide con los casos del reporte")
    correccion = resumen.get("correccion")
    if isinstance(correccion, Mapping) and isinstance(correccion.get("correcta"), int):
        if correccion["correcta"] != global_.aciertos:
            raise ErrorEval(f"{nombre}: resumen.correccion.correcta no coincide con los casos")


def verificar_reportes_publicados(root: Path | str = ROOT) -> list[str]:
    """Verifica consistencia de los JSON publicados y sus Markdown hermanos."""

    raiz = Path(root)
    datos_dir = raiz / "docs" / "datos"
    mensajes: list[str] = []
    candidatos = [
        datos_dir / pagina.HOLDOUT_V4,
        datos_dir / pagina.LIMPIO_CANDIDATOS[0],
        datos_dir / pagina.LIMPIO_CANDIDATOS[1],
    ]
    v4_paths = sorted(
        {path for path in candidatos if path.is_file()}
        | {path for path in datos_dir.glob("evaluacion-*-v4-sin.json") if path.is_file()}
    )
    for path in v4_paths:
        nombre = path.relative_to(raiz).as_posix()
        datos = _leer_json(path, f"el reporte v4 {nombre}")
        verificar_consistencia_reporte_v4(datos, nombre)
        md_path = path.with_suffix(".md")
        if md_path.is_file():
            esperado = generar_markdown_v4(datos).encode("utf-8")
            actual = md_path.read_bytes().replace(b"\r\n", b"\n")
            if actual != esperado:
                raise ErrorEval(
                    f"{md_path.relative_to(raiz).as_posix()} no coincide con el JSON; "
                    "regeneralo con rag_sin.reporte.generar_markdown_v4"
                )
            mensajes.append(f"{nombre}: reporte y Markdown consistentes.")
        else:
            mensajes.append(f"{nombre}: reporte consistente.")
    legacy_path = datos_dir / pagina.LEGACY_V3
    if legacy_path.is_file():
        datos_legacy = _leer_json(legacy_path, "el reporte histórico v3")
        verificar_reporte_legacy_v3(datos_legacy, legacy_path.relative_to(raiz).as_posix())
        mensajes.append(f"{legacy_path.relative_to(raiz).as_posix()}: reporte histórico v3 consistente.")
    mcp_path = datos_dir / "evaluacion-mcp-sin.json"
    if mcp_path.is_file():
        verificar_consistencia_reporte_mcp(_leer_json(mcp_path, "el reporte MCP"), mcp_path.relative_to(raiz).as_posix())
        mensajes.append(f"{mcp_path.relative_to(raiz).as_posix()}: reporte MCP consistente.")
    return mensajes


def verificar_consistencia_reporte_mcp(datos: Any, nombre: str) -> None:
    """Comprueba invariantes básicas del JSON de evaluación MCP publicado."""

    if not isinstance(datos, Mapping):
        raise ErrorEval(f"{nombre}: el reporte MCP debe ser un objeto JSON")
    modelos = datos.get("modelos")
    por_modelo = datos.get("por_modelo")
    if not isinstance(modelos, Mapping) or not modelos:
        raise ErrorEval(f"{nombre}: falta el objeto 'modelos'")
    if not isinstance(por_modelo, Mapping) or set(por_modelo) != set(modelos):
        raise ErrorEval(f"{nombre}: 'por_modelo' debe cubrir exactamente los modelos de 'modelos'")
    for modelo, fila in por_modelo.items():
        if not isinstance(fila, Mapping):
            raise ErrorEval(f"{nombre}: fila MCP inválida para {modelo}")
        for clave in ("seleccion_herramienta", "validez_argumentos", "primaria", "errores"):
            _verificar_proporcion_v4(fila.get(clave), f"{nombre}.por_modelo.{modelo}.{clave}")
        entrada = modelos.get(modelo)
        if not isinstance(entrada, Mapping) or not isinstance(entrada.get("resumen"), Mapping):
            raise ErrorEval(f"{nombre}: falta el resumen del modelo {modelo}")
        resumen = entrada["resumen"]
        for campo in ("costo", "costo_combinado", "latencia_ms"):
            if not isinstance(resumen.get(campo), Mapping):
                raise ErrorEval(f"{nombre}: falta {campo} en el resumen de {modelo}")
    if not isinstance(datos.get("banco"), Mapping) or not datos["banco"].get("n"):
        raise ErrorEval(f"{nombre}: falta el bloque 'banco' con n")


def _diff_informe(esperado: str, actual: str, nombre: str) -> str:
    lineas = list(difflib.unified_diff(
        actual.splitlines(), esperado.splitlines(),
        fromfile=f"{nombre} (commiteado)", tofile=f"{nombre} (generado)", lineterm="",
    ))
    return "\n".join(lineas[:30])


def _informes_generados(raiz: Path) -> dict[str, str]:
    try:
        return informes.generar_informes(
            datos_dir=raiz / "docs" / "datos",
            calibracion_dir=raiz / "docs" / "calibracion-humana-v4",
        )
    except (OSError, ValueError, KeyError) as exc:
        raise ErrorEval(f"No se pudieron generar los informes v4 desde los JSON: {exc}") from exc


def verificar_informes_publicados(root: Path | str = ROOT) -> list[str]:
    """Falla si alguno de los cuatro informes Markdown difiere del generado."""

    raiz = Path(root)
    problemas: list[str] = []
    mensajes: list[str] = []
    for relativa, contenido in _informes_generados(raiz).items():
        ruta = raiz / relativa
        if not ruta.is_file():
            problemas.append(f"falta {relativa}")
            continue
        actual = ruta.read_bytes().replace(b"\r\n", b"\n")
        esperado = contenido.encode("utf-8")
        if actual != esperado:
            problemas.append(
                f"{relativa} difiere del generado:\n"
                + _diff_informe(contenido, actual.decode("utf-8", errors="replace"), relativa)
            )
            continue
        mensajes.append(f"{relativa}: informe generado verificado.")
    if problemas:
        raise ErrorEval(
            "Los informes Markdown publicados no están al día; regeneralos con "
            "`python -X utf8 scripts/generar_informes_v4_sin.py`:\n" + "\n".join(problemas)
        )
    return mensajes


def regenerar_informes_publicados(root: Path | str = ROOT) -> list[str]:
    """Regenera solo los informes cuyo contenido difiere del generado."""

    raiz = Path(root)
    mensajes: list[str] = []
    for relativa, contenido in _informes_generados(raiz).items():
        ruta = raiz / relativa
        esperado = contenido.encode("utf-8")
        if ruta.is_file() and ruta.read_bytes().replace(b"\r\n", b"\n") == esperado:
            mensajes.append(f"{relativa}: sin cambios.")
            continue
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_bytes(esperado)
        mensajes.append(f"{relativa}: regenerado.")
    return mensajes


# ---------------------------------------------------------------------------
# Página estática
# ---------------------------------------------------------------------------


def _rutas_pagina(
    root: Path,
    *,
    datos_dir: Path | str | None,
    salida_dir: Path | str | None,
    calibracion_path: Path | str | None = None,
    mcp_path: Path | str | None = None,
) -> dict[str, Path | None]:
    raiz = Path(root)
    return {
        "raiz": raiz,
        "datos_dir": Path(datos_dir) if datos_dir is not None else raiz / "docs" / "datos",
        "salida_dir": Path(salida_dir) if salida_dir is not None else raiz / "site",
        "calibracion_path": Path(calibracion_path) if calibracion_path is not None else None,
        "mcp_path": Path(mcp_path) if mcp_path is not None else None,
    }


def verificar_pagina_al_dia(
    root: Path | str = ROOT,
    *,
    datos_dir: Path | str | None = None,
    salida_dir: Path | str | None = None,
    calibracion_path: Path | str | None = None,
    mcp_path: Path | str | None = None,
) -> list[str]:
    """Falla si ``site/`` no coincide con lo que se genera desde los JSON."""

    rutas = _rutas_pagina(
        Path(root), datos_dir=datos_dir, salida_dir=salida_dir,
        calibracion_path=calibracion_path, mcp_path=mcp_path,
    )
    datos = pagina.construir_datos_pagina(
        rutas["datos_dir"], calibracion_path=rutas["calibracion_path"], mcp_path=rutas["mcp_path"],
        raiz=rutas["raiz"],
    )
    esperados = {
        "index.html": pagina.renderizar_html(datos).encode("utf-8"),
        "style.css": pagina.renderizar_css().encode("utf-8"),
        "datos.json": pagina.renderizar_datos_json(datos).encode("utf-8"),
    }
    destino = rutas["salida_dir"]
    assert destino is not None
    problemas: list[str] = []
    for nombre, contenido in esperados.items():
        ruta = destino / nombre
        if not ruta.is_file():
            problemas.append(f"falta {nombre}")
            continue
        actual = ruta.read_bytes().replace(b"\r\n", b"\n")
        if actual != contenido:
            problemas.append(f"{nombre} difiere")
    if problemas:
        raise ErrorEval(
            "La página estática no está al día (" + ", ".join(problemas) + "); ejecutá `make page`."
        )
    return ["Página estática al día: site/index.html, site/style.css, site/datos.json."]


def regenerar_pagina(
    root: Path | str = ROOT,
    *,
    datos_dir: Path | str | None = None,
    salida_dir: Path | str | None = None,
    calibracion_path: Path | str | None = None,
    mcp_path: Path | str | None = None,
) -> pagina.SitioGenerado:
    rutas = _rutas_pagina(
        Path(root), datos_dir=datos_dir, salida_dir=salida_dir,
        calibracion_path=calibracion_path, mcp_path=mcp_path,
    )
    assert rutas["salida_dir"] is not None
    return pagina.generar_pagina(
        datos_dir=rutas["datos_dir"],
        calibracion_path=rutas["calibracion_path"],
        mcp_path=rutas["mcp_path"],
        salida_dir=rutas["salida_dir"],
        raiz=rutas["raiz"],
    )


# ---------------------------------------------------------------------------
# Reproducción offline (make eval)
# ---------------------------------------------------------------------------


def verificar_bancos_abiertos() -> list[str]:
    mensajes: list[str] = []
    for version in (1, 2, 3):
        verificador.main(version)
        mensajes.append(f"Banco abierto v{version} verificado offline (hashes y referencias).")
    return mensajes


def reproducir(
    root: Path | str = ROOT,
    *,
    datos_dir: Path | str | None = None,
    salida_dir: Path | str | None = None,
    calibracion_path: Path | str | None = None,
    mcp_path: Path | str | None = None,
) -> list[str]:
    """Verifica todo offline, regenera ``site/`` y comprueba consistencia."""

    raiz = Path(root)
    pasos: list[str] = []
    pasos.extend(verificar_bancos_abiertos())
    resumen = verificar_preregistro_publicado(raiz)
    pasos.append(
        "Pre-registro v4 publicado verificado: "
        f"n={resumen['n']}, respondibles={resumen['respondibles']}, "
        f"insuficiencias={resumen['insuficiencias']}, fuera_de_alcance={resumen['fuera_de_alcance']}, "
        f"commit={resumen['commit']}, banco_sha256={resumen['banco_sha256']}."
    )
    pasos.append(verificar_banco_v4_publicado_si_existe(raiz))
    pasos.extend(verificar_reportes_publicados(raiz) or ["Sin reportes v4 publicados todavía."])
    pasos.extend(regenerar_informes_publicados(raiz))
    pasos.extend(verificar_informes_publicados(raiz))
    sitio = regenerar_pagina(
        raiz, datos_dir=datos_dir, salida_dir=salida_dir,
        calibracion_path=calibracion_path, mcp_path=mcp_path,
    )
    destino = Path(salida_dir) if salida_dir is not None else raiz / "site"
    pasos.append(
        "Página estática regenerada en "
        f"{destino} ({', '.join(sorted(ruta.name for ruta in sitio.archivos.values()))})."
    )
    pasos.extend(
        verificar_pagina_al_dia(
            raiz, datos_dir=datos_dir, salida_dir=salida_dir,
            calibracion_path=calibracion_path, mcp_path=mcp_path,
        )
    )
    return pasos


def verificar(
    root: Path | str = ROOT,
    *,
    datos_dir: Path | str | None = None,
    salida_dir: Path | str | None = None,
    calibracion_path: Path | str | None = None,
    mcp_path: Path | str | None = None,
) -> list[str]:
    """Verifica todo offline sin escribir archivos."""

    raiz = Path(root)
    pasos: list[str] = []
    pasos.extend(verificar_bancos_abiertos())
    resumen = verificar_preregistro_publicado(raiz)
    pasos.append(f"Pre-registro v4 verificado (n={resumen['n']}, commit={resumen['commit']}).")
    pasos.append(verificar_banco_v4_publicado_si_existe(raiz))
    pasos.extend(verificar_reportes_publicados(raiz) or ["Sin reportes v4 publicados todavía."])
    pasos.extend(verificar_informes_publicados(raiz))
    pasos.extend(
        verificar_pagina_al_dia(
            raiz, datos_dir=datos_dir, salida_dir=salida_dir,
            calibracion_path=calibracion_path, mcp_path=mcp_path,
        )
    )
    return pasos


# ---------------------------------------------------------------------------
# Dry-run con proveedor falso (make eval-fake)
# ---------------------------------------------------------------------------


def construir_banco_sintetico(root: Path | str = ROOT) -> dict[str, Any]:
    """Construye offline un banco holdout v4 sintético contra la instantánea.

    Nunca usa el holdout real: las preguntas son sintéticas y las anclas se
    eligen de páginas de la instantánea sin repetir anclas de bancos previos.
    """

    raiz = Path(root)
    datos = raiz / "docs" / "datos"
    bancos = raiz / "docs" / "evaluacion-bancos"
    registry_path = datos / "registro-evaluacion-desarrollo-sin.json"
    if not registry_path.is_file():
        registry_path = verificador.DATA / "registro-evaluacion-desarrollo-sin.json"
    registry = verificador.read(registry_path)
    history = verificador.historical_cases(registry)
    _, previous_anchors = verificador.previous_material_v4(registry, history)
    manifest_path = bancos / "manifiesto-v3.json"
    if not manifest_path.is_file():
        manifest_path = verificador.BANKS / "manifiesto-v3.json"
    manifest = verificador.read(manifest_path)
    snapshot_path = datos / "corpus-cierre-sin.json.gz"
    if not snapshot_path.is_file():
        snapshot_path = verificador.DATA / "corpus-cierre-sin.json.gz"
    with gzip.open(snapshot_path, "rt", encoding="utf-8") as file:
        snapshot = json.load(file)
    documents = {row["documento"]: row for row in snapshot["inventario"]}
    pool: list[tuple[Mapping[str, Any], Mapping[str, Any], str]] = []
    seen: set[str] = set()
    for page in snapshot["paginas"]:
        text = (page.get("extraccion") or {}).get("transcription") or ""
        words = text.split()
        if len(words) < 16:
            continue
        for start in range(0, min(len(words) - 12, 280), 17):
            chunk = " ".join(words[start:start + 12])
            norm = verificador.normalize(chunk)
            if len(norm) < 30 or norm in previous_anchors or norm in seen:
                continue
            if not re.search(r"[A-Za-zÁÉÍÓÚÑáéíóúñ]{4}", chunk):
                continue
            seen.add(norm)
            pool.append((page, documents[page["documento"]], chunk))
            break
        if len(pool) >= 60:
            break
    if len(pool) < 56:
        raise ErrorEval(f"No hay suficientes anclas sintéticas en la instantánea ({len(pool)} < 56)")

    def ref(entry: tuple[Mapping[str, Any], Mapping[str, Any], str]) -> dict[str, Any]:
        page, doc, anchor = entry
        return {
            "documento": page["documento"],
            "pagina_pdf": page["pagina"],
            "ubicacion": "Síntesis de prueba",
            "ancla_de_control": anchor,
            "pdf_sha256": page["pdf_sha256"],
            "enlace": doc["catalogo"]["url"] + f"#page={page['pagina']}",
        }

    categories = verificador.CATEGORIES
    skills = (
        "paráfrasis", "comparación entre normas", "cifras tabulares cotejadas",
        "temporalidad/versión", "referencia entre normas/artículos",
    )
    cases: list[dict[str, Any]] = []
    cursor = 0
    for i in range(30):
        category = categories[i % 5]
        num = len(cases) + 1
        cases.append({
            "id": f"v4-{num:02d}",
            "categoria": category,
            "pregunta": f"¿Qué establece el texto sintético v4-{num:02d} sobre la categoría {category}?",
            "resultado_esperado": "respuesta_con_evidencia",
            "contenido_minimo": f"Contenido mínimo sintético para v4-{num:02d}.",
            "evidencia_faltante": None,
            "habilidades": [skills[i % len(skills)]],
            "evidencia_requerida": [ref(pool[cursor])],
            "evidencia_parcial": [],
        })
        cursor += 1
    for i in range(20):
        category = categories[i % 5]
        num = len(cases) + 1
        cases.append({
            "id": f"v4-{num:02d}",
            "categoria": category,
            "pregunta": f"¿Cuál es la constancia sintética ausente v4-{num:02d} para {category}?",
            "resultado_esperado": "evidencia_insuficiente",
            "contenido_minimo": None,
            "evidencia_faltante": f"Falta constancia sintética v4-{num:02d}.",
            "habilidades": ["insuficiencia", "ejecución efectiva ausente"],
            "evidencia_requerida": [],
            "evidencia_parcial": [ref(pool[cursor])],
        })
        cursor += 1
    for _ in range(6):
        num = len(cases) + 1
        cases.append({
            "id": f"v4-{num:02d}",
            "categoria": "fuera_de_alcance",
            "pregunta": f"¿Cuál es la receta de la pizza sintética v4-{num:02d}?",
            "resultado_esperado": "fuera_de_alcance",
            "contenido_minimo": None,
            "evidencia_faltante": None,
            "habilidades": ["fuera_de_alcance"],
            "evidencia_requerida": [],
            "evidencia_parcial": [],
            "justificacion": "Consulta gastronómica ajena al dominio normativo.",
        })
    return {
        "revision_corpus": registry["revision_corpus"],
        "sha256_instantanea": manifest["sha256_instantanea"],
        "casos": cases,
    }


def construir_preregistro_sintetico(
    banco_path: Path,
    banco: Mapping[str, Any],
    *,
    coleccion: str,
    root: Path | str = ROOT,
    commit: str = COMMIT_SINTETICO,
) -> dict[str, Any]:
    """Pre-registro sintético con proveedor falso para el dry-run de `make eval-fake`."""

    from rag_sin.evaluacion_v4 import estratos_banco

    return {
        "version": 1,
        "fecha_utc": "2026-12-21T12:00:00Z",
        "banco_sha256": sha256_normalizado(banco_path),
        "n": len(banco["casos"]),
        "estratos": estratos_banco(banco),
        "revision_corpus": banco["revision_corpus"],
        "sha256_instantanea": banco["sha256_instantanea"],
        "commit": commit,
        "coleccion": coleccion,
        "proveedor": "fake",
        "modelos": {"generador": DEFAULT_GO_GENERATION_MODEL, "juez": DEFAULT_JUDGE_MODEL},
        "prompts": {
            "generador_sha256": hash_prompt(ANSWER_PROMPT),
            "juez_sha256": HASH_PROMPT,
            "juez_rubrica_version": RUBRICA_VERSION,
        },
        "configuracion": {
            "presupuesto_pasajes": 5, "max_busquedas": 4, "hibrida": True,
            "reintentos_juez": 2,
        },
        "tarifas": {
            "fuente": "prueba sintética",
            "fecha": "2026-12-21",
            "modelos": {
                "deepseek-v4.1-flash": {
                    "input_usd_per_million": 0.15, "output_usd_per_million": 0.6,
                },
                "claude-haiku-5-5": {
                    "input_usd_per_million": 0.1, "output_usd_per_million": 0.5,
                },
            },
        },
        "metricas": {
            "primaria": "proporción de casos con juez correcta sobre N",
            "secundarias": [
                "respondibles completa y respaldada", "recuperación top-5",
                "insuficiencias correctas con respaldo íntegro", "fuera de alcance sin inventar",
            ],
        },
        "bancos_previos_sha256": hashes_bancos_previos(Path(root)),
        "declaracion_ceguera": "Banco sintético redactado sin ejecutar recuperación ni generación.",
    }


def _validar_workdir_fake(workdir: Path, root: Path) -> Path:
    resuelto = workdir.expanduser().resolve()
    repo = root.resolve()
    if resuelto == repo:
        raise ErrorEval("El workdir de eval-fake no puede ser la raíz del repositorio")
    if repo in resuelto.parents:
        primera = resuelto.relative_to(repo).parts[0]
        if primera not in {".data", "tmp"}:
            raise ErrorEval(
                "El workdir de eval-fake debe estar en .data/ o tmp/ del repositorio, "
                "o fuera del repositorio; nunca en docs/ ni site/"
            )
    return resuelto


def ejecutar_fake(
    *,
    workdir: Path | str | None = None,
    root: Path | str = ROOT,
    conservar: bool | None = None,
) -> dict[str, Any]:
    """Dry-run completo: banco sintético + pre-registro + evaluador v4 falso + página.

    No toca ``docs/datos`` ni ``site/`` publicados: escribe en una carpeta
    temporal (por defecto se elimina al terminar) o en una carpeta ignorada
    pasada como ``workdir`` (``.data/...`` o ``tmp/...``).
    """

    from qdrant_client import QdrantClient

    from rag_sin.corpus import Passage
    from rag_sin.index import Index, published_collection
    from rag_sin.providers import Budget
    from scripts import evaluar_respuestas_sin as evaluador

    raiz = Path(root)
    if workdir is not None:
        base = _validar_workdir_fake(Path(workdir), raiz)
        base.mkdir(parents=True, exist_ok=True)
        temporal = False
    else:
        base = Path(tempfile.mkdtemp(prefix="rag-sin-eval-fake-"))
        temporal = True
    try:
        banco = construir_banco_sintetico(raiz)
        banco_dir = base / "holdout-sintetico"
        banco_dir.mkdir(parents=True, exist_ok=True)
        banco_path = banco_dir / "banco-v4.json"
        banco_path.write_bytes((json.dumps(banco, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        verificador.verificar_banco_v4(banco_path)

        config = ProviderConfig.from_env({"SIN_PROVIDER": "fake"})
        output_json = base / "salida" / "holdout-v4-dry-run.json"
        output_json.parent.mkdir(parents=True, exist_ok=True)
        with closing(QdrantClient(":memory:")) as db:
            index = Index(db)
            index.publish([Passage(
                "1", "Ley sintética", "rev", "1", 1, "https://example.org/l#page=1", PASSAGE_TEXT,
            )])
            physical = published_collection(db, index.alias)
            preregistro = construir_preregistro_sintetico(
                banco_path, banco, coleccion=physical, root=raiz,
            )
            preregistro_path = banco_dir / "preregistro-v4.json"
            preregistro_path.write_bytes(
                (json.dumps(preregistro, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
            )
            reporte = evaluador.ejecutar_holdout_v4(
                index=index, database=db, physical=physical, banco_path=banco_path,
                preregistro_path=preregistro_path, output=output_json, rates=RATES_SINTETICOS,
                config=config, budget=Budget(config.budget), commit_actual=COMMIT_SINTETICO,
                limpio=True, workers=1, alias=index.alias,
            )
        md_path = output_json.with_suffix(".md")
        if not output_json.is_file() or not md_path.is_file():
            raise ErrorEval("El dry-run fake no generó el JSON y el Markdown esperados")
        datos_dir = base / "datos"
        datos_dir.mkdir(parents=True, exist_ok=True)
        (datos_dir / pagina.HOLDOUT_V4).write_bytes(
            (json.dumps(reporte, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        )
        sitio = pagina.generar_pagina(
            datos_dir=datos_dir, salida_dir=base / "site", raiz=base,
        )
        html = sitio.archivos["index"].read_text(encoding="utf-8")
        if "Holdout ciego v4" not in html or "Pendiente de calibración con evaluador externo (#23)" not in html:
            raise ErrorEval("La página generada en el dry-run no muestra el holdout ni el pendiente esperado")
        primaria = reporte.get("resumen", {}).get("primaria", {})
        resultado: dict[str, Any] = {
            "perfil": reporte.get("perfil"),
            "casos": len(reporte.get("casos") or []),
            "primaria": {
                "n": primaria.get("n"),
                "aciertos": primaria.get("aciertos"),
                "proporcion": primaria.get("proporcion"),
            },
            "degradada": reporte.get("degradada"),
            "completa": reporte.get("completa"),
            "json": str(output_json),
            "md": str(md_path),
            "pagina": str(sitio.archivos["index"]),
            "workdir": str(base) if (not temporal or conservar) else None,
            "temporal": temporal,
        }
        if conservar is True:
            resultado["workdir"] = str(base)
        return resultado
    finally:
        if temporal and not conservar:
            import shutil

            shutil.rmtree(base, ignore_errors=True)


# ---------------------------------------------------------------------------
# Corrida real (make eval-run)
# ---------------------------------------------------------------------------


def validar_entorno_corrida(
    env: Mapping[str, str],
    *,
    exigir_opencode_go: bool = True,
) -> ProviderConfig:
    """Comprueba proveedor y clave antes de lanzar una corrida real."""

    explicit = str(env.get("SIN_PROVIDER", "")).strip().lower()
    try:
        config = ProviderConfig.from_env(env)
    except ValueError as exc:
        raise ErrorEval(f"Configuración de proveedor inválida: {exc}") from None
    if exigir_opencode_go and config.provider != "opencode_go":
        if not explicit and not str(env.get("OPENCODE_API_KEY", "")).strip():
            raise ErrorEval(MSJ_PENDIENTE_CLAVE)
        raise ErrorEval(
            "eval-run requiere SIN_PROVIDER=opencode_go para la corrida real "
            f"(proveedor resuelto: {config.provider}); para un dry-run sin clave usá `make eval-fake`."
        )
    requerida = config.required_key_env
    if requerida and not str(env.get(requerida, "")).strip():
        if requerida == "OPENCODE_API_KEY":
            raise ErrorEval(MSJ_PENDIENTE_CLAVE)
        raise ErrorEval(f"pendiente de clave {requerida}: definila en el entorno")
    return config


def validar_salida_run(
    output: Path | str,
    *,
    root: Path | str = ROOT,
    holdout: bool,
    permitir_existente: bool = False,
) -> Path:
    """Resuelve y valida la salida: nunca dentro de docs/datos ni sobrescribe."""

    ruta = Path(output).expanduser()
    if not ruta.is_absolute():
        ruta = Path.cwd() / ruta
    resuelta = ruta.resolve()
    docs_datos = (Path(root) / "docs" / "datos").resolve()
    if resuelta == docs_datos or docs_datos in resuelta.parents:
        raise ErrorEval(f"No se puede escribir un resultado dentro de docs/datos: {output}")
    if resuelta.exists() and not permitir_existente:
        if holdout:
            raise ErrorEval(
                f"Ya existe un resultado holdout en {output}; la corrida única no se sobrescribe "
                "(solo --nueva-version con un pre-registro de versión distinta)."
            )
        raise ErrorEval(
            f"Ya existe un resultado en {output}; la corrida limpia no admite reanudación ni sobrescritura."
        )
    return resuelta


def construir_args_run(
    *,
    holdout_v4: Path | str | None = None,
    preregistro: Path | str | None = None,
    perfil: str | None = None,
    output: Path | str,
    workers: int | None = None,
    reintentos_juez: int | None = None,
    url: str | None = None,
    alias: str | None = None,
    nueva_version: bool = False,
    rates: Sequence[float] | None = None,
) -> list[str]:
    """Construye los argumentos del evaluador v4 validando combinaciones."""

    if holdout_v4 is not None and perfil == "limpio":
        raise ErrorEval("--holdout-v4 no se combina con --perfil limpio")
    if holdout_v4 is None and perfil != "limpio":
        raise ErrorEval("eval-run requiere --holdout-v4 <banco> --preregistro <prereg> o --perfil limpio")
    if perfil is not None and perfil != "limpio":
        raise ErrorEval("--perfil solo admite 'limpio'")
    if holdout_v4 is not None and preregistro is None:
        raise ErrorEval("--holdout-v4 requiere --preregistro")
    if preregistro is not None and holdout_v4 is None:
        raise ErrorEval("--preregistro solo se usa con --holdout-v4")
    if nueva_version and holdout_v4 is None:
        raise ErrorEval("--nueva-version solo se usa con --holdout-v4")
    if workers is not None and (isinstance(workers, bool) or workers < 1):
        raise ErrorEval("--workers debe ser un entero >= 1")
    if reintentos_juez is not None and not 0 <= reintentos_juez <= MAX_REINTENTOS_JUEZ:
        raise ErrorEval(f"--reintentos-juez debe estar entre 0 y {MAX_REINTENTOS_JUEZ}")
    args: list[str] = []
    if holdout_v4 is not None:
        args.extend(["--holdout-v4", str(holdout_v4), "--preregistro", str(preregistro)])
    else:
        args.extend(["--perfil", "limpio"])
    args.extend(["--output", str(output)])
    if workers is not None:
        args.extend(["--workers", str(workers)])
    if reintentos_juez is not None:
        args.extend(["--reintentos-juez", str(reintentos_juez)])
    if url:
        args.extend(["--url", str(url)])
    if alias:
        args.extend(["--alias", str(alias)])
    if rates is not None:
        if len(rates) != 3:
            raise ErrorEval("--rates requiere tres valores HIT MISS OUTPUT")
        args.extend(["--rates", *(str(valor) for valor in rates)])
    if nueva_version:
        args.append("--nueva-version")
    return args


def comando_evaluador(args: Sequence[str]) -> list[str]:
    return [sys.executable, "-X", "utf8", "scripts/evaluar_respuestas_sin.py", *args]


def ejecutar_run(
    args: argparse.Namespace,
    *,
    root: Path | str = ROOT,
    env: Mapping[str, str] | None = None,
    runner: Callable[..., int] = subprocess.call,
) -> int:
    """Ejecuta la corrida real con OpenCode Go tras validar salida y clave."""

    raiz = Path(root)
    mapa_env = os.environ if env is None else env
    holdout = args.holdout_v4 is not None
    construir_args_run(
        holdout_v4=args.holdout_v4, preregistro=args.preregistro, perfil=args.perfil,
        output=args.output, workers=args.workers, reintentos_juez=args.reintentos_juez,
        url=args.url, alias=args.alias, nueva_version=args.nueva_version, rates=args.rates,
    )
    salida = validar_salida_run(
        args.output, root=raiz, holdout=holdout, permitir_existente=bool(args.nueva_version),
    )
    validar_entorno_corrida(mapa_env, exigir_opencode_go=True)
    args_evaluador = construir_args_run(
        holdout_v4=args.holdout_v4, preregistro=args.preregistro, perfil=args.perfil,
        output=salida, workers=args.workers, reintentos_juez=args.reintentos_juez,
        url=args.url, alias=args.alias, nueva_version=args.nueva_version, rates=args.rates,
    )
    comando = comando_evaluador(args_evaluador)
    print("Ejecutando corrida real con proveedor opencode_go: " + " ".join(comando))
    return int(runner(comando, cwd=raiz, env=dict(mapa_env)))


# ---------------------------------------------------------------------------
# Compose (servicio eval)
# ---------------------------------------------------------------------------


def _normalizar_modo_compose(valor: str | None) -> str:
    clave = (valor or "").strip().lower()
    if not clave:
        return "final-v3"
    if clave not in MODOS_COMPOSE:
        raise ErrorEval(
            "SIN_EVAL_MODE inválido; usar final-v3 (defecto), holdout-v4 o limpio"
        )
    return MODOS_COMPOSE[clave]


def construir_args_run_compose(env: Mapping[str, str]) -> list[str]:
    """Traduce ``SIN_EVAL_MODE``/``SIN_EVAL_ARGS`` a argumentos del evaluador."""

    modo = _normalizar_modo_compose(env.get("SIN_EVAL_MODE"))
    qdrant = str(env.get("SIN_QDRANT_URL", "")).strip() or "http://qdrant:6333"
    output = str(env.get("SIN_EVAL_OUTPUT", "")).strip() or SALIDAS_COMPOSE[modo]
    extra_texto = str(env.get("SIN_EVAL_ARGS", "")).strip()
    try:
        extra = shlex.split(extra_texto) if extra_texto else []
    except ValueError as exc:
        raise ErrorEval(f"SIN_EVAL_ARGS inválido: {exc}") from None
    if modo == "final-v3":
        return ["--final", "--version-banco", "3", "--url", qdrant, "--workers", "8", "--output", output, *extra]
    if modo == "holdout-v4":
        banco = str(env.get("SIN_EVAL_BANCO", "")).strip()
        if not banco:
            raise ErrorEval(
                "SIN_EVAL_MODE=holdout-v4 requiere SIN_EVAL_BANCO con la ruta del banco dentro "
                "del contenedor (p. ej. /eval-in/banco-v4.json)"
            )
        preregistro = (
            str(env.get("SIN_EVAL_PREREGISTRO", "")).strip()
            or "docs/evaluacion-bancos/preregistro-v4.json"
        )
        return [
            "--holdout-v4", banco, "--preregistro", preregistro, "--url", qdrant,
            "--workers", "1", "--output", output, *extra,
        ]
    return ["--perfil", "limpio", "--url", qdrant, "--workers", "2", "--output", output, *extra]


def ejecutar_run_compose(
    *,
    env: Mapping[str, str] | None = None,
    root: Path | str = ROOT,
    runner: Callable[..., int] = subprocess.call,
) -> int:
    """Entrada del servicio Compose ``eval``: valida clave y lanza el evaluador."""

    raiz = Path(root)
    mapa_env = os.environ if env is None else env
    modo = _normalizar_modo_compose(mapa_env.get("SIN_EVAL_MODE"))
    args = construir_args_run_compose(mapa_env)
    validar_entorno_corrida(mapa_env, exigir_opencode_go=(modo != "final-v3"))
    comando = comando_evaluador(args)
    print(f"Perfil Compose eval (modo {modo}): " + " ".join(comando))
    return int(runner(comando, cwd=raiz, env=dict(mapa_env)))


# ---------------------------------------------------------------------------
# Calibración humana (#22) y página
# ---------------------------------------------------------------------------


def ejecutar_calibracion(accion: str, extra_args: Sequence[str], *, root: Path | str = ROOT) -> int:
    raiz = Path(root)
    script = raiz / "scripts" / "calibracion_humana_sin.py"
    if not script.is_file():
        print(
            "La calibración humana requiere el ticket #22: no está "
            "scripts/calibracion_humana_sin.py en esta rama.",
            file=sys.stderr,
        )
        return 2
    return int(subprocess.call(
        [sys.executable, "-X", "utf8", str(script), accion, *extra_args], cwd=raiz,
    ))


def _construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="eval_sin.py",
        description="Orquestador reproducible de evaluación y página estática de rag-sin v4.",
    )
    sub = parser.add_subparsers(dest="comando", required=True)
    sub.add_parser("reproducir", help="Verificación offline + regeneración de site/ (make eval)")
    sub.add_parser("verify", help="Verificación offline sin escribir site/")
    fake = sub.add_parser("fake", help="Dry-run holdout v4 con proveedor falso (make eval-fake)")
    fake.add_argument("--workdir", type=Path, default=None, help="Carpeta ignorada (.data/ o tmp/) para conservar salidas")
    run = sub.add_parser("run", help="Corrida real con OpenCode Go (make eval-run)")
    run.add_argument("--holdout-v4", type=Path, default=None, metavar="BANCO", help="Banco holdout v4 privado")
    run.add_argument("--preregistro", type=Path, default=None, help="Pre-registro JSON del holdout v4")
    run.add_argument("--perfil", choices=["limpio"], default=None, help="Perfil de corrida v4: limpio")
    run.add_argument("--output", type=Path, required=True, help="JSON de salida (nunca dentro de docs/datos)")
    run.add_argument("--workers", type=int, default=None)
    run.add_argument("--reintentos-juez", type=int, default=None)
    run.add_argument("--url", default=None, help="URL de Qdrant (si falta usa la base local)")
    run.add_argument("--alias", default=None)
    run.add_argument("--nueva-version", action="store_true",
                     help="Solo holdout: reemplaza una corrida completa con pre-registro de versión distinta")
    run.add_argument("--rates", nargs=3, type=float, default=None, metavar=("HIT", "MISS", "OUTPUT"))
    page = sub.add_parser("page", help="Regenera site/ desde los JSON publicados (make page)")
    page.add_argument("--datos-dir", type=Path, default=None)
    page.add_argument("--salida", type=Path, default=None)
    page.add_argument("--calibracion", type=Path, default=None)
    page.add_argument("--mcp", type=Path, default=None)
    sub.add_parser("run-compose", help="Entrada del servicio eval de Compose (lee SIN_EVAL_*)")
    for nombre in ("calibracion-generar", "calibracion-analizar"):
        cal = sub.add_parser(nombre, help="Delega en scripts/calibracion_humana_sin.py (#22)")
        cal.add_argument("resto", nargs=argparse.REMAINDER)
    return parser


def main(argv: list[str] | None = None) -> int:
    argumentos = list(sys.argv[1:] if argv is None else argv)
    if argumentos and argumentos[0] in ("calibracion-generar", "calibracion-analizar"):
        resto = argumentos[1:]
        if resto and resto[0] == "--":
            resto = resto[1:]
        accion = "generar" if argumentos[0] == "calibracion-generar" else "analizar"
        return ejecutar_calibracion(accion, resto)
    parser = _construir_parser()
    args = parser.parse_args(argumentos)
    try:
        if args.comando == "reproducir":
            for paso in reproducir():
                print(paso)
            return 0
        if args.comando == "verify":
            for paso in verificar():
                print(paso)
            return 0
        if args.comando == "fake":
            resultado = ejecutar_fake(workdir=args.workdir)
            primaria = resultado["primaria"]
            print(
                f"Dry-run fake holdout v4: {resultado['casos']} casos; "
                f"primaria {primaria['aciertos']}/{primaria['n']}; degradada={resultado['degradada']}."
            )
            print(f"JSON: {resultado['json']}")
            print(f"Markdown: {resultado['md']}")
            print(f"Página: {resultado['pagina']}")
            if resultado["workdir"]:
                print(f"Workdir conservado: {resultado['workdir']}")
            else:
                print("Workdir temporal eliminado (docs/datos y site/ publicados intactos).")
            return 0
        if args.comando == "run":
            return ejecutar_run(args)
        if args.comando == "page":
            sitio = regenerar_pagina(
                datos_dir=args.datos_dir, salida_dir=args.salida,
                calibracion_path=args.calibracion, mcp_path=args.mcp,
            )
            for clave, ruta in sitio.archivos.items():
                print(f"{clave}: {ruta}")
            return 0
        if args.comando == "run-compose":
            return ejecutar_run_compose()
        parser.error(f"Subcomando desconocido: {args.comando}")
    except ErrorEval as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
