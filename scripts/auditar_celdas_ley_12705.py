"""Compare cached OCR words with cells transcribed from the official scans."""

import csv
import json
import re
from hashlib import sha256
from io import StringIO
from pathlib import Path


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def words_in_preview(tsv, preview):
    page, *words = csv.reader(StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE)
    width, height = map(int, page[8:10])
    for word in words:
        if len(word) != 12 or word[0] != "5" or not word[11].strip():
            continue
        x, y, w, h = map(int, word[6:10])
        yield (x + w / 2) * preview[0] / width, (y + h / 2) * preview[1] / height, word[11]


def digits(text):
    # The reference cells contain unsigned integer amounts only.
    return "".join(re.findall(r"[0-9]", text))


def main():
    data = Path("docs/datos")
    manifest = read(data / "lote-sin-tanda-04.json")
    docs = {doc["id"]: doc for doc in manifest["documents"]}
    sample = read(data / "evaluacion-celdas-ley-12705.json")
    results = []
    for page in sample["paginas"]:
        doc = docs[page["documento"]]
        fingerprint = sha256(Path(doc["local_pdf"]).read_bytes()).hexdigest()
        assert fingerprint == doc["sha256"] == page["sha256"]
        number = page["pagina"]
        assert page["url"] == f"{doc['url']}#page={number}"
        entry = Path(".data/sin-extracciones") / fingerprint / doc["ocr_profile"] / f"{number:04}.json"
        row = read(entry)
        assert (row["page"], row["pdf_sha256"], row["model"]) == (number, fingerprint, doc["ocr_profile"])
        words = sorted(words_in_preview(row["tsv"], page["vista"]))
        for cell in page["celdas"]:
            left, top, right, bottom = cell["caja"]
            observed = " ".join(word for x, y, word in words if left <= x < right and top <= y < bottom)
            exact = digits(observed) == digits(cell["valor"])
            results.append({**cell, "url": page["url"], "ocr": observed, "cifra_exacta": exact})
            if not exact:
                print(f"{doc['id']} / {cell['fila']} / {cell['columna']}: {observed!r} != {cell['valor']}")
    hits = sum(row["cifra_exacta"] for row in results)
    report = Path(".data/sin-tanda-04/auditoria-celdas-ley-12705.json")
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps({"exactas": hits, "total": len(results), "celdas": results},
                                 ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Cifras exactas: {hits}/{len(results)}")
    return 0 if hits == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
