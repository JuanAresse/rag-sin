import argparse
import json
import os
import re
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from statistics import quantiles
from time import perf_counter

import httpx
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient

sys.path.insert(0, str(Path.cwd()))
from rag_sin.api import create_app
from rag_sin.corpus import document_catalog, manifest, passages, read_json, write_atomic
from rag_sin.index import Index
from rag_sin.providers import Providers
from rag_sin.routing import normalized_question

root = Path(".data/validacion-conjunta")
source = Path("docs/datos")
judicial = Path(".data/piloto-inicial/evaluacion-reranking.json")
presupuesto = Path(".data/validacion-presupuesto/resultados.json")
cases = []
for name, bundle, bank in [
    ("judicial", judicial, "evaluacion-piloto-organizacion-judicial-sin.json"),
    ("presupuesto", presupuesto, "evaluacion-validacion-presupuesto-sin.json"),
]:
    answers = {row.get("id") or row["caso"]["id"]: row for row in read_json(bundle)["casos"]}
    corrected = read_json(presupuesto.parent / "abstencion-verificada.json") if name == "presupuesto" else None
    for case in read_json(source / bank)["preguntas"]:
        saved = answers[case["id"]]
        expected = saved.get("esperado") or saved["caso"]
        if expected != case:
            raise ValueError(f"El caso {case['id']} cambió desde la evaluación separada.")
        baseline = saved["respuesta"]
        if corrected and case["id"] == "presupuesto-12":
            if corrected["pregunta"] != case["pregunta"]:
                raise ValueError("La abstención verificada corresponde a otra pregunta.")
            baseline = corrected["despues"]
        cases.append((name, case, baseline))


def canonical(text):
    text = re.sub(r"\bn(?:\s*\.\s*)?\s*[°ºo](?=\s*\d)", "n ", text, flags=re.I)
    text = re.sub(r"(?<=\d)[.,](?=\d{3}\b)", "", text)
    return f" {normalized_question(text)} "


def rankings(case, passages):
    ranks = []
    for item in case.get("evidencia_requerida", []):
        terms = item.get("terminos") or [item["ancla_de_control"]]
        if case["id"] == "sin-judicial-11":
            terms = ["4.10) N° 10: tres en lo Civil, Comercial y Laboral"]
        elif case["id"] == "sin-judicial-12":
            terms = ["180 días corridos después de su publicación"]
        ranks.append(next((i for i, passage in enumerate(passages, 1)
                           if (passage["documento"], passage["pagina_pdf"]) ==
                           (item["documento"], item["pagina_pdf"])
                           and all(canonical(t) in canonical(passage["fragmento"]) for t in terms)), None))
    return ranks


def evaluate(retriever, revision, generate, entries):
    tokens_by_question = {}

    def usage(response):
        if response.request.url.host == "api.deepseek.com" and response.is_success:
            response.read()
            request = json.loads(response.request.content)
            question = json.loads(request["messages"][-1]["content"])["consulta"]
            tokens_by_question[question] = response.json().get("usage", {})

    with httpx.Client(timeout=120, event_hooks={"response": [usage]}) as session:
        def answer(q, evidence):
            if generate:
                return Providers(session).answer(q, evidence)
            return {"estado": "abstencion", "afirmaciones": [], "evidencia_faltante": "Prueba local de recuperación."}

        with TestClient(create_app(retriever, answer)) as api:
            inventory = api.post("/consultas", json={"pregunta": "¿Qué documentos tenés en tu base?"}).json()
            outside = api.post("/consultas", json={"pregunta": "¿Cuánto cuesta una hamburguesa?"}).json()

        with TestClient(create_app(retriever, lambda *_: {
            "estado":"abstencion", "afirmaciones":[], "evidencia_faltante":"Prueba local de recuperación.",
        })) as local_api, TestClient(create_app(retriever, answer)) as api:
            def one(entry):
                name, case, baseline = entry
                start = perf_counter()
                local_response = local_api.post("/consultas", json={"pregunta": case["pregunta"]})
                local_response.raise_for_status()
                elapsed = round((perf_counter() - start) * 1000, 3)
                evidence = local_response.json()["pasajes_recuperados"]
                earlier = baseline["pasajes_recuperados"]
                assert len(evidence) <= 5
                row = {"lote": name, "caso": case, "separado_top5": rankings(case, earlier),
                       "conjunto_top5": rankings(case, evidence), "recuperacion_api_ms": elapsed,
                       "evidencia": evidence, "misma_evidencia": evidence == earlier,
                       "documentos_de_otro_lote": sorted({p["documento"] for p in evidence
                                                         if owners[p["documento"]] != name})}
                if evidence == earlier:
                    row.update(respuesta=baseline, generacion="reutilizada", tokens={})
                elif generate:
                    cache_file = root / "respuestas" / f"{revision}-{case['id']}.json"
                    if cache_file.is_file():
                        prior = read_json(cache_file)
                        if prior["evidencia"] == evidence and prior["pregunta"] == case["pregunta"]:
                            row.update(respuesta=prior["respuesta"], generacion="cache_conjunta", tokens=prior["tokens"])
                            return row
                    response = api.post("/consultas", json={"pregunta": case["pregunta"]})
                    response.raise_for_status()
                    confirmed = response.json()
                    if confirmed["pasajes_recuperados"] != evidence:
                        raise RuntimeError(f"Cambió la evidencia de {case['id']} entre la prueba local y la API")
                    tokens = tokens_by_question.get(case["pregunta"], {})
                    row.update(respuesta=confirmed, generacion="deepseek", tokens=tokens)
                    write_atomic(cache_file, json.dumps(
                        {"pregunta":case["pregunta"], "evidencia":evidence,
                         "respuesta":confirmed,"tokens":tokens}, ensure_ascii=False).encode())
                print(case["id"], row["separado_top5"], row["conjunto_top5"], row.get("generacion"), flush=True)
                return row

            # Local timing is measured sequentially. Generation can use three simultaneous requests.
            with ThreadPoolExecutor(max_workers=3 if generate else 1) as pool:
                rows = list(pool.map(one, entries))
    return rows, inventory, outside


parser = argparse.ArgumentParser()
parser.add_argument("--generar", action="store_true")
parser.add_argument("--clave-stdin", action="store_true", help=argparse.SUPPRESS)
args = parser.parse_args()
if args.clave_stdin:
    os.environ["DEEPSEEK_API_KEY"] = sys.stdin.readline().strip()
if args.generar and not os.getenv("DEEPSEEK_API_KEY"):
    parser.error("--generar requiere DEEPSEEK_API_KEY")

docs = {
    "judicial": manifest(source/"lote-piloto-organizacion-judicial-sin.json", None),
    "presupuesto": manifest(source/"lote-validacion-presupuesto-sin.json", None),
}
owners = {doc.id:name for name, group in docs.items() for doc in group}
documents = docs["judicial"] + docs["presupuesto"]
assert len(documents) == len(owners) == 9
chunks = passages(documents, Path(".data/sin-extracciones"))
catalog = document_catalog(documents, Path.cwd())
expected_pages = sum(len(doc.wanted_pages(None)) for doc in documents)
assert expected_pages == 166

with closing(QdrantClient(path=str(root / "qdrant"))) as qdrant:
    index = Index(qdrant, alias="sin_conjunto_validacion")
    result = index.publish(chunks, catalog)
    print(result,flush=True)
    rows, inventory, outside = evaluate(index, result["revision"], args.generar, cases)

assert len(inventory["documentos"]) == 9
assert sum(len(row["paginas_procesadas"]) for row in inventory["documentos"]) == expected_pages
assert outside["tipo"] == "fuera_de_alcance"
metrics = {
    "paginas": expected_pages,
    "recuperacion": {
        name: {
            "evaluables": len(filtered := [row for row in rows if row["lote"] == name and row["separado_top5"]]),
            "separado": sum(all(row["separado_top5"]) for row in filtered),
            "conjunto": sum(all(row["conjunto_top5"]) for row in filtered),
        } for name in docs
    },
    "p95_api_recuperacion_ms": round(quantiles([r["recuperacion_api_ms"] for r in rows], n=20, method="inclusive")[18],3),
    "generacion": dict(Counter(row.get("generacion","pendiente") for row in rows)),
    "tokens_deepseek": sum(row["tokens"].get("total_tokens", 0) for row in rows if row.get("generacion") == "deepseek"),
    "estados": dict(Counter(row["respuesta"]["estado"] for row in rows if "respuesta" in row)),
}
write_atomic(root / ("respuestas.json" if args.generar else "recuperacion.json"),
             json.dumps({"indice":result,"metricas":metrics,"inventario":inventory,"casos":rows},
                        ensure_ascii=False,indent=2).encode())
print(metrics,flush=True)
