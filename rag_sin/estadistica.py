"""Estadística reutilizable para proporciones: intervalo de Wilson y agregados.

El cuantil normal estándar para una confianza del 95 % se fija en ``Z_95``
(1,959964). Otras confianzas usan ``statistics.NormalDist``. Con ``n = 0`` no
se informa intervalo ni proporción (``None``) en lugar de inventar un valor.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from math import isfinite, sqrt
from statistics import NormalDist, StatisticsError
from typing import Any

Z_95 = 1.959964
ETIQUETAS_VEREDICTO = ("correcta", "parcial", "incorrecta")


@dataclass(frozen=True)
class IntervaloConfianza:
    """Límites inferior y superior de un intervalo de confianza."""

    inferior: float
    superior: float


@dataclass(frozen=True)
class Proporcion:
    """Agregado de una proporción con su intervalo de Wilson."""

    n: int
    aciertos: int
    proporcion: float | None
    intervalo: IntervaloConfianza | None


def _z_para(confianza: float) -> float:
    if isinstance(confianza, bool) or not isinstance(confianza, (int, float)):
        raise ValueError("La confianza debe ser un número entre 0 y 1")
    if not isfinite(confianza) or not 0 < confianza < 1:
        raise ValueError("La confianza debe estar estrictamente entre 0 y 1")
    if confianza == 0.95:
        return Z_95
    try:
        z = NormalDist().inv_cdf((1 + confianza) / 2)
    except StatisticsError as exc:
        raise ValueError("La confianza no produce un cuantil normal finito") from exc
    if not isfinite(z):
        raise ValueError("La confianza no produce un cuantil normal finito")
    return z


def wilson_interval(k: int, n: int, confianza: float = 0.95) -> IntervaloConfianza | None:
    """Intervalo de confianza de Wilson para ``k`` aciertos en ``n`` intentos.

    Lanza ``ValueError`` si ``k`` o ``n`` no son enteros, si ``n < 0``, si
    ``k < 0`` o ``k > n``, o si ``confianza`` no está entre 0 y 1. Con ``n = 0``
    y ``k = 0`` devuelve ``None``: no hay proporción ni intervalo que informar.
    """

    if isinstance(k, bool) or not isinstance(k, int):
        raise ValueError("k debe ser un entero")
    if isinstance(n, bool) or not isinstance(n, int):
        raise ValueError("n debe ser un entero")
    if n < 0:
        raise ValueError("n no puede ser negativo")
    if k < 0 or k > n:
        raise ValueError("k debe estar entre 0 y n")
    z = _z_para(confianza)
    if n == 0:
        return None
    p = k / n
    z2 = z * z
    denominador = 1 + z2 / n
    centro = (p + z2 / (2 * n)) / denominador
    margen = z * sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / denominador
    return IntervaloConfianza(max(0.0, centro - margen), min(1.0, centro + margen))


def wilson_interval_bools(resultados: Iterable[bool], confianza: float = 0.95) -> IntervaloConfianza | None:
    """Intervalo de Wilson sobre una colección de resultados booleanos."""

    valores = [bool(resultado) for resultado in resultados]
    return wilson_interval(sum(valores), len(valores), confianza)


def agregar_proporcion(resultados: Iterable[bool], confianza: float = 0.95) -> Proporcion:
    """Agrega una colección de booleanos en N, aciertos, proporción e IC de Wilson."""

    valores = [bool(resultado) for resultado in resultados]
    n = len(valores)
    aciertos = sum(valores)
    return Proporcion(
        n=n,
        aciertos=aciertos,
        proporcion=None if n == 0 else aciertos / n,
        intervalo=wilson_interval(aciertos, n, confianza),
    )


def _validar_etiquetas(etiquetas: Sequence[str]) -> tuple[str, ...]:
    crudas = tuple(etiquetas)
    if any(not isinstance(etiqueta, str) for etiqueta in crudas):
        raise ValueError("Las etiquetas deben ser textos no vacíos")
    lista = tuple(etiqueta.strip() for etiqueta in crudas)
    if not lista or any(not etiqueta for etiqueta in lista):
        raise ValueError("Las etiquetas deben ser textos no vacíos")
    if len(set(lista)) != len(lista):
        raise ValueError("Las etiquetas no pueden repetirse")
    return lista


def cohen_kappa(
    juicios_a: Sequence[str],
    juicios_b: Sequence[str],
    etiquetas: Sequence[str] = ETIQUETAS_VEREDICTO,
) -> dict[str, Any]:
    """κ de Cohen no ponderado y matriz de confusión para dos series de etiquetas.

    Devuelve ``n``, ``acuerdo`` (proporción observada, ``None`` con ``n = 0``),
    ``observado`` (``po``), ``esperado_por_azar`` (``pe``), ``kappa`` y
    ``matriz`` (filas = ``juicios_a``, columnas = ``juicios_b``). Con
    ``n > 0`` y ``pe = 1`` (una sola clase observada en ambos juicios) κ queda
    indefinido y se devuelve ``None``. Lanza ``ValueError`` si las longitudes
    difieren, si alguna etiqueta es desconocida o si la lista de etiquetas es
    inválida.
    """

    lista_etiquetas = _validar_etiquetas(etiquetas)
    valores_a = list(juicios_a)
    valores_b = list(juicios_b)
    if len(valores_a) != len(valores_b):
        raise ValueError("Los juicios deben tener la misma longitud")
    conocidas = set(lista_etiquetas)
    for valor in valores_a:
        if valor not in conocidas:
            raise ValueError(f"Etiqueta desconocida en juicios_a: {valor!r}")
    for valor in valores_b:
        if valor not in conocidas:
            raise ValueError(f"Etiqueta desconocida en juicios_b: {valor!r}")

    matriz: dict[str, dict[str, int]] = {
        fila: {columna: 0 for columna in lista_etiquetas} for fila in lista_etiquetas
    }
    for valor_a, valor_b in zip(valores_a, valores_b, strict=True):
        matriz[valor_a][valor_b] += 1

    n = len(valores_a)
    if n == 0:
        return {
            "n": 0,
            "acuerdo": None,
            "observado": None,
            "esperado_por_azar": None,
            "kappa": None,
            "matriz": matriz,
        }

    diagonal = sum(matriz[etiqueta][etiqueta] for etiqueta in lista_etiquetas)
    observado = diagonal / n
    marginal_a = {etiqueta: sum(matriz[etiqueta].values()) for etiqueta in lista_etiquetas}
    marginal_b = {
        etiqueta: sum(matriz[fila][etiqueta] for fila in lista_etiquetas)
        for etiqueta in lista_etiquetas
    }
    esperado_por_azar = sum(
        marginal_a[etiqueta] * marginal_b[etiqueta] for etiqueta in lista_etiquetas
    ) / (n * n)
    if esperado_por_azar >= 1.0:
        kappa: float | None = None
    else:
        kappa = (observado - esperado_por_azar) / (1.0 - esperado_por_azar)
    return {
        "n": n,
        "acuerdo": observado,
        "observado": observado,
        "esperado_por_azar": esperado_por_azar,
        "kappa": kappa,
        "matriz": matriz,
    }


def acuerdo_simple(
    valores_a: Sequence[str | None],
    valores_b: Sequence[str | None],
    *,
    no_aplica: str = "no_aplica",
) -> dict[str, Any]:
    """Acuerdo simple entre dos series de etiquetas de una dimensión.

    Los valores ``None`` o vacíos se normalizan a ``no_aplica``. Los pares en
    que ambos lados son ``no_aplica`` se excluyen del denominador
    (``excluidos_no_aplica``); un par con un solo lado ``no_aplica`` cuenta
    como desacuerdo. Devuelve ``n`` (pares aplicables), ``n_total``,
    También devuelve ``porcentaje`` (0–100) y ``matriz`` (filas = ``valores_a``,
    columnas = ``valores_b``).
    """

    lista_a = list(valores_a)
    lista_b = list(valores_b)
    if len(lista_a) != len(lista_b):
        raise ValueError("Las series deben tener la misma longitud")

    def normalizar(valor: str | None) -> str:
        if valor is None or not str(valor).strip():
            return no_aplica
        return str(valor).strip()

    normalizados_a = [normalizar(valor) for valor in lista_a]
    normalizados_b = [normalizar(valor) for valor in lista_b]
    matriz: dict[str, dict[str, int]] = {}
    for valor_a, valor_b in zip(normalizados_a, normalizados_b, strict=True):
        fila = matriz.setdefault(valor_a, {})
        fila[valor_b] = fila.get(valor_b, 0) + 1

    n_total = len(normalizados_a)
    excluidos = sum(
        valor_a == no_aplica and valor_b == no_aplica
        for valor_a, valor_b in zip(normalizados_a, normalizados_b, strict=True)
    )
    aplicables = [
        (valor_a, valor_b)
        for valor_a, valor_b in zip(normalizados_a, normalizados_b, strict=True)
        if not (valor_a == no_aplica and valor_b == no_aplica)
    ]
    coincidencias = sum(valor_a == valor_b for valor_a, valor_b in aplicables)
    n = len(aplicables)
    acuerdo = None if n == 0 else coincidencias / n
    return {
        "n": n,
        "n_total": n_total,
        "excluidos_no_aplica": excluidos,
        "coincidencias": coincidencias,
        "acuerdo": acuerdo,
        "porcentaje": None if acuerdo is None else acuerdo * 100.0,
        "matriz": matriz,
    }
