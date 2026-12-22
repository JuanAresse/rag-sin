"""CLI de evaluación de tool-use de ``rag-sin-mcp``.

Modo real (OpenCode Go + MCP por stdio)::

    python -X utf8 scripts/evaluar_mcp_tool_use_sin.py \
        --modelos deepseek-v4.1-flash,claude-haiku-5-5 \
        --banco <ruta-banco-privado.json> \
        --salida-json docs/datos/evaluacion-mcp-sin.json \
        --salida-md docs/evaluacion-mcp-sin.md \
        --tope-usd 0.6

``OPENCODE_API_KEY`` se lee del entorno del proceso (el orquestador la exporta;
el script no lee ``.env.local`` ni imprime la clave). Modo sin red para tests::

    python -X utf8 scripts/evaluar_mcp_tool_use_sin.py --fake --guion <guion.json> ...
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any
from uuid import uuid4

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from rag_sin.mcp_eval import (  # noqa: E402
    MAX_LLAMADAS_DEFECTO,
    MAX_TOKENS_DEFECTO,
    TIMEOUT_TAREA_DEFECTO,
    ClienteMCPStdio,
    ClienteModeloOpenCodeGo,
    ModeloGuionado,
    OpcionesEval,
    ejecutar_evaluacion,
    generar_markdown_mcp,
    sha256_archivo_normalizado,
    validar_banco_mcp,
)
from rag_sin.providers import BudgetLimits  # noqa: E402


def _lista_modelos(valor: str) -> list[str]:
    modelos = [m.strip() for m in valor.split(",") if m.strip()]
    if not modelos:
        raise argparse.ArgumentTypeError("--modelos requiere al menos un modelo")
    return list(dict.fromkeys(modelos))


def _parser() -> argparse.ArgumentParser:
    env = os.environ
    parser = argparse.ArgumentParser(
        prog="evaluar_mcp_tool_use_sin.py",
        description="Evalúa tool-use de rag-sin-mcp con un banco congelado y modelos vía OpenCode Go o guionados.",
    )
    parser.add_argument("--modelos", type=_lista_modelos, default=["deepseek-v4.1-flash", "claude-haiku-5-5"],
                        help="Modelos separados por coma (default: deepseek-v4.1-flash,claude-haiku-5-5).")
    parser.add_argument("--banco", required=True, help="Ruta del banco JSON de tareas MCP.")
    parser.add_argument("--salida-json", help="Ruta del JSON de resultados.")
    parser.add_argument("--salida-md", help="Ruta del informe Markdown (default: <salida-json>.md).")
    parser.add_argument("--tope-usd", type=float, default=None,
                        help="Tope de gasto en USD (default: SIN_BUDGET_MAX_USD si está definido).")
    parser.add_argument("--max-llamadas", type=int, default=MAX_LLAMADAS_DEFECTO,
                        help="Máximo de llamadas a herramientas por tarea.")
    parser.add_argument("--max-tokens", type=int, default=MAX_TOKENS_DEFECTO,
                        help="Máximo de tokens de salida por respuesta del modelo (max_tokens).")
    parser.add_argument("--timeout", type=float, default=TIMEOUT_TAREA_DEFECTO,
                        help="Tiempo máximo por tarea en segundos.")
    parser.add_argument("--timeout-modelo", type=float, default=60.0,
                        help="Timeout HTTP por llamada al modelo en segundos.")
    parser.add_argument("--max-errores-consecutivos", type=int, default=3,
                        help="Cortar un modelo tras N tareas consecutivas con error de proveedor sin respuesta.")
    parser.add_argument("--session", default=env.get("SIN_OPENCODE_SESSION", ""),
                        help="Valor de x-opencode-session (default: SIN_OPENCODE_SESSION o uno generado por corrida).")
    parser.add_argument("--qdrant-path", default=env.get("SIN_QDRANT_PATH", ".data/cierre-sin/qdrant-final"),
                        help="SIN_QDRANT_PATH para el servidor MCP.")
    parser.add_argument("--index-alias", default=env.get("SIN_INDEX_ALIAS", "sin_portafolio_recuperacion"),
                        help="SIN_INDEX_ALIAS para el servidor MCP.")
    parser.add_argument("--indice-revision", default=env.get("SIN_INDEX_REVISION", ""),
                        help="Revisión/colección física del índice (solo metadato del reporte).")
    parser.add_argument("--hibrida", default=env.get("SIN_HYBRID_SEARCH", "1"),
                        help="SIN_HYBRID_SEARCH para el servidor MCP (0 o 1).")
    parser.add_argument("--mcp-provider", choices=("opencode_go", "fake"), default=None,
                        help="SIN_PROVIDER del servidor MCP (default: fake con --fake; opencode_go si no).")
    parser.add_argument("--mcp-generation-model", default=env.get("SIN_GENERATION_MODEL", "deepseek-v4.1-flash"),
                        help="SIN_GENERATION_MODEL del servidor MCP.")
    parser.add_argument("--mcp-judge-model", default=env.get("SIN_JUDGE_MODEL", "claude-haiku-5-5"),
                        help="SIN_JUDGE_MODEL del servidor MCP.")
    parser.add_argument("--fake", action="store_true",
                        help="Usar modelo guionado determinista (sin red) en lugar de OpenCode Go.")
    parser.add_argument("--guion", help="JSON de guiones por tarea para --fake (mapa id -> lista de turnos).")
    parser.add_argument("--verificar-banco", action="store_true",
                        help="Solo valida estructura, SHA-256 y (opcional) manifiesto del banco; no ejecuta.")
    parser.add_argument("--manifiesto", help="Manifiesto a verificar con --verificar-banco.")
    return parser


def _leer_json(ruta: str | Path) -> Any:
    return json.loads(Path(ruta).read_text(encoding="utf-8"))


def _limites(args: argparse.Namespace) -> BudgetLimits:
    base = BudgetLimits.from_env(os.environ)
    max_usd = args.tope_usd if args.tope_usd is not None else base.max_usd
    if max_usd is not None and (max_usd < 0 or max_usd != max_usd):
        raise ValueError("--tope-usd debe ser un número no negativo")
    return replace(base, max_usd=max_usd)


def _entorno_mcp(args: argparse.Namespace, *, fake: bool, tope_usd: float | None) -> dict[str, str]:
    env = dict(os.environ)
    env.update({
        "SIN_QDRANT_PATH": str(args.qdrant_path),
        "SIN_INDEX_ALIAS": str(args.index_alias),
        "SIN_HYBRID_SEARCH": str(args.hibrida),
        "HF_HUB_OFFLINE": env.get("HF_HUB_OFFLINE", "1"),
        "SIN_PROVIDER": args.mcp_provider or ("fake" if fake else "opencode_go"),
        "SIN_GENERATION_MODEL": str(args.mcp_generation_model),
        "SIN_JUDGE_MODEL": str(args.mcp_judge_model),
        "PYTHONIOENCODING": "utf-8",
        "PYTHONUTF8": "1",
    })
    if tope_usd is not None:
        env["SIN_BUDGET_MAX_USD"] = str(tope_usd)
    if fake:
        env.pop("OPENCODE_API_KEY", None)
        env.pop("DEEPSEEK_API_KEY", None)
    return env


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    banco_path = Path(args.banco)
    try:
        banco = _leer_json(banco_path)
        if args.verificar_banco:
            resumen = validar_banco_mcp(banco, exigir_rango=True)
            sha = sha256_archivo_normalizado(banco_path)
            salida: dict[str, Any] = {
                "ok": True, "version": banco.get("version") if isinstance(banco, dict) else None,
                "sha256": sha, "n": resumen["n"], "categorias": resumen["categorias"],
            }
            if args.manifiesto:
                manifiesto = _leer_json(args.manifiesto)
                coincide = (
                    isinstance(manifiesto, dict) and manifiesto.get("sha256") == sha
                    and manifiesto.get("n") == resumen["n"]
                    and manifiesto.get("categorias") == resumen["categorias"]
                )
                salida["manifiesto_ok"] = coincide
                if not coincide:
                    print(json.dumps(salida, ensure_ascii=False))
                    return 1
            print(json.dumps(salida, ensure_ascii=False))
            return 0
        validar_banco_mcp(banco)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"Banco inválido o ilegible: {exc}", file=sys.stderr)
        return 1
    if not args.salida_json:
        parser.error("--salida-json es obligatorio salvo con --verificar-banco")
    if args.max_llamadas < 1 or args.max_tokens < 1 or args.timeout <= 0:
        parser.error("--max-llamadas, --max-tokens y --timeout deben ser positivos")
    if not args.fake and not os.environ.get("OPENCODE_API_KEY", "").strip():
        print(
            "OPENCODE_API_KEY no está configurada en el entorno: corrida real pendiente de clave OpenCode Go. "
            "Exportala desde .env.local sin imprimirla, o ejecutá un dry-run con --fake --guion <archivo.json>.",
            file=sys.stderr,
        )
        return 2
    try:
        limites = _limites(args)
    except ValueError as exc:
        print(f"Presupuesto inválido: {exc}", file=sys.stderr)
        return 1
    if args.fake:
        if not args.guion:
            parser.error("--fake requiere --guion <archivo.json> con guiones por tarea")
        try:
            guiones = _leer_json(args.guion)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            print(f"Guion inválido o ilegible: {exc}", file=sys.stderr)
            return 1
        if not isinstance(guiones, dict):
            print("El guion debe ser un objeto JSON {id_tarea: [turnos]}", file=sys.stderr)
            return 1
        clientes: dict[str, Any] = {
            modelo: ModeloGuionado(guiones=guiones) for modelo in args.modelos
        }
        proveedor = "fake"
    else:
        session = args.session.strip() or f"rag-sin-mcp-eval-{uuid4().hex[:12]}"
        base_url = os.environ.get("OPENCODE_GO_BASE_URL", "").strip() or None
        clientes = {
            modelo: ClienteModeloOpenCodeGo(
                base_url=base_url, session=session, timeout=args.timeout_modelo,
            )
            for modelo in args.modelos
        }
        proveedor = "opencode_go"
        args._session_resuelta = session  # type: ignore[attr-defined]
    session_cond = getattr(args, "_session_resuelta", None)
    condiciones_extra: dict[str, Any] = {
        "mcp_transporte": "stdio",
        "indice_alias": args.index_alias,
        "indice_revision": args.indice_revision or None,
        "hibrida": str(args.hibrida) not in {"0", "false", "False"},
        "mcp_provider": args.mcp_provider or ("fake" if args.fake else "opencode_go"),
        "mcp_generation_model": args.mcp_generation_model,
        "mcp_judge_model": args.mcp_judge_model,
        "opencode_base_url": None if args.fake else (
            os.environ.get("OPENCODE_GO_BASE_URL", "").strip() or "https://opencode.ai/inference/go/openai/v1"
        ),
        "opencode_session": session_cond,
    }
    env_mcp = _entorno_mcp(args, fake=args.fake, tope_usd=limites.max_usd)
    opciones = OpcionesEval(
        max_llamadas=args.max_llamadas,
        max_tokens=args.max_tokens,
        timeout_tarea=args.timeout,
        max_errores_consecutivos=args.max_errores_consecutivos,
    )

    def abrir_mcp() -> Any:
        return ClienteMCPStdio(
            command=sys.executable,
            args=["-X", "utf8", "-m", "rag_sin.mcp_server"],
            env=env_mcp,
            cwd=str(REPO),
        )

    reporte = asyncio.run(ejecutar_evaluacion(
        banco, clientes, abrir_mcp, proveedor=proveedor, opciones=opciones, tope_usd=limites.max_usd,
        banco_sha256=sha256_archivo_normalizado(banco_path), condiciones_extra=condiciones_extra,
        presupuesto_limites=limites,
    ))
    salida_json = Path(args.salida_json)
    salida_json.parent.mkdir(parents=True, exist_ok=True)
    salida_json.write_text(json.dumps(reporte, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    salida_md = Path(args.salida_md) if args.salida_md else salida_json.with_suffix(".md")
    salida_md.parent.mkdir(parents=True, exist_ok=True)
    salida_md.write_text(generar_markdown_mcp(reporte), encoding="utf-8", newline="\n")
    resumen = {
        "ok": True,
        "banco": reporte["banco"],
        "fecha_utc": reporte["fecha_utc"],
        "commit": reporte["commit"],
        "arbol_limpio": reporte["arbol_limpio"],
        "proveedor": proveedor,
        "salida_json": str(salida_json),
        "salida_md": str(salida_md),
        "modelos": {
            nombre: {
                "estado": datos.get("estado"),
                "tareas": (datos.get("resumen") or {}).get("tareas"),
                "seleccion_herramienta": (datos.get("resumen") or {}).get("seleccion_herramienta"),
                "validez_argumentos": (datos.get("resumen") or {}).get("validez_argumentos"),
                "exito": (datos.get("resumen") or {}).get("exito"),
                "costo": (datos.get("resumen") or {}).get("costo"),
            }
            for nombre, datos in reporte["modelos"].items()
        },
        "presupuesto": reporte["presupuesto"],
    }
    print(json.dumps(resumen, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
