"""Prepara copias de DeepSeek para publicar las tablas con su estado de cotejo."""

import argparse
import json
import re
import sys
from collections import Counter
from hashlib import sha256
from html import escape
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
from rag_sin.corpus import (
    cache_path,
    cached_deepseek_page,
    manifest,
    read_json,
    table_heading,
    write_atomic,
)
from scripts.corregir_planillas_ley_12705 import load_table, render_table
from scripts.publicar_cierre_adjuntos_sin import (
    CACHE,
    MANIFEST,
    OUTPUT,
    REVIEWED_CACHE,
    UNCHECKED_CACHE,
)

NUMBER = re.compile(r"\d[ \d.,]*\d|\d")
MARKER = "[cifra pendiente de cotejo]"
COTEJO_CIERRE = Path("docs/datos/cotejo-cierre-adjuntos-sin.json")
NORMATIVE_HEADING_REFERENCE = re.compile(
    r"\b(?:planilla\s+anexa|anexo)\s+(?:n[°º.]\s*)?\d+[º°ª]?(?:\s+[a-z]\b)?"
    r"|\bart[ií]culo\s+\d+[º°ª]?", re.I,
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--incluir-sin-cotejo", action="store_true")
    include_unchecked = parser.parse_args().incluir_sin_cotejo
    source = OUTPUT / "celdas-cotejadas.json" if include_unchecked else COTEJO_CIERRE
    findings = read_json(source) if source.is_file() or not include_unchecked else []
    keys = ("documento", "pagina", "tabla", "fila", "columna")
    review = {tuple(row[key] for key in keys): row for row in findings}
    if len(review) != len(findings):
        raise ValueError("Hay posiciones de planilla duplicadas en el cotejo")
    used = set()
    reports = []
    for doc in manifest(MANIFEST, None):
        if sha256(Path(doc.local_pdf).read_bytes()).hexdigest() != doc.sha256:
            raise ValueError(f"El PDF original no coincide con el manifiesto: {doc.id}")
        for page in doc.wanted_pages(None):
            original = cached_deepseek_page(CACHE, doc, page)
            if original is None:
                raise ValueError(f"Falta la extracción de {doc.id}, página {page}")
            reserved = []
            confirmed = []
            parsed = []
            unchecked_tables = set()
            for table_index, html in enumerate(original["tables_html"], 1):
                rows = load_table(html)
                parsed.append(rows)
                for row_index, row in enumerate(rows, 1):
                    column_index = 1
                    for cell in row:
                        key = (doc.id, page, table_index, row_index, column_index)
                        if NUMBER.search(cell.text):
                            if key in review:
                                finding = review[key]
                                if (finding["pdf_sha256"] != doc.sha256 or finding["deepseek"] != cell.text.strip()
                                        or not finding["fila_pdf"] or not finding["columna_pdf"]):
                                    raise ValueError(f"El cotejo difiere de su fuente: {key}")
                                cell.text = finding["valor_pdf"]
                                used.add(key)
                                confirmed.append(finding)
                            else:
                                reserved.append(dict(tabla=table_index, fila=row_index, columna=column_index,
                                                     extraido=cell.text))
                                if include_unchecked:
                                    unchecked_tables.add(table_index)
                                else:
                                    cell.text = NUMBER.sub(MARKER, cell.text)
                        column_index += cell.columns

            # Covers financial schedules even if the extractor supplied only a transcription.
            schedule = doc.id == "14385" and page >= 41
            continuation = doc.id == "12396" and page == 10
            revised = bool(reserved or schedule or continuation or confirmed)
            target = cache_path(CACHE, doc, 200, 7000, page)
            if revised:
                text = original["transcription"]
                if reserved or schedule or continuation:
                    text = NUMBER.sub(MARKER, text)
                tables = []
                for table_index, rows in enumerate(parsed, 1):
                    rendered = render_table(rows)
                    if table_index in unchecked_tables:
                        rendered = rendered.replace(
                            "<table>", "<table><caption>Contiene cifras de DeepSeek sin cotejo.</caption>\n", 1,
                        )
                    tables.append(rendered)
                corrected_cells = [
                    finding for finding in confirmed
                    if finding["valor_pdf"] and finding["valor_pdf"] != finding["deepseek"]
                    and (include_unchecked or NUMBER.fullmatch(finding["valor_pdf"]))
                ]
                if corrected_cells:
                    cells = (
                        "<tr>" + "".join(f"<td>{escape(finding[field])}</td>"
                                         for field in ("fila_pdf", "columna_pdf", "valor_pdf")) + "</tr>"
                        for finding in corrected_cells
                    )
                    tables.append(
                        "<table><caption>Celdas verificadas contra el PDF original.</caption>\n"
                        "<tr><th>Fila</th><th>Columna</th><th>Importe</th></tr>"
                        + "".join(cells) + "</table>"
                    )
                heading = table_heading(original["transcription"])
                if heading and not include_unchecked:
                    annex, title = heading.split("\n", 1)
                    references = NORMATIVE_HEADING_REFERENCE.findall(annex)
                    heading = "\n".join([" ".join(references), NUMBER.sub(MARKER, title)])
                row = original | {"transcription": text, "tables_html": tables,
                                  "table_heading": heading}
                cache = UNCHECKED_CACHE if include_unchecked else REVIEWED_CACHE
                target = cache_path(cache, doc, 200, 7000, page)
                write_atomic(target, json.dumps(row, ensure_ascii=False).encode())
            reports.append(dict(documento=doc.id, pagina=page, pdf_sha256=doc.sha256,
                                url=f"{doc.url}#page={page}", copia_revisada=revised,
                                sha256_extraccion_indexable=sha256(target.read_bytes()).hexdigest(),
                                celdas_confirmadas=confirmed, celdas_reservadas=reserved,
                                reserva_transcripcion=bool(reserved or schedule or continuation)))
    if used != set(review):
        raise ValueError("Hay verificaciones que no encuentran su celda en DeepSeek")
    summary = Counter(paginas=len(reports), paginas_revisadas=sum(row["copia_revisada"] for row in reports),
                      celdas_confirmadas=sum(len(row["celdas_confirmadas"]) for row in reports),
                      celdas_reservadas=sum(len(row["celdas_reservadas"]) for row in reports),
                      paginas_con_reserva=sum(row["reserva_transcripcion"] for row in reports))
    output = OUTPUT / "cotejo-tablas.json"
    if include_unchecked:
        summary["celdas_indexables_sin_cotejo"] = summary["celdas_reservadas"]
        summary["celdas_reservadas"] = 0
        for report in reports:
            report["celdas_sin_cotejo"] = report.pop("celdas_reservadas")
        output = OUTPUT / "tablas-sin-cotejo.json"
    write_atomic(output, json.dumps(
        dict(resumen=dict(summary), paginas=reports), ensure_ascii=False, indent=2,
    ).encode())
    print(json.dumps(dict(summary), ensure_ascii=False))


if __name__ == "__main__":
    main()
