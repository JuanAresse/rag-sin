"""Publish a revision derived from the frozen corpus and additional PDF reviews."""

import argparse
import gzip
import json
import re
import sys
from contextlib import closing
from dataclasses import fields
from hashlib import sha256
from pathlib import Path

from qdrant_client import QdrantClient, models

sys.path.insert(0, str(Path.cwd()))
from rag_sin.corpus import IndexedDocument, Passage, read_json, write_atomic
from rag_sin.dense import LAYOUT, MODEL, DenseIndex
from rag_sin.index import Index, published_collection
from scripts.corregir_planillas_ley_12705 import load_table

DATA = Path("docs/datos")
SNAPSHOT = DATA / "corpus-cierre-sin.json.gz"
LEDGER = DATA / "cotejo-adicional-recuperacion-sin.json"
DATABASE = Path(".data/cierre-sin/qdrant-final")
BASE_ALIAS = "sin_portafolio_cierre_final"
ALIAS = "sin_portafolio_recuperacion"


def supplementary_passages():
    review = read_json(LEDGER)
    snapshot_bytes = SNAPSHOT.read_bytes()
    if sha256(snapshot_bytes).hexdigest() != review["snapshot_sha256"]:
        raise ValueError("Instantánea base distinta del cotejo")
    snapshot = json.loads(gzip.decompress(snapshot_bytes))
    pages = {(row["documento"], row["pagina"]): row for row in snapshot["paginas"]}
    catalog = {row["documento"]: row["catalogo"] for row in snapshot["inventario"]}

    def source(row):
        page = pages[row["documento"], row["pagina_pdf"]]
        doc = catalog[row["documento"]]
        expected_url = f"{doc['url']}#page={row['pagina_pdf']}"
        if (row["pdf_sha256"] != page["pdf_sha256"] or row["enlace"] != expected_url
                or row["extraccion_origen_sha256"] != page["extraccion_origen_sha256"]):
            raise ValueError("Procedencia de cotejo incorrecta")
        return page, doc

    for table in review["tablas"]:
        page, doc = source(table)
        original = load_table(page["extraccion"]["tables_html"][table["tabla"] - 1])
        pending = {(row["tabla"], row["fila"], row["columna"]): row["extraido"]
                   for row in page["cotejo"]["celdas_reservadas"]}
        lines = ["Códigos de actividad cotejados en el PDF original", "Código | Actividad"]
        for row in table["filas"]:
            identity = table["tabla"], row["fila"], table["columna"]
            description = " ".join(original[row["fila"] - 1][1].text.split())
            if pending.get(identity) != row["valor"] or description != row["descripcion"]:
                raise ValueError(f"El cotejo no corresponde a la fila extraída {identity}")
            lines.append(f"{row['valor']} | {row['descripcion']}")
        yield Passage(table["documento"], doc["titulo"], doc["revision"], None,
                      table["pagina_pdf"], table["enlace"], "\n".join(lines), "tabla")

    for row in review["prosa"]:
        page, doc = source(row)
        # Confirm this is the same extracted paragraph, with masked numbers restored.
        extracted = page["extraccion"]["transcription"].split("\n\n", 1)[0]
        pattern = re.escape(" ".join(extracted.split())).replace(
            re.escape("[cifra pendiente de cotejo]"), r"\d+"
        )
        if re.fullmatch(pattern, " ".join(row["texto"].split()), re.I) is None:
            raise ValueError("El párrafo cotejado no corresponde a la extracción")
        yield Passage(row["documento"], doc["titulo"], doc["revision"], None,
                      row["pagina_pdf"], row["enlace"], row["texto"])


def points(database, collection, *, with_vectors=False):
    offset = None
    while True:
        batch, offset = database.scroll(collection, offset=offset, limit=128,
                                        with_payload=True, with_vectors=with_vectors)
        yield from batch
        if offset is None:
            break


def copy_base(source, destination):
    review = read_json(LEDGER)
    base = published_collection(source, BASE_ALIAS)
    if base != f"sin_judicial_{review['revision_base']}" or not DenseIndex.is_prepared(source, base):
        raise ValueError("La base local no contiene la revisión congelada y su índice denso")
    current = published_collection(destination, BASE_ALIAS)
    if current not in (base, BASE_ALIAS):
        raise ValueError("El servidor contiene un alias base de otra revisión")
    for collection in (base, f"{base}_{LAYOUT}"):
        if not destination.collection_exists(collection):
            params = source.get_collection(collection).config.params
            destination.create_collection(collection, vectors_config=params.vectors or {},
                                          sparse_vectors_config=params.sparse_vectors)
        source_ids = set()
        batch = []
        for point in points(source, collection, with_vectors=True):
            source_ids.add(point.id)
            batch.append(models.PointStruct(id=point.id, vector=point.vector or {}, payload=point.payload))
            if len(batch) == 128:
                destination.upsert(collection, batch, wait=True)
                batch = []
        if batch:
            destination.upsert(collection, batch, wait=True)
        if {point.id for point in points(destination, collection)} != source_ids:
            raise ValueError(f"El servidor no contiene la misma colección {collection}")
    aliases = {row.alias_name: row.collection_name for row in destination.get_aliases().aliases}
    for alias, collection in ((BASE_ALIAS, base), (f"{base}_{LAYOUT}_listo", f"{base}_{LAYOUT}")):
        if alias in aliases and aliases[alias] != collection:
            raise ValueError(f"Alias incompatible: {alias}")
        if alias not in aliases:
            destination.update_collection_aliases([models.CreateAliasOperation(
                create_alias=models.CreateAlias(alias_name=alias, collection_name=collection))])


def select_fields(cls, row):
    return {field.name: row[field.name] for field in fields(cls)}


def publish(database):
    review = read_json(LEDGER)
    base = published_collection(database, BASE_ALIAS)
    if base != f"sin_judicial_{review['revision_base']}":
        raise ValueError("Alias base distinto de la revisión congelada")
    chunks = []
    catalog = []
    source_ids = set()
    for point in points(database, base):
        if point.payload.get("tipo_registro") == "documento":
            catalog.append(IndexedDocument(**select_fields(IndexedDocument, point.payload)))
        else:
            chunks.append(Passage(**select_fields(Passage, point.payload)))
            source_ids.add(point.id)
    additions = list(supplementary_passages())
    if len(catalog) != 61 or len(chunks) != 4959:
        raise ValueError("La revisión de base está incompleta")
    staging = Index(database, alias=ALIAS + "_en_validacion")
    result = staging.publish(chunks + additions, catalog)
    physical = published_collection(database, staging.alias)
    new_points = {point.id: point.payload for point in points(database, physical)
                  if point.payload.get("tipo_registro") != "documento"}
    if not source_ids <= new_points.keys() or len(new_points) != len(source_ids) + len(additions):
        raise ValueError("La revisión derivada debe conservar todos los pasajes anteriores")
    for addition in additions:
        if not any(all(payload[key] == value for key, value in addition.payload().items())
                   for payload in new_points.values()):
            raise ValueError("Falta materializar un cotejo adicional")
    dense = DenseIndex.local(database)
    collection = f"{physical}_{LAYOUT}"
    if not dense.is_prepared(database, physical):
        if not dense.is_prepared(database, base):
            raise ValueError("Falta el índice denso de base")
        if not database.collection_exists(collection):
            database.create_collection(collection, vectors_config=models.VectorParams(
                size=dense.size, distance=models.Distance.COSINE))
        ordered = sorted(source_ids)
        for start in range(0, len(ordered), 128):
            existing = database.retrieve(f"{base}_{LAYOUT}", ordered[start:start + 128],
                                         with_payload=True, with_vectors=True)
            database.upsert(collection, [models.PointStruct(id=p.id, vector=p.vector, payload=p.payload)
                                         for p in existing], wait=True)
    dense_report = dense.prepare(staging.alias)
    dense_ids = {point.id for point in points(database, collection)}
    if dense_ids != new_points.keys():
        raise ValueError("Identificadores densos distintos de los léxicos")
    active = published_collection(database, ALIAS)
    if active != physical:
        changes = []
        if active != ALIAS:
            changes.append(models.DeleteAliasOperation(delete_alias=models.DeleteAlias(alias_name=ALIAS)))
        changes.append(models.CreateAliasOperation(create_alias=models.CreateAlias(
            alias_name=ALIAS, collection_name=physical)))
        database.update_collection_aliases(changes)
    return {"revision_base": review["revision_base"], "revision": result["revision"],
            "alias": ALIAS, "pasajes_base": len(chunks), "pasajes_adicionales": len(additions),
            "pasajes": len(new_points), "reutilizada": result["reutilizada"],
            "modelo": MODEL, "denso": dense_report | {"ids_iguales": True},
            "cotejo_sha256": sha256(LEDGER.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
            "snapshot_sha256": review["snapshot_sha256"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=DATABASE)
    parser.add_argument("--url")
    parser.add_argument("--copiar-base", action="store_true", help="Copiar la revisión local al servidor antes de publicar")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.copiar_base and not args.url:
        parser.error("--copiar-base requiere --url")
    connection = QdrantClient(url=args.url, timeout=120) if args.url else QdrantClient(path=str(args.database))
    with closing(connection) as database:
        if args.copiar_base:
            with closing(QdrantClient(path=str(args.database))) as source:
                copy_base(source, database)
        report = publish(database)
    write_atomic(args.output, json.dumps(report, ensure_ascii=False, indent=2).encode())
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
