"""Run the frozen v3 evaluation against the local Compose stack with one command."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def main() -> int:
    if git("status", "--porcelain"):
        raise SystemExit("La evaluación final requiere una revisión Git limpia y congelada")
    commit = git("rev-parse", "HEAD")
    command = [
        "docker", "compose", "--profile", "eval", "run", "--rm", "--build", "eval",
    ]
    env = os.environ | {"SIN_EVAL_COMMIT": commit}
    print(f"Evaluando el commit {commit} contra el stack Compose local...")
    return subprocess.call(command, cwd=ROOT, env=env)


if __name__ == "__main__":
    sys.exit(main())
