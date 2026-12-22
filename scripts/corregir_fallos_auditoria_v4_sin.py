"""Migración determinista de los reportes v4 publicados (22/12/2026).

Reclasifica como ``resultado="error"`` los CallRecord de auditoría que
correspondían a intentos desalineados del juez (antes quedaban como ``ok``),
recalcula ``resumen`` y los agregados con :func:`rag_sin.evaluacion_v4.metricas_v4`,
reemplaza ``tarifas_usd_millon`` por las tarifas efectivas verificadas y agrega
la nota de revisión. Conserva el orden y formato de los JSON.

Uso:
    python -X utf8 scripts/corregir_fallos_auditoria_v4_sin.py
    python -X utf8 scripts/corregir_fallos_auditoria_v4_sin.py --check
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rag_sin.evaluacion_v4 import (  # noqa: E402
    GRUPOS_HOLDOUT,
    GRUPOS_LIMPIOS,
    ORDEN_CATEGORIAS,
    ORDEN_RESULTADOS,
    TARIFAS_FECHA_VERIFICADA,
    TARIFAS_FUENTE_VERIFICADA,
    TARIFAS_VERIFICADAS,
    _formatear_tarifas,
    metricas_v4,
    resultado_esperado_de_fila,
)
from rag_sin.reporte import etiqueta_grupo  # noqa: E402

NOTA_REVISION = (
    "22/12/2026: se reclasificaron como error los intentos de auditoría "
    "desalineados (antes quedaban como ok); métricas y totales recalculados."
)
ERROR_DESALINEACION = (
    "Auditoría desalineada: la auditoría omitió o desalineó afirmaciones o citas"
)
REPORTES = (
    "evaluacion-final-v4-sin.json",
    "evaluacion-limpia-confirmacion-v4-sin.json",
    "evaluacion-limpia-v4-sin.json",
)
TARIFAS_EFECTIVAS = {
    "fuente": TARIFAS_FUENTE_VERIFICADA,
    "fecha": TARIFAS_FECHA_VERIFICADA,
    "modelos": {
        modelo: {
            "input_usd_per_million": tasas["input_usd_per_million"],
            "output_usd_per_million": tasas["output_usd_per_million"],
            "source": TARIFAS_FUENTE_VERIFICADA,
            "date": TARIFAS_FECHA_VERIFICADA,
        }
        for modelo, tasas in sorted(TARIFAS_VERIFICADAS.items())
    },
}


def reclasificar_caso(caso: dict[str, Any]) -> int:
    """Marca como error los CallRecord de auditoría desalineados que faltaban."""

    intentos = int(caso.get("juez_intentos") or 0)
    auditoria_final_valida = caso.get("auditoria") is not None and not caso.get("error")
    fallidos_esperados = intentos - (1 if auditoria_final_valida else 0)
    auditor = caso.get("auditor")
    if not isinstance(auditor, list):
        return 0
    fallidos_actuales = sum(
        1 for call in auditor
        if isinstance(call, Mapping)
        and (call.get("resultado") == "error" or bool(call.get("error")))
    )
    faltantes = max(fallidos_esperados - fallidos_actuales, 0)
    if faltantes == 0:
        return 0
    marcados = 0
    for indice, call in enumerate(auditor):
        if marcados >= faltantes:
            break
        if not isinstance(call, Mapping):
            continue
        if call.get("etapa") != "auditoria":
            continue
        if call.get("resultado") == "ok" and call.get("error") is None:
            actualizado = dict(call)
            actualizado["resultado"] = "error"
            actualizado["error"] = ERROR_DESALINEACION
            auditor[indice] = actualizado
            marcados += 1
    return marcados


def _conservar_orden(viejo: Any, nuevo: Any) -> Any:
    if isinstance(viejo, Mapping) and isinstance(nuevo, Mapping):
        resultado: dict[str, Any] = {}
        for clave in viejo:
            if clave in nuevo:
                resultado[clave] = _conservar_orden(viejo[clave], nuevo[clave])
        for clave in nuevo:
            if clave not in resultado:
                resultado[clave] = nuevo[clave]
        return resultado
    return nuevo


def _agrupar(
    filas: Sequence[Mapping[str, Any]],
    claves: Callable[[Mapping[str, Any]], list[str]],
    orden: Sequence[str],
) -> dict[str, dict[str, Any]]:
    grupos: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for fila in filas:
        for clave in claves(fila):
            if isinstance(clave, str) and clave.strip():
                grupos[clave].append(fila)
    prioridad = {nombre: indice for indice, nombre in enumerate(orden)}
    return {
        clave: metricas_v4(grupos[clave])
        for clave in sorted(grupos, key=lambda nombre: (prioridad.get(nombre, len(prioridad)), nombre))
    }


def migrar_reporte(reporte: dict[str, Any]) -> dict[str, Any]:
    """Aplica la migración determinista a un reporte v4 en memoria."""

    casos = reporte.get("casos")
    if not isinstance(casos, list):
        raise ValueError("El reporte no contiene una lista 'casos'")
    for caso in casos:
        if isinstance(caso, dict):
            reclasificar_caso(caso)
    filas = [caso for caso in casos if isinstance(caso, Mapping)]
    perfil = str(reporte.get("perfil") or "holdout_v4")
    orden_grupos = GRUPOS_LIMPIOS if perfil == "limpio" else GRUPOS_HOLDOUT

    def clave_grupo(row: Mapping[str, Any]) -> list[str]:
        grupo = row.get("banco") or row.get("grupo")
        if not isinstance(grupo, str) or not grupo:
            return []
        return [etiqueta_grupo(grupo) if perfil == "limpio" else grupo]

    nuevo_resumen = metricas_v4(filas)
    nuevos_agregados = {
        "por_grupo": _agrupar(filas, clave_grupo, orden_grupos),
        "por_categoria": _agrupar(
            filas,
            lambda row: [row["categoria"]]
            if isinstance(row.get("categoria"), str) and row["categoria"].strip() else [],
            ORDEN_CATEGORIAS,
        ),
        "por_resultado_esperado": _agrupar(
            filas, lambda row: [resultado_esperado_de_fila(row)], ORDEN_RESULTADOS,
        ),
        "por_habilidad": _agrupar(
            filas,
            lambda row: [
                habilidad for habilidad in (row.get("habilidades") or [])
                if isinstance(habilidad, str) and habilidad.strip()
            ],
            (),
        ),
    }
    reporte["resumen"] = _conservar_orden(reporte.get("resumen"), nuevo_resumen)
    for clave, agregado in nuevos_agregados.items():
        reporte[clave] = _conservar_orden(reporte.get(clave), agregado)
    reporte["tarifas"] = json.loads(json.dumps(TARIFAS_EFECTIVAS))
    reporte.pop("tarifas_usd_millon", None)
    condiciones = reporte.get("condiciones")
    if isinstance(condiciones, dict) and "Tarifas" in condiciones:
        condiciones["Tarifas"] = _formatear_tarifas(TARIFAS_EFECTIVAS)
    total_fallos = nuevo_resumen["fallos_proveedor"]["total"]
    motivos = reporte.get("motivos_degradada")
    if isinstance(motivos, list):
        reporte["motivos_degradada"] = [
            f"fallos_proveedor={total_fallos}" if isinstance(m, str) and m.startswith("fallos_proveedor=") else m
            for m in motivos
        ]
    if isinstance(condiciones, dict) and isinstance(condiciones.get("Motivos de degradación"), str):
        partes = []
        for parte in condiciones["Motivos de degradación"].split(";"):
            parte = parte.strip()
            partes.append(
                f"fallos_proveedor={total_fallos}" if parte.startswith("fallos_proveedor=") else parte
            )
        condiciones["Motivos de degradación"] = "; ".join(partes)
    reporte["nota_revision"] = NOTA_REVISION
    return reporte


def _serializar(reporte: Mapping[str, Any]) -> bytes:
    return (json.dumps(reporte, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--datos-dir", type=Path, default=ROOT / "docs" / "datos")
    parser.add_argument("--check", action="store_true", help="No escribe; falla si hay diferencias")
    args = parser.parse_args(argv)
    for nombre in REPORTES:
        ruta = args.datos_dir / nombre
        original = json.loads(ruta.read_text(encoding="utf-8"))
        antes = {
            "fallos_proveedor": (original.get("resumen") or {}).get("fallos_proveedor"),
            "formato": (original.get("resumen") or {}).get("fallos_auditoria_formato"),
        }
        migrado = migrar_reporte(original)
        despues = {
            "fallos_proveedor": migrado["resumen"].get("fallos_proveedor"),
            "formato": migrado["resumen"].get("fallos_auditoria_formato"),
        }
        contenido = _serializar(migrado)
        if args.check:
            actual = ruta.read_bytes().replace(b"\r\n", b"\n")
            if actual != contenido:
                print(f"{nombre}: difiere de la migración", file=sys.stderr)
                return 1
            continue
        ruta.write_bytes(contenido)
        print(
            f"{nombre}: fallos_proveedor {antes['fallos_proveedor']} -> "
            f"{despues['fallos_proveedor']}; formato {antes['formato']} -> {despues['formato']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
