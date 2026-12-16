"""Compara celdas de DeepSeek con Tesseract y prepara una revisión por excepción."""

import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys

from PIL import Image

sys.path.insert(0, str(Path.cwd()))
from rag_sin.corpus import cached_deepseek_page, manifest, read_json, write_atomic
from scripts.corregir_planillas_ley_12705 import load_table
from scripts.cotejar_planillas_sin import amount, check_table, grid, ocr_lines
from scripts.publicar_cierre_adjuntos_sin import CACHE, MANIFEST, OUTPUT


def number(text):
    return amount(re.sub(r"^\s*\$\s*", "", text).replace("\u00a0", " "))


def run_ocr(root, filename, tasks, workers):
    if not tasks:
        return
    path = root / filename
    write_atomic(path, json.dumps(tasks, ensure_ascii=False).encode())
    run = subprocess.run(["node", "scripts/ocr_cotejo_sin.cjs", str(path), str(workers)],
                         stderr=subprocess.PIPE, encoding="utf-8", errors="replace")
    if run.returncode:
        write_atomic(root / f"{path.stem}-errores.txt", run.stderr.encode())


def page_matches(tables, lines):
    matches = {}
    for table_index, html in enumerate(tables, 1):
        table = load_table(html)
        identities = {}
        for row_index, row in enumerate(table, 1):
            column = 1
            for cell in row:
                identities[id(cell)] = (table_index, row_index, column)
                column += cell.columns
                if number(cell.text) is not None:
                    cell.text = re.sub(r"^\s*\$\s*", "", cell.text).replace("\u00a0", " ")
        cells = grid(table)
        for row in check_table(table, lines, include_region=True):
            cell = cells[row["fila_html"] - 1][row["columna_html"] - 1]
            matches[identities[id(cell)]] = row
    return matches


def write_review(path, rows):
    def safe(value):
        return "'" + value if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")) else value

    columns = ("documento", "pagina", "tabla", "fila", "columna", "extraido", "rotulo_fila",
               "rotulo_columna", "ocr_pagina", "ocr_recorte", "estado", "pdf", "imagen", "recorte",
               "valor_verificado", "observaciones")
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, columns, delimiter=";", extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: safe(value) for key, value in row.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--muestra", type=int, default=0, help="Páginas pendientes espaciadas en el lote. 0 abarca todas")
    parser.add_argument("--trabajadores", type=int, default=4)
    args = parser.parse_args()
    if args.muestra < 0 or args.trabajadores < 1:
        parser.error("Usá una muestra mayor o igual a cero y al menos un trabajador")

    root = OUTPUT / "cotejo-local"
    images = root / "imagenes"
    crops = root / "recortes"
    images.mkdir(parents=True, exist_ok=True)
    crops.mkdir(parents=True, exist_ok=True)
    docs = {doc.id: doc for doc in manifest(MANIFEST, None)}
    entries = read_json(OUTPUT / "cotejo-tablas.json")["paginas"]
    targets = [row for row in entries if row["celdas_reservadas"]]
    if 0 < args.muestra < len(targets):
        targets = [targets[(i * len(targets)) // args.muestra] for i in range(args.muestra)]
    selection = targets + [row for row in entries if row["celdas_confirmadas"] and not row["celdas_reservadas"]]
    for identity in {row["documento"] for row in selection}:
        doc = docs[identity]
        if sha256(Path(doc.local_pdf).read_bytes()).hexdigest() != doc.sha256:
            raise ValueError(f"La huella del PDF original no coincide: {identity}")

    page_jobs = []
    for page in selection:
        doc = docs[page["documento"]]
        if page["pdf_sha256"] != doc.sha256:
            raise ValueError(f"El cotejo no corresponde al original de {doc.id}")
        stem = f"{doc.id}-{doc.sha256[:12]}-{page['pagina']:03}"
        page_jobs.append(dict(pdf=doc.local_pdf, page=page["pagina"], image=str(images / f"{stem}.png"),
                              output=str(images / f"{stem}.tsv")))
    run_ocr(root, "trabajos-pagina.json", page_jobs, args.trabajadores)

    rows = []
    crop_jobs = []
    for page, job in zip(selection, page_jobs, strict=True):
        doc = docs[page["documento"]]
        cached = cached_deepseek_page(CACHE, doc, page["pagina"])
        tsv = Path(job["output"])
        matches = page_matches(cached["tables_html"], ocr_lines(tsv.read_text(encoding="utf-8"))) if tsv.is_file() else {}
        image_path = Path(job["image"])
        checks = [(cell, False) for cell in page["celdas_reservadas"]]
        checks.extend((cell | {"extraido": cell["deepseek"]}, True) for cell in page["celdas_confirmadas"])
        raster = None
        for cell, control in checks:
            position = (cell["tabla"], cell["fila"], cell["columna"])
            match = matches.get(position, {})
            row = dict(cell, documento=doc.id, pagina=page["pagina"], pdf=page["url"], imagen=job["image"],
                       es_control=control, rotulo_fila=match.get("fila"), rotulo_columna=match.get("columna"),
                       ocr_pagina=match.get("ocr"), estado=match.get("estado", "sin_posicion" if tsv.is_file() else "ocr_no_disponible"))
            if match.get("region") and image_path.is_file():
                suffix = "-".join(map(str, position))
                crop = crops / f"{image_path.stem}-{suffix}.png"
                if not crop.is_file():
                    if raster is None:
                        with Image.open(image_path) as image:
                            raster = image.copy()
                    x0, y0, x1, y1 = map(round, match["region"])
                    raster.crop((max(0, x0), max(0, y0), min(raster.width, x1), min(raster.height, y1))).save(crop)
                output = crop.with_suffix(".txt")
                crop_jobs.append(dict(image=str(crop), output=str(output)))
                row.update(recorte=str(crop), salida_recorte=str(output))
            rows.append(row)
    run_ocr(root, "trabajos-recorte.json", crop_jobs, args.trabajadores)

    for row in rows:
        path = row.pop("salida_recorte", None)
        if not path or not Path(path).is_file():
            continue
        row["ocr_recorte"] = Path(path).read_text(encoding="utf-8").strip()
        expected = number(row["extraido"])
        observed = number(row["ocr_recorte"])
        if observed is not None and expected is not None:
            row["estado"] = ("coincide_recorte_y_pagina" if observed == expected == number(row["ocr_pagina"] or "")
                             else "lecturas_divergentes")
        else:
            row["estado"] = "recorte_no_concluyente"
    pending = [row for row in rows if not row["es_control"]]
    controls = [row for row in rows if row["es_control"]]
    corroborated = [row for row in controls if row["estado"] == "coincide_recorte_y_pagina"]
    summary = dict(paginas_pendientes_procesadas=len(targets), celdas_pendientes=len(pending),
                   estados=dict(Counter(row["estado"] for row in pending)),
                   controles=dict(Counter(row["estado"] for row in controls)),
                   controles_coincidentes_con_original=sum(number(row["ocr_recorte"]) == number(row["valor_pdf"])
                                                           for row in corroborated),
                   controles_coincidentes_incorrectos=sum(number(row["ocr_recorte"]) != number(row["valor_pdf"])
                                                         for row in corroborated))
    suffix = "-muestra" if args.muestra else ""
    write_atomic(root / f"resultado{suffix}.json", json.dumps(
        dict(resumen=summary, celdas=rows), ensure_ascii=False, indent=2,
    ).encode())
    write_review(root / f"revision{suffix}.csv", pending)
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
