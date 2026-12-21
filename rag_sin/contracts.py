from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class AfirmacionModelo(BaseModel):
    texto: str = Field(min_length=1)
    evidencias: list[str] = Field(min_length=1)


class RespuestaModelo(BaseModel):
    estado: Literal["completa", "parcial", "abstencion", "fuera_de_alcance"]
    afirmaciones: list[AfirmacionModelo]
    evidencia_faltante: str | None = None


class ClaimAudit(BaseModel):
    respaldo: Literal["exacto", "parcial", "sin_respaldo"]
    citas: list[Literal["exacta", "parcial", "irrelevante"]]
    error_temporal: bool
    error_cifra: bool
    motivo: str


class Audit(BaseModel):
    correccion: Literal["correcta", "parcial", "incorrecta"]
    faltante_correcto: bool
    falsa_abstencion: bool
    afirmaciones: list[ClaimAudit]
    motivo: str
