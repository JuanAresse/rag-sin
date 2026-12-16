"""Reconcile pending cells with a fresh reading of the original PDF pages."""

from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path.cwd()))
from rag_sin.corpus import cache_path, manifest, read_json, write_atomic
from scripts.cotejar_planillas_sin import Tables, amount, grid, numeric_rows, tokens


def parse_page(result):
    tables = []
    for html in result["tables_html"]:
        parser = Tables()
        parser.feed(html)
        tables.extend(grid(rows) for rows in parser.tables)
    return tables


def semantic_cells(result):
    by_key = defaultdict(list)
    by_position = {}
    for i, table in enumerate(parse_page(result), 1):
        rows = list(numeric_rows(table))
        if not rows:
            continue
        first_data_row = rows[0][0]
        for y, row, values in rows:
            for x, cell in values:
                headers = [
                    tuple(tokens(line[x].text)) for line in table[:first_data_row]
                    if x in line and line[x].columns == 1 and tokens(line[x].text)
                ]
                header = headers[-1] if headers else ()
                key = tuple(tokens(row)), header
                if all(key):
                    position = i, y + 1, x + 1
                    by_position[position] = key
                    by_key[key].append((position, cell.text.strip()))
    return by_key, by_position


def main():
    base = Path(".data/sin-tanda-04/deepseek")
    cache = Path(".data/sin-extracciones")
    audit = read_json(base / "cotejo-celdas.json")
    resolutions = read_json(base / "resoluciones-por-pagina.json")
    docs = {doc.id: doc for doc in manifest(base / "lote-planillas-deepseek.json", None)}
    for doc in docs.values():
        assert sha256(Path(doc.local_pdf).read_bytes()).hexdigest() == doc.sha256
    visuals = {}
    sources = [base / filename for filename in (
        "revision-visual-i-ii.json", "revision-visual-iii-iv.json", "revision-visual-correcciones-adicionales.json"
    )]
    sources.extend(sorted(base.glob("revision-visual-tanda-*.json")))
    for source in sources:
        if not source.exists():
            continue
        for cell in read_json(source):
            key = (cell["documento"], cell["pagina"], cell["tabla"], cell["fila_html"], cell["columna_html"])
            visuals[key] = cell
    results = []
    for page in audit["detalle"]:
        doc = docs[page["documento"]]
        number = page["pagina"]
        dpi = resolutions.get(doc.id, {}).get(str(number), 200)
        first = read_json(cache_path(cache, doc, dpi, 7000, number))
        target = cache_path(cache, doc, 300, 7000, number)
        second = read_json(target) if target.exists() else None
        by_key, by_position = semantic_cells(first)
        alternate = semantic_cells(second)[0] if second else {}
        if second:
            assert (second["pdf_sha256"], second["page"]) == (doc.sha256, number)
        for cell in page["celdas"]:
            if not cell["estado"].startswith("pendiente"):
                continue
            pos = cell["tabla"], cell["fila_html"], cell["columna_html"]
            key = by_position.get(pos)
            value = None
            visual = visuals.get((doc.id, number, *pos))
            if visual:
                state = visual["estado"] + "_visualmente"
                value = visual["valor_pdf"]
            elif not second:
                state = "pendiente_segunda_lectura"
            elif key is None or len(by_key[key]) != 1 or len(alternate.get(key, [])) != 1:
                state = "pendiente_asociacion_univoca"
            else:
                _, value = alternate[key][0]
                state = ("coincide_segunda_lectura" if amount(cell["deepseek"]) == amount(value)
                         else "discrepancia_segunda_lectura")
            result = dict(documento=doc.id, pagina=number, url=page["url"], **cell,
                          segunda_lectura=value, resultado_revision=state)
            if visual:
                result.update({key: visual[key] for key in (
                    "valor_pdf", "fila_pdf", "columna_pdf", "motivo_pdf"
                ) if key in visual})
                assert visual.get("pdf_sha256", doc.sha256) == doc.sha256
                result["pdf_sha256"] = doc.sha256
            results.append(result)
    assert len(results) == 4059
    counts = dict(Counter(cell["resultado_revision"] for cell in results))
    write_atomic(base / "revision-pendientes.json", json.dumps(
        dict(total=len(results), resumen=counts, celdas=results), ensure_ascii=False, indent=2
    ).encode())
    print(counts)


if __name__ == "__main__":
    main()
