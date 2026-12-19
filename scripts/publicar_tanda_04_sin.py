import argparse
import json
import os
import sys
from contextlib import closing
from dataclasses import replace
from pathlib import Path

import httpx
from qdrant_client import QdrantClient

sys.path.insert(0, str(Path.cwd()))
from rag_sin.corpus import (
    IndexedDocument,
    cached_deepseek_page,
    ingest,
    manifest,
    passages,
    read_json,
    write_atomic,
)
from rag_sin.index import Index
from rag_sin.providers import Providers
from scripts.evaluar_lote_ampliado_sin import BUILD_INPUTS

BASE = Path(".data/sin-tanda-04")
OUTPUT = BASE / "deepseek"
CACHE = Path(".data/sin-extracciones")


def documents_for_tanda():
    batches = [Path(f"docs/datos/lote-sin-tanda-0{n}.json") for n in range(1, 4)]
    plans = OUTPUT / "lote-planillas-deepseek.json"
    docs = {doc.id: doc for spec in [*BUILD_INPUTS, batches[0], plans] for doc in manifest(spec, None)}
    for spec in [*batches[1:], OUTPUT / "lote-normas-digitales.json"]:
        for doc in manifest(spec, None):
            previous = docs.get(doc.id)
            if previous is None:
                docs[doc.id] = doc
                continue
            first, last = sorted((doc, previous), key=lambda part: part.first_page)
            if first.last_page + 1 != last.first_page or replace(
                first, first_page=last.first_page, last_page=last.last_page,
            ) != last:
                raise ValueError(f"Se requieren rangos contiguos del mismo adjunto: {doc.id}")
            docs[doc.id] = replace(first, last_page=last.last_page)
    return docs


def page_batches(docs):
    overrides = read_json(OUTPUT / "resoluciones-por-pagina.json")
    corrections = read_json(OUTPUT / "correcciones-visuales.json")
    corrected = {(row["documento"], row["pagina"]): row["dpi"] for row in corrections}
    for doc in docs.values():
        resolutions = {int(page): dpi for page, dpi in overrides.get(doc.id, {}).items()}
        resolutions.update({page: dpi for (doc_id, page), dpi in corrected.items() if doc_id == doc.id})
        standard = set(doc.wanted_pages(None)) - resolutions.keys()
        if standard:
            yield doc, CACHE, 200, standard
        for page, dpi in sorted(resolutions.items()):
            cache = OUTPUT / "cache-corregida" if (doc.id, page) in corrected else CACHE
            yield doc, cache, dpi, {page}


def main():
    parser = argparse.ArgumentParser(description="Extracción y publicación de la cuarta tanda del SIN")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--verificar", action="store_true", help="Informa páginas sin caché DeepSeek válida")
    action.add_argument("--extraer", action="store_true", help="Completa la caché DeepSeek sin publicar en Qdrant")
    args = parser.parse_args()
    docs = documents_for_tanda()
    batches = list(page_batches(docs))
    pending = [
        (doc, cache, dpi, missing)
        for doc, cache, dpi, pages in batches
        if (missing := {page for page in pages if cached_deepseek_page(cache, doc, page, dpi=dpi) is None})
    ]
    if args.extraer:
        if any(cache == CACHE for _, cache, _, _ in pending) and not os.environ.get("DEEPSEEK_API_KEY"):
            parser.error("--extraer requiere DEEPSEEK_API_KEY para completar las páginas pendientes")
        reports = []
        with httpx.Client(timeout=120) as client:
            extract = Providers(client).extract
            for doc, cache, dpi, missing in pending:
                if cache == CACHE:
                    reports.extend(ingest([doc], Path.cwd(), cache, client, extract,
                                          pages=missing, dpi=dpi)["paginas"])
                else:
                    reports.extend(dict(documento=doc.id, pagina=page, estado="pendiente",
                                        motivo="Falta restaurar la caché con correcciones visuales")
                                   for page in sorted(missing))
        write_atomic(OUTPUT / "ingesta-deepseek.json", json.dumps(reports, ensure_ascii=False, indent=2).encode())
        failures = sum(row["estado"] == "pendiente" for row in reports)
        print(json.dumps({"extraidas": sum(row["estado"] == "extraida" for row in reports),
                          "reutilizadas": sum(row["estado"] == "reutilizada" for row in reports),
                          "pendientes": failures}))
        return int(failures > 0)
    if args.verificar or pending:
        print(json.dumps({"documentos": len(docs), "paginas": sum(len(pages) for *_, pages in batches),
                          "pendientes": sum(len(pages) for *_, pages in pending)}, ensure_ascii=False))
        for doc, cache, dpi, pages in pending:
            print(f"{doc.id} · {dpi} ppp · {cache} · {len(pages)} páginas pendientes")
        return int(bool(pending))

    previous = read_json(BASE / "revision.json")
    scanned = {row["documento"]: row for row in read_json(BASE / "planillas-verificadas.json")}
    inventory = [IndexedDocument(**scanned.get(row["documento"], {
        key: value for key, value in row.items() if key != "tipo_registro"
    })) for row in previous["inventario"]]
    planned = {doc.id: doc.wanted_pages(None) for doc in docs.values()}
    if {row.documento: row.paginas_procesadas for row in inventory} != planned:
        raise ValueError("El plan de extracción no coincide con el inventario de la cuarta tanda")
    chunks = [chunk for doc, cache, dpi, pages in batches
              for chunk in passages([doc], cache, pages=pages, dpi=dpi)]
    represented = {(chunk.document_id, chunk.page) for chunk in chunks}
    if any((doc_id, page) not in represented for doc_id in scanned for page in planned[doc_id]):
        raise ValueError("Faltan pasajes de las planillas de la Ley 12.705")
    with closing(QdrantClient(path=str(OUTPUT / "qdrant"))) as db:
        index = Index(db, alias="sin_tanda_04_deepseek_validacion")
        result = index.publish(chunks, inventory)
        report = {"indice": result, "inventario": index.documents()}
        write_atomic(OUTPUT / "revision-visual.json", json.dumps(report, ensure_ascii=False, indent=2).encode())
    print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
