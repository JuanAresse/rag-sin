"""Regenera o verifica los informes Markdown v4 publicados desde sus JSON.

Uso:
    python -X utf8 scripts/generar_informes_v4_sin.py
    python -X utf8 scripts/generar_informes_v4_sin.py --check
"""
from __future__ import annotations

import argparse
import difflib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rag_sin.informes import generar_informes  # noqa: E402


def _diff_texto(esperado: str, actual: str, nombre: str) -> str:
    lineas = list(difflib.unified_diff(
        actual.splitlines(), esperado.splitlines(),
        fromfile=f"{nombre} (commiteado)", tofile=f"{nombre} (generado)", lineterm="",
    ))
    return "\n".join(lineas[:40])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--check", action="store_true", help="No escribe; falla si algún informe difiere")
    args = parser.parse_args(argv)
    raiz = args.root
    informes = generar_informes(
        datos_dir=raiz / "docs" / "datos",
        calibracion_dir=raiz / "docs" / "calibracion-humana-v4",
    )
    problemas: list[str] = []
    for relativa, contenido in informes.items():
        ruta = raiz / relativa
        esperado = contenido.encode("utf-8")
        if args.check:
            if not ruta.is_file():
                problemas.append(f"falta {relativa}")
                continue
            actual = ruta.read_bytes().replace(b"\r\n", b"\n")
            if actual != esperado:
                problemas.append(
                    f"{relativa} difiere del generado:\n"
                    + _diff_texto(contenido, actual.decode("utf-8", errors="replace"), relativa)
                )
        else:
            ruta.parent.mkdir(parents=True, exist_ok=True)
            if not ruta.is_file() or ruta.read_bytes().replace(b"\r\n", b"\n") != esperado:
                ruta.write_bytes(esperado)
                print(f"Generado: {relativa}")
            else:
                print(f"Sin cambios: {relativa}")
    if problemas:
        print("Informes publicados desactualizados:", file=sys.stderr)
        for problema in problemas:
            print(problema, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
