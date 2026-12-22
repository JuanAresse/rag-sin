"""Genera el paquete HITL de calibración humana ciega y analiza el acuerdo.

Uso:
    python -X utf8 scripts/calibracion_humana_sin.py generar --reporte <json v4> --salida <dir> [--n 40] [--semilla 20261221]
    python -X utf8 scripts/calibracion_humana_sin.py analizar --paquete <dir> --reporte <json v4> --planilla <csv> [--adjudicacion <csv>] --evaluador <nombre> --evaluador-tipo <persona|agente_externo|otro> --salida-json <ruta> --salida-md <ruta>

Sin red, sin claves y sin proveedores: opera solo con archivos locales.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rag_sin.calibracion import (  # noqa: E402
    COLUMNAS_ADJUDICACION,
    N_POR_DEFECTO,
    SEMILLA_POR_DEFECTO,
    analizar_calibracion,
    generar_markdown_calibracion,
    generar_paquete_calibracion,
    generar_planilla_adjudicacion,
)


def _leer_json(path: Path, descripcion: str) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except OSError as exc:
        raise ValueError(f"No se pudo leer {descripcion} ({path}): {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"{descripcion} no es JSON válido ({path}): {exc}") from exc


def _comando_generar(args: argparse.Namespace) -> None:
    reporte = _leer_json(args.reporte, "el reporte")
    banco = _leer_json(args.banco, "el banco") if args.banco is not None else None
    manifiesto = generar_paquete_calibracion(
        reporte,
        args.salida,
        n=args.n,
        semilla=args.semilla,
        fecha_utc=args.fecha_utc,
        banco=banco,
    )
    print(f"Paquete generado en {args.salida}")
    print(
        f"Semilla: {manifiesto['semilla']}; N: {manifiesto['n']}; "
        f"elegibles: {manifiesto['elegibles']}; "
        f"excluidos sin respuesta: {manifiesto['excluidos_sin_respuesta']}"
    )
    print("Archivos: muestra.md, planilla.csv, rubrica.md, instructivo.md, manifiesto.json")
    print("Ceguera: no abrir el reporte JSON con juicios hasta completar planilla.csv.")


def _comando_analizar(args: argparse.Namespace) -> None:
    paquete = Path(args.paquete)
    manifiesto_path = paquete / "manifiesto.json"
    manifiesto = _leer_json(manifiesto_path, "el manifiesto")
    if not isinstance(manifiesto, Mapping):
        raise ValueError("El manifiesto debe ser un objeto JSON")
    reporte = _leer_json(args.reporte, "el reporte")

    analisis = analizar_calibracion(
        args.planilla,
        manifiesto_path,
        reporte=reporte,
        adjudicacion_path=args.adjudicacion,
        evaluador=args.evaluador,
        evaluador_tipo=args.evaluador_tipo,
    )
    salida_json = Path(args.salida_json)
    salida_md = Path(args.salida_md)
    salida_json.parent.mkdir(parents=True, exist_ok=True)
    salida_md.parent.mkdir(parents=True, exist_ok=True)
    salida_json.write_bytes((json.dumps(analisis, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    metadatos = {
        "evaluador": args.evaluador,
        "evaluador_tipo": args.evaluador_tipo,
        "fecha_utc": manifiesto.get("fecha_utc"),
        "semilla": manifiesto.get("semilla"),
        "n": manifiesto.get("n"),
        "reporte": str(args.reporte),
        "paquete": str(paquete),
        "planilla": str(args.planilla),
        "adjudicacion": str(args.adjudicacion) if args.adjudicacion is not None else None,
    }
    markdown = generar_markdown_calibracion(analisis, metadatos)
    salida_md.write_bytes(markdown.encode("utf-8"))

    ruta_adjudicacion: Path | None = Path(args.salida_adjudicacion) if args.salida_adjudicacion else None
    if ruta_adjudicacion is None and analisis["desacuerdos"]:
        ruta_adjudicacion = salida_json.parent / "planilla-adjudicacion.csv"
    if ruta_adjudicacion is not None:
        ruta_adjudicacion.parent.mkdir(parents=True, exist_ok=True)
        ruta_adjudicacion.write_bytes(generar_planilla_adjudicacion(analisis).encode("utf-8"))

    resumen = analisis["resumen"]
    kappa = resumen["kappa"]
    acuerdo = resumen["acuerdo_crudo"]
    acuerdo_texto = "—" if acuerdo is None else f"{acuerdo * 100:.1f} %"
    kappa_texto = "indefinido" if kappa is None else f"{kappa:.3f}"
    print(f"Análisis escrito en {salida_json} y {salida_md}")
    print(
        f"N: {resumen['n']}; pares: {resumen['n_pares']}; "
        f"acuerdo crudo: {acuerdo_texto}; κ de Cohen: {kappa_texto}; "
        f"desacuerdos: {len(analisis['desacuerdos'])}"
    )
    if analisis["adjudicacion"] is not None:
        adjudicacion = analisis["adjudicacion"]
        print(
            f"Adjudicación: {adjudicacion['adjudicados']} decisiones finales; "
            f"pendientes: {len(adjudicacion['pendientes'])}"
        )
    if ruta_adjudicacion is not None and analisis["desacuerdos"]:
        print(f"Planilla de adjudicación ({','.join(COLUMNAS_ADJUDICACION)}): {ruta_adjudicacion}")


def _construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="calibracion_humana_sin.py",
        description="Paquete HITL de calibración ciega y analizador de acuerdo juez–evaluador para rag-sin v4.",
    )
    subcomandos = parser.add_subparsers(dest="comando", required=True)

    generar = subcomandos.add_parser(
        "generar",
        help="Genera muestra, planilla, rúbrica, instructivo y manifiesto a partir del reporte v4",
    )
    generar.add_argument("--reporte", required=True, type=Path, help="JSON de resultados v4 del holdout")
    generar.add_argument("--salida", required=True, type=Path, help="Carpeta de salida del paquete")
    generar.add_argument("--n", type=int, default=N_POR_DEFECTO, help="Cantidad de casos (por defecto 40)")
    generar.add_argument(
        "--semilla", type=int, default=SEMILLA_POR_DEFECTO,
        help="Semilla del muestreo y del barajado (por defecto 20261221)",
    )
    generar.add_argument("--fecha-utc", default=None, help="Fecha UTC ISO del manifiesto (para reproducibilidad)")
    generar.add_argument(
        "--banco", type=Path, default=None,
        help="Banco v4 en JSON para tomar la anotación esperada si las filas del reporte no la incluyen",
    )

    analizar = subcomandos.add_parser(
        "analizar",
        help="Cruza la planilla del evaluador con el veredicto del juez y escribe JSON, Markdown y adjudicación",
    )
    analizar.add_argument("--paquete", required=True, type=Path, help="Carpeta del paquete con manifiesto.json")
    analizar.add_argument("--reporte", required=True, type=Path, help="JSON de resultados v4 que originó el paquete")
    analizar.add_argument("--planilla", required=True, type=Path, help="Planilla CSV completada")
    analizar.add_argument("--adjudicacion", type=Path, default=None, help="CSV de adjudicación con veredicto_final")
    analizar.add_argument(
        "--evaluador", required=True,
        help="Nombre o descripción de quién completó la planilla ciega (obligatorio)",
    )
    analizar.add_argument(
        "--evaluador-tipo", required=True, choices=("persona", "agente_externo", "otro"),
        help="Tipo de evaluador (obligatorio): persona, agente_externo u otro",
    )
    analizar.add_argument("--salida-json", required=True, type=Path, help="Ruta del análisis JSON")
    analizar.add_argument("--salida-md", required=True, type=Path, help="Ruta del informe Markdown")
    analizar.add_argument(
        "--salida-adjudicacion", type=Path, default=None,
        help="Ruta del CSV de adjudicación (por defecto planilla-adjudicacion.csv junto al JSON si hay desacuerdos)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _construir_parser()
    args = parser.parse_args(argv)
    try:
        if args.comando == "generar":
            _comando_generar(args)
        else:
            _comando_analizar(args)
    except (ValueError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
