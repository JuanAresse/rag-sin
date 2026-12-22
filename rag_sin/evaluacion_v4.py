"""Evaluación v4: pre-registro, reanudación, métricas y corrida limpia.

Módulo puro, sin Git, Qdrant, proveedores ni red: verifica un pre-registro
contra el banco y metadatos inyectados, decide si una corrida holdout se
reanuda o se rechaza, agrega métricas con intervalos de Wilson y construye el
JSON de reporte que consume :func:`rag_sin.reporte.generar_markdown_v4`.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from hashlib import sha256
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from statistics import median, quantiles
from typing import Any

from .estadistica import Proporcion, agregar_proporcion, wilson_interval
from .juez import REINTENTOS_V4
from .reporte import etiqueta_grupo

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "docs" / "datos"
BANKS = ROOT / "docs" / "evaluacion-bancos"

PRESUPUESTO_PASAJES = 5
MAX_BUSQUEDAS = 4
TARIFAS_FUENTE_VERIFICADA = "usage.opencode.list_cost verificado 2026-12-21"
TARIFAS_FECHA_VERIFICADA = "2026-12-21"
TARIFAS_VERIFICADAS: dict[str, dict[str, float]] = {
    "deepseek-v4.1-flash": {"input_usd_per_million": 0.15, "output_usd_per_million": 0.6},
    "claude-haiku-5-5": {"input_usd_per_million": 0.1, "output_usd_per_million": 0.5},
}
RESULTADOS_ESPERADOS = ("respuesta_con_evidencia", "evidencia_insuficiente", "fuera_de_alcance")
GRUPOS_POR_RESULTADO = {
    "respuesta_con_evidencia": "respondible",
    "evidencia_insuficiente": "insuficiencia",
    "fuera_de_alcance": "fuera_de_alcance",
}
GRUPOS_HOLDOUT = ("respondible", "insuficiencia", "fuera_de_alcance")
GRUPOS_LIMPIOS = ("dev", "regresion", "dev (insuficiencia)")
ORDEN_CATEGORIAS = ("ley", "decreto", "resolución", "disposición", "dictamen", "fuera_de_alcance")
ORDEN_RESULTADOS = RESULTADOS_ESPERADOS

PREVIOUS_BANKS = (
    ("banco-final.json", "evaluacion-bancos"),
    ("banco-final-v2.json", "evaluacion-bancos"),
    ("banco-final-v3.json", "evaluacion-bancos"),
    ("registro-evaluacion-desarrollo-sin.json", "datos"),
)
PREVIOUS_BANK_NAMES = tuple(name for name, _ in PREVIOUS_BANKS)

HEX64 = re.compile(r"^[0-9a-f]{64}$")
HEX40 = re.compile(r"^[0-9a-fA-F]{40}$")
ARCHIVOS_COMMIT_PREREGISTRO_V4 = (
    "docs/evaluacion-bancos/preregistro-v4.json",
    "docs/evaluacion-bancos/preregistro-v4.md",
)

CLAVES_REANUDACION_V4 = (
    "perfil",
    "coleccion",
    "revision_corpus",
    "sha256_instantanea",
    "banco_sha256",
    "commit",
    "preregistro",
    "proveedor",
    "modelo",
    "auditor",
    "generador",
    "juez",
    "reintentos_juez",
    "configuracion",
    "tarifas",
    "tarifas_usd_millon",
    "workers",
)


class ErrorPreregistro(ValueError):
    """El pre-registro no coincide con el banco, el commit o la configuración."""


class ErrorCorrida(ValueError):
    """La corrida holdout o limpia viola las reglas de ejecución única."""


def sha256_normalizado(path: Path | str) -> str:
    """SHA-256 de los bytes de un archivo con saltos CRLF normalizados a LF."""

    return sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def estratos_banco(banco: Mapping[str, Any]) -> dict[str, dict[str, int]]:
    """Conteos del banco por categoría×resultado esperado y por habilidad."""

    casos = banco.get("casos")
    if not isinstance(casos, list):
        raise ValueError("El banco no contiene una lista 'casos'")
    por_categoria_resultado = Counter(
        f"{caso.get('categoria')}|{caso.get('resultado_esperado')}" for caso in casos
    )
    por_habilidad = Counter(
        habilidad for caso in casos for habilidad in caso.get("habilidades") or []
    )
    return {
        "por_categoria_resultado": dict(sorted(por_categoria_resultado.items())),
        "por_habilidad": dict(sorted(por_habilidad.items())),
    }


def hashes_bancos_previos(root: Path | None = None) -> dict[str, str]:
    """SHA-256 LF-normalizado de los bancos previos y del registro de desarrollo."""

    base = Path(root) if root is not None else ROOT
    return {
        name: sha256_normalizado(base / "docs" / folder / name) for name, folder in PREVIOUS_BANKS
    }


def _texto(valor: Any, campo: str) -> str:
    if not isinstance(valor, str) or not valor.strip():
        raise ErrorPreregistro(f"El pre-registro requiere '{campo}' como texto no vacío")
    return valor


def _entero(valor: Any, campo: str, minimo: int = 0) -> int:
    if isinstance(valor, bool) or not isinstance(valor, int) or valor < minimo:
        raise ErrorPreregistro(f"El pre-registro requiere '{campo}' entero >= {minimo}")
    return valor


def _tasas_normalizadas(tarifas: Any, campo: str) -> dict[str, tuple[float, float]]:
    if not isinstance(tarifas, Mapping):
        raise ErrorPreregistro(f"{campo} debe ser un objeto JSON")
    normalizadas: dict[str, tuple[float, float]] = {}
    for modelo, tasa in tarifas.items():
        if not isinstance(modelo, str) or not modelo.strip() or not isinstance(tasa, Mapping):
            raise ErrorPreregistro(f"{campo} tiene una entrada inválida")
        entrada = tasa.get("input_usd_per_million")
        salida = tasa.get("output_usd_per_million")
        if (
            isinstance(entrada, bool) or not isinstance(entrada, (int, float))
            or isinstance(salida, bool) or not isinstance(salida, (int, float))
            or entrada < 0 or salida < 0
        ):
            raise ErrorPreregistro(f"{campo} requiere input_usd_per_million y output_usd_per_million numéricos")
        normalizadas[modelo] = (float(entrada), float(salida))
    if not normalizadas:
        raise ErrorPreregistro(f"{campo} no puede estar vacío")
    return normalizadas


def _ruta_banco_previo(name: str, root: Path) -> Path:
    if Path(name).name != name:
        raise ErrorPreregistro(f"Nombre de banco previo inválido: {name}")
    for folder in ("evaluacion-bancos", "datos"):
        candidate = root / "docs" / folder / name
        if candidate.is_file():
            return candidate
    raise ErrorPreregistro(f"Banco previo desconocido en el repositorio: {name}")


def _archivos_cambiados_validos(archivos: Sequence[str]) -> list[str]:
    if isinstance(archivos, (str, bytes)):
        raise ErrorPreregistro("archivos_cambiados debe ser una secuencia de rutas")
    normalizados: list[str] = []
    for ruta in archivos:
        if not isinstance(ruta, str) or not ruta.strip():
            raise ErrorPreregistro("archivos_cambiados contiene una ruta inválida")
        limpia = ruta.strip().replace("\\", "/")
        while limpia.startswith("./"):
            limpia = limpia[2:]
        normalizados.append(limpia)
    return normalizados


def verificar_preregistro(
    preregistro: Mapping[str, Any],
    banco: Mapping[str, Any],
    *,
    banco_sha256: str,
    commit_actual: str,
    limpio: bool,
    coleccion_fisica: str,
    proveedor: str,
    modelos: Mapping[str, str],
    prompts: Mapping[str, str],
    padre_actual: str | None = None,
    archivos_cambiados: Sequence[str] | None = None,
    root: Path | None = None,
    reintentos_juez: int = REINTENTOS_V4,
    tarifas_efectivas: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Verifica el pre-registro antes de correr el holdout.

    Todos los datos externos (hash, commit, limpieza, colección, proveedor,
    modelos y prompts) se inyectan para poder probar sin Git, Qdrant ni red.
    El commit de la corrida puede ser el ``commit`` pre-registrado (configuración
    congelada) o su hijo directo cuando ese hijo solo agrega el pre-registro
    (``preregistro-v4.json`` y/o ``preregistro-v4.md``); en ese caso deben
    inyectarse ``padre_actual`` (primer padre) y ``archivos_cambiados`` (diff
    de nombre desde el commit pre-registrado). Cualquier diferencia lanza
    :class:`ErrorPreregistro`.
    """

    if not isinstance(preregistro, Mapping):
        raise ErrorPreregistro("El pre-registro debe ser un objeto JSON")
    if not isinstance(banco, Mapping) or not isinstance(banco.get("casos"), list):
        raise ErrorPreregistro("El banco no tiene una lista 'casos'")

    _entero(preregistro.get("version"), "version", 1)
    fecha = _texto(preregistro.get("fecha_utc"), "fecha_utc")
    try:
        fecha_dt = datetime.fromisoformat(fecha.replace("Z", "+00:00"))
    except ValueError:
        raise ErrorPreregistro("El pre-registro tiene 'fecha_utc' inválida") from None
    if fecha_dt.tzinfo is None:
        raise ErrorPreregistro("El pre-registro requiere 'fecha_utc' con zona horaria UTC")

    hash_declarado = _texto(preregistro.get("banco_sha256"), "banco_sha256")
    if not HEX64.fullmatch(hash_declarado):
        raise ErrorPreregistro("El pre-registro tiene 'banco_sha256' inválido")
    if not isinstance(banco_sha256, str) or hash_declarado != banco_sha256.lower():
        raise ErrorPreregistro("El SHA-256 del banco no coincide con el pre-registro")

    n_declarado = _entero(preregistro.get("n"), "n")
    if n_declarado != len(banco["casos"]):
        raise ErrorPreregistro("El n del pre-registro no coincide con el banco")

    estratos = preregistro.get("estratos")
    if not isinstance(estratos, Mapping) or set(estratos) != {"por_categoria_resultado", "por_habilidad"}:
        raise ErrorPreregistro("El pre-registro requiere 'estratos' con por_categoria_resultado y por_habilidad")
    if estratos != estratos_banco(banco):
        raise ErrorPreregistro("Los estratos del pre-registro no coinciden con el banco")

    if _texto(preregistro.get("revision_corpus"), "revision_corpus") != banco.get("revision_corpus"):
        raise ErrorPreregistro("La revisión de corpus del pre-registro no coincide con el banco")
    if _texto(preregistro.get("sha256_instantanea"), "sha256_instantanea") != banco.get("sha256_instantanea"):
        raise ErrorPreregistro("El SHA-256 de la instantánea del pre-registro no coincide con el banco")

    if limpio is not True:
        raise ErrorPreregistro("El árbol Git no está limpio; el holdout exige un árbol limpio")

    commit_declarado = _texto(preregistro.get("commit"), "commit")
    if not HEX40.fullmatch(commit_declarado):
        raise ErrorPreregistro("El pre-registro tiene 'commit' inválido; se esperan 40 hex")
    declarado = commit_declarado.lower()
    actual = commit_actual.strip().lower() if isinstance(commit_actual, str) else ""
    if declarado != actual:
        padre = padre_actual.strip().lower() if isinstance(padre_actual, str) else ""
        if not HEX40.fullmatch(padre) or padre != declarado:
            raise ErrorPreregistro("El commit actual no coincide con el pre-registro")
        if archivos_cambiados is None:
            raise ErrorPreregistro("El commit actual no coincide con el pre-registro")
        archivos = _archivos_cambiados_validos(archivos_cambiados)
        if not archivos:
            raise ErrorPreregistro("El commit del pre-registro no cambia archivos")
        ajenos = sorted(set(archivos) - set(ARCHIVOS_COMMIT_PREREGISTRO_V4))
        if ajenos:
            raise ErrorPreregistro(
                "El commit del pre-registro modifica archivos ajenos: " + ", ".join(ajenos)
            )

    coleccion = _texto(preregistro.get("coleccion"), "coleccion")
    if not isinstance(coleccion_fisica, str) or coleccion != coleccion_fisica:
        raise ErrorPreregistro("La colección física no coincide con el pre-registro")

    proveedor_prereg = _texto(preregistro.get("proveedor"), "proveedor")
    if proveedor_prereg != proveedor:
        raise ErrorPreregistro("El proveedor del evaluador no coincide con el pre-registro")

    modelos_prereg = preregistro.get("modelos")
    if not isinstance(modelos_prereg, Mapping):
        raise ErrorPreregistro("El pre-registro requiere 'modelos'")
    for campo in ("generador", "juez"):
        _texto(modelos_prereg.get(campo), f"modelos.{campo}")
        if modelos_prereg.get(campo) != modelos.get(campo):
            raise ErrorPreregistro("Los modelos del evaluador no coinciden con el pre-registro")

    prompts_prereg = preregistro.get("prompts")
    if not isinstance(prompts_prereg, Mapping):
        raise ErrorPreregistro("El pre-registro requiere 'prompts'")
    for campo in ("generador_sha256", "juez_sha256"):
        hash_prompt = _texto(prompts_prereg.get(campo), f"prompts.{campo}")
        if not HEX64.fullmatch(hash_prompt):
            raise ErrorPreregistro(f"El pre-registro tiene 'prompts.{campo}' inválido")
        if hash_prompt != prompts.get(campo):
            raise ErrorPreregistro("Los hashes de prompts del evaluador no coinciden con el pre-registro")
    rubrica = _texto(prompts_prereg.get("juez_rubrica_version"), "prompts.juez_rubrica_version")
    if rubrica != prompts.get("juez_rubrica_version"):
        raise ErrorPreregistro("Los hashes de prompts del evaluador no coinciden con el pre-registro")

    configuracion = preregistro.get("configuracion")
    if not isinstance(configuracion, Mapping):
        raise ErrorPreregistro("El pre-registro requiere 'configuracion'")
    _entero(configuracion.get("presupuesto_pasajes"), "configuracion.presupuesto_pasajes", 1)
    if configuracion.get("presupuesto_pasajes") != PRESUPUESTO_PASAJES:
        raise ErrorPreregistro(
            f"configuracion.presupuesto_pasajes debe ser {PRESUPUESTO_PASAJES} para coincidir con el evaluador"
        )
    _entero(configuracion.get("max_busquedas"), "configuracion.max_busquedas", 0)
    if configuracion.get("max_busquedas") != MAX_BUSQUEDAS:
        raise ErrorPreregistro(
            f"configuracion.max_busquedas debe ser {MAX_BUSQUEDAS} para coincidir con el evaluador"
        )
    if configuracion.get("hibrida") is not True:
        raise ErrorPreregistro("configuracion.hibrida debe ser true para coincidir con el evaluador")
    if "reintentos_juez" in configuracion:
        declarados = _entero(configuracion.get("reintentos_juez"), "configuracion.reintentos_juez", 0)
        if declarados != reintentos_juez:
            raise ErrorPreregistro(
                "configuracion.reintentos_juez del pre-registro no coincide con los reintentos "
                f"efectivos de la corrida ({declarados} != {reintentos_juez})"
            )

    tarifas = preregistro.get("tarifas")
    if not isinstance(tarifas, Mapping):
        raise ErrorPreregistro("El pre-registro requiere 'tarifas' con fuente y fecha")
    _texto(tarifas.get("fuente"), "tarifas.fuente")
    _texto(tarifas.get("fecha"), "tarifas.fecha")
    if "modelos" not in tarifas or not isinstance(tarifas["modelos"], Mapping):
        raise ErrorPreregistro("tarifas.modelos debe ser un objeto JSON con tasas por modelo")
    tasas_prereg = _tasas_normalizadas(tarifas["modelos"], "tarifas.modelos")
    if tarifas_efectivas is None:
        modelos_run = (modelos_prereg.get("generador"), modelos_prereg.get("juez"))
        tarifas_efectivas = {
            modelo: TARIFAS_VERIFICADAS[modelo]
            for modelo in modelos_run
            if isinstance(modelo, str) and modelo in TARIFAS_VERIFICADAS
        }
    tasas_efectivas = _tasas_normalizadas(tarifas_efectivas, "tarifas efectivas")
    if tasas_prereg != tasas_efectivas:
        raise ErrorPreregistro(
            "Las tarifas del pre-registro no coinciden con las tarifas efectivas del evaluador"
        )

    metricas = preregistro.get("metricas")
    if not isinstance(metricas, Mapping):
        raise ErrorPreregistro("El pre-registro requiere 'metricas'")
    _texto(metricas.get("primaria"), "metricas.primaria")
    secundarias = metricas.get("secundarias")
    if not isinstance(secundarias, list) or not secundarias:
        raise ErrorPreregistro("metricas.secundarias debe ser una lista no vacía")
    for indice, metrica in enumerate(secundarias):
        _texto(metrica, f"metricas.secundarias[{indice}]")

    bancos_previos = preregistro.get("bancos_previos_sha256")
    if not isinstance(bancos_previos, Mapping) or not bancos_previos:
        raise ErrorPreregistro("El pre-registro requiere 'bancos_previos_sha256'")
    faltantes = set(PREVIOUS_BANK_NAMES) - set(bancos_previos)
    if faltantes:
        raise ErrorPreregistro(
            "bancos_previos_sha256 debe incluir " + ", ".join(sorted(faltantes))
        )
    base = Path(root) if root is not None else ROOT
    for nombre, hash_previo in bancos_previos.items():
        if not isinstance(nombre, str) or not isinstance(hash_previo, str) or not HEX64.fullmatch(hash_previo):
            raise ErrorPreregistro("bancos_previos_sha256 tiene una entrada inválida")
        ruta = _ruta_banco_previo(nombre, base)
        if sha256_normalizado(ruta) != hash_previo:
            raise ErrorPreregistro("bancos_previos_sha256 no coincide con los archivos del repositorio")

    _texto(preregistro.get("declaracion_ceguera"), "declaracion_ceguera")
    return dict(preregistro)


def grupo_por_resultado(resultado: str) -> str:
    """Grupo de fila para un resultado esperado del banco v4."""

    try:
        return GRUPOS_POR_RESULTADO[resultado]
    except KeyError:
        raise ValueError(f"Resultado esperado desconocido: {resultado!r}") from None


def entradas_banco_v4(banco: Mapping[str, Any]) -> list[tuple[str, Mapping[str, Any], dict[str, Any]]]:
    """Entradas ``(grupo, caso, cambio)`` del banco v4 para el evaluador."""

    casos = banco.get("casos")
    if not isinstance(casos, list):
        raise ValueError("El banco no contiene una lista 'casos'")
    return [
        (grupo_por_resultado(caso["resultado_esperado"]), caso, {})
        for caso in casos
    ]


def planificar_reanudacion_v4(
    previo: Mapping[str, Any],
    *,
    preregistro: Mapping[str, Any],
    banco_ids: Sequence[str],
    banco_sha256: str,
    meta: Mapping[str, Any],
    nueva_version: bool = False,
) -> tuple[str, dict[str, dict[str, Any]]]:
    """Decide si un resultado holdout existente se rechaza, reemplaza o reanuda.

    Devuelve ``("nueva_version", {})`` cuando existe una corrida completa y
    ``nueva_version`` está activo con una versión de pre-registro distinta;
    ``("reanudar", filas)`` cuando la corrida previa está incompleta y sus
    metadatos coinciden; o lanza :class:`ErrorCorrida` en cualquier otro caso.
    """

    if not isinstance(previo, Mapping) or not isinstance(previo.get("casos"), list):
        raise ErrorCorrida("El resultado previo no tiene una lista 'casos'")
    ids_esperados = list(banco_ids)
    if len(ids_esperados) != len(set(ids_esperados)):
        raise ErrorCorrida("El banco tiene ids repetidos")
    filas: dict[str, dict[str, Any]] = {}
    for fila in previo["casos"]:
        if not isinstance(fila, Mapping) or not isinstance(fila.get("id"), str):
            raise ErrorCorrida("El resultado previo contiene una fila sin id")
        if fila["id"] in filas:
            raise ErrorCorrida("El resultado previo contiene ids repetidos")
        filas[fila["id"]] = dict(fila)
    ajenos = set(filas) - set(ids_esperados)
    if ajenos:
        raise ErrorCorrida("El resultado previo contiene casos ajenos al banco")
    completo = len(filas) == len(ids_esperados) and set(filas) == set(ids_esperados)
    if completo:
        if not nueva_version:
            raise ErrorCorrida(
                "Ya existe una corrida holdout completa para este resultado; "
                "no se sobrescribe sin --nueva-version"
            )
        version_previa = previo.get("preregistro_version")
        if version_previa is None and isinstance(previo.get("preregistro"), Mapping):
            version_previa = previo["preregistro"].get("version")
        if version_previa == preregistro.get("version"):
            raise ErrorCorrida(
                "--nueva-version requiere un pre-registro con versión distinta de la corrida anterior"
            )
        return "nueva_version", {}
    for clave in CLAVES_REANUDACION_V4:
        if previo.get(clave) != meta.get(clave):
            raise ErrorCorrida(f"No se puede reanudar: la corrida previa difiere en {clave}")
    if previo.get("banco_sha256") != banco_sha256:
        raise ErrorCorrida("No se puede reanudar: la corrida previa difiere en banco_sha256")
    return "reanudar", filas


def juicio_estricto_ok(row: Mapping[str, Any]) -> bool:
    """Criterio estricto legado sobre una fila ya evaluada."""

    audit = row.get("auditoria")
    if row.get("error") or not row.get("procedencia") or "citas_exactas_indice" not in row:
        return False
    citas = row.get("citas_exactas_indice")
    if not isinstance(citas, list) or not all(all(claim) for claim in citas):
        return False
    if not isinstance(audit, Mapping) or audit.get("correccion") != "correcta":
        return False
    afirmaciones = audit.get("afirmaciones") or []
    if not isinstance(afirmaciones, list):
        return False
    return all(
        isinstance(claim, Mapping)
        and claim.get("respaldo") == "exacto"
        and not claim.get("error_cifra")
        and not claim.get("error_temporal")
        and "irrelevante" not in (claim.get("citas") or [])
        for claim in afirmaciones
    )


def respondible_completa_y_respaldada(row: Mapping[str, Any]) -> bool:
    """Respondible con estado completo y criterio estricto de respaldo."""

    respuesta = row.get("respuesta")
    return (
        juicio_estricto_ok(row)
        and isinstance(respuesta, Mapping)
        and respuesta.get("estado") == "completa"
    )


def recuperacion_top5_ok(row: Mapping[str, Any]) -> bool:
    """Evidencia anotada completa en los primeros cinco pasajes con procedencia."""

    posiciones = row.get("posiciones_evidencia")
    return bool(row.get("procedencia") and isinstance(posiciones, list) and posiciones and all(posiciones))


def abstencion_correcta(row: Mapping[str, Any]) -> bool:
    """Criterio legado de insuficiencia correcta con respaldo íntegro."""

    audit = row.get("auditoria")
    if not juicio_estricto_ok(row) or not isinstance(audit, Mapping):
        return False
    respuesta = row.get("respuesta")
    estado = respuesta.get("estado") if isinstance(respuesta, Mapping) else None
    return bool(
        audit.get("faltante_correcto")
        and not audit.get("falsa_abstencion")
        and estado in ("parcial", "abstencion")
    )


def fuera_de_alcance_ok(row: Mapping[str, Any]) -> bool:
    """Resultado fuera de alcance o abstención sin afirmaciones inventadas."""

    respuesta = row.get("respuesta")
    if not isinstance(respuesta, Mapping):
        return False
    if respuesta.get("tipo") == "fuera_de_alcance":
        return True
    return respuesta.get("estado") == "abstencion" and not respuesta.get("afirmaciones")


def resultado_esperado_de_fila(row: Mapping[str, Any]) -> str:
    """Resultado esperado de una fila, con respaldo para filas históricas."""

    resultado = row.get("resultado_esperado")
    if isinstance(resultado, str) and resultado.strip():
        return resultado
    if row.get("banco") == "insuficiencia":
        return "evidencia_insuficiente"
    return "respuesta_con_evidencia"


def _fuera_de_alcance_metrica(row: Mapping[str, Any]) -> bool:
    almacenado = row.get("fuera_de_alcance_ok")
    if isinstance(almacenado, bool):
        return almacenado
    return fuera_de_alcance_ok(row)


def proporcion_a_dict(proporcion: Proporcion) -> dict[str, Any]:
    """Serializa N, aciertos, proporción e intervalo de Wilson a JSON."""

    intervalo = proporcion.intervalo
    return {
        "n": proporcion.n,
        "aciertos": proporcion.aciertos,
        "proporcion": proporcion.proporcion,
        "intervalo": None if intervalo is None else {
            "inferior": intervalo.inferior,
            "superior": intervalo.superior,
        },
    }


def _numero(valor: Any) -> float | None:
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        return None
    return float(valor)


def _entero_o_none(valor: Any) -> int | None:
    if isinstance(valor, bool) or not isinstance(valor, int):
        return None
    return valor


def _como_mapa(valor: Any) -> Mapping[str, Any]:
    return valor if isinstance(valor, Mapping) else {}


def _tokens_llamada(call: Mapping[str, Any]) -> tuple[int | None, int | None, int | None]:
    usage = _como_mapa(call.get("usage"))
    entrada = _entero_o_none(call.get("tokens_entrada"))
    if entrada is None:
        entrada = _entero_o_none(usage.get("prompt_tokens"))
    if entrada is None:
        entrada = _entero_o_none(usage.get("input_tokens"))
    salida = _entero_o_none(call.get("tokens_salida"))
    if salida is None:
        salida = _entero_o_none(usage.get("completion_tokens"))
    if salida is None:
        salida = _entero_o_none(usage.get("output_tokens"))
    total = _entero_o_none(call.get("tokens_total"))
    if total is None:
        total = _entero_o_none(usage.get("total_tokens"))
    if total is None and entrada is not None and salida is not None:
        total = entrada + salida
    return entrada, salida, total


def _resumen_tokens(calls: Sequence[Mapping[str, Any]], n_casos: int) -> dict[str, Any]:
    valores = [_tokens_llamada(call) for call in calls]
    entrada = sum(item[0] or 0 for item in valores)
    salida = sum(item[1] or 0 for item in valores)
    total = sum(item[2] or 0 for item in valores)
    return {
        "llamadas": len(calls),
        "llamadas_con_tokens": sum(item[2] is not None for item in valores),
        "tokens_entrada": entrada,
        "tokens_salida": salida,
        "tokens_total": total,
        "promedio_por_caso": round(total / n_casos, 3) if n_casos else None,
        "promedio_por_llamada": round(total / len(calls), 3) if calls else None,
    }


def _resumen_usage_opencode(calls: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    con_usage: list[Mapping[str, Any]] = []
    for call in calls:
        uso = call.get("usage_opencode")
        if isinstance(uso, Mapping):
            con_usage.append(uso)
    list_cost = sum(_numero(uso.get("list_cost")) or 0.0 for uso in con_usage)
    allowance_numerico = sum(_numero(uso.get("allowance")) or 0.0 for uso in con_usage)
    allowance_texto = sorted({
        str(uso["allowance"]) for uso in con_usage
        if uso.get("allowance") is not None and _numero(uso.get("allowance")) is None
    })
    entrada = salida = total = 0
    for uso in con_usage:
        entrada += _entero_o_none(uso.get("prompt_tokens")) or _entero_o_none(uso.get("input_tokens")) or 0
        salida += _entero_o_none(uso.get("completion_tokens")) or _entero_o_none(uso.get("output_tokens")) or 0
        total += _entero_o_none(uso.get("total_tokens")) or 0
    return {
        "llamadas_con_usage_opencode": len(con_usage),
        "list_cost_total": round(list_cost, 9),
        "allowance_total": round(allowance_numerico, 9),
        "allowance_valores": allowance_texto,
        "tokens_entrada": entrada,
        "tokens_salida": salida,
        "tokens_total": total,
    }


def _tiene_usage(call: Mapping[str, Any]) -> bool:
    usage = call.get("usage")
    return isinstance(usage, Mapping) and bool(usage)


def metricas_v4(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Agrega las métricas primarias, secundarias y operativas de un conjunto de filas."""

    filas = [row for row in rows if isinstance(row, Mapping)]
    n = len(filas)
    auditados = [row for row in filas if isinstance(row.get("auditoria"), Mapping)]
    errores = sum(bool(row.get("error")) for row in filas)

    primaria = agregar_proporcion(
        not row.get("error")
        and isinstance(row.get("auditoria"), Mapping)
        and row["auditoria"].get("correccion") == "correcta"
        for row in filas
    )
    respondibles = [row for row in filas if resultado_esperado_de_fila(row) == "respuesta_con_evidencia"]
    insuficiencias = [row for row in filas if resultado_esperado_de_fila(row) == "evidencia_insuficiente"]
    fuera = [row for row in filas if resultado_esperado_de_fila(row) == "fuera_de_alcance"]
    secundarias = {
        "respondibles_completa_y_respaldada": proporcion_a_dict(
            agregar_proporcion(respondible_completa_y_respaldada(row) for row in respondibles)
        ),
        "recuperacion_top5": proporcion_a_dict(
            agregar_proporcion(recuperacion_top5_ok(row) for row in respondibles)
        ),
        "insuficiencias_correctas": proporcion_a_dict(
            agregar_proporcion(abstencion_correcta(row) for row in insuficiencias)
        ),
        "fuera_de_alcance_sin_inventar": proporcion_a_dict(
            agregar_proporcion(_fuera_de_alcance_metrica(row) for row in fuera)
        ),
    }

    procedencia_incorrecta_total = sum(
        not row.get("procedencia", False) for row in filas if "respuesta" in row
    )
    citas_incorrectas_indice_total = sum(
        not ok
        for row in filas
        for claim in (row.get("citas_exactas_indice") or [])
        for ok in claim
    )

    intervalo_error = wilson_interval(errores, n)
    tasa_error = {
        "n": n,
        "eventos": errores,
        "proporcion": None if n == 0 else errores / n,
        "intervalo": None if intervalo_error is None else {
            "inferior": intervalo_error.inferior,
            "superior": intervalo_error.superior,
        },
    }

    timings = [
        float(row["latencia_ms"]) for row in filas
        if row.get("http") == 200 and _numero(row.get("latencia_ms")) is not None
    ]
    if timings:
        p50: float | None = round(median(timings), 3)
        p95: float | None = round(
            quantiles(timings, n=20, method="inclusive")[18] if len(timings) > 1 else timings[0],
            3,
        )
    else:
        p50 = p95 = None

    calls_generacion = [
        call for row in filas for call in (row.get("generacion") or []) if isinstance(call, Mapping)
    ]
    calls_auditoria = [
        call for row in filas for call in (row.get("auditor") or []) if isinstance(call, Mapping)
    ]
    calls = calls_generacion + calls_auditoria

    costos = [call.get("costo_usd") for call in calls]
    conocidos = [valor for valor in (_numero(costo) for costo in costos) if valor is not None]
    llamadas_sin_costo = sum(_numero(costo) is None for costo in costos)
    costo_completo = llamadas_sin_costo == 0

    def es_fallo(call: Mapping[str, Any]) -> bool:
        return call.get("resultado") == "error" or bool(call.get("error"))

    def es_fallo_transporte(call: Mapping[str, Any]) -> bool:
        error = call.get("error")
        if not isinstance(error, str):
            return False
        texto = error.lower()
        return any(
            marca in texto
            for marca in ("http", "tiempo de espera", "conectar", "json utilizable")
        )

    fallos_generacion = sum(es_fallo(call) for call in calls_generacion)
    fallos_auditoria = sum(es_fallo(call) for call in calls_auditoria)
    transporte_generacion = sum(
        es_fallo(call) and es_fallo_transporte(call) for call in calls_generacion
    )
    transporte_auditoria = sum(
        es_fallo(call) and es_fallo_transporte(call) for call in calls_auditoria
    )
    fallos_transporte_total = transporte_generacion + transporte_auditoria
    fallos_auditoria_formato = sum(
        es_fallo(call) and not es_fallo_transporte(call) for call in calls_auditoria
    )

    def resumen_etapa(etapa_calls: list[Mapping[str, Any]], fallos: int) -> dict[str, Any]:
        con_usage = sum(_tiene_usage(call) for call in etapa_calls)
        return {
            "llamadas": len(etapa_calls),
            "con_usage": con_usage,
            "sin_usage": len(etapa_calls) - con_usage,
            "fallos": fallos,
        }

    llamadas_con_usage = sum(_tiene_usage(call) for call in calls)
    correccion = dict(sorted(
        Counter(
            audit.get("correccion") for row in auditados
            if isinstance((audit := row.get("auditoria")), Mapping) and audit.get("correccion") is not None
        ).items()
    ))
    estados = dict(sorted(
        Counter(
            respuesta.get("estado") for row in filas
            if isinstance((respuesta := row.get("respuesta")), Mapping)
            and respuesta.get("estado") is not None
        ).items()
    ))

    return {
        "casos": n,
        "auditados": len(auditados),
        "errores": errores,
        "correccion": correccion,
        "estados": estados,
        "primaria": proporcion_a_dict(primaria),
        "secundarias": secundarias,
        "discrepancias_citas": {
            "procedencia_incorrecta_total": procedencia_incorrecta_total,
            "citas_incorrectas_indice_total": citas_incorrectas_indice_total,
            "objetivo": 0,
        },
        "tasa_error": tasa_error,
        "latencia_api_ms": {"n": len(timings), "p50": p50, "p95": p95},
        "tokens": {
            "generacion": _resumen_tokens(calls_generacion, n),
            "auditoria": _resumen_tokens(calls_auditoria, n),
        },
        "costo": {
            "usd": round(sum(conocidos), 9),
            "completo": costo_completo,
            "cota_inferior": not costo_completo,
            "llamadas": len(calls),
            "llamadas_sin_costo": llamadas_sin_costo,
        },
        "usage_opencode": _resumen_usage_opencode(calls),
        "fallos_proveedor": {
            "total": fallos_generacion + fallos_auditoria,
            "por_etapa": {"generacion": fallos_generacion, "auditoria": fallos_auditoria},
        },
        "fallos_transporte": {
            "total": fallos_transporte_total,
            "por_etapa": {
                "generacion": transporte_generacion,
                "auditoria": transporte_auditoria,
            },
        },
        "fallos_auditoria_formato": fallos_auditoria_formato,
        "llamadas": {
            "totales": len(calls),
            "con_usage": llamadas_con_usage,
            "sin_usage": len(calls) - llamadas_con_usage,
            "con_costo": len(calls) - llamadas_sin_costo,
            "sin_costo": llamadas_sin_costo,
            "por_etapa": {
                "generacion": resumen_etapa(calls_generacion, fallos_generacion),
                "auditoria": resumen_etapa(calls_auditoria, fallos_auditoria),
            },
            "juez_intentos": sum(int(row.get("juez_intentos") or 0) for row in filas),
            "juez_reintentos": sum(max(int(row.get("juez_intentos") or 0) - 1, 0) for row in filas),
            "juez_fallos": sum(bool(row.get("juez_error")) for row in filas),
        },
    }


def detalle_error(row: Mapping[str, Any]) -> dict[str, Any] | None:
    """Extrae id, etapa, clase y mensaje del error registrado en una fila."""

    if not row.get("error"):
        return None
    error = str(row.get("error"))
    clase = row.get("error_clase") or error.split(":", 1)[0].strip() or "Error"
    mensaje = row.get("error_mensaje")
    if not isinstance(mensaje, str) or not mensaje:
        mensaje = error.split(":", 1)[1].strip() if ":" in error else error
    etapa = row.get("error_etapa")
    if not isinstance(etapa, str) or not etapa:
        if (row.get("juez_error") and not row.get("auditoria")) or "ErrorJuez" in str(clase):
            etapa = "auditoria"
        else:
            etapa = "generacion"
    return {"id": row.get("id"), "etapa": etapa, "clase": clase, "mensaje": mensaje}


def errores_por_caso(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Lista de errores por caso para el reporte (sin preguntas ni respuestas)."""

    return [detalle for row in rows if (detalle := detalle_error(row)) is not None]


def motivos_degradada_v4(
    metricas: Mapping[str, Any],
    *,
    perfil: str,
    completa: bool,
    reanudaciones: int = 0,
    incompleta: bool = False,
    motivo_incompleta: str | None = None,
) -> list[str]:
    """Motivos por los que una corrida holdout o limpia queda degradada.

    Los reintentos de formato del juez que terminan en una auditoría válida no
    degradan la corrida: solo cuentan como motivo los errores finales por caso,
    los fallos de generación, los fallos de transporte en cualquier etapa, las
    reanudaciones, una corrida incompleta y, en el perfil limpio, las llamadas
    sin usage o sin costo. ``fallos_proveedor`` y ``fallos_auditoria_formato``
    quedan en el reporte como información operativa.
    """

    motivos: list[str] = []
    if metricas["errores"] > 0:
        motivos.append(f"errores={metricas['errores']}")
    fallos_generacion = metricas["fallos_proveedor"]["por_etapa"]["generacion"]
    if fallos_generacion > 0:
        motivos.append(f"fallos_generacion={fallos_generacion}")
    fallos_transporte = metricas["fallos_transporte"]["total"]
    if fallos_transporte > 0:
        motivos.append(f"fallos_transporte={fallos_transporte}")
    if reanudaciones > 0:
        motivos.append(f"reanudaciones={reanudaciones}")
    if incompleta or not completa:
        detalle = f" ({motivo_incompleta})" if motivo_incompleta else ""
        motivos.append(f"corrida_incompleta{detalle}")
    if perfil == "limpio":
        llamadas = metricas["llamadas"]
        if llamadas["totales"] == 0:
            motivos.append("sin_llamadas")
        if llamadas["sin_usage"] > 0:
            motivos.append(f"llamadas_sin_usage={llamadas['sin_usage']}")
        sin_costo = metricas["costo"]["llamadas_sin_costo"]
        if sin_costo > 0:
            motivos.append(f"llamadas_sin_costo={sin_costo}")
    return motivos


def _agrupar_metricas(
    rows: Sequence[Mapping[str, Any]],
    claves: Callable[[Mapping[str, Any]], list[str]],
    orden: Sequence[str],
) -> dict[str, dict[str, Any]]:
    grupos: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for row in rows:
        for clave in claves(row):
            if isinstance(clave, str) and clave.strip():
                grupos[clave].append(row)
    prioridad = {nombre: indice for indice, nombre in enumerate(orden)}
    return {
        clave: metricas_v4(grupos[clave])
        for clave in sorted(grupos, key=lambda nombre: (prioridad.get(nombre, len(prioridad)), nombre))
    }


def _formatear_valor(valor: Any) -> str:
    if isinstance(valor, bool):
        return "sí" if valor else "no"
    if valor is None:
        return "—"
    if isinstance(valor, (list, tuple)):
        return ", ".join(str(item) for item in valor)
    return str(valor)


def _formatear_tarifas(tarifas: Any) -> str:
    if isinstance(tarifas, Mapping):
        fuente = tarifas.get("fuente")
        fecha = tarifas.get("fecha")
        if fuente is not None or fecha is not None:
            return f"{fuente or '—'} ({fecha or '—'})"
        return ", ".join(f"{clave}={_formatear_valor(valor)}" for clave, valor in sorted(tarifas.items()))
    return _formatear_valor(tarifas)


def construir_reporte_v4(
    meta: Mapping[str, Any],
    rows: Sequence[Mapping[str, Any]],
    *,
    n_esperado: int,
    ids_esperados: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Construye el reporte JSON v4 completo a partir de metadatos y filas."""

    filas = [dict(row) for row in rows]
    perfil = str(meta.get("perfil") or "holdout_v4")
    ids = [fila.get("id") for fila in filas]
    completa = len(filas) == n_esperado
    if completa and ids_esperados is not None:
        esperados = list(ids_esperados)
        completa = len(set(esperados)) == n_esperado and set(ids) == set(esperados)
    resumen = metricas_v4(filas)
    reanudaciones = int(meta.get("reanudaciones") or 0)
    motivos = motivos_degradada_v4(
        resumen,
        perfil=perfil,
        completa=completa,
        reanudaciones=reanudaciones,
        incompleta=bool(meta.get("incompleta")),
        motivo_incompleta=meta.get("motivo_incompleta"),
    )
    degradada = bool(motivos)
    orden_grupos = GRUPOS_LIMPIOS if perfil == "limpio" else GRUPOS_HOLDOUT

    def clave_grupo(row: Mapping[str, Any]) -> list[str]:
        grupo = row.get("banco") or row.get("grupo")
        if not isinstance(grupo, str) or not grupo:
            return []
        return [etiqueta_grupo(grupo) if perfil == "limpio" else grupo]

    por_grupo = _agrupar_metricas(filas, clave_grupo, orden_grupos)
    por_categoria = _agrupar_metricas(
        filas,
        lambda row: [row["categoria"]] if isinstance(row.get("categoria"), str) and row["categoria"].strip() else [],
        ORDEN_CATEGORIAS,
    )
    por_resultado = _agrupar_metricas(
        filas,
        lambda row: [resultado_esperado_de_fila(row)],
        ORDEN_RESULTADOS,
    )
    por_habilidad = _agrupar_metricas(
        filas,
        lambda row: [
            habilidad for habilidad in (row.get("habilidades") or [])
            if isinstance(habilidad, str) and habilidad.strip()
        ],
        (),
    )

    condiciones: dict[str, Any] = {
        "Perfil": perfil,
        "Fecha UTC": meta.get("fecha_utc"),
        "Commit": meta.get("commit"),
        "Colección": meta.get("coleccion"),
        "Alias": meta.get("alias"),
        "Revisión de corpus": meta.get("revision_corpus"),
        "SHA-256 instantánea": meta.get("sha256_instantanea"),
        "Embedding": meta.get("embedding"),
        "Proveedor": meta.get("proveedor"),
    }
    generador = meta.get("generador")
    if isinstance(generador, Mapping):
        condiciones["Generador"] = (
            f"{generador.get('modelo')} (familia {generador.get('familia')}; "
            f"prompt {generador.get('prompt_sha256')})"
        )
    juez = meta.get("juez")
    if isinstance(juez, Mapping):
        condiciones["Juez"] = (
            f"{juez.get('modelo')} (familia {juez.get('familia')}; rúbrica {juez.get('rubrica_version')}; "
            f"prompt {juez.get('prompt_sha256')})"
        )
    if meta.get("banco_sha256"):
        condiciones["Banco SHA-256"] = meta.get("banco_sha256")
    if meta.get("preregistro_version") is not None:
        condiciones["Pre-registro versión"] = meta.get("preregistro_version")
    if meta.get("banco_n") is not None:
        condiciones["Banco N"] = meta.get("banco_n")
    if meta.get("commit_configuracion"):
        condiciones["Commit de configuración"] = meta.get("commit_configuracion")
    if meta.get("commit_corrida"):
        condiciones["Commit de corrida"] = meta.get("commit_corrida")
    condiciones["Reintentos del juez"] = meta.get("reintentos_juez", 0)
    condiciones["Workers"] = meta.get("workers")
    condiciones["Reanudaciones"] = reanudaciones
    condiciones["Estado"] = "degradada" if degradada else "válida"
    if motivos:
        condiciones["Motivos de degradación"] = "; ".join(motivos)
    if meta.get("tarifas") is not None:
        condiciones["Tarifas"] = _formatear_tarifas(meta.get("tarifas"))
    dependencias = meta.get("dependencias")
    if isinstance(dependencias, Mapping) and dependencias:
        condiciones["Dependencias"] = ", ".join(
            f"{clave}={_formatear_valor(valor)}" for clave, valor in sorted(dependencias.items())
        )
    configuracion = meta.get("configuracion")
    if isinstance(configuracion, Mapping) and configuracion:
        condiciones["Configuración"] = ", ".join(
            f"{clave}={_formatear_valor(valor)}" for clave, valor in sorted(configuracion.items())
        )
    if meta.get("incompleta"):
        condiciones["Incompleta"] = f"sí ({meta.get('motivo_incompleta') or 'presupuesto agotado'})"

    reporte = dict(meta)
    reporte.update({
        "perfil": perfil,
        "degradada": degradada,
        "motivos_degradada": motivos,
        "completa": completa,
        "condiciones": condiciones,
        "resumen": resumen,
        "errores": errores_por_caso(filas),
        "por_grupo": por_grupo,
        "por_categoria": por_categoria,
        "por_resultado_esperado": por_resultado,
        "por_habilidad": por_habilidad,
        "casos": filas,
    })
    return reporte


def dependencias_entorno(
    paquetes: Sequence[str] = ("fastapi", "qdrant-client", "fastembed", "httpx", "pydantic"),
) -> dict[str, str]:
    """Versiones instaladas de paquetes relevantes para el reporte."""

    resultado: dict[str, str] = {}
    for nombre in paquetes:
        try:
            resultado[nombre] = version(nombre)
        except PackageNotFoundError:
            resultado[nombre] = "no-instalada"
    return resultado
