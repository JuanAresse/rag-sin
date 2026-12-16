"""Compara ambos modos de DeepSeek con importes ya cotejados visualmente."""

import base64
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import sys
from time import perf_counter

import httpx
from PIL import Image

sys.path.insert(0, str(Path.cwd()))
from rag_sin.corpus import manifest, read_json, render_page, write_atomic
from rag_sin.providers import FLASH, ProviderError, Providers
from scripts.cotejo_local_cierre_sin import number
from scripts.publicar_cierre_adjuntos_sin import MANIFEST, OUTPUT


PROMPT = (
    "En la imagen de una página de un PDF oficial, leé las celdas que se piden por su fila y columna. "
    "Si la etiqueta del encabezado viene de la página anterior, conservá el orden de columnas de la tabla. "
    "Copiá el número visible con su signo y decimales. Si no podés localizar o leer una celda con certeza, "
    "devolvé null. No reconstruyas por aritmética ni por conocimiento previo. "
    'Devolvé un objeto JSON con los identificadores solicitados como claves y los números como cadenas. '
    'Ejemplo: {"c01":"1.234,50","c02":null}. Celdas solicitadas: '
)
LITERAL = re.compile(r"[-−+]?\s*\d+(?:[. ]\d{3})*(?:,\d+)?\s*%?")


def select_controls():
    by_page = defaultdict(list)
    controls = read_json(OUTPUT / "celdas-cotejadas.json")
    for cell in controls:
        if number(cell["valor_pdf"]) is not None and cell["fila_pdf"] != cell["columna_pdf"]:
            by_page[cell["documento"], cell["pagina"]].append(cell)
    for key, cells in sorted(by_page.items()):
        labels = defaultdict(list)
        for cell in cells:
            labels[cell["fila_pdf"], cell["columna_pdf"]].append(cell)
        unique = [group[0] for group in labels.values() if len(group) == 1]
        count = min(len(unique), 8)
        if count:
            sample = [unique[(i * len(unique)) // count] for i in range(count)]
            yield key, {f"c{i:02}": cell for i, cell in enumerate(sample, 1)}


def disclosed_values(cells):
    return {number(match) for cell in cells for text in (cell["fila"], cell["columna"])
            for match in LITERAL.findall(text)} - {None}


def measure(provider, image, cells, mode):
    questions = {key: {"fila": cell["fila_pdf"], "columna": cell["columna_pdf"]} for key, cell in cells.items()}
    payload = {
        "model": FLASH, "thinking": {"type": mode}, "max_tokens": 4096,
        "response_format": {"type": "json_object"},
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": PROMPT + json.dumps(questions, ensure_ascii=False)},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{image}"}},
        ]}],
    }
    if mode == "enabled":
        payload["reasoning_effort"] = "high"
    start = perf_counter()
    try:
        response = provider._post(payload)
        choice = response["choices"][0]
        finish = choice["finish_reason"]
        message = choice["message"]
        values = json.loads(message["content"]) if finish == "stop" and message.get("content") else {}
        if not isinstance(values, dict):
            raise ValueError("La respuesta no es un objeto JSON")
        error = None if finish == "stop" else finish
    except (ProviderError, ValueError, KeyError, TypeError, IndexError) as exc:
        return dict(error=str(exc) if isinstance(exc, ProviderError) else type(exc).__name__, duracion_s=round(perf_counter() - start, 2))
    results = []
    for key, cell in cells.items():
        value = values.get(key)
        expected = number(cell["valor_pdf"])
        normalized = number(value) if isinstance(value, str) else None
        status = "sin_lectura" if value is None else "correcta" if normalized == expected else "incorrecta"
        results.append(dict(id=key, fila=cell["fila_pdf"], columna=cell["columna_pdf"],
                            esperado=cell["valor_pdf"], leido=value, estado=status))
    return dict(error=error, modelo=response.get("model"), razonamiento_recibido=bool(message.get("reasoning_content")),
                duracion_s=round(perf_counter() - start, 2), tokens=response.get("usage", {}), celdas=results)


def main():
    docs = {doc.id: doc for doc in manifest(MANIFEST, None)}
    pairs = list(select_controls())
    for identity in {key[0] for key, _ in pairs}:
        doc = docs[identity]
        if sha256(Path(doc.local_pdf).read_bytes()).hexdigest() != doc.sha256:
            raise ValueError(f"El PDF original no corresponde a {identity}")
    root = OUTPUT / "prueba-razonamiento"
    with httpx.Client(timeout=100) as client:
        provider = Providers(client)

        def compare(item):
            (identity, page), cells = item
            doc = docs[identity]
            original = render_page(Path(doc.local_pdf), page, 200)
            with Image.open(BytesIO(original)) as raster:
                left, top = raster.width // 50, raster.height // 50
                buffer = BytesIO()
                raster.crop((left, top, raster.width - left, raster.height - top)).save(buffer, format="PNG")
            image = base64.b64encode(buffer.getvalue()).decode("ascii")
            modes = {mode: measure(provider, image, cells, mode) for mode in ("disabled", "enabled")}
            return dict(documento=identity, pagina=page, pdf_sha256=doc.sha256, imagen_sha256=sha256(buffer.getvalue()).hexdigest(),
                        url=f"{doc.url}#page={page}", modos=modes)

        with ThreadPoolExecutor(max_workers=4) as pool:
            report = list(pool.map(compare, pairs))
    destination = root / "resultado.json"
    summary = {}
    excluded = set()
    print(f"Páginas: {len(pairs)}. Celdas por modo: {sum(len(cells) for _, cells in pairs)}")
    for mode in ("disabled", "enabled"):
        pages = [row["modos"][mode] for row in report]
        cells = []
        for page in report:
            items = page["modos"][mode].get("celdas", [])
            disclosed = disclosed_values(items)
            for cell in items:
                if number(cell["esperado"]) in disclosed:
                    excluded.add((page["documento"], page["pagina"], cell["id"]))
                else:
                    cells.append(cell)
        result = {state: sum(cell["estado"] == state for cell in cells)
                  for state in ("correcta", "incorrecta", "sin_lectura")}
        result.update(errores=[row["error"] for row in pages if row["error"]],
                      tokens=sum(row.get("tokens", {}).get("total_tokens", 0) for row in pages),
                      razonamiento=sum(row.get("razonamiento_recibido", False) for row in pages))
        summary[mode] = result
        print(mode, json.dumps(result, ensure_ascii=False))
    write_atomic(destination, json.dumps(dict(paginas=report, resumen=summary,
                                              excluidas_por_valor_visible_en_pregunta=sorted(excluded)),
                                         ensure_ascii=False, indent=2).encode())
    return int(any(row["error"] for page in report for row in page["modos"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
