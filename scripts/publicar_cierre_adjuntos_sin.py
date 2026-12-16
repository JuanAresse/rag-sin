"""Completa los adjuntos de las fichas ya seleccionadas para el portafolio."""

import argparse
from collections import defaultdict
from contextlib import closing
from dataclasses import replace
import json
from pathlib import Path
import sys

from qdrant_client import QdrantClient

sys.path.insert(0, str(Path.cwd()))
from rag_sin.corpus import IndexedDocument, document_catalog, manifest, passages, read_json, write_atomic
from rag_sin.index import Index
from scripts.publicar_tanda_04_sin import CACHE, documents_for_tanda, page_batches
from scripts.publicar_tanda_05_sin import DATABASE, MANIFEST as TANDA_05_MANIFEST, OUTPUT as TANDA_05


MANIFEST = Path("docs/datos/lote-completar-adjuntos-sin.json")
OUTPUT = Path(".data/sin-completar-adjuntos")
REVIEWED_CACHE = OUTPUT / "cache-para-indexar"
UNCHECKED_CACHE = OUTPUT / "cache-tablas-sin-cotejo"
ALIAS = "sin_portafolio_deepseek_validacion"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--incluir-sin-cotejo", action="store_true")
    include_unchecked = parser.parse_args().incluir_sin_cotejo
    previous = read_json(TANDA_05 / "revision.json")
    evaluated = read_json(TANDA_05 / "evaluacion-completa.json")
    if previous["indice"]["revision"] != evaluated["revision"] or evaluated["resumen"]["faltantes"]:
        raise ValueError("La revisión de partida debe coincidir con la quinta tanda evaluada")
    prior_docs = documents_for_tanda()
    prior_docs.update({doc.id: doc for doc in manifest(TANDA_05_MANIFEST, None)})
    prior_inventory = {row["documento"]: IndexedDocument(**{
        key: value for key, value in row.items() if key != "tipo_registro"
    }) for row in previous["inventario"]}
    if {key: (row.revision, row.paginas_procesadas) for key, row in prior_inventory.items()} != {
        doc.id: (doc.sha256, doc.wanted_pages(None)) for doc in prior_docs.values()
    }:
        raise ValueError("El manifiesto de partida difiere del inventario publicado")

    additions = manifest(MANIFEST, None)
    plan = read_json(OUTPUT / ("tablas-sin-cotejo.json" if include_unchecked else "cotejo-tablas.json"))
    prepared_cache = UNCHECKED_CACHE if include_unchecked else REVIEWED_CACHE
    reviewed = {(row["documento"], row["pagina"]): row for row in plan["paginas"]}
    targets = {(doc.id, page) for doc in additions for page in doc.wanted_pages(None)}
    if len(targets) != 444 or set(reviewed) != targets:
        raise ValueError("El registro de cotejo debe cubrir las 444 páginas pendientes")
    for doc in additions:
        if any(reviewed[doc.id, page]["pdf_sha256"] != doc.sha256 for page in doc.wanted_pages(None)):
            raise ValueError(f"El cotejo no corresponde a la huella de {doc.id}")

    chunks = [chunk for doc, cache, dpi, pages in page_batches(prior_docs)
              for chunk in passages([doc], cache, pages=pages, dpi=dpi)]
    complete = dict(prior_inventory)
    for addition in additions:
        old = prior_docs.get(addition.id)
        if old and (old.last_page + 1 != addition.first_page or replace(
            old, first_page=addition.first_page, last_page=addition.last_page,
        ) != addition):
            raise ValueError(f"El rango no continúa el mismo PDF: {addition.id}")
        full = replace(addition, first_page=old.first_page) if old else addition
        pages_by_cache = defaultdict(set)
        for page in addition.wanted_pages(None):
            page_review = reviewed[addition.id, page]
            cache = prepared_cache if page_review["copia_revisada"] else CACHE
            pages_by_cache[cache].add(page)
        complete[full.id], = document_catalog([full], Path.cwd())
        if old:
            pages_by_cache[CACHE].update(old.wanted_pages(None))
        new_pages = set(addition.wanted_pages(None))
        for cache, pages in pages_by_cache.items():
            chunks.extend(chunk for chunk in passages([full], cache, pages=pages) if chunk.page in new_pages)

    with closing(QdrantClient(path=str(DATABASE))) as database:
        index = Index(database, alias=ALIAS)
        result = index.publish(chunks, list(complete.values()))
        inventory = index.documents()
    assert len(inventory) == 61 and sum(len(row["paginas_procesadas"]) for row in inventory) == 1502
    report = dict(indice=result, alias=ALIAS, revision_base=evaluated["revision"],
                  inventario=inventory, control_tablas=plan["resumen"])
    write_atomic(OUTPUT / "revision.json", json.dumps(report, ensure_ascii=False, indent=2).encode())
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
