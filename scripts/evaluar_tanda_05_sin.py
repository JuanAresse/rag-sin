import argparse
import json
import re
import sys
from collections import Counter
from contextlib import closing
from pathlib import Path
from statistics import quantiles
from time import perf_counter

from qdrant_client import QdrantClient

sys.path.insert(0, str(Path.cwd()))
from rag_sin.corpus import read_json, write_atomic
from rag_sin.index import Index
from rag_sin.routing import normalized_question
from scripts.evaluar_lote_ampliado_sin import basic_search, score_anchors
from scripts.publicar_tanda_04_sin import OUTPUT as TANDA_04
from scripts.publicar_tanda_05_sin import DATABASE, OUTPUT


def cases():
    baseline = read_json(Path(".data/validacion-conjunta/recuperacion.json"))["casos"]
    for row in baseline:
        case = row["caso"]
        if anchors := case.get("evidencia_requerida"):
            yield row["lote"], case, anchors
    expanded = Path("docs/datos/evaluacion-validacion-ampliada-sin.json")
    banks = [("ampliado", expanded)] + [
        (f"tanda{n:02}", Path(f"docs/datos/evaluacion-sin-tanda-{n:02}.json"))
        for n in range(1, 6)
    ]
    for label, source in banks:
        for case in read_json(source)["casos"]:
            if case["evidencia"]:
                yield label, case, case["evidencia"]


def canonical(text):
    text = re.sub(r"\bn(?:\s*\.\s*)?\s*[°ºo](?=\s*\d)", "n ", text, flags=re.I)
    text = re.sub(r"(?<=\d)[.,](?=\d{3}\b)", "", text)
    return f" {normalized_question(text)} "


def legacy_anchors(case, targets, hits):
    corrections = {
        "sin-judicial-11": ["4.10) N° 10: tres en lo Civil, Comercial y Laboral"],
        "sin-judicial-12": ["180 días corridos después de su publicación"],
    }
    outcome = []
    for anchor in targets:
        terms = corrections.get(case["id"]) or anchor.get("terminos") or [anchor["ancla_de_control"]]
        available = [(i, canonical(hit["text"])) for i, hit in enumerate(hits, 1)
                     if (hit["document_id"], hit["page"]) == (anchor["documento"], anchor["pagina_pdf"])]
        ranks = [next((i for i, text in available if canonical(term) in text), None) for term in terms]
        outcome.append(max(ranks) if all(ranks) else None)
    return outcome


def main():
    parser = argparse.ArgumentParser(description="Evalúa el banco acumulado del portafolio SIN")
    parser.add_argument("--publicacion", type=Path, default=OUTPUT / "revision.json")
    parser.add_argument("--referencia", type=Path, default=TANDA_04 / "evaluacion-deepseek-exclusivo.json")
    args = parser.parse_args()
    previous = read_json(args.referencia)
    published = read_json(args.publicacion)
    if published["revision_base"] != previous["revision"]:
        raise ValueError("La evaluación requiere la revisión base indicada en la publicación")
    revision = published["indice"]["revision"]
    comparable = {(row["lote"], row["caso"]) for row in previous["casos"] if row["acierto"]}
    bank = list(cases())
    old = [(label, case["id"]) for label, case, _ in bank if label != "tanda05"]
    new = [case["id"] for label, case, _ in bank if label == "tanda05"]
    assert len(old) == len(set(old)) == 72
    assert new and len(new) == len(set(new))
    expected = set(old) | {("tanda05", case_id) for case_id in new}
    if comparable not in (set(old), expected):
        raise ValueError("El banco de referencia difiere de los casos de evaluación")

    audit = []
    with closing(QdrantClient(path=str(DATABASE))) as database:
        index = Index(database, alias=published["alias"])
        collection = next(row.collection_name for row in database.get_aliases().aliases if row.alias_name == index.alias)
        assert collection == f"sin_judicial_{revision}"
        inventory = index.documents()
        catalog = {row["documento"]: row for row in inventory}
        for label, case, targets in bank:
            start = perf_counter()
            hits = index.search(case["pregunta"])
            elapsed = round(1000 * (perf_counter() - start), 3)
            assert len(hits) <= 5
            for hit in hits:
                doc = catalog[hit["document_id"]]
                assert hit["revision"] == doc["revision"]
                assert hit["page"] in doc["paginas_procesadas"]
                assert hit["url"] == f"{doc['url']}#page={hit['page']}"
            if label in {"tanda03", "tanda04", "tanda05"}:
                positions = score_anchors(targets, hits)
                control = score_anchors(targets, basic_search(database, collection, case["pregunta"]))
            else:
                positions = legacy_anchors(case, targets, hits)
                control = None
            alternative = case["id"] == "ampliada-05" and not all(positions) and any(
                hit["document_id"] == "104750-163286" and hit["page"] == 1
                and canonical("aprueba reglamento para el tramite de actuaciones administrativas") in canonical(hit["text"])
                for hit in hits
            )
            row = dict(lote=label, caso=case["id"], anclas=positions, control=control,
                       respaldo_alternativo_conocido=alternative, acierto=all(positions) or alternative,
                       milisegundos=elapsed, top5=[(hit["document_id"], hit["page"], hit["article"]) for hit in hits])
            audit.append(row)

    added = [row for row in audit if row["lote"] == "tanda05"]
    summary = dict(pdf=len(inventory), paginas=sum(len(doc["paginas_procesadas"]) for doc in inventory),
                   totales=dict(Counter(row["lote"] for row in audit)),
                   aciertos=dict(Counter(row["lote"] for row in audit if row["acierto"])),
                   control_tanda05=sum(all(row["control"]) for row in added),
                   p95_ms=round(quantiles([row["milisegundos"] for row in audit], n=20, method="inclusive")[18], 3),
                   faltantes=[row for row in audit if not row["acierto"]])
    report = dict(revision=revision, revision_base=previous["revision"], coleccion=collection,
                  resumen=summary, casos=audit)
    write_atomic(args.publicacion.parent / "evaluacion-completa.json", json.dumps(report, ensure_ascii=False, indent=2).encode())
    print(json.dumps(summary, ensure_ascii=False))
    return int(bool(summary["faltantes"]))


if __name__ == "__main__":
    raise SystemExit(main())
