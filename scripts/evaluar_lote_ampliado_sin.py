from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from statistics import quantiles
from threading import Lock
from time import perf_counter

import httpx
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient, models

sys.path.insert(0, str(Path.cwd()))
from rag_sin.api import create_app
from rag_sin.corpus import document_catalog, manifest, passages, read_json, write_atomic
from rag_sin.index import Index, search_vectors
from rag_sin.providers import Providers
from rag_sin.routing import normalized_question

SOURCE = Path("docs/datos")
OUTPUT = Path(".data/validacion-ampliada")
NEW_MANIFEST = SOURCE / "lote-validacion-ampliada-sin.json"
BANK = SOURCE / "evaluacion-validacion-ampliada-sin.json"
ALIAS = "sin_ampliado_validacion"
BUILD_INPUTS = [
    SOURCE / "lote-piloto-organizacion-judicial-sin.json",
    SOURCE / "lote-validacion-presupuesto-sin.json",
    NEW_MANIFEST,
]


def canonical(text):
    text = re.sub(r"(?<=\d)[.,](?=\d{3}\b)", "", text)
    return f" {normalized_question(text)} "


def score_anchors(anchors, passages):
    ranks = []
    for anchor in anchors:
        candidates = [(i, canonical(row["text"])) for i, row in enumerate(passages, 1)
                      if (row["document_id"], row["page"]) == (anchor["documento"], anchor["pagina_pdf"])]
        term_ranks = [next((i for i, text in candidates if canonical(term) in text), None)
                      for term in anchor["terminos"]]
        ranks.append(max(term_ranks) if term_ranks and all(term_ranks) else None)
    return ranks


def basic_search(database, physical, question):
    prefetch = [
        models.Prefetch(query=vector, using=field, limit=20)
        for field, vector in search_vectors(question).items() if vector.indices
    ]
    if len(prefetch) == 1:
        field = prefetch[0]
        result = database.query_points(physical, query=field.query, using=field.using, limit=5)
    else:
        result = database.query_points(physical, prefetch=prefetch,
                                       query=models.FusionQuery(fusion=models.Fusion.RRF), limit=5)
    return [row.payload for row in result.points]


def verify_provenance(evidence, documents):
    for passage in evidence:
        doc = documents[passage["document_id"]]
        if (passage["revision"] != doc.sha256 or passage["page"] not in doc.wanted_pages(None)
                or passage["url"] != f"{doc.url.split('#', 1)[0]}#page={passage['page']}"):
            raise ValueError(f"Procedencia incorrecta de {passage['id']}")


def generate(rows, aliases, revision, output):
    usage = {}
    lock = Lock()
    provider_hash = sha256(Path("rag_sin/providers.py").read_bytes()
                           + Path("rag_sin/answer_support.py").read_bytes()
                           + Path("rag_sin/api.py").read_bytes()).hexdigest()

    def meter(response):
        if not response.is_success:
            return
        request = json.loads(response.request.content)
        question = json.loads(request["messages"][-1]["content"])["consulta"]
        response.read()
        with lock:
            usage[question] = response.json().get("usage") or {}

    with httpx.Client(timeout=120, event_hooks={"response": [meter]}) as session:
        with TestClient(create_app(aliases, Providers(session).answer)) as api:
            def one(row):
                case = row["caso"]
                destination = output / "respuestas" / f"{revision}-{case['id']}.json"
                if destination.is_file():
                    previous = read_json(destination)
                    if (previous["caso"] == case and previous["pipeline_sha256"] == provider_hash
                            and previous["evidencia_local"] == row["evidencia"]):
                        return row | previous | {"reutilizada": True}
                start = perf_counter()
                response = api.post("/consultas", json={"pregunta": case["pregunta"]})
                response.raise_for_status()
                answer = response.json()
                cited = {item["id"] for item in answer["pasajes_recuperados"]}
                for claim in answer["afirmaciones"]:
                    if not claim["citas"] or any(ref["id"] not in cited for ref in claim["citas"]):
                        raise ValueError(f"Cita no recuperada en {case['id']}")
                record = {"caso":case, "pipeline_sha256":provider_hash, "respuesta":answer,
                          "evidencia_local":row["evidencia"], "tokens":usage.get(case["pregunta"],{}),
                          "segundos":round(perf_counter() - start, 3)}
                write_atomic(destination, json.dumps(record,ensure_ascii=False).encode())
                print(case["id"],answer["estado"],flush=True)
                return row | record | {"reutilizada":False}

            with ThreadPoolExecutor(max_workers=3) as workers:
                return list(workers.map(one, rows))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--generar", action="store_true")
    parser.add_argument("--lote", action="append", type=Path, default=[])
    parser.add_argument("--rango-adicional", "--digital", action="append", type=Path, default=[],
                        help="Manifiesto adicional de páginas extraídas con DeepSeek. Se puede repetir.")
    parser.add_argument("--banco", type=Path, default=BANK)
    parser.add_argument("--salida", type=Path, default=OUTPUT)
    parser.add_argument("--alias", default=ALIAS)
    parser.add_argument("--clave-stdin", action="store_true", help=argparse.SUPPRESS)
    options = parser.parse_args()
    if options.clave_stdin:
        os.environ["DEEPSEEK_API_KEY"] = sys.stdin.readline().strip()
    if options.generar and not os.environ.get("DEEPSEEK_API_KEY"):
        parser.error("--generar requiere DEEPSEEK_API_KEY")

    documents = [doc for spec in [*BUILD_INPUTS, *options.lote] for doc in manifest(spec, None)]
    by_id = {doc.id: doc for doc in documents}
    assert len(documents) == len(by_id)
    for spec in options.rango_adicional:
        for doc in manifest(spec, None):
            previous = by_id.get(doc.id)
            if previous is None:
                by_id[doc.id] = doc
                continue
            first, last = sorted([doc, previous], key=lambda item: item.first_page)
            if (first.last_page + 1 != last.first_page or
                    replace(first, first_page=last.first_page, last_page=last.last_page) != last):
                parser.error(f"Se requieren rangos contiguos del mismo adjunto: {doc.id}")
            by_id[doc.id] = replace(first, last_page=last.last_page)
    documents = list(by_id.values())
    catalog = document_catalog(documents, Path.cwd())
    chunks = passages(documents, Path(".data/sin-extracciones"))
    cases = read_json(options.banco)["casos"]

    with closing(QdrantClient(path=str(options.salida / "qdrant"))) as database:
        index = Index(database, alias=options.alias)
        built = index.publish(chunks, catalog)
        physical = next(item.collection_name for item in database.get_aliases().aliases if item.alias_name == options.alias)
        inventory = index.documents()
        rows = []
        for case in cases:
            control = basic_search(database, physical, case["pregunta"])
            started = perf_counter()
            found = index.search(case["pregunta"])
            elapsed = (perf_counter() - started) * 1000
            verify_provenance(found, by_id)
            assert len(found) <= 5
            row = {"caso":case, "evidencia":found, "control_top5":score_anchors(case["evidencia"],control),
                   "ranking_top5":score_anchors(case["evidencia"],found), "milisegundos_busqueda":round(elapsed,3)}
            rows.append(row)
            print(case["id"],row["control_top5"],row["ranking_top5"],flush=True)

        if options.generar:
            rows = generate(rows,index,built["revision"],options.salida)

    evaluated = [r for r in rows if r["caso"]["evidencia"]]
    assert len(inventory)==len(documents)
    assert sum(len(item["paginas_procesadas"]) for item in inventory)==sum(len(doc.wanted_pages(None)) for doc in documents)
    spans = [row["milisegundos_busqueda"] for row in rows]
    metrics = {"pdf_indexados":len(inventory),"paginas_indexadas":sum(len(i["paginas_procesadas"]) for i in inventory),
               "preguntas_respondibles":len(evaluated),
               "control_top5":sum(all(r["control_top5"]) for r in evaluated),
               "ranking_top5":sum(all(r["ranking_top5"]) for r in evaluated),
               "p95_ms":round(quantiles(spans,n=20,method="inclusive")[18],3)}
    if options.generar:
        metrics["estados"] = dict(Counter(r["respuesta"]["estado"] for r in rows))
        metrics["tokens_nuevos"] = sum(r["tokens"].get("total_tokens",0) for r in rows if not r["reutilizada"])
    path = options.salida / ("respuestas.json" if options.generar else "recuperacion.json")
    write_atomic(path,json.dumps({"indice":built,"inventario":inventory,"casos":rows,"metricas":metrics},
                                 ensure_ascii=False,indent=2).encode())
    print(metrics,flush=True)

if __name__ == "__main__":
    main()
