from collections import defaultdict
from contextlib import closing
import json
from pathlib import Path
from statistics import quantiles
import sys
from time import perf_counter

from qdrant_client import QdrantClient

sys.path.insert(0, str(Path.cwd()))
from rag_sin.corpus import read_json, write_atomic
from rag_sin.dense import DenseIndex, MODEL
from rag_sin.index import Index
from scripts.evaluar_lote_ampliado_sin import score_anchors
from scripts.evaluar_tanda_05_sin import canonical, cases, legacy_anchors
from scripts.publicar_cierre_adjuntos_sin import OUTPUT
from scripts.publicar_tanda_05_sin import DATABASE


RESERVED = Path("docs/datos/evaluacion-hibrida-sin.json")
CONTRAST = Path("docs/datos/evaluacion-hibrida-ajuste-sin.json")
CANDIDATES = Path("docs/datos/evaluacion-hibrida-candidatos-sin.json")


def evaluate(index, label, case, targets, catalog):
    start = perf_counter()
    hits = index.search(case["pregunta"])
    elapsed = 1000 * (perf_counter() - start)
    for hit in hits:
        doc = catalog[hit["document_id"]]
        assert hit["revision"] == doc["revision"]
        assert hit["page"] in doc["paginas_procesadas"]
        assert hit["url"] == f"{doc['url']}#page={hit['page']}"
    positions = (score_anchors(targets, hits) if label in {"candidatos", "contraste", "reservado", "tanda03", "tanda04", "tanda05"}
                 else legacy_anchors(case, targets, hits))
    alternative = case["id"] == "ampliada-05" and any(
        hit["document_id"] == "104750-163286" and hit["page"] == 1
        and canonical("aprueba reglamento para el tramite de actuaciones administrativas") in canonical(hit["text"])
        for hit in hits
    )
    return dict(acierto=all(positions) or alternative, posiciones=positions,
                milisegundos=round(elapsed, 3), top5=[
                    dict(documento=hit["document_id"], pagina=hit["page"], articulo=hit["article"], id=hit["id"])
                    for hit in hits
                ])


def summarize(rows):
    modes = ("actual", "hibrida")
    timings = {mode: [row[mode]["milisegundos"] for row in rows] for mode in modes}
    return dict(
        casos=len(rows),
        aciertos={mode: sum(row[mode]["acierto"] for row in rows) for mode in modes},
        p95_ms={mode: round(quantiles(values, n=20, method="inclusive")[18] if len(values) > 1
                            else values[0], 3) for mode, values in timings.items()},
        ganancias=[row["id"] for row in rows if not row["actual"]["acierto"] and row["hibrida"]["acierto"]],
        perdidas=[row["id"] for row in rows if row["actual"]["acierto"] and not row["hibrida"]["acierto"]],
    )


def main():
    published = read_json(OUTPUT / "revision.json")
    alias = published["alias"]
    revision = published["indice"]["revision"]
    banks = {"contraste": CONTRAST, "reservado": RESERVED, "candidatos": CANDIDATES}
    bank = [(label, case, case["evidencia"]) for label, path in banks.items()
            for case in read_json(path)["casos"]] + list(cases())
    results = defaultdict(list)
    families = {label: defaultdict(list) for label in banks}
    with closing(QdrantClient(path=str(DATABASE))) as database:
        physical = next(row.collection_name for row in database.get_aliases().aliases if row.alias_name == alias)
        if physical != f"sin_judicial_{revision}":
            raise ValueError("El alias no sirve la revisión publicada")
        dense = DenseIndex.local(database)
        modes = {"actual": Index(database, alias), "hibrida": Index(database, alias, dense=dense)}
        catalog = {row["documento"]: row for row in modes["actual"].documents()}
        for index in modes.values():
            index.search("¿Qué dispuso la transformación del juzgado de Gobernador Crespo?")
        for i, (label, case, targets) in enumerate(bank):
            order = tuple(modes) if i % 2 == 0 else tuple(reversed(modes))
            row = dict(id=case["id"], lote=label, pregunta=case["pregunta"], evidencia=targets)
            for mode in order:
                row[mode] = evaluate(modes[mode], label, case, targets, catalog)
            group = label if label in banks else "regresion"
            results[group].append(row)
            if label in banks:
                families[label][case["tipo"]].append(row)
            if (i + 1) % 10 == 0 or label in banks or i + 1 == len(bank):
                print(f"{i + 1}/{len(bank)} {case['id']} actual={row['actual']['acierto']} "
                      f"hibrida={row['hibrida']['acierto']}", flush=True)
    summary = {group: summarize(rows) for group, rows in results.items()}
    by_family = {bank: {label: summarize(rows) for label, rows in groups.items()}
                 for bank, groups in families.items()}
    report = dict(revision=revision, modelo=MODEL, variante="union_para_reranking", resumen=summary,
                  familias=by_family, casos=results)
    write_atomic(OUTPUT / "evaluacion-hibrida-candidatos.json", json.dumps(report, ensure_ascii=False, indent=2).encode())
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
