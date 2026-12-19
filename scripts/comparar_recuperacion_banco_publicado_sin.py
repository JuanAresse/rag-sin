"""Repeat retrieval on the published v1 benchmark as an exposed comparison."""
import argparse
import json
import subprocess
from contextlib import closing
from pathlib import Path
from statistics import quantiles
from time import perf_counter

from qdrant_client import QdrantClient

from rag_sin.corpus import read_json, write_atomic
from rag_sin.dense import MODEL, DenseIndex
from rag_sin.index import Index, published_collection
from scripts.evaluar_recuperacion_sin import (
    ALIAS,
    DATABASE,
    digest,
    rank_evidence,
    verify_provenance,
)
from scripts.verificar_bancos_evaluacion_sin import BANKS
from scripts.verificar_bancos_evaluacion_sin import main as verify


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url")
    parser.add_argument("--database", type=Path, default=DATABASE)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if subprocess.check_output(["git", "status", "--porcelain"], text=True).strip():
        parser.error("La comparación exige una revisión Git limpia")
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    verify(1)
    bank = BANKS / "banco-final.json"
    cases = [c for c in read_json(bank)["casos"] if c["resultado_esperado"] == "respuesta_con_evidencia"]
    connection = QdrantClient(url=args.url, timeout=120) if args.url else QdrantClient(path=str(args.database))
    with closing(connection) as client:
        physical = published_collection(client, ALIAS)
        if physical != "sin_judicial_fc6504b8a67a5cc9311bce2c":
            raise ValueError("La comparación requiere la revisión física del banco publicado")
        dense = DenseIndex.local(client)
        if not dense.is_prepared(client, physical):
            raise ValueError("La revisión no cuenta con índice denso publicado")
        index = Index(client, physical, dense)
        catalog = {row["documento"]: row for row in index.documents()}
        index.search_multistage("Normativa de Santa Fe")
        rows = []
        for case in cases:
            trace = []
            started = perf_counter()
            hits = index.search_multistage(case["pregunta"], trace=trace)
            elapsed = round((perf_counter() - started) * 1000, 3)
            verify_provenance(hits, catalog)
            positions = rank_evidence(case, {}, hits)
            rows.append({"id": case["id"], "categoria": case["categoria"], "pregunta": case["pregunta"],
                         "posiciones": positions, "acierto": bool(positions) and all(positions),
                         "ms": elapsed, "pasajes": hits, "busquedas": trace})
    report = {"commit": commit, "coleccion": physical, "embedding": MODEL, "presupuesto_pasajes": 5,
              "banco_sha256": digest(bank), "banco_expuesto": True, "total": len(rows),
              "aciertos_literales": sum(row["acierto"] for row in rows),
              "p95_ms": quantiles([row["ms"] for row in rows], n=20, method="inclusive")[18],
              "casos": rows}
    write_atomic(args.output, json.dumps(report, ensure_ascii=False, indent=2).encode())
    print(json.dumps({key: value for key, value in report.items() if key != "casos"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
