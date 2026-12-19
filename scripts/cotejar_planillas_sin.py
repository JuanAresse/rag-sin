"""Cross-check DeepSeek table cells against independent OCR coordinates."""

import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
from rag_sin.corpus import Document, cache_path, read_json, write_atomic

AMOUNT = re.compile(r"[-−+]?\s*(?:\d{1,3}(?:[. ]\d{3})+|\d+)(?:,\d+)?\s*%?")


def amount(text):
    text = text.strip()
    return re.sub(r"[.\s]", "", text).replace("−", "-") if AMOUNT.fullmatch(text) else None


def tokens(text):
    text = unicodedata.normalize("NFKD", text.casefold())
    return re.findall(r"[a-z0-9]+", "".join(c for c in text if not unicodedata.combining(c)))


@dataclass
class Cell:
    text: str
    columns: int
    rows: int


class Tables(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tables = []
        self.table = None
        self.row = None
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.table = []
            self.tables.append(self.table)
        elif tag == "tr" and self.table is not None:
            self.row = []
            self.table.append(self.row)
        elif tag in ("td", "th") and self.row is not None:
            attrs = dict(attrs)
            spans = []
            for name in ("colspan", "rowspan"):
                value = attrs.get(name, "1")
                spans.append(max(1, min(100, int(value))) if value and value.isdigit() else 1)
            self.cell = Cell("", *spans)
            self.row.append(self.cell)
        elif tag == "br" and self.cell:
            self.cell.text += " "

    def handle_data(self, text):
        if self.cell:
            self.cell.text += text

    def handle_endtag(self, tag):
        if tag in ("td", "th", "tr", "table"):
            self.cell = None
        if tag in ("tr", "table"):
            self.row = None
        if tag == "table":
            self.table = None


def grid(rows):
    slots = defaultdict(dict)
    for y, row in enumerate(rows):
        x = 0
        for cell in row:
            while x in slots[y]:
                x += 1
            for dy in range(cell.rows):
                for dx in range(cell.columns):
                    slots[y + dy][x + dx] = cell
            x += cell.columns
    return [slots[y] for y in sorted(slots)]


@dataclass(frozen=True)
class Word:
    x: float
    y: float
    height: int
    text: str


def ocr_lines(tsv):
    words = []
    for line in tsv.splitlines():
        parts = line.split("\t", 11)
        if len(parts) == 12 and parts[0] == "5" and parts[11].strip():
            x, y, w, h = map(int, parts[6:10])
            words.append(Word(x + w / 2, y + h / 2, h, parts[11].strip()))
    lines = []
    for word in sorted(words, key=lambda item: item.y):
        if not lines or abs(word.y - lines[-1][0].y) > max(5, min(13, word.height * .55)):
            lines.append([])
        lines[-1].append(word)
    return [sorted(line, key=lambda item: item.x) for line in lines]


def has_phrase(phrase, sequence):
    return bool(phrase) and any(sequence[i:i + len(phrase)] == phrase for i in range(len(sequence)))


def numeric_rows(rows):
    for iy, row in enumerate(rows):
        numbers = [(x, cell) for x, cell in sorted(row.items()) if cell.columns == cell.rows == 1 and amount(cell.text) is not None]
        if numbers:
            left = [cell.text.strip() for x, cell in sorted(row.items()) if x < numbers[0][0] and tokens(cell.text) and not amount(cell.text)]
            yield iy, " ".join(dict.fromkeys(left)), numbers


def named_columns(rows, first, columns, lines, before):
    positions = {}
    column_tokens = {}
    headings = {}
    for x in columns:
        labels = [row[x].text.strip() for row in rows[:first] if x in row and row[x].columns == 1 and tokens(row[x].text)]
        if labels:
            headings[x] = labels[-1]
            column_tokens[x] = set(tokens(labels[-1]))
    for x, terms in column_tokens.items():
        distinct = terms - set().union(*(other for col, other in column_tokens.items() if col != x))
        hits = [word for line in lines if 0 < before - line[0].y < 360 for word in line
                if set(tokens(word.text)) & distinct]
        if hits and max(word.x for word in hits) - min(word.x for word in hits) < 95:
            positions[x] = sum(word.x for word in hits) / len(hits)
    return headings, positions


def check_table(table, lines, *, include_region=False):
    rows = grid(table)
    numeric = list(numeric_rows(rows))
    if not numeric:
        return []
    matched = {}
    for iy, label, _ in numeric:
        phrase = tokens(label)
        matches = [line for line in lines if len(phrase) >= 1 and has_phrase(phrase, tokens(" ".join(word.text for word in line)))]
        if len(matches) == 1:
            matched[iy] = matches[0]
    first = numeric[0][0]
    first_y = min((line[0].y for line in matched.values()), default=0)
    columns = sorted({x for _, _, elements in numeric for x, _ in elements})
    labels, positions = named_columns(rows, first, columns, lines, first_y)
    ordered = [positions[x] for x in columns if x in positions]
    reliable = len(ordered) >= 2 and ordered == sorted(set(ordered))
    results = []
    for iy, label, elements in numeric:
        line = matched.get(iy, [])
        for x, cell in elements:
            expected = amount(cell.text)
            state = "pendiente_fila"
            observed = None
            region = None
            if line:
                state = "pendiente_columna"
                if reliable and x in positions:
                    neighbors = [abs(positions[x] - p) for p in ordered if p != positions[x]]
                    margin = min(neighbors) * .42
                    if margin >= 12:
                        top = min(word.y - word.height / 2 for word in line)
                        bottom = max(word.y + word.height / 2 for word in line)
                        region = [positions[x] - margin, top - 2, positions[x] + margin, bottom + 2]
                        lane = [word.text for word in line if abs(word.x - positions[x]) <= margin]
                        proposed = amount(" ".join(lane))
                        if proposed is not None:
                            observed = " ".join(lane)
                            state = "coincide_región_ocr" if proposed == expected else "discrepancia_ocr"
            result = dict(fila=label, fila_html=iy + 1, columna=labels.get(x), columna_html=x + 1,
                          deepseek=cell.text.strip(), ocr=observed, estado=state)
            if include_region:
                result["region"] = region
            results.append(result)
    return results


def main():
    base = Path(".data/sin-tanda-04/deepseek")
    source = read_json(Path("docs/datos/lote-sin-tanda-04.json"))
    cache = Path(".data/sin-extracciones")
    resolutions = base / "resoluciones-por-pagina.json"
    dpi_by_page = read_json(resolutions) if resolutions.exists() else {}
    results = []
    for record in source["documents"]:
        if not record.get("ocr_profile"):
            continue
        doc = Document.from_record(record)
        assert sha256(Path(doc.local_pdf).read_bytes()).hexdigest() == doc.sha256
        for page in doc.wanted_pages(None):
            dpi = dpi_by_page.get(doc.id, {}).get(str(page), 200)
            entry = cache_path(cache, doc, dpi, 7000, page)
            if not entry.exists():
                results.append(dict(documento=doc.id, pagina=page, estado="pendiente_extraccion"))
                continue
            extracted = read_json(entry)
            ocr = read_json(cache / doc.sha256 / doc.ocr_profile / f"{page:04}.json")
            for observation in (extracted, ocr):
                assert (observation["page"], observation["pdf_sha256"]) == (page, doc.sha256)
            lines = ocr_lines(ocr["tsv"])
            checks = []
            for table in extracted["tables_html"]:
                parser = Tables()
                parser.feed(table)
                checks.extend(check_table(rows, lines) for rows in parser.tables)
            cells = [dict(cell, tabla=index) for index, table in enumerate(checks, 1) for cell in table]
            results.append(dict(documento=doc.id, pagina=page, dpi=dpi, pdf_sha256=doc.sha256,
                                url=f"{doc.url}#page={page}", tablas=len(checks), celdas=cells,
                                estado="auditada_por_ocr" if cells else "sin_celdas_cotejables"))
    summary = dict(Counter(page["estado"] for page in results))
    counts = dict(Counter(cell["estado"] for page in results for cell in page.get("celdas", [])))
    write_atomic(base / "cotejo-celdas.json", json.dumps(dict(paginas=summary, celdas=counts, detalle=results),
                                                       ensure_ascii=False, indent=2).encode())
    print(summary, counts)


if __name__ == "__main__":
    main()
