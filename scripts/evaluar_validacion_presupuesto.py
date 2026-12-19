import argparse
import json
import os
import re
import sys
from collections import Counter
from contextlib import closing
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter

import httpx
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient, models

sys.path.insert(0, str(Path.cwd()))
from rag_sin.api import create_app
from rag_sin.corpus import document_catalog, manifest, passages, read_json, write_atomic
from rag_sin.index import ARTICLE_NUMBER, Index, norm_references, search_vectors
from rag_sin.providers import Providers
from rag_sin.routing import normalized_question

root = Path(".data/validacion-presupuesto")
parser = argparse.ArgumentParser(description="Comparar búsqueda y reranking en la muestra presupuestaria.")
parser.add_argument("--generar", action="store_true", help="Enviar las doce consultas a DeepSeek Flash.")
options = parser.parse_args()
if options.generar and not os.environ.get("DEEPSEEK_API_KEY"):
    parser.error("--generar requiere DEEPSEEK_API_KEY")
report_name = "resultados.json" if options.generar else "resultados-recuperacion.json"
docs = manifest(Path("docs/datos/lote-validacion-presupuesto-sin.json"), None)
bank_path = Path("docs/datos/evaluacion-validacion-presupuesto-sin.json")
bank = read_json(bank_path)["preguntas"]
chunks = passages(docs, Path(".data/sin-extracciones"))
catalog = document_catalog(docs, Path.cwd())
calls = []


def trace(response):
    if response.request.url.host == "api.deepseek.com":
        response.read()
        calls.append(response.json().get("usage", {}) if response.is_success else {})


def control(database, collection, query):
    vectors = {name: vec for name, vec in search_vectors(query).items() if vec.indices}
    lead = []
    norms = norm_references(query)
    articles = set(ARTICLE_NUMBER.findall(query))
    if len(norms) == len(articles) == 1:
        exact = models.Filter(must=[
            models.FieldCondition(key="norma_referencia", match=models.MatchValue(value=next(iter(norms)))),
            models.FieldCondition(key="article", match=models.MatchValue(value=next(iter(articles)))),
        ])
        lead = database.query_points(collection, query=vectors["lexica"], using="lexica",
                                     query_filter=exact, limit=2).points
    fetched = database.query_points(
        collection, query=models.FusionQuery(fusion=models.Fusion.RRF),
        prefetch=[models.Prefetch(query=vec, using=name, limit=20) for name, vec in vectors.items()], limit=5,
    ).points
    return list({p.id: p.payload for p in [*lead, *fetched]}.values())[:5]


def canonical(text):
    # Preserve the identity of quantities across common thousands separator typography.
    return normalized_question(re.sub(r"(?<=\d)[.,](?=\d{3}\b)", "", text))


def evidence_ranks(rows, anchors):
    return [
        next((i for i, row in enumerate(rows, 1) if row["document_id"] == anchor["documento"]
              and row["page"] == anchor["pagina_pdf"]
              and all(f" {canonical(term)} " in f" {canonical(row['text'])} " for term in anchor["terminos"])),
             None)
        for anchor in anchors
    ]


summary = []
with closing(QdrantClient(path=str(root / "qdrant"))) as database:
    index = Index(database, alias="sin_presupuesto_validacion")
    state = index.publish(chunks, catalog)
    by_alias = next(row.collection_name for row in database.get_aliases().aliases if row.alias_name == index.alias)
    with httpx.Client(timeout=120, event_hooks={"response": [trace]}) as session:
        with TestClient(create_app(index, Providers(session).answer)) as api:
            for case in bank:
                q = case["pregunta"]
                required = case["evidencia_requerida"]
                baseline = control(database, by_alias, q)
                start = perf_counter()
                current = index.search(q)
                local_ms = round((perf_counter()-start) * 1000, 3)
                row = {"caso": case, "control_top5": evidence_ranks(baseline, required),
                       "ranking_top5": evidence_ranks(current, required), "ranking_ms": local_ms}
                if options.generar:
                    start = perf_counter()
                    before = len(calls)
                    response = api.post("/consultas", json={"pregunta": q})
                    row.update(http=response.status_code, segundos=round(perf_counter() - start,3),
                               respuesta=response.json(), uso=calls[before:])
                summary.append(row)
                print(case["id"],row["control_top5"],row["ranking_top5"],row.get("http"),
                      row.get("respuesta",{}).get("estado"),flush=True)
            inventory = api.post("/consultas", json={"pregunta": "¿Qué documentos tenés en tu base?"}).json()

answerable = [row for row in summary if row["caso"]["evidencia_requerida"]]
times = [row["ranking_ms"] for row in summary]
metrics = {
    "evaluable": len(answerable),
    "control_top5": sum(all(row["control_top5"]) for row in answerable),
    "ranking_top5": sum(all(row["ranking_top5"]) for row in answerable),
    "ranking_p50_ms": median(times),
    "ranking_p95_ms": quantiles(times,n=20,method="inclusive")[18],
    "uso_consultas": sum(call.get("total_tokens", 0) for call in calls),
    "estados": dict(Counter(row.get("respuesta",{}).get("estado","sin_generacion") for row in summary)),
}
write_atomic(root / report_name, json.dumps(
    {"indice": state, "inventario": inventory, "casos": summary, "metricas": metrics},
    ensure_ascii=False, indent=2,
).encode())
print(metrics, flush=True)
