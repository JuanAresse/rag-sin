"""Estadística reutilizable para proporciones: intervalo de Wilson y agregados.

El cuantil normal estándar para una confianza del 95 % se fija en ``Z_95``
(1,959964). Otras confianzas usan ``statistics.NormalDist``. Con ``n = 0`` no
se informa intervalo ni proporción (``None``) en lugar de inventar un valor.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from math import isfinite, sqrt
from statistics import NormalDist, StatisticsError

Z_95 = 1.959964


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
