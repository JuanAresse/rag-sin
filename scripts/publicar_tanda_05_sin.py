import json
import sys
from contextlib import closing
from pathlib import Path

from qdrant_client import QdrantClient

sys.path.insert(0, str(Path.cwd()))
from rag_sin.corpus import (
    IndexedDocument,
    document_catalog,
    manifest,
    passages,
    read_json,
    write_atomic,
)
from rag_sin.index import Index
from scripts.publicar_tanda_04_sin import CACHE, documents_for_tanda, page_batches
from scripts.publicar_tanda_04_sin import OUTPUT as TANDA_04

OUTPUT = Path(".data/sin-tanda-05")
MANIFEST = Path("docs/datos/lote-sin-tanda-05.json")
DATABASE = TANDA_04 / "qdrant"
ALIAS = "sin_tanda_05_deepseek_validacion"


def main():
    previous = read_json(TANDA_04 / "revision-visual.json")
    evaluated = read_json(TANDA_04 / "evaluacion-deepseek-exclusivo.json")
    if previous["indice"]["revision"] != evaluated["revision"] or evaluated["resumen"]["faltantes"]:
        raise ValueError("La revisión de partida debe coincidir con la cuarta tanda evaluada")

    prior_docs = documents_for_tanda()
    additions = manifest(MANIFEST, None)
    prior_hashes = {doc.sha256 for doc in prior_docs.values()}
    if any(doc.id in prior_docs or doc.sha256 in prior_hashes for doc in additions):
        raise ValueError("La quinta tanda contiene un adjunto que ya estaba indexado")
    prior_inventory = [IndexedDocument(**{key: value for key, value in row.items() if key != "tipo_registro"})
                       for row in previous["inventario"]]
    if {row.documento: (row.revision, row.paginas_procesadas) for row in prior_inventory} != {
        doc.id: (doc.sha256, doc.wanted_pages(None)) for doc in prior_docs.values()
    }:
        raise ValueError("El inventario de partida difiere de los PDF y páginas del manifiesto")

    added_chunks = passages(additions, CACHE)
    if {chunk.document_id for chunk in added_chunks} != {doc.id for doc in additions}:
        raise ValueError("Cada adjunto incorporado debe aportar evidencia al índice")
    chunks = [chunk for doc, cache, dpi, pages in page_batches(prior_docs)
              for chunk in passages([doc], cache, pages=pages, dpi=dpi)]
    catalog = prior_inventory + document_catalog(additions, Path.cwd())

    with closing(QdrantClient(path=str(DATABASE))) as database:
        index = Index(database, alias=ALIAS)
        result = index.publish(chunks + added_chunks, catalog)
        inventory = index.documents()
    if len(inventory) != len(catalog):
        raise ValueError("El inventario publicado está incompleto")
    report = {"indice": result, "alias": ALIAS, "revision_base": evaluated["revision"],
              "nuevos_pdf": [doc.id for doc in additions], "inventario": inventory}
    write_atomic(OUTPUT / "revision.json", json.dumps(report, ensure_ascii=False, indent=2).encode())
    print(json.dumps(result | {"pdf": len(inventory), "paginas": sum(len(row["paginas_procesadas"])
                                                                   for row in inventory)}))


if __name__ == "__main__":
    main()
