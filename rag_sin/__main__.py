from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import httpx

from .api import qdrant_client
from .corpus import document_catalog, ingest, manifest, passages, write_atomic
from .dense import DenseIndex, DenseUnavailable
from .index import ALIAS, DEMO_ALIAS, Index
from .providers import ProviderError, Providers, timeout_proveedor


def parse_pages(value: str) -> set[int]:
    try:
        numbers = {int(part.strip()) for part in value.split(",")}
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Indicá páginas separadas por comas") from exc
    if any(number < 1 for number in numbers):
        raise argparse.ArgumentTypeError("La numeración de páginas empieza en 1")
    return numbers


def main() -> int:
    parser = argparse.ArgumentParser(description="Ingesta, indexación y preparación de búsqueda del SIN")
    parser.add_argument("accion", choices=["extraer", "indexar", "preparar-hibrida"])
    parser.add_argument("--alias", help="Alias de la revisión para preparar la búsqueda híbrida")
    parser.add_argument("--manifiesto", type=Path, default=Path("docs/datos/lote-piloto-organizacion-judicial-sin.json"))
    parser.add_argument("--cache", type=Path, default=Path(".data/sin-extracciones"))
    parser.add_argument("--documento")
    parser.add_argument("--paginas", type=parse_pages)
    parser.add_argument("--informe", type=Path)
    args = parser.parse_args()
    if args.paginas is not None and args.documento is None:
        parser.error("--paginas requiere indicar --documento")
    if args.accion == "preparar-hibrida":
        if not args.alias:
            parser.error("preparar-hibrida requiere indicar --alias")
        try:
            qdrant = qdrant_client()
            try:
                result = DenseIndex.local(qdrant).prepare(args.alias)
            finally:
                qdrant.close()
        except (ImportError, DenseUnavailable) as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print(json.dumps(result, ensure_ascii=False))
        return 0
    try:
        docs = manifest(args.manifiesto, args.documento)
        with httpx.Client(timeout=timeout_proveedor()) as client:
            providers = Providers(client)
            if args.accion == "extraer":
                result = ingest(docs, Path.cwd(), args.cache, client, providers.extract, pages=args.paginas)
            else:
                chunks = passages(docs, args.cache, pages=args.paginas)
                qdrant = qdrant_client()
                try:
                    alias = DEMO_ALIAS if args.documento else ALIAS
                    catalog = document_catalog(docs, Path.cwd(), pages=args.paginas)
                    result = Index(qdrant, alias=alias).publish(chunks, catalog) | {"alias": alias}
                finally:
                    qdrant.close()
        report = json.dumps(result, ensure_ascii=False, indent=2).encode()
        if args.informe:
            write_atomic(args.informe, report + b"\n")
        if args.accion == "extraer":
            counts = {state: sum(p["estado"] == state for p in result["paginas"])
                      for state in ("extraida", "reutilizada", "pendiente")}
            print(json.dumps(counts, ensure_ascii=False))
            if result["pendientes"]:
                for page in result["paginas"]:
                    if page["estado"] == "pendiente":
                        print(f'{page["documento"]} p. {page["pagina"]}: {page["motivo"]}', file=sys.stderr)
                return 1
        else:
            print(report.decode())
        return 0
    except (OSError, ValueError, ProviderError, httpx.HTTPError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
