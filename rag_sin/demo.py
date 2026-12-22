"""Modo demo de solo lectura: configuración y presupuesto de consultas en memoria.

Apagado por defecto. Con ``SIN_DEMO_MODE=readonly`` la API aplica un tope de
consultas por ventana fija (en memoria y por proceso) y un tope de tokens de
salida por consulta. No agrega escrituras ni estado persistente.
"""
from __future__ import annotations

import math
import os
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass

MODO_DEMO_READONLY = "readonly"
MODOS_DEMO_APAGADO = frozenset({"", "off"})

DEMO_MAX_CONSULTAS_DEFECTO = 200
DEMO_PERIODO_SEGUNDOS_DEFECTO = 86400.0
DEMO_MAX_TOKENS_SALIDA_DEFECTO = 900

MENSAJE_LIMITE_DEMO = "Se alcanzó el límite de consultas de la demo; probá más tarde."


def _entero_positivo(env: Mapping[str, str], variable: str, defecto: int) -> int:
    texto = env.get(variable, "").strip()
    if not texto:
        return defecto
    try:
        valor = int(texto)
    except ValueError:
        raise ValueError(f"{variable} debe ser un entero positivo") from None
    if valor < 1:
        raise ValueError(f"{variable} debe ser un entero positivo")
    return valor


def _numero_positivo(env: Mapping[str, str], variable: str, defecto: float) -> float:
    texto = env.get(variable, "").strip()
    if not texto:
        return defecto
    try:
        valor = float(texto)
    except ValueError:
        raise ValueError(f"{variable} debe ser un número positivo de segundos") from None
    if not math.isfinite(valor) or valor <= 0:
        raise ValueError(f"{variable} debe ser un número positivo de segundos")
    return valor


@dataclass(frozen=True)
class DemoConfig:
    activo: bool = False
    max_consultas: int = DEMO_MAX_CONSULTAS_DEFECTO
    periodo_segundos: float = DEMO_PERIODO_SEGUNDOS_DEFECTO
    max_tokens_salida: int = DEMO_MAX_TOKENS_SALIDA_DEFECTO

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> DemoConfig:
        source = os.environ if env is None else env
        modo = source.get("SIN_DEMO_MODE", "").strip().lower()
        if modo not in MODOS_DEMO_APAGADO and modo != MODO_DEMO_READONLY:
            raise ValueError("SIN_DEMO_MODE debe ser 'readonly' u 'off' (vacío = apagado)")
        return cls(
            activo=modo == MODO_DEMO_READONLY,
            max_consultas=_entero_positivo(source, "SIN_DEMO_MAX_CONSULTAS", DEMO_MAX_CONSULTAS_DEFECTO),
            periodo_segundos=_numero_positivo(
                source, "SIN_DEMO_PERIODO_SEGUNDOS", DEMO_PERIODO_SEGUNDOS_DEFECTO,
            ),
            max_tokens_salida=_entero_positivo(
                source, "SIN_DEMO_MAX_TOKENS_SALIDA", DEMO_MAX_TOKENS_SALIDA_DEFECTO,
            ),
        )


@dataclass(frozen=True)
class DecisionDemo:
    permitido: bool
    espera_segundos: int = 0


class LimiteConsultasDemo:
    """Contador en memoria por proceso con ventana fija y reloj inyectable."""

    def __init__(
        self,
        max_consultas: int,
        periodo_segundos: float,
        *,
        clock: Callable[[], float] = time.monotonic,
    ):
        if isinstance(max_consultas, bool) or not isinstance(max_consultas, int) or max_consultas < 1:
            raise ValueError("max_consultas debe ser un entero positivo")
        if (
            isinstance(periodo_segundos, bool)
            or not isinstance(periodo_segundos, (int, float))
            or not math.isfinite(periodo_segundos)
            or periodo_segundos <= 0
        ):
            raise ValueError("periodo_segundos debe ser un número positivo")
        self.max_consultas = max_consultas
        self.periodo_segundos = float(periodo_segundos)
        self._clock = clock
        self._lock = threading.Lock()
        self._inicio: float | None = None
        self._consumidas = 0

    def consumir(self) -> DecisionDemo:
        with self._lock:
            ahora = self._clock()
            if self._inicio is None or ahora - self._inicio >= self.periodo_segundos:
                self._inicio = ahora
                self._consumidas = 0
            if self._consumidas >= self.max_consultas:
                transcurrido = ahora - self._inicio
                restante = math.ceil(self.periodo_segundos - transcurrido)
                espera = max(1, min(math.ceil(self.periodo_segundos), restante))
                return DecisionDemo(permitido=False, espera_segundos=espera)
            self._consumidas += 1
            return DecisionDemo(permitido=True)
