"""Compare development retrieval methods on the same published SIN revision."""

import argparse
from collections import defaultdict
from contextlib import closing
from hashlib import sha256
from importlib.metadata import version
import json
import re
from pathlib import Path
from statistics import quantiles
import sys
from time import perf_counter

from qdrant_client import QdrantClient

sys.path.insert(0, str(Path.cwd()))
from rag_sin.corpus import read_json, write_atomic
from rag_sin.dense import DenseIndex, LAYOUT, MODEL, RERANK_MODEL, local_semantic_ranker
from rag_sin.index import Index, published_collection, search_vectors, CANDIDATE_LIMIT, SEMANTIC_RERANK_LIMIT, sparse_candidates
from scripts.evaluar_tanda_05_sin import canonical

DATA = Path("docs/datos")
DEVELOPMENT = DATA / "registro-evaluacion-desarrollo-sin.json"
ANNOTATIONS = DATA / "reanotaciones-recuperacion-sin.json"
BANKS = (
    "evaluacion-hibrida-sin.json",
    "evaluacion-hibrida-candidatos-sin.json",
    "evaluacion-hibrida-ajuste-sin.json",
)
DATABASE = Path(".data/cierre-sin/qdrant-final")
ALIAS = "sin_portafolio_recuperacion"
MODES = ("lexica", "densa", "hibrida", "estructurada", "reranking", "expansion", "lexica_actual", "semantica", "balance", "contexto", "terminos", "terminos_contexto", "descomposicion", "relaciones", "adicional", "multietapa")
LIMIT = 5


def digest(path):
    raw = path.read_bytes()
    return sha256(raw.replace(b"\r\n", b"\n")).hexdigest()


def development_cases():
    registry = read_json(DEVELOPMENT)
    supplements = read_json(ANNOTATIONS)
    for source in registry["fuentes"]:
        path = DATA / source["archivo"]
        if digest(path) != source["sha256"]:
            raise ValueError(f"Banco histórico modificado: {path}")
        bank = read_json(path)
        for case in bank.get("preguntas", bank.get("casos")):
            if case["id"] in source["regresiones"]:
                yield "regresion", case, registry["reanotaciones"].get(case["id"], {}) | supplements.get(case["id"], {})
    for filename in BANKS:
        for case in read_json(DATA / filename)["casos"]:
            yield filename, case, {}


def rank_targets(targets, hits):
    positions = []
    for target in targets:
        if cell := target.get("celda"):
            expected = [canonical(cell[key]) for key in ("fila", "columna", "valor")]
            positions.append(next((rank for rank, hit in enumerate(hits, 1)
                                   if (hit["document_id"], hit["page"]) == (target["documento"], target["pagina_pdf"])
                                   and any([canonical(part) for part in line.strip().strip("|").split("|")] == expected
                                           for line in hit["text"].splitlines())), None))
            continue
        annotated = str(target.get("articulo", ""))
        article = re.match(r"\d+(?: (?:bis|ter|quater))?", annotated)
        terms = target.get("terminos") or [target["ancla_de_control"]]
        candidates = [
            (rank, canonical(hit["text"])) for rank, hit in enumerate(hits, 1)
            if (hit["document_id"], hit["page"]) == (target["documento"], target["pagina_pdf"])
            and (not article or hit["article"] == article.group())
            and ("continuación" not in annotated or hit.get("continuation"))
        ]
        ranks = [next((rank for rank, text in candidates if canonical(term) in text), None)
                 for term in terms]
        positions.append(max(ranks) if ranks and all(ranks) else None)
    return positions


def rank_evidence(case, change, hits):
    targets = case.get("evidencia_requerida", case.get("evidencia", []))
    if anchor := change.get("ancla"):
        targets = [target | {"terminos": [anchor]} for target in targets]
    if cell := change.get("celda"):
        # The closing corpus materializes verified cells as three-column rows.
        expected = [canonical(cell[key]) for key in ("fila", "columna", "valor")]
        return [next((rank for rank, hit in enumerate(hits, 1)
                      if (hit["document_id"], hit["page"]) == (cell["documento"], cell["pagina_pdf"])
                      and any([canonical(part) for part in line.strip().strip("|").split("|")] == expected
                              for line in hit["text"].splitlines())), None)]
    positions = rank_targets(targets, hits)
    if not all(positions):
        alternative = change.get("reemplazo_evidencia") or change.get("evidencia_alternativa")
        if alternative:
            return rank_targets(alternative, hits)
    return positions


def family(case):
    label = canonical(case.get("tipo") or case.get("clase") or "judicial").strip()
    return {"referencias": "referencia", "referencia exacta": "referencia"}.get(label, label)


def raw_search(database, physical, dense, question, mode):
    vectors = search_vectors(question)
    sparse = sparse_candidates(database, physical, vectors, CANDIDATE_LIMIT) if mode != "densa" else []
    if mode != "lexica":
        sparse = dense.fuse(physical, dense.query_vector(question), sparse, None, CANDIDATE_LIMIT)
    return [dict(point.payload, id=str(point.id)) for point in sparse[:LIMIT]]


def verify_provenance(hits, catalog):
    if len(hits) > LIMIT or len({hit["id"] for hit in hits}) != len(hits):
        raise ValueError("Presupuesto o duplicación de pasajes")
    for hit in hits:
        doc = catalog[hit["document_id"]]
        if (hit["revision"] != doc["revision"] or hit["page"] not in doc["paginas_procesadas"]
                or hit["url"] != f"{doc['url']}#page={hit['page']}"):
            raise ValueError(f"Procedencia incorrecta: {hit['id']}")


def summarize(rows, modes):
    summary = {}
    for mode in modes:
        timings = [row["variantes"][mode]["ms"] for row in rows]
        summary[mode] = {
            "aciertos": sum(row["variantes"][mode]["acierto"] for row in rows),
            "total": len(rows), "p95_ms": round(quantiles(timings, n=20, method="inclusive")[18]
                                              if len(timings) > 1 else timings[0], 3),
        }
    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--database", type=Path, default=DATABASE)
    parser.add_argument("--alias", default=ALIAS)
    parser.add_argument("--url", help="Servidor Qdrant que contiene la misma revisión publicada")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--modes", nargs="+", choices=MODES, default=MODES)
    args = parser.parse_args()
    cases = list(development_cases())
    assert sum(group == "regresion" for group, _, _ in cases) == 80
    assert len(cases) == 121
    rows = []
    connection = QdrantClient(url=args.url, timeout=120) if args.url else QdrantClient(path=str(args.database))
    with closing(connection) as database:
        server_version = database.info().version if args.url else None
        physical = published_collection(database, args.alias)
        dense = DenseIndex.local(database)
        hybrid = Index(database, physical, dense, balance_thematic=False, contextual_expansion=False, expand_terms=False)
        lexical = Index(database, physical)
        catalog = {row["documento"]: row for row in hybrid.documents()}
        if not dense.is_prepared(database, physical):
            raise ValueError("La revisión no cuenta con índice denso publicado")
        semantic = (Index(database, physical, dense, local_semantic_ranker(),
                          balance_thematic=False, contextual_expansion=False, expand_terms=False)
                    if "semantica" in args.modes else None)
        balanced = Index(database, physical, dense, contextual_expansion=False, expand_terms=False)
        context = Index(database, physical, dense, expand_terms=False)
        terms = Index(database, physical, dense, contextual_expansion=False)
        terms_context = Index(database, physical, dense)
        methods = {
            "lexica": lambda q: raw_search(database, physical, dense, q, "lexica"),
            "densa": lambda q: raw_search(database, physical, dense, q, "densa"),
            "hibrida": lambda q: raw_search(database, physical, dense, q, "hibrida"),
            "estructurada": lambda q: hybrid.search(q, rerank=False, expand=False),
            "reranking": lambda q: hybrid.search(q, expand=False),
            "expansion": hybrid.search,
            "lexica_actual": lexical.search,
            "semantica": semantic.search if semantic else None,
            "balance": balanced.search,
            "contexto": context.search,
            "terminos": terms.search,
            "terminos_contexto": terms_context.search,
            "descomposicion": lambda q, trace=None: terms_context.search_multistage(q, relations=False, followup=False, trace=trace),
            "relaciones": lambda q, trace=None: terms_context.search_multistage(q, decompose=False, followup=False, trace=trace),
            "adicional": lambda q, trace=None: terms_context.search_multistage(q, decompose=False, relations=False, trace=trace),
            "multietapa": terms_context.search_multistage,
        }
        for mode in args.modes:
            methods[mode]("Normativa de Santa Fe")
        for i, (group, case, change) in enumerate(cases):
            variants = {}
            order = args.modes[i % len(args.modes):] + args.modes[:i % len(args.modes)]
            for mode in order:
                start = perf_counter()
                trace = []
                hits = (methods[mode](case["pregunta"], trace=trace)
                        if mode in {"descomposicion", "relaciones", "adicional", "multietapa"}
                        else methods[mode](case["pregunta"]))
                ms = round(1000 * (perf_counter() - start), 3)
                verify_provenance(hits, catalog)
                positions = rank_evidence(case, change, hits)
                variants[mode] = {
                    "acierto": bool(positions) and all(positions), "posiciones": positions, "ms": ms,
                    "busquedas_adicionales": trace,
                    "top5": [{key: hit[key] for key in ("id", "document_id", "page", "article", "url", "revision", "continuation")} for hit in hits],
                }
            rows.append({"id": case["id"], "lote": group, "familia": family(case),
                         "pregunta": case["pregunta"], "variantes": variants})
            if i % 10 == 0 or not variants.get("expansion", {}).get("acierto", True):
                print(i + 1, case["id"], {key: row["acierto"] for key, row in variants.items()}, flush=True)
    groups = defaultdict(list)
    families = defaultdict(list)
    for row in rows:
        groups[row["lote"]].append(row)
        families[row["familia"]].append(row)
    comparisons = {}
    for before, after in (
        ("lexica", "densa"), ("lexica", "hibrida"), ("hibrida", "estructurada"),
        ("estructurada", "reranking"), ("reranking", "expansion"), ("expansion", "balance"),
        ("balance", "contexto"), ("balance", "terminos"), ("terminos", "terminos_contexto"),
        ("expansion", "terminos_contexto"), ("expansion", "semantica"),
        *(("terminos_contexto", mode) for mode in ("descomposicion", "relaciones", "adicional", "multietapa")),
    ):
        if before not in args.modes or after not in args.modes:
            continue
        comparisons[f"{before}_a_{after}"] = {
            "ganancias": [row["id"] for row in rows if not row["variantes"][before]["acierto"]
                          and row["variantes"][after]["acierto"]],
            "perdidas": [row["id"] for row in rows if row["variantes"][before]["acierto"]
                         and not row["variantes"][after]["acierto"]],
        }
    report = {"coleccion": physical, "alias": args.alias, "modelo": MODEL, "layout_denso": LAYOUT,
              "qdrant": {"cliente": version("qdrant-client"), "servidor": server_version},
              "fastembed": version("fastembed"),
              "top": LIMIT, "candidatos_por_rama": CANDIDATE_LIMIT,
              "modelo_reranking_semantico": RERANK_MODEL if "semantica" in args.modes else None,
              "limite_reranking_semantico": SEMANTIC_RERANK_LIMIT if "semantica" in args.modes else None,
              "comparaciones": comparisons,
              "total": summarize(rows, args.modes),
              "bancos_tematicos": summarize([row for row in rows if row["lote"] != "regresion"], args.modes),
              "bancos_sha256": {name: digest(DATA / name) for name in BANKS} | {
                  DEVELOPMENT.name: digest(DEVELOPMENT), ANNOTATIONS.name: digest(ANNOTATIONS)},
              "coste_variable_usd": 0, "llamadas_proveedores_externos": 0,
              "resumen": {group: summarize(values, args.modes) for group, values in groups.items()},
              "familias": {group: summarize(values, args.modes) for group, values in families.items()},
              "casos": rows}
    write_atomic(args.output, json.dumps(report, ensure_ascii=False, indent=2).encode())
    print(json.dumps(report["resumen"], ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
