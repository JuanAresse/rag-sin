"""Score the two saved DeepSeek extractions against the published scans."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import unicodedata
from xml.etree import ElementTree

from auditar_celdas_ley_12705 import digits, read


def label(text):
    normalized = unicodedata.normalize("NFKD", text.casefold())
    plain = "".join(char for char in normalized if not unicodedata.combining(char))
    return " ".join(re.findall(r"[a-z0-9]+", plain))


def parse_rows(table):
    xml = re.sub(r"<br\s*/?>", " ", table, flags=re.IGNORECASE).replace("&nbsp;", " ")
    root = ElementTree.fromstring(xml)
    return [
        ["".join(cell.itertext()).strip() for cell in row if cell.tag in ("th", "td")]
        for row in root.iter("tr")
    ]


def compare(output, bank):
    data = Path("docs/datos")
    root = Path(".data/sin-tanda-04")
    refs = read(bank)["paginas"]
    docs = {doc["id"]: doc for doc in read(data / "lote-sin-tanda-04.json")["documents"]}
    ocr = {
        (row["url"], row["fila"], row["columna"]): row
        for row in read(root / "auditoria-celdas-ley-12705.json")["celdas"]
    }
    cells = []
    pages = []
    for page in refs:
        doc = docs[page["documento"]]
        fingerprint = sha256(Path(doc["local_pdf"]).read_bytes()).hexdigest()
        extracted = read(output / f"{doc['id']}-p{page['pagina']:02}.json")
        assert fingerprint == page["sha256"] == doc["sha256"] == extracted["pdf_sha256"]
        assert extracted["url"] == page["url"] == f"{doc['url']}#page={page['pagina']}"
        assert extracted["pagina"] == page["pagina"]
        columns = list(dict.fromkeys(label(cell["columna"]) for cell in page["celdas"]))
        candidates = []
        for table in extracted["extraccion"]["tables_html"]:
            rows = parse_rows(table)
            for index, row in enumerate(rows):
                titles = [label(value) for value in row]
                if titles == columns or titles[1:] == columns:
                    candidates.append(rows[index + 1:])
        assert len(candidates) == 1, f"Cabecera de columnas ausente o ambigua en {page['url']}"
        for cell in page["celdas"]:
            matching = [
                row for row in candidates[0] if len(row) == len(columns) + 1 and label(row[0]) == label(cell["fila"])
            ]
            position = columns.index(label(cell["columna"])) + 1
            observed = matching[0][position] if len(matching) == 1 else None
            baseline = ocr.get((page["url"], cell["fila"], cell["columna"]))
            assert baseline is None or baseline["valor"] == cell["valor"]
            cells.append({
                "documento": doc["id"], "pagina": page["pagina"], "url": page["url"],
                "fila": cell["fila"], "columna": cell["columna"], "original": cell["valor"],
                "deepseek": observed, "deepseek_fila_y_columna": len(matching) == 1,
                "deepseek_exacta": observed == cell["valor"],
                "tesseract": baseline["ocr"] if baseline else None,
                "tesseract_digitos_exactos_en_caja": digits(baseline["ocr"]) == digits(cell["valor"]) if baseline else None,
            })
        pages.append({key: extracted[key] for key in (
            "documento", "pagina", "pdf_sha256", "imagen_sha256", "dpi", "modelo", "segundos", "uso"
        )})
    assert len(cells) == sum(len(page["celdas"]) for page in refs)
    counts = Counter(
        key for cell in cells for key in (
            "deepseek_exacta", "deepseek_fila_y_columna", "tesseract_digitos_exactos_en_caja"
        ) if cell[key]
    )
    result = {"total": len(cells), "aciertos": dict(counts), "paginas": pages, "celdas": cells}
    report = output / "resultado.json"
    report.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"total": len(cells), **counts}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directorio", type=Path, default=Path(".data/sin-tanda-04/comparacion-deepseek-tesseract"))
    parser.add_argument("--banco", type=Path, default=Path("docs/datos/evaluacion-celdas-ley-12705.json"))
    args = parser.parse_args()
    compare(args.directorio, args.banco)
