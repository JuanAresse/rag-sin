"""Genera la página estática de resultados (``site/``) desde los JSON publicados.

Uso:
    python -X utf8 scripts/generar_pagina_resultados.py
    python -X utf8 scripts/generar_pagina_resultados.py --datos-dir docs/datos --salida site
    python -X utf8 scripts/generar_pagina_resultados.py --calibracion docs/calibracion-humana-v4/analisis.json

Lee ``evaluacion-final-v4-sin.json``, la corrida limpia v4, la evaluación MCP
y la referencia histórica v3 si existen en ``--datos-dir``; la ausencia de
alguno se muestra como «pendiente». No usa red ni claves.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rag_sin.pagina import generar_pagina  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--datos-dir", type=Path, default=None, help="Carpeta de JSON (por defecto docs/datos)")
    parser.add_argument("--salida", type=Path, default=None, help="Carpeta del sitio (por defecto site)")
    parser.add_argument(
        "--calibracion", type=Path, default=None,
        help="Ruta del análisis de calibración humana (por defecto se busca en docs/calibracion-humana-v4/)",
    )
    parser.add_argument("--mcp", type=Path, default=None, help="Ruta del JSON de evaluación MCP")
    parser.add_argument("--raiz", type=Path, default=None, help="Raíz del repositorio para resolver enlaces")
    args = parser.parse_args(argv)
    raiz = args.raiz if args.raiz is not None else ROOT
    try:
        sitio = generar_pagina(
            datos_dir=args.datos_dir,
            calibracion_path=args.calibracion,
            mcp_path=args.mcp,
            salida_dir=args.salida if args.salida is not None else raiz / "site",
            raiz=raiz,
        )
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    reportes = sitio.datos.get("reportes", [])
    pendientes = [str(r.get("clave")) for r in reportes if isinstance(r, dict) and r.get("estado") == "pendiente"]
    print(f"Página generada con {len(reportes)} reportes v4; pendientes: {', '.join(pendientes) or 'ninguno'}.")
    calibracion = sitio.datos.get("calibracion", {})
    print(f"Calibración humana: {calibracion.get('estado', 'pendiente')}.")
    print(f"Evaluación MCP: {sitio.datos.get('mcp', {}).get('estado', 'pendiente')}.")
    for nombre, ruta in sitio.archivos.items():
        print(f"{nombre}: {ruta}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
