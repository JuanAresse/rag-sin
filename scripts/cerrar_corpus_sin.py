"""Prepara y publica el corpus de entrega con cifras respaldadas por cotejo."""

import argparse
import gzip
import json
import re
import sys
from collections import Counter, defaultdict
from contextlib import closing
from dataclasses import replace
from hashlib import sha256
from html import escape
from pathlib import Path
from urllib.parse import parse_qs, urldefrag, urlparse

from qdrant_client import QdrantClient, models

sys.path.insert(0, str(Path.cwd()))
from rag_sin.corpus import (
    Document,
    IndexedDocument,
    cache_path,
    cached_deepseek_page,
    manifest,
    passages,
    read_json,
    table_heading,
    write_atomic,
)
from rag_sin.dense import LAYOUT as DENSE_LAYOUT
from rag_sin.dense import MODEL, DenseIndex
from rag_sin.index import Index, published_collection
from scripts.corregir_planillas_ley_12705 import load_table, render_table
from scripts.evaluar_lote_ampliado_sin import BUILD_INPUTS
from scripts.preparar_cierre_adjuntos_sin import (
    COTEJO_CIERRE,
    MARKER,
    NORMATIVE_HEADING_REFERENCE,
    NUMBER,
)
from scripts.publicar_cierre_adjuntos_sin import CACHE, CANDIDATE_REPORT, MANIFEST
from scripts.publicar_tanda_04_sin import OUTPUT as TANDA_04
from scripts.publicar_tanda_04_sin import documents_for_tanda, page_batches
from scripts.publicar_tanda_05_sin import MANIFEST as TANDA_05

DATA = Path("docs/datos")
OUTPUT = Path(".data/cierre-sin")
SNAPSHOT = DATA / "corpus-cierre-sin.json.gz"
INVENTORY = DATA / "inventario-cierre-sin.json"
PRIOR_REVIEW = DATA / "cotejo-previo-cierre-sin.jsonl"
PDF_AUDIT = DATA / "paginas-tabulares-pdf-cierre.json"
ALIAS = "sin_portafolio_cierre_final"
STAGING_ALIAS = "sin_portafolio_cierre_en_validacion"
DATABASE = OUTPUT / "qdrant-final"
CHECKPOINTS = OUTPUT / "paginas"
ARTICLE_PREFIX = re.compile(r"^(\s*art[ií]culo\s+\d+[º°ª]?)", re.I)
AMOUNT = re.compile(r"\d{1,3}(?:[., ]\d{3})+(?:,\d+)?|\d+[,.]\d{2}\b")
TABLE_SEPARATOR = re.compile(r"\t|\||\.{3,}")
LAYOUT = "cierre-cotejado-v2"


def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def fingerprint(value):
    return sha256(encoded(value)).hexdigest()


def review_records():
    records = [json.loads(line) for line in PRIOR_REVIEW.read_text(encoding="utf-8").splitlines() if line]
    for row in read_json(COTEJO_CIERRE):
        status = ("descartado" if not row["valor_pdf"] else "corregido"
                  if row["valor_pdf"] != row["deepseek"] else "verificado")
        records.append(row | {"estado": status, "registro": COTEJO_CIERRE.name})
    groups = defaultdict(list)
    for record in records:
        groups[(record["documento"], record["pagina"])].append(record)
    return groups


def is_schedule(doc, page):
    return (doc.id in {"110204-225121", "110204-225122", "110204-225123", "110204-225124", "110204-225125"}
            or doc.id == "14385" and page >= 41)


def tabular_line(line):
    return bool(TABLE_SEPARATOR.search(line) and NUMBER.search(line)) or (
        len(AMOUNT.findall(line)) >= 2 and len(line.split()) <= 14)


def is_table_page(doc, page, extraction):
    return bool(extraction["tables_html"] or table_heading(extraction["transcription"]) or is_schedule(doc, page)
                or any(tabular_line(line) for line in extraction["transcription"].splitlines()))


def is_legal_prose(line):
    return (not tabular_line(line) and len(line.split()) >= 12
            and (ARTICLE_PREFIX.match(line) or line.rstrip().endswith((".", ":", ";", ".-", "-"))))


def verified_facts(doc, page, records):
    facts = defaultdict(list)
    for record in records:
        if record["pdf_sha256"] != doc.sha256 or record["fuente"] != f"{urldefrag(doc.url).url}#page={page}":
            raise ValueError(f"Cotejo ajeno al original de {doc.id}, página {page}")
        if (record["estado"] in {"corregido", "verificado"} and record["fila_pdf"] and record["columna_pdf"]
                and re.fullmatch(r"[\d.,()\-+%\s]+", record["valor_pdf"]) and NUMBER.search(record["valor_pdf"])):
            key = (" ".join(record["fila_pdf"].casefold().split()), " ".join(record["columna_pdf"].casefold().split()))
            facts[key].append(record)
    verified = []
    conflicts = []
    for group in facts.values():
        values = {re.sub(r"\s", "", record["valor_pdf"]) for record in group}
        if len(values) == 1:
            verified.append(group[0])
        else:
            conflicts.extend(group)

    return verified, conflicts


def safe_page(doc, page, extraction, records, detected_table=False):
    # Keep legal prose separate from tables and admit figures through the PDF review records.
    verified, conflicts = verified_facts(doc, page, records)
    table_page = detected_table or is_table_page(doc, page, extraction) or bool(records)
    transcription = extraction["transcription"]
    original_heading = table_heading(transcription)
    heading = original_heading
    transcribed_pending = []
    retained_prose = []
    if table_page:
        lines = []
        for index, line in enumerate(transcription.splitlines(), 1):
            if not is_schedule(doc, page) and is_legal_prose(line):
                lines.append(line)
                retained_prose.append(index)
                continue
            prefix = ARTICLE_PREFIX.match(line)
            offset = prefix.end() if prefix else 0
            transcribed_pending.extend({"linea": index, "texto": match.group()} for match in NUMBER.finditer(line[offset:]))
            lines.append(line[:offset] + NUMBER.sub(MARKER, line[offset:]))
        transcription = "\n".join(lines)
        if heading:
            annex, title = heading.split("\n", 1)
            heading = "\n".join([" ".join(NORMATIVE_HEADING_REFERENCE.findall(annex)), NUMBER.sub(MARKER, title)])

    tables = []
    reserved = []
    indexed_positions = {(r.get("tabla"), r.get("fila"), r.get("columna")): r for r in verified if r.get("tabla")}
    for table_number, table in enumerate(extraction["tables_html"], 1):
        rows = load_table(table)
        for row_number, row in enumerate(rows, 1):
            column = 1
            for cell in row:
                if NUMBER.search(cell.text):
                    reviewed = indexed_positions.get((table_number, row_number, column))
                    if reviewed is None or cell.text.strip() not in {reviewed.get("deepseek"), reviewed["valor_pdf"]}:
                        reserved.append({"tabla": table_number, "fila": row_number, "columna": column, "extraido": cell.text})
                    cell.text = NUMBER.sub(MARKER, cell.text)
                column += cell.columns
        tables.append(render_table(rows))
    if verified:
        body = "".join("<tr>" + "".join(f"<td>{escape(row[field])}</td>" for field in ("fila_pdf", "columna_pdf", "valor_pdf")) + "</tr>" for row in verified)
        tables.append("<table><caption>Valores cotejados en el PDF original</caption><tr><th>Fila</th><th>Columna</th><th>Importe</th></tr>" + body + "</table>")
    safe = {"model": extraction["model"], "pdf_sha256": doc.sha256, "page": page,
            "transcription": transcription, "tables_html": tables, "table_heading": heading}
    if extraction.get("blank_verified"):
        safe["blank_verified"] = True
    return {"extraccion": safe, "cotejo": {"tabular": table_page, "verificados": verified,
            "conflictos": conflicts, "celdas_reservadas": reserved, "numeros_transcripcion_reservados": transcribed_pending,
            "lineas_prosa_conservadas": retained_prose, "registros": Counter(r["estado"] for r in records)}}


def source_plan():
    prior = documents_for_tanda()
    prior.update({d.id: d for d in manifest(TANDA_05, None)})
    documents = dict(prior)
    batches = list(page_batches(prior))
    for doc in manifest(MANIFEST, None):
        old = prior.get(doc.id)
        if old:
            if old.last_page + 1 != doc.first_page or replace(old, first_page=doc.first_page, last_page=doc.last_page) != doc:
                raise ValueError(f"Rango incongruente de {doc.id}")
            documents[doc.id] = replace(doc, first_page=old.first_page)
        else:
            documents[doc.id] = doc
        batches.append((doc, CACHE, 200, doc.wanted_pages(None)))
    paths = [*BUILD_INPUTS, *(DATA / f"lote-sin-tanda-0{n}.json" for n in range(1, 4)),
             TANDA_04 / "lote-planillas-deepseek.json", TANDA_04 / "lote-normas-digitales.json", TANDA_05, MANIFEST]
    sources = {row["id"]: row for path in paths for row in read_json(path)["documents"]}
    catalog = {row["documento"]: row for row in read_json(CANDIDATE_REPORT)["inventario"]}
    entries = []
    for doc in sorted(documents.values(), key=lambda d: d.id):
        if sha256(Path(doc.local_pdf).read_bytes()).hexdigest() != doc.sha256:
            raise ValueError(f"PDF distinto del manifiesto: {doc.id}")
        entry = catalog[doc.id]
        if entry["revision"] != doc.sha256 or entry["paginas_procesadas"] != doc.wanted_pages(None):
            raise ValueError(f"Inventario anterior incompatible: {doc.id}")
        ficha = sources[doc.id]["ficha"]
        ficha_id = parse_qs(urlparse(ficha).query)["id"][0]
        observation_path = Path(f".data/reconciliacion-sin/fichas/{ficha_id}.json")
        observation = read_json(observation_path) if observation_path.is_file() else None
        if sources[doc.id]["provider"] == "SIN" and (not observation or observation["estado"] != "accesible"):
            raise ValueError(f"Falta la observación de la ficha del SIN {ficha_id}")
        entries.append({"documento": doc.id, "titulo": doc.title, "ficha": ficha, "ficha_id": ficha_id,
                        "fuente": sources[doc.id]["provider"], "url": urldefrag(doc.url).url,
                        "sha256": doc.sha256, "revision_documental": doc.sha256,
                        "revision_observada": fingerprint(observation) if observation else None,
                        "observacion_ficha": observation, "paginas_pdf_total": doc.pdf_pages,
                        "paginas_declaradas": doc.wanted_pages(None), "catalogo": entry,
                        "manifiesto": sources[doc.id] | {"pdf_page_range": [doc.first_page, doc.last_page]}})
    pages = [(doc, cache, dpi, page) for doc, cache, dpi, selected in batches for page in sorted(selected)]
    expected = {(doc.id, p) for doc in documents.values() for p in doc.wanted_pages(None)}
    if len(documents) != 61 or len(pages) != 1502 or {(d.id, p) for d, _, _, p in pages} != expected:
        raise ValueError("El corpus debe contener los 61 PDF y 1.502 páginas acordados")
    return entries, sorted(pages, key=lambda row: (row[0].id, row[3]))


def prepare(limit):
    inventory, sources = source_plan()
    ledger = review_records()
    pdf_audit = read_json(PDF_AUDIT)
    detected = {(row["documento"], row["pagina"]): row["sha256"] for row in pdf_audit}
    expected = {(doc.id, page) for doc, _, _, page in sources}
    if not set(ledger) <= expected:
        raise ValueError("Hay registros de cotejo fuera del corpus")
    results = []
    counts = Counter()
    for doc, cache, dpi, page in sources:
        original = cached_deepseek_page(cache, doc, page, dpi=dpi)
        if original is None:
            raise ValueError(f"Falta DeepSeek para {doc.id}, página {page}")
        source_hash = sha256(cache_path(cache, doc, dpi, 7000, page).read_bytes()).hexdigest()
        records = ledger[doc.id, page]
        detected_table = (doc.id, page) in detected
        if detected_table and detected[doc.id, page] != doc.sha256:
            raise ValueError(f"La auditoría tabular difiere del PDF {doc.id}, página {page}")
        key = fingerprint([LAYOUT, source_hash, records, detected_table])
        target = CHECKPOINTS / f"{doc.id}-{page:04}.json"
        prior = read_json(target) if target.exists() else None
        if prior and prior.get("clave") == key and prior.get("integridad") == fingerprint(prior["resultado"]):
            result = prior["resultado"]
            counts["reutilizadas"] += 1
        else:
            if limit is not None and counts["preparadas"] >= limit:
                break
            result = safe_page(doc, page, original, records, detected_table) | {"documento": doc.id, "pagina": page,
                     "pdf_sha256": doc.sha256, "extraccion_origen_sha256": source_hash, "dpi_origen": dpi}
            write_atomic(target, encoded({"clave": key, "resultado": result, "integridad": fingerprint(result)}))
            counts["preparadas"] += 1
        results.append(result)
    counts["paginas"] = len(results)
    counts["completa"] = len(results) == len(sources)
    if counts["completa"]:
        snapshot = {"formato": LAYOUT, "inventario": inventory, "paginas": results,
                    "registros_sha256": {p.name: sha256(p.read_bytes()).hexdigest() for p in (PRIOR_REVIEW, COTEJO_CIERRE, PDF_AUDIT)}}
        write_atomic(SNAPSHOT, gzip.compress(encoded(snapshot), mtime=0))
    print(json.dumps(counts, ensure_ascii=False))


def reuse_dense_vectors(database, dense, collection, ids, previous_path):
    """Reuse only vectors with identical passage identifiers and the same dense layout."""
    if previous_path is None or dense.is_prepared(database, collection):
        return 0
    target = f"{collection}_{DENSE_LAYOUT}"
    if not database.collection_exists(target):
        database.create_collection(target, vectors_config=models.VectorParams(size=dense.size, distance=models.Distance.COSINE))
    with closing(QdrantClient(path=str(previous_path))) as previous:
        candidates = [item.name for item in previous.get_collections().collections if item.name.endswith(f"_{DENSE_LAYOUT}")]
        if len(candidates) != 1:
            raise ValueError("Se requiere una única colección densa anterior del mismo layout")
        source = candidates[0]
        params = previous.get_collection(source).config.params.vectors
        if params.size != dense.size or params.distance != models.Distance.COSINE:
            raise ValueError("Configuración densa anterior incompatible")
        ordered = sorted(ids)
        copied = 0
        for start in range(0, len(ordered), 128):
            old = previous.retrieve(source, ordered[start:start + 128], with_payload=True, with_vectors=True)
            if old:
                database.upsert(target, [models.PointStruct(id=point.id, vector=point.vector, payload=point.payload) for point in old], wait=True)
                copied += len(old)
    return copied


def publish(previous_dense=None):
    snapshot_bytes = SNAPSHOT.read_bytes()
    snapshot = json.loads(gzip.decompress(snapshot_bytes))
    if snapshot["formato"] != LAYOUT or len(snapshot["paginas"]) != 1502 or len(snapshot["inventario"]) != 61:
        raise ValueError("Instantánea incompleta")
    for path in (PRIOR_REVIEW, COTEJO_CIERRE, PDF_AUDIT):
        if snapshot["registros_sha256"][path.name] != sha256(path.read_bytes()).hexdigest():
            raise ValueError(f"El cotejo cambió desde la preparación: {path.name}")
    records = {(row["documento"], row["pagina"]): row for row in snapshot["paginas"]}
    ledger = review_records()
    docs = [Document.from_record(row["manifiesto"]) for row in snapshot["inventario"]]
    if set(records) != {(doc.id, page) for doc in docs for page in doc.wanted_pages(None)}:
        raise ValueError("Las páginas de la instantánea difieren del manifiesto")
    cache = OUTPUT / "cache-publicable"
    for doc in docs:
        for page in doc.wanted_pages(None):
            row = records[doc.id, page]
            if row["pdf_sha256"] != doc.sha256:
                raise ValueError(f"Huella incorrecta de {doc.id}, página {page}")
            extraction = row["extraccion"]
            verified = row["cotejo"]["verificados"]
            expected_facts, expected_conflicts = verified_facts(doc, page, ledger[doc.id, page])
            if verified != expected_facts or row["cotejo"]["conflictos"] != expected_conflicts:
                raise ValueError(f"Cifras distintas del registro versionado: {doc.id}, página {page}")
            raw_tables = extraction["tables_html"][:-1] if verified else extraction["tables_html"]
            if any(NUMBER.search(cell.text) for table in raw_tables for cells in load_table(table) for cell in cells):
                raise ValueError(f"Cifra fuera del cotejo en la tabla de {doc.id}, página {page}")
            if row["cotejo"]["tabular"]:
                retained_prose = set(row["cotejo"]["lineas_prosa_conservadas"])
                for number, line in enumerate(extraction["transcription"].splitlines(), 1):
                    if number in retained_prose:
                        if is_schedule(doc, page) or not is_legal_prose(line):
                            raise ValueError(f"Prosa no acreditada en {doc.id}, página {page}")
                        continue
                    prefix = ARTICLE_PREFIX.match(line)
                    if NUMBER.search(line[prefix.end() if prefix else 0:]):
                        raise ValueError(f"Cifra fuera del cotejo en la transcripción de {doc.id}, página {page}")
            if verified:
                expected_rows = [[record[field] for field in ("fila_pdf", "columna_pdf", "valor_pdf")] for record in verified]
                actual_rows = [[" ".join(cell.text.split()) for cell in cells] for cells in load_table(extraction["tables_html"][-1])][1:]
                if actual_rows != [[" ".join(value.split()) for value in cells] for cells in expected_rows]:
                    raise ValueError(f"Tabla cotejada distinta del registro: {doc.id}, página {page}")
            write_atomic(cache_path(cache, doc, 200, 7000, page), encoded(row["extraccion"]))
    catalog = [IndexedDocument(**{k: v for k, v in row["catalogo"].items() if k != "tipo_registro"}) for row in snapshot["inventario"]]
    chunks = passages(docs, cache)
    expected = {encoded(chunk.payload()) for chunk in chunks}
    passage_fields = chunks[0].payload().keys()
    DATABASE.mkdir(parents=True, exist_ok=True)
    with closing(QdrantClient(path=str(DATABASE))) as database:
        index = Index(database, alias=STAGING_ALIAS)
        first = index.publish(chunks, catalog)
        collection = published_collection(database, STAGING_ALIAS)
        if collection != f"sin_judicial_{first['revision']}":
            raise ValueError("Alias de publicación incorrecto")
        only_passages = models.Filter(must_not=[models.FieldCondition(key="tipo_registro", match=models.MatchValue(value="documento"))])
        actual = set()
        ids = set()
        indexed_pages = defaultdict(set)
        indexed_tables = defaultdict(list)
        offset = None
        while True:
            points, offset = database.scroll(collection, scroll_filter=only_passages, limit=128, offset=offset, with_vectors=False)
            for point in points:
                payload = {key: point.payload[key] for key in passage_fields}
                actual.add(encoded(payload))
                ids.add(str(point.id))
                indexed_pages[payload["document_id"]].add(payload["page"])
                if payload["kind"] == "tabla":
                    indexed_tables[payload["document_id"], payload["page"]].append((str(point.id), " ".join(payload["text"].split()), payload["url"]))
            if offset is None:
                break
        if actual != expected or len(ids) != len(expected) or first["pasajes"] != len(ids):
            raise ValueError("Los pasajes materializados difieren de la instantánea o contienen duplicados")
        missing_pages = {(doc, page) for doc, page in records if page not in indexed_pages[doc]}
        if missing_pages != {("14385", 265)}:
            raise ValueError(f"Páginas sin pasaje fuera de la excepción cotejada: {sorted(missing_pages)}")
        evidence = []
        for key, row in records.items():
            for fact in row["cotejo"]["verificados"]:
                needle = " | ".join(" ".join(fact[field].split()) for field in ("fila_pdf", "columna_pdf", "valor_pdf"))
                hit = next((item for item in indexed_tables[key] if needle in item[1]), None)
                if not hit:
                    raise ValueError(f"Cifra cotejada sin pasaje íntegro: {key}, {needle}")
                evidence.append({"documento": key[0], "pagina": key[1], "fila": fact["fila_pdf"], "columna": fact["columna_pdf"],
                                 "valor": fact["valor_pdf"], "pasaje": hit[0], "url": hit[2]})
        sample = []
        for doc, page, amount in [("12396", 1, "378.055.109"), ("12396", 5, "1.066"), ("14385", 11, "1.421"),
                                  ("14385", 44, "2.418.917.714.000"), ("14385", 244, "280.100.000.000,00"),
                                  ("110204-225121", 1, "1.334.424.406")]:
            match = next((r for r in evidence if (r["documento"], r["pagina"], r["valor"]) == (doc, page, amount)), None)
            if match is None:
                raise ValueError(f"No se encuentra la cifra de control del PDF: {doc}, {page}, {amount}")
            sample.append(match)
        first_inventory = index.documents()
        second = index.publish(chunks, catalog)
        if second["revision"] != first["revision"] or not second["reutilizada"] or index.documents() != first_inventory:
            raise ValueError("La republicación no es idempotente")
        dense = DenseIndex.local(database)
        reused_vectors = reuse_dense_vectors(database, dense, collection, ids, previous_dense)
        dense_report = dense.prepare(STAGING_ALIAS)
        if dense_report["origen"] != collection or dense_report["pasajes"] != len(ids) or not dense.is_prepared(database, collection):
            raise ValueError("El índice denso no corresponde a la revisión publicada")
        dense_ids = set()
        offset = None
        while True:
            points, offset = database.scroll(dense_report["coleccion"], limit=128, offset=offset, with_vectors=False, with_payload=False)
            dense_ids.update(str(point.id) for point in points)
            if offset is None:
                break
        if dense_ids != ids:
            raise ValueError("El índice denso tiene identificadores distintos del índice léxico")
        aliases = {row.alias_name: row.collection_name for row in database.get_aliases().aliases}
        if aliases.get(ALIAS) != collection:
            changes = []
            if ALIAS in aliases:
                changes.append(models.DeleteAliasOperation(delete_alias=models.DeleteAlias(alias_name=ALIAS)))
            changes.append(models.CreateAliasOperation(create_alias=models.CreateAlias(alias_name=ALIAS, collection_name=collection)))
            database.update_collection_aliases(change_aliases_operations=changes)
        if published_collection(database, ALIAS) != collection:
            raise ValueError("No se pudo promover la revisión verificada al alias final")
    inventory = []
    for row in snapshot["inventario"]:
        declared = set(row["paginas_declaradas"])
        indexed = indexed_pages[row["documento"]]
        inventory.append({k: v for k, v in row.items() if k not in {"catalogo", "manifiesto"}} | {
            "paginas_extraidas": sorted(declared), "paginas_indexadas": sorted(indexed), "paginas_pendientes_extraccion": [],
            "paginas_sin_pasaje": [{"pagina": p, "motivo": "Marcas de perforación; página sin contenido normativo, verificada visualmente en el PDF original"} for p in sorted(declared - indexed)]})
    summary = Counter()
    for row in records.values():
        audit = row["cotejo"]
        summary.update(audit["registros"])
        summary["hechos_indexables"] += len(audit["verificados"])
        summary["celdas_extraidas_reservadas"] += len(audit["celdas_reservadas"])
        summary["numeros_transcripcion_reservados"] += len(audit["numeros_transcripcion_reservados"])
        summary["registros_en_conflicto"] += len(audit["conflictos"])
    report = {"indice": first, "republicacion": second, "alias": ALIAS, "snapshot_sha256": sha256(snapshot_bytes).hexdigest(),
              "indice_denso": dense_report | {"modelo": MODEL, "ids_iguales": True, "vectores_reutilizados": reused_vectors}, "control_tablas": summary,
              "inventario": inventory, "pasajes_unicos": len(ids), "hechos_materializados": len(evidence), "auditoria_muestra": sample,
              "cobertura": {"pdf": len(inventory), "pdf_sin": sum(r["fuente"] == "SIN" for r in inventory),
                            "fichas_sin": len({r["ficha_id"] for r in inventory if r["fuente"] == "SIN"}),
                            "paginas_extraidas": len(records), "paginas_indexadas": sum(len(p) for p in indexed_pages.values()),
                            "paginas_sin_pasaje": len(missing_pages)}}
    write_atomic(INVENTORY, json.dumps(report, ensure_ascii=False, indent=2).encode())
    print(json.dumps({k: v for k, v in report.items() if k != "inventario"}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("accion", choices=["preparar", "publicar"])
    parser.add_argument("--limite", type=int, help="Detener preparación después de esta cantidad de páginas nuevas")
    parser.add_argument("--reutilizar-denso", type=Path, help="Base Qdrant previa con vectores del mismo modelo y layout")
    args = parser.parse_args()
    if args.limite is not None and (args.accion != "preparar" or args.limite < 1):
        parser.error("--limite requiere preparar y un entero positivo")
    if args.reutilizar_denso is not None and args.accion != "publicar":
        parser.error("--reutilizar-denso requiere publicar")
    if args.accion == "preparar":
        prepare(args.limite)
    else:
        publish(args.reutilizar_denso)
