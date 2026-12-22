"""Ejecuta la evaluación congelada contra el stack Compose local con un comando.

Modos soportados (``--mode`` o ``SIN_EVAL_MODE``):
- ``final-v3`` (defecto): evaluación final legada v3 sobre el benchmark abierto
  de dev/regresión; escribe ``.data/cierre-sin/evaluacion-final-v3.json``.
- ``holdout-v4``: corrida única del holdout ciego v4; requiere
  ``--holdout-v4 <ruta-banco-privado>`` (se monta en solo lectura en
  ``/eval-in/banco-v4.json``) y usa ``docs/evaluacion-bancos/preregistro-v4.json``
  por defecto (``--preregistro`` para otro archivo).
- ``limpio``: corrida limpia sobre el banco abierto dev/regresión; escribe
  ``.data/cierre-sin/evaluacion-limpia-v4.json``.

El servicio ``eval`` de Compose ejecuta ``scripts/eval_sin.py run-compose`` y
recibe el modo, la salida y los argumentos extra por ``SIN_EVAL_MODE``,
``SIN_EVAL_OUTPUT``, ``SIN_EVAL_BANCO``, ``SIN_EVAL_PREREGISTRO`` y
``SIN_EVAL_ARGS``. La salida debe quedar dentro de ``.data/cierre-sin``
(montado en ``/eval-out``); el repositorio se monta en ``/repo``.

Ejemplos:
    python -X utf8 scripts/evaluar_final_compose_sin.py
    python -X utf8 scripts/evaluar_final_compose_sin.py --mode limpio
    python -X utf8 scripts/evaluar_final_compose_sin.py --mode holdout-v4 \\
        --holdout-v4 <ruta-privada>/banco-holdout-v4.json --workers 1
"""
from __future__ import annotations

import argparse
import os
import shlex
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / ".data" / "cierre-sin"
BANCO_CONTENEDOR = "/eval-in/banco-v4.json"
PREREG_CONTENEDOR = "/eval-in/preregistro-v4.json"
PREREG_POR_DEFECTO = "docs/evaluacion-bancos/preregistro-v4.json"
SALIDAS_POR_DEFECTO = {
    "final-v3": "evaluacion-final-v3.json",
    "holdout-v4": "holdout-v4.json",
    "limpio": "evaluacion-limpia-v4.json",
}
MODOS = {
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


@dataclass(frozen=True)
class PlanCompose:
    """Comando, variables de entorno y rutas resueltas para ``docker compose run``."""

    modo: str
    comando: list[str]
    entorno: dict[str, str]
    salida_host: Path
    salida_contenedor: str
    banco_host: Path | None


def normalizar_modo(valor: str | None) -> str:
    clave = (valor or "").strip().lower() or "final-v3"
    if clave not in MODOS:
        raise ValueError("modo inválido; usar final-v3 (defecto), holdout-v4 o limpio")
    return MODOS[clave]


def git(*args: str, root: Path = ROOT) -> str:
    return subprocess.check_output(["git", *args], cwd=root, text=True).strip()


def _resolver_salida(output: str | Path | None, *, modo: str, root: Path) -> tuple[Path, str]:
    base = (root / ".data" / "cierre-sin").resolve()
    if output is None:
        ruta = base / SALIDAS_POR_DEFECTO[modo]
    else:
        ruta = Path(output).expanduser()
        if not ruta.is_absolute():
            ruta = root / ruta
        ruta = ruta.resolve()
    if ruta == base or base not in ruta.parents:
        raise ValueError(
            "la salida debe quedar dentro de .data/cierre-sin (montado en /eval-out); "
            f"recibido: {output}"
        )
    return ruta, "/eval-out/" + ruta.relative_to(base).as_posix()


def _resolver_preregistro(
    preregistro: str | Path | None,
    *,
    root: Path,
    volumenes: list[str],
) -> str:
    if preregistro is None:
        return PREREG_POR_DEFECTO
    ruta = Path(preregistro).expanduser()
    if not ruta.is_absolute():
        ruta = root / ruta
    ruta = ruta.resolve()
    repo = root.resolve()
    if ruta == repo or repo in ruta.parents:
        return ruta.relative_to(repo).as_posix()
    if not ruta.is_file():
        raise ValueError(f"no existe el pre-registro: {ruta}")
    volumenes.extend(["-v", f"{ruta}:{PREREG_CONTENEDOR}:ro"])
    return PREREG_CONTENEDOR


def construir_plan_compose(
    *,
    modo: str = "final-v3",
    banco: str | Path | None = None,
    preregistro: str | Path | None = None,
    output: str | Path | None = None,
    workers: int | None = None,
    reintentos_juez: int | None = None,
    commit: str = "",
    root: Path | str = ROOT,
    extra_args: tuple[str, ...] = (),
) -> PlanCompose:
    """Construye el comando y el entorno para ejecutar el perfil ``eval``."""

    raiz = Path(root)
    modo_norm = normalizar_modo(modo)
    volumenes: list[str] = []
    if modo_norm != "holdout-v4":
        if banco is not None:
            raise ValueError("--holdout-v4 solo se usa con --mode holdout-v4")
        if preregistro is not None:
            raise ValueError("--preregistro solo se usa con --mode holdout-v4")
    salida_host, salida_contenedor = _resolver_salida(output, modo=modo_norm, root=raiz)
    banco_host: Path | None = None
    banco_contenedor = ""
    prereg_contenedor = ""
    if modo_norm == "holdout-v4":
        if banco is None:
            raise ValueError(
                "el modo holdout-v4 requiere --holdout-v4 <ruta-banco-privado> "
                "(o SIN_EVAL_BANCO en Compose)"
            )
        ruta_banco = Path(banco).expanduser()
        if not ruta_banco.is_absolute():
            ruta_banco = Path.cwd() / ruta_banco
        banco_host = ruta_banco.resolve()
        if not banco_host.is_file():
            raise ValueError(f"no existe el banco holdout v4: {banco_host}")
        banco_contenedor = BANCO_CONTENEDOR
        volumenes.extend(["-v", f"{banco_host}:{BANCO_CONTENEDOR}:ro"])
        prereg_contenedor = _resolver_preregistro(preregistro, root=raiz, volumenes=volumenes)
    extra: list[str] = []
    if workers is not None:
        if workers < 1:
            raise ValueError("--workers debe ser >= 1")
        extra.extend(["--workers", str(workers)])
    if reintentos_juez is not None:
        if not 0 <= reintentos_juez <= 2:
            raise ValueError("--reintentos-juez debe estar entre 0 y 2")
        extra.extend(["--reintentos-juez", str(reintentos_juez)])
    extra.extend(str(token) for token in extra_args)
    comando = [
        "docker", "compose", "--profile", "eval", "run", "--rm", "--build",
        *volumenes, "eval",
    ]
    entorno = {
        "SIN_EVAL_COMMIT": commit,
        "SIN_EVAL_MODE": modo_norm,
        "SIN_EVAL_OUTPUT": salida_contenedor,
        "SIN_EVAL_ARGS": shlex.join(extra) if extra else "",
        "SIN_EVAL_BANCO": banco_contenedor,
        "SIN_EVAL_PREREGISTRO": prereg_contenedor,
    }
    return PlanCompose(
        modo=modo_norm,
        comando=comando,
        entorno=entorno,
        salida_host=salida_host,
        salida_contenedor=salida_contenedor,
        banco_host=banco_host,
    )


def _construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "--mode", "--modo", dest="mode", default=None,
        help="final-v3 (defecto), holdout-v4 o limpio; por defecto también SIN_EVAL_MODE",
    )
    parser.add_argument(
        "--holdout-v4", dest="banco", default=None, metavar="RUTA_BANCO",
        help="Banco holdout v4 privado (solo modo holdout-v4); se monta en /eval-in en solo lectura",
    )
    parser.add_argument("--preregistro", default=None, help="Pre-registro JSON (solo modo holdout-v4)")
    parser.add_argument(
        "--output", default=None,
        help="Salida dentro de .data/cierre-sin (por defecto evaluacion-final-v3.json, holdout-v4.json o evaluacion-limpia-v4.json)",
    )
    parser.add_argument("--workers", type=int, default=None, help="Workers concurrentes (holdout 1 por defecto, limpio 2, v3 legado 8)")
    parser.add_argument("--reintentos-juez", dest="reintentos_juez", type=int, default=None, help="Reintentos acotados del juez (0..2)")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _construir_parser()
    args = parser.parse_args(argv)
    modo = args.mode if args.mode is not None else os.environ.get("SIN_EVAL_MODE", "")
    try:
        modo_norm = normalizar_modo(modo)
        if git("status", "--porcelain"):
            raise SystemExit("La evaluación requiere una revisión Git limpia y congelada")
        commit = git("rev-parse", "HEAD")
        plan = construir_plan_compose(
            modo=modo_norm, banco=args.banco, preregistro=args.preregistro,
            output=args.output, workers=args.workers, reintentos_juez=args.reintentos_juez,
            commit=commit, root=ROOT,
        )
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    env = os.environ | plan.entorno
    print(
        f"Evaluando el commit {commit} contra el stack Compose local "
        f"(modo {plan.modo}; salida {plan.salida_host})..."
    )
    return subprocess.call(plan.comando, cwd=ROOT, env=env)


if __name__ == "__main__":
    sys.exit(main())
