"""Reúne fichas y adjuntos públicos del SIN con checkpoints por página y ficha."""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from math import ceil
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlsplit

from bs4 import BeautifulSoup

from censo_sin import COUNT, ROOT, TYPES, fetch


OUTPUT = Path(".data/reconciliacion-sin")
CENSUS = Path("docs/datos/censo-sin-2026-12-09.json")
INDEX = Path(".data/sin-tanda-05/revision.json")
LINKED_FICHAS = {
    "108865": urljoin(ROOT, "item.php?id=108865&cod=a13144ead28f54612e14ad6d28981bcf"),
    "273110": urljoin(ROOT, "item.php?id=273110&cod=f0d2eeea809de23e77058b863a7bae67"),
}


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def query(url, parameter):
    return parse_qs(urlsplit(url).query).get(parameter, [None])[0]


def listing(kind, page, year="", organization=""):
    path = OUTPUT / "listados" / f"{kind}-{year or 'todo'}-{organization or 'general'}-{page:05}.json"
    if path.exists():
        return load(path)
    fields = dict(tipoNorma=kind, organismoSelect=organization, anio=year, action="buscar",
                  pagina=str(page), ordenarPor="2", ordenBusqueda="ASC")
    soup = BeautifulSoup(fetch("src/busqueda.php?organismo=&tbusqueda=", fields), "html.parser")
    count = COUNT.search(soup.get_text(" ", strip=True))
    if count is None:
        raise ValueError("El portal no devolvió el total del listado")
    expected = int(count[1].replace(".", ""))
    records = []
    for tr in soup.select("table tr"):
        cells = tr.find_all("td", recursive=False)
        link = cells[-1].select_one('a[href*="item.php"]') if len(cells) == 5 else None
        if link:
            url = urljoin(ROOT, link["href"])
            if identity := query(url, "id"):
                number, label, description, date, _ = (cell.get_text(" ", strip=True) for cell in cells)
                records.append(dict(id=identity, url=url, numero=number, tipo_mostrado=label,
                                    descripcion=description, fecha_mostrada=date))
    if len(records) != max(0, min(10, expected - 10 * (page - 1))):
        raise ValueError(f"Listado incompleto en tipo {kind}, página {page}")
    result = dict(tipo=kind, pagina=page, anio=year, organismo=organization, resultados=expected, fichas=records)
    save(path, result)
    return result


def fiche(record):
    path = OUTPUT / "fichas" / f"{record['id']}.json"
    if path.exists():
        return load(path)
    soup = BeautifulSoup(fetch(record["url"]), "html.parser")
    if not {"Número:", "Descripción:"} <= {label.get_text(strip=True) for label in soup.select("label")}:
        raise ValueError("El contenido recibido no es una ficha del SIN")
    attachments = {}
    for table in soup.select("table"):
        section = table.find("th")
        for link in table.select('a[href*="getFile.php"]'):
            url = urljoin(record["url"], link["href"])
            identity = query(url, "id")
            if identity and query(url, "item") == record["id"]:
                attachments[identity] = dict(id=identity, url=url,
                                             seccion=section.get_text(" ", strip=True) if section else None,
                                             detalle=link.find_parent("tr").get_text(" ", strip=True))
    result = dict(id=record["id"], url=record["url"], estado="accesible", adjuntos=list(attachments.values()))
    save(path, result)
    return result


def run_many(pool, function, args, failures):
    jobs = {pool.submit(function, *values): values for values in args}
    for job in as_completed(jobs):
        try:
            yield job.result()
        except (OSError, ValueError) as error:
            failures.append(dict(operacion=function.__name__, argumentos=jobs[job], error=str(error)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paginas-por-tipo", type=int, default=20,
                        help="Páginas del listado general por tipo, separadas regularmente")
    parser.add_argument("--todo", action="store_true", help="Recorre también todos los filtros conocidos")
    args = parser.parse_args()
    if args.paginas_por_tipo < 1:
        parser.error("--paginas-por-tipo debe ser al menos 1")

    known = load(CENSUS)["tipos"]
    inventory = load(INDEX)["inventario"]
    failures = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        general = list(run_many(pool, listing, [(kind, 1) for kind in TYPES], failures))
        routes = []
        for row in general:
            kind = row["tipo"]
            pages = ceil(row["resultados"] / 10)
            sample = min(pages, args.paginas_por_tipo)
            if args.todo or sample == pages:
                selected = range(2, pages + 1)
            else:
                selected = sorted({1 + round(i * (pages - 1) / (sample - 1)) for i in range(1, sample)})
            routes.extend((kind, page) for page in selected)
        routes.append(("5", 1, "1997"))
        routes.extend(("5", 1, "1997", org) for org, row in known["5"]["por_organismo"].items()
                      if "ADMINISTRAC" in row["nombre"].upper() and "IMPUEST" in row["nombre"].upper())
        if args.todo:
            for kind, details in known.items():
                for org, value in details["por_organismo"].items():
                    routes.extend((kind, page, "", org) for page in range(1, ceil((value["resultados"] or 0) / 10) + 1))
                for year, count in details["por_anio"].items():
                    routes.extend((kind, page, year) for page in range(1, ceil((count or 0) / 10) + 1))
        pages = general + list(run_many(pool, listing, dict.fromkeys(routes), failures))
        snapshot = {(r["tipo"], r["anio"], r["organismo"], r["pagina"]): r for r in pages}
        # Reuse other successful listing pages from the same snapshot directory.
        for file in sorted((OUTPUT / "listados").glob("*.json")):
            recorded = load(file)
            key = tuple(recorded[k] for k in ("tipo", "anio", "organismo", "pagina"))
            snapshot.setdefault(key, recorded)
        pages = list(snapshot.values())

        registry = {}
        by_type = defaultdict(set)
        for page in sorted(pages, key=lambda r: (r["tipo"], r["organismo"], r["anio"], r["pagina"])):
            route = {k: page[k] for k in ("tipo", "pagina", "anio", "organismo")}
            for row in page["fichas"]:
                rec = registry.setdefault(row["id"], row | {"rutas": []})
                rec["rutas"].append(route)
                by_type[page["tipo"]].add(row["id"])
        # An indexed attachment without a current listing match still has a traceable ficha URL.
        indexed = defaultdict(list)
        external = []
        known_fiches = dict(LINKED_FICHAS)
        for path in [*Path("docs/datos").glob("lote-*.json"),
                     *Path(".data/sin-tanda-04/deepseek").glob("lote-*.json")]:
            for row in load(path).get("documents", []):
                if url := row.get("ficha"):
                    if identity := query(url, "id"):
                        known_fiches.setdefault(identity, url)
        for row in inventory:
            url = row["url"]
            owner, attachment = query(url, "item"), query(url, "id")
            if urlsplit(url).netloc != urlsplit(ROOT).netloc or not owner or not attachment:
                external.append(row)
                continue
            indexed[owner].append((attachment, row))
            if owner not in registry:
                registry[owner] = dict(id=owner, url=known_fiches.get(owner), rutas=[])
        targets = set(registry) if args.todo else set(indexed) | by_type["6"]
        for ident in sorted(targets):
            if not registry[ident]["url"]:
                failures.append(dict(operacion="fiche", id=ident, error="Falta la URL oficial completa"))
        details = {row["id"]: row for row in run_many(pool, fiche,
                   [(registry[ident],) for ident in sorted(targets) if registry[ident]["url"]], failures)}

    matched = []
    for owner, attachments in indexed.items():
        declared = {row["id"] for row in details.get(owner, {}).get("adjuntos", [])}
        for attachment, row in attachments:
            status = ("declarado" if attachment in declared else
                      "sin_coincidencia" if owner in details else "ficha_pendiente")
            matched.append(dict(ficha=owner, adjunto=attachment, documento=row["documento"], estado=status,
                                total_paginas=row["paginas_pdf_total"], indexadas=row["paginas_procesadas"]))

    summary = dict(totales_listados={TYPES[r["tipo"]]: r["resultados"] for r in general},
                   paginas_por_tipo=dict(Counter(TYPES[r["tipo"]] for r in pages if not r["organismo"] and not r["anio"])),
                   fichas_por_tipo={TYPES[key]: len(value) for key, value in by_type.items()},
                   filas_listadas=sum(len(row["fichas"]) for row in pages),
                   ids_listados=len(set().union(*by_type.values())), fichas_con_adjuntos_leidos=len(details),
                   adjuntos_declarados=sum(len(row["adjuntos"]) for row in details.values()),
                   fichas_sin_adjuntos=sum(not row["adjuntos"] for row in details.values()),
                   fichas_indexadas=len(indexed), coincidencias_indexadas=dict(Counter(row["estado"] for row in matched)))
    report = dict(fuente=ROOT, resumen=summary, registros=list(registry.values()),
                  fichas=list(details.values()), cruce_indice=matched, externos_al_sin=external, fallos=failures)
    save(OUTPUT / "reconciliacion.json", report)
    print(json.dumps(summary | {"fallos": len(failures)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
