"""Build an auditable inventory of the public Santa Fe SIN search counts."""

import argparse
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urljoin, urlsplit
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from bs4 import BeautifulSoup


ROOT = "https://www.santafe.gov.ar/normativa/"
TYPES = {"1": "Leyes", "2": "Decretos", "4": "Disposiciones", "5": "Resoluciones", "6": "Dictámenes"}
COUNT = re.compile(r"La consulta ha arrojado\s+([\d.]+)\s+resultados?\b", re.IGNORECASE)
YEAR = re.compile(r"\d{2}-\d{2}-(\d{4})")
HEADERS = {"User-Agent": "SIN-Census/1.0", "X-Requested-With": "XMLHttpRequest", "Referer": ROOT}


def fetch(path, fields=None, sniff=False):
    url = urljoin(ROOT, path)
    if urlsplit(url).netloc != urlsplit(ROOT).netloc:
        raise ValueError(f"Unexpected source URL: {url}")
    headers = HEADERS | ({"Range": "bytes=0-1023"} if sniff else {})
    data = urlencode(fields).encode() if fields is not None else None
    request = Request(url, data=data, headers=headers)
    for attempt in range(3):
        time.sleep(0.35)
        try:
            with urlopen(request, timeout=20) as response:
                if sniff:
                    return response.read(1024)
                return response.read().decode(response.headers.get_content_charset() or "utf-8")
        except (TimeoutError, URLError) as error:
            if isinstance(error, HTTPError) and error.code not in {429, 500, 502, 503, 504}:
                raise
            if attempt == 2:
                raise
            retry_after = error.headers.get("Retry-After", "") if isinstance(error, HTTPError) else ""
            if retry_after.isdigit() and int(retry_after) > 20:
                raise
            time.sleep(int(retry_after) if retry_after.isdigit() else 2 ** (attempt + 1))
    raise AssertionError("Unreachable")


def search(kind, *, year="", organization="", order="ASC"):
    fields = {
        "tipoNorma": kind,
        "organismoSelect": organization,
        "anio": year,
        "action": "buscar",
        "pagina": "1",
        "ordenarPor": "2",
        "ordenBusqueda": order,
    }
    html = fetch("src/busqueda.php?organismo=&tbusqueda=", fields)
    soup = BeautifulSoup(html, "html.parser")
    match = COUNT.search(soup.get_text(" ", strip=True))
    if match is None:
        raise ValueError(f"No count in SIN response for {fields}")
    records = []
    for row in soup.select("table tr"):
        cells = row.find_all("td", recursive=False)
        if len(cells) != 5:
            continue
        link = cells[-1].select_one("a[href]")
        if link:
            records.append({"url": urljoin(ROOT, link["href"]), "fecha_mostrada": cells[3].get_text(strip=True)})
    return {"resultados": int(match[1].replace(".", "")), "fichas": records}


def organizations(kind):
    html = fetch("src/ajaxServices.php?" + urlencode({"tipoNorma": kind, "accion": "treeOrg"}))
    soup = BeautifulSoup(html, "html.parser")
    options = {option["value"]: option.get_text(" ", strip=True)
               for option in soup.select("option[value]") if option["value"].isdigit()}
    if not options and soup.get_text(strip=True) != "0":
        raise ValueError(f"Unrecognized organization response for type {kind}")
    return options


def inspect_record(record):
    result = dict(record)
    try:
        soup = BeautifulSoup(fetch(record["url"]), "html.parser")
        labels = {element.get_text(" ", strip=True) for element in soup.select("label")}
        if not {"Número:", "Descripción:"} <= labels:
            raise ValueError("Unrecognized record page")
        text_table = next((heading.find_parent("table") for heading in soup.select("th")
                           if heading.get_text(" ", strip=True) == "Texto completo:"), None)
        links = text_table.select('a[href*="getFile.php"]') if text_table else []
        attachments = list(dict.fromkeys(urljoin(record["url"], link["href"]) for link in links))
        result["ficha"] = "accesible"
        result["adjuntos_de_texto_completo"] = len(attachments)
        result["adjuntos_probados"] = []
        for url in attachments[:2]:
            try:
                sample = fetch(url, sniff=True)
                status = "firma PDF" if sample.startswith(b"%PDF-") else "sin firma PDF"
            except (OSError, ValueError) as error:
                status = type(error).__name__
            result["adjuntos_probados"].append({"url": url, "estado": status})
    except (OSError, ValueError) as error:
        result["ficha"] = type(error).__name__
    return result


def collect_date_years(*pages):
    return [int(match[1]) for page in pages for row in page["fichas"]
            if (match := YEAR.fullmatch(row["fecha_mostrada"]))]


def attempt(function, *args, **kwargs):
    try:
        return function(*args, **kwargs), None
    except (OSError, ValueError) as error:
        return None, f"{type(error).__name__}: {error}"


def census(pool, year, on_progress):
    report = {}
    for kind, label in TYPES.items():
        ascending = pool.submit(attempt, search, kind)
        descending = pool.submit(attempt, search, kind, order="DESC")
        org_future = pool.submit(attempt, organizations, kind)
        oldest, oldest_error = ascending.result()
        newest, newest_error = descending.result()
        options, org_error = org_future.result()
        pages = [page for page in (oldest, newest) if page is not None]
        dates = collect_date_years(*pages)
        result = {
            "tipo": label,
            "total_sin_filtros": oldest["resultados"] if oldest is not None else None,
            "total_orden_inverso": newest["resultados"] if newest is not None else None,
            "primer_anio_visible": min(dates) if dates else None,
            "ultimo_anio_visible": max(dates) if dates else None,
            "por_anio": {},
            "por_organismo": {},
            "errores": [{"consulta": scope, "error": error} for scope, error in
                        (("orden_ascendente", oldest_error), ("orden_descendente", newest_error),
                         ("organismos", org_error)) if error],
        }
        if oldest is not None and dates:
            years = range(min(dates), max(year, max(dates)) + 1)
        else:
            years = ()
            result["errores"].append({"consulta": "limites_anuales", "error": "No hay fechas de inicio verificables"})
        by_year = {y: pool.submit(attempt, search, kind, year=y) for y in years}
        by_org = {key: pool.submit(attempt, search, kind, organization=key) for key in (options or {})}
        records = {r["url"]: r for page in pages for r in page["fichas"][:3]}
        samples = [pool.submit(inspect_record, r) for r in records.values()]
        for y, future in by_year.items():
            page, error = future.result()
            result["por_anio"][y] = page["resultados"] if page is not None else None
            if error:
                result["errores"].append({"anio": y, "error": error})
        for key, future in by_org.items():
            page, error = future.result()
            result["por_organismo"][key] = {"nombre": options[key], "resultados": page["resultados"] if page is not None else None}
            if error:
                result["errores"].append({"organismo": key, "error": error})
        result["muestra_de_fichas"] = [future.result() for future in samples]
        report[kind] = result
        on_progress(report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Path to the JSON census")
    args = parser.parse_args()
    try:
        tz = ZoneInfo("America/Argentina/Buenos_Aires")
    except ZoneInfoNotFoundError:
        from datetime import timedelta, timezone
        tz = timezone(timedelta(hours=-3))
    start = datetime.now(tz)

    def save(report):
        payload = {"fuente": ROOT, "inicio": start.isoformat(), "actualizado": datetime.now(tz).isoformat(), "tipos": report}
        temporary = args.output.with_suffix(".tmp")
        temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temporary.replace(args.output)
        last = list(report.values())[-1]
        print(f"{last['tipo']}: {last['total_sin_filtros']} fichas reportadas", flush=True)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=2) as pool:
        report = census(pool, start.year, save)
    if any(entry["errores"] for entry in report.values()):
        raise SystemExit("Census completed with unresolved query errors. See the JSON.")


if __name__ == "__main__":
    main()
