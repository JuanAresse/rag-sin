"""Apply corrections confirmed by inspecting the original PDF rows."""

from collections import defaultdict
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path.cwd()))
from rag_sin.corpus import cache_path, manifest, read_json, write_atomic
from scripts.cotejar_planillas_sin import Cell, Tables, grid


def render_table(rows):
    def render_cell(cell):
        return (f'<td colspan="{cell.columns}" rowspan="{cell.rows}">'
                f"{escape(cell.text.strip())}</td>")

    return "<table>" + "".join("<tr>" + "".join(map(render_cell, row)) + "</tr>" for row in rows) + "</table>"


def load_table(html):
    parser = Tables()
    parser.feed(html)
    assert len(parser.tables) == 1
    return parser.tables[0]


def texto_original_sha256(source):
    payload = [source["transcription"], source["tables_html"]]
    return sha256(json.dumps(payload, ensure_ascii=False).encode()).hexdigest()


def correct_transcription(text, corrections):
    labels = {
        item["deepseek"]: item["valor_pdf"] for item in corrections if item.get("tipo") == "rotulo"
    }
    duplicate_table = any(
        line.strip().startswith("|") and any(label in line for label in labels)
        for line in text.splitlines()
    )
    return "\n".join(
        labels.get(line.strip(), line) for line in text.splitlines()
        if not (duplicate_table and line.strip().startswith("|") and line.strip().endswith("|"))
    )


def main():
    root = Path(".data/sin-tanda-04/deepseek")
    cache = Path(".data/sin-extracciones")
    corrected = root / "cache-corregida"
    docs = {doc.id: doc for doc in manifest(root / "lote-planillas-deepseek.json", None)}
    resolutions = read_json(root / "resoluciones-por-pagina.json")
    paths = [root / "revision-visual-i-ii.json", root / "revision-visual-iii-iv.json"]
    for filename in ("revision-visual-correcciones-adicionales.json", "revision-visual-rotulos-adicionales.json"):
        additional = root / filename
        if additional.exists():
            paths.append(additional)
    paths.extend(sorted(root.glob("revision-visual-tanda-*.json")))
    findings = [item for path in paths for item in read_json(path)]
    replacement_records = [
        entry
        for path in sorted(root.glob("sustituciones-visual-tanda-*.json"))
        for entry in read_json(path)
    ]
    replacements = {(entry["documento"], entry["pagina"]): entry for entry in replacement_records}
    assert len(replacements) == len(replacement_records)
    identities = {(c["documento"], c["pagina"], c["tabla"], c["fila_html"], c["columna_html"]) for c in findings}
    audit = read_json(root / "cotejo-celdas.json")
    prior = {
        (p["documento"], p["pagina"], c["tabla"], c["fila_html"], c["columna_html"])
        for p in audit["detalle"] for c in p["celdas"] if c["estado"] == "discrepancia_ocr"
    }
    assert len(identities) == len(findings) and len(prior) == 132 and prior <= identities
    changes = defaultdict(list)
    for cell in findings:
        if cell["estado"] in {"corregir", "corregir_columna", "descartado"}:
            changes[cell["documento"], cell["pagina"]].append(cell)
    report = []
    for doc_id, page in sorted(changes.keys() | replacements.keys()):
        cells = changes.get((doc_id, page), [])
        replacement = replacements.get((doc_id, page))
        doc = docs[doc_id]
        dpi = resolutions.get(doc_id, {}).get(str(page), 200)
        assert sha256(Path(doc.local_pdf).read_bytes()).hexdigest() == doc.sha256
        source = read_json(cache_path(cache, doc, dpi, 7000, page))
        assert (source["pdf_sha256"], source["page"]) == (doc.sha256, page)
        if replacement:
            assert replacement["pdf_sha256"] == doc.sha256
            assert replacement["texto_original_sha256"] == texto_original_sha256(source)
        parsed = {}
        for cell in cells:
            assert cell.get("pdf_sha256", doc.sha256) == doc.sha256
            table = cell["tabla"] - 1
            if table not in parsed:
                parsed[table] = load_table(source["tables_html"][table])
            original = grid(parsed[table])[cell["fila_html"] - 1][cell["columna_html"] - 1]
            assert original.text.strip() == cell["deepseek"], cell
            if cell["estado"] in {"corregir", "descartado"}:
                original.text = cell["valor_pdf"]
        if any(cell["estado"] == "corregir_columna" for cell in cells):
            assert (doc_id, page) == ("110204-225121", 8)
            header = [Cell("Económica", 1, 2), Cell("Nivel Institucional", 3, 1), Cell("TOTAL", 1, 2)]
            subheader = [Cell(title, 1, 1) for title in (
                "Administración Central", "Organismos Descentralizados", "Instituciones de Seguridad Social"
            )]
            parsed[0][5:9] = [header, subheader]
        for table, rows in parsed.items():
            source["tables_html"][table] = render_table(rows)
        if replacement:
            source["transcription"] = replacement["transcription"]
            source["tables_html"] = replacement["tables_html"]
        else:
            source["transcription"] = correct_transcription(source["transcription"], cells)
        source["correccion_visual"] = cells
        target = cache_path(corrected, doc, dpi, 7000, page)
        write_atomic(target, json.dumps(source, ensure_ascii=False, indent=2).encode())
        entry = dict(documento=doc_id, pagina=page, dpi=dpi, pdf_sha256=doc.sha256,
                     url=f"{doc.url}#page={page}", cambios=cells)
        if replacement:
            entry["sustitucion"] = replacement["motivo"]
        report.append(entry)
    write_atomic(root / "correcciones-visuales.json", json.dumps(report, ensure_ascii=False, indent=2).encode())
    print(f"{len(prior)} discrepancias revisadas, {sum(map(len, changes.values()))} casos corregidos en {len(changes)} páginas")


if __name__ == "__main__":
    main()
