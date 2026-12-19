from __future__ import annotations

import json
import re
import subprocess
from collections import Counter
from dataclasses import asdict, dataclass
from hashlib import sha256
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from urllib.parse import urldefrag
from uuid import uuid4

import httpx
import pdfplumber
from pdfminer.pdfexceptions import PDFException
from PIL import Image, ImageDraw
from pypdf import PdfReader

from .providers import EXTRACT_PROMPT, FLASH, ProviderError

ARTICLE = re.compile(r"(?im)^[ \t]*art[ií]culo[ \t]+(\d+)(?:[º°ª])?(?:[ \t]+(bis|ter|qu[aá]ter))?(?!\w)")


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.{uuid4().hex}.tmp")
    try:
        temporary.write_bytes(data)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


@dataclass(frozen=True)
class Document:
    id: str
    title: str
    url: str
    sha256: str
    pdf_pages: int
    local_pdf: str
    role: str
    first_page: int
    last_page: int
    ocr_profile: str | None = None

    @classmethod
    def from_record(cls, record: dict) -> Document:
        first, last = record["pdf_page_range"]
        document = cls(
            record["id"], record["title"], record["url"], record["sha256"], record["pdf_pages"],
            record["local_pdf"], record["role"], first, last, record.get("ocr_profile"),
        )
        if not re.fullmatch(r"[0-9a-f]{64}", document.sha256) or not (
            1 <= first <= last <= document.pdf_pages
        ) or document.ocr_profile not in (None, "tesseract-spa-220"):
            raise ValueError(f"Manifiesto inválido para {document.id}")
        return document

    def wanted_pages(self, only: set[int] | None) -> list[int]:
        offered = set(range(self.first_page, self.last_page + 1))
        if only is not None and not only <= offered:
            raise ValueError(f"Hay páginas fuera del rango de {self.id}")
        return sorted(offered if only is None else only)

    def source(self, workspace: Path, client: httpx.Client) -> Path:
        path = (workspace / self.local_pdf).resolve()
        if not path.is_relative_to(workspace.resolve()):
            raise ValueError("La ruta del PDF debe estar dentro del repositorio")
        if path.exists():
            data = path.read_bytes()
        else:
            response = client.get(self.url, follow_redirects=True)
            response.raise_for_status()
            data = response.content
        if sha256(data).hexdigest() != self.sha256 or not data.startswith(b"%PDF-"):
            raise ValueError(f"El PDF de {self.id} no coincide con la huella del manifiesto")
        if not path.exists():
            write_atomic(path, data)
        if len(PdfReader(path).pages) != self.pdf_pages:
            raise ValueError(f"El PDF de {self.id} no coincide con el conteo del manifiesto")
        return path


@dataclass(frozen=True)
class IndexedDocument:
    documento: str
    titulo: str
    revision: str
    url: str
    paginas_pdf_total: int | None
    paginas_procesadas: list[int]
    paginas_escaneadas: list[int]
    paginas_sin_clasificar: list[int]

    def payload(self) -> dict:
        return asdict(self)


def _page_kind(page, *, uses_ocr: bool = False) -> str:
    has_text = any(char["text"].strip() for char in page.chars)
    if not page.images or page.width <= 0 or page.height <= 0:
        return "digital" if has_text else "sin_clasificar"
    if uses_ocr and not has_text:
        return "escaneada"

    # A small mask measures the union of image regions, including tiled scans.
    size = 256
    mask = Image.new("L", (size, size))
    draw = ImageDraw.Draw(mask)
    x_origin, y_origin, _, _ = page.bbox
    for image in page.images:
        left, right = [round((image[key] - x_origin) * size / page.width) for key in ("x0", "x1")]
        top, bottom = [round((image[key] - y_origin) * size / page.height) for key in ("top", "bottom")]
        if right > left and bottom > top:
            draw.rectangle((left, top, right - 1, bottom - 1), fill=255)
    if mask.histogram()[255] >= 0.8 * size**2:
        return "sin_clasificar" if has_text else "escaneada"
    return "digital" if has_text else "sin_clasificar"


def document_catalog(
    documents: list[Document], workspace: Path, *, pages: set[int] | None = None,
) -> list[IndexedDocument]:
    catalog = []
    for doc in documents:
        selected = doc.wanted_pages(pages)
        kinds = {}
        path = (workspace / doc.local_pdf).resolve()
        if not path.is_relative_to(workspace.resolve()):
            raise ValueError("La ruta del PDF debe estar dentro del repositorio")
        try:
            if path.is_file() and sha256(path.read_bytes()).hexdigest() == doc.sha256:
                with pdfplumber.open(path) as pdf:
                    for n in selected:
                        kinds[n] = _page_kind(pdf.pages[n - 1], uses_ocr=bool(doc.ocr_profile))
        except (OSError, IndexError, TypeError, ValueError, PDFException):
            # An unreadable original does not invalidate an already extracted page.
            pass
        catalog.append(IndexedDocument(
            doc.id, doc.title, doc.sha256, urldefrag(doc.url).url, doc.pdf_pages, selected,
            [n for n in selected if kinds.get(n) == "escaneada"],
            [n for n in selected if kinds.get(n, "sin_clasificar") == "sin_clasificar"],
        ))
    return catalog


def manifest(path: Path, document_id: str | None) -> list[Document]:
    items = [Document.from_record(row) for row in read_json(path)["documents"]]
    selected = [doc for doc in items if document_id is None or doc.id == document_id]
    if not selected or len({doc.id for doc in selected}) != len(selected):
        raise ValueError("El manifiesto debe seleccionar documentos con identificadores únicos")
    return selected


def cache_path(cache: Path, doc: Document, dpi: int, limit: int, page: int) -> Path:
    settings = sha256(f"{FLASH}|{dpi}|{limit}|off|{EXTRACT_PROMPT}".encode()).hexdigest()[:20]
    return cache / doc.sha256 / settings / f"{page:04}.json"


def render_page(path: Path, page: int, dpi: int) -> bytes:
    with TemporaryDirectory() as temp:
        out = Path(temp) / "page"
        subprocess.run(
            ["pdftoppm", "-gray", "-r", str(dpi), "-png", "-singlefile",
             "-f", str(page), "-l", str(page), str(path), str(out)],
            check=True, capture_output=True, timeout=90,
        )
        return out.with_suffix(".png").read_bytes()


def valid_extraction(data: dict) -> bool:
    return (
        isinstance(data, dict)
        and isinstance(data.get("transcription"), str)
        and isinstance(data.get("tables_html"), list)
        and all(isinstance(table, str) for table in data["tables_html"])
    )


def _table_text(html: str) -> str:
    parser = TableText()
    parser.feed(html)
    parser.close()
    text = " ".join(parser.parts).strip(" |\t\r\n")
    return text if text.replace("|", "").strip() else ""


def _has_content(data: dict) -> bool:
    return bool(data["transcription"].strip() or any(_table_text(table) for table in data["tables_html"]))

def _verified_blank(image: bytes) -> bool:
    with Image.open(BytesIO(image)) as source:
        extrema = source.convert("L").getextrema()
        return isinstance(extrema[0], (int, float)) and extrema[0] >= 250


def cached_deepseek_page(
    cache: Path, doc: Document, page: int, *, dpi: int = 200, limit: int = 7000,
) -> dict | None:
    try:
        data = read_json(cache_path(cache, doc, dpi, limit, page))
    except (OSError, ValueError):
        return None
    if (
        valid_extraction(data)
        and data.get("model") == FLASH
        and data.get("pdf_sha256") == doc.sha256
        and data.get("page") == page
        and (_has_content(data) or data.get("blank_verified") is True)
    ):
        return data
    return None


def ingest(
    documents: list[Document], workspace: Path, cache: Path, client: httpx.Client,
    extract, *, pages: set[int] | None = None, dpi: int = 200, limit: int = 7000,
    render=render_page,
) -> dict:
    results = []
    for document in documents:
        path = document.source(workspace, client)
        for page in document.wanted_pages(pages):
            target = cache_path(cache, document, dpi, limit, page)
            entry = {"documento": document.id, "pagina": page}
            if cached_deepseek_page(cache, document, page, dpi=dpi, limit=limit) is not None:
                results.append(dict(entry, estado="reutilizada"))
                continue
            start = perf_counter()
            try:
                image = render(path, page, dpi)
                output, usage = extract(image, limit)
                if not valid_extraction(output):
                    raise ProviderError("La extracción no satisface el esquema de página")
                blank = not _has_content(output)
                if blank and not _verified_blank(image):
                    raise ProviderError("Extracción vacía en una página con contenido visible")
                record = dict(
                    output, usage=usage, blank_verified=blank, pdf_sha256=document.sha256, page=page,
                    model=FLASH, dpi=dpi, seconds=round(perf_counter() - start, 3),
                )
                write_atomic(target, json.dumps(record, ensure_ascii=False).encode())
                results.append(dict(entry, estado="extraida", segundos=record["seconds"], tokens=usage))
            except (OSError, subprocess.SubprocessError, ProviderError) as exc:
                reason = str(exc) if isinstance(exc, ProviderError) else type(exc).__name__
                results.append(dict(entry, estado="pendiente", motivo=reason))
    return {"paginas": results, "pendientes": sum(row["estado"] == "pendiente" for row in results)}


class TableText(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag in {"td", "th"}:
            self.parts.append(" | ")
        if tag == "tr":
            self.parts.append("\n")


@dataclass(frozen=True)
class Passage:
    document_id: str
    title: str
    revision: str
    article: str | None
    page: int
    url: str
    text: str
    kind: str = "articulo"
    continuation: bool = False
    article_start_page: int | None = None

    def payload(self) -> dict:
        return asdict(self)


def _split_text(text: str, size: int = 1600, stride: int = 1350):
    if len(text) <= size:
        if text.strip():
            yield text.strip()
        return
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            cut = text.rfind(" ", start + stride, end)
            if cut > start:
                end = cut
        chunk = text[start:end].strip()
        if chunk:
            yield chunk
        if end == len(text):
            break
        start = end - (size - stride)


PAGE_MARKER = re.compile(r"(?:p[áa]g(?:ina)?\.?\s+\d+|[a-z]{2}-\d{4}-\d+-[\w#-]+)", re.I)

ATTACHMENT_START = re.compile(r"(?im)^[ \t]*(?:hoja adicional de firmas|firmado digitalmente por)")
PROMULGATION_START = re.compile(
    r"(?im)^[ \t]*(?:decreto[ \t]+(?:n\.?[°ºo]?\.?[ \t]*)?\d[\d./-]*[ \t]*$|n[uú]mero:\s*DEC-|"
    r"de conformidad a lo prescripto en el art[ií]culo 57 de la constituci[oó]n provincial)"
)

EXECUTIVE_PRELUDE = re.compile(
    r'(?im)^[ \t]*(?:provincia de santa fe(?:[ \t]*[-–][ \t]*|\n)[ \t]*poder ejecutivo|'
    r'santa fe,[ \t]*["“]?cuna de la constituci[oó]n nacional)'
)


def _line_key(line: str) -> str:
    return " ".join(line.casefold().split())


def _edge_lines(text: str) -> set[str]:
    lines = [line for line in text.splitlines() if line.strip()]
    prefix = []
    for line in lines[:5]:
        if ARTICLE.match(line):
            break
        prefix.append(_line_key(line))
    return set(prefix)


def _clean_page(text: str, repeated: set[str]) -> str:
    lines = text.splitlines()
    window = [i for i, line in enumerate(lines) if line.strip()][:5]
    matching_prefix = _edge_lines(text) & repeated
    removable = set()
    for i in window:
        if ARTICLE.match(lines[i].lstrip()):
            break
        if _line_key(lines[i]) in matching_prefix:
            removable.add(i)
    return "\n".join(
        line for i, line in enumerate(lines)
        if i not in removable and not PAGE_MARKER.fullmatch(line.strip())
    )


ANNEX_LABEL = re.compile(r"\b(?:planilla\s+anexa|anexo)\s+(?:n[°º.]\s*)?\d+\b", re.I)
TABLE_TITLE = re.compile(
    r"^(?:composici[oó]n|c[aá]lculo|distribuci[oó]n|detalle|clasificaci[oó]n|"
    r"fuentes? financieras?|aplicaciones? financieras?|(?:gastos?|contribuciones?) figurativ[oa]s)\b",
    re.I,
)


def table_heading(transcription: str) -> str:
    lines = [line.strip() for line in transcription.splitlines() if line.strip()][:24]
    annex = next((line for line in lines if ANNEX_LABEL.search(line)), "")
    title = next((line for line in lines if TABLE_TITLE.match(line)), "")
    return f"{annex}\n{title}" if annex and title else ""


def _table_passages(table: str, context: str):
    text = _table_text(table)
    if not context or not text:
        yield from _split_text(text)
        return

    rows = [line.strip() for line in text.splitlines() if line.strip()]
    first_value = next((index for index, row in enumerate(rows)
                        if re.search(r"\|\s*[-+]?\d[\d .,%]*\s*(?:\||$)", row)), None)
    if first_value is None or not 0 < first_value <= 5:
        yield from _split_text(text)
        return

    heading = "\n".join([context, *rows[:first_value]])
    block = heading
    for row in rows[first_value:]:
        if len(block) + len(row) > 1600 and block != heading:
            yield block
            block = heading
        block += "\n" + row
    yield block


def passages(
    documents: list[Document], cache: Path, *, pages: set[int] | None = None,
    dpi: int = 200, limit: int = 7000,
) -> list[Passage]:
    found = []
    for doc in documents:
        previous_page = 0
        article = None
        article_start_page = None
        in_attachment = bool(doc.ocr_profile and doc.role == "anexo")
        extracted = []
        for page in doc.wanted_pages(pages):
            result = cached_deepseek_page(cache, doc, page, dpi=dpi, limit=limit)
            if result is None:
                raise ValueError(f"Falta una extracción válida de {doc.id}, página {page}, con DeepSeek")
            extracted.append((page, result))
        margins = Counter(key for _, row in extracted for key in _edge_lines(row["transcription"]))
        repeated = {line for line, count in margins.items() if count >= 2}
        for page, result in extracted:
            if page != previous_page + 1:
                article = None
                article_start_page = None
            previous_page = page
            link = f"{urldefrag(doc.url).url}#page={page}"
            text = _clean_page(result["transcription"], repeated)
            prefix = "\n".join(text.splitlines()[:12])
            boundaries = [match.start() for match in ATTACHMENT_START.finditer(prefix)]
            if not doc.title.lstrip().casefold().startswith("decreto"):
                boundaries.extend(match.start() for match in PROMULGATION_START.finditer(prefix))
            boundary = 0 if in_attachment else min(boundaries, default=len(text))
            if boundaries and (prelude := EXECUTIVE_PRELUDE.search(prefix[:boundary])):
                boundary = prelude.start()
            body, attachment = text[:boundary], text[boundary:]
            if result.get("blank_verified") is True:
                article = None
                article_start_page = None
            start = 0
            continuation = article is not None
            for heading in ARTICLE.finditer(body):
                for chunk in _split_text(body[start:heading.start()]):
                    found.append(Passage(doc.id, doc.title, doc.sha256, article, page, link, chunk,
                                         continuation=continuation, article_start_page=article_start_page))
                article = " ".join(part.lower() for part in heading.groups() if part)
                article_start_page = page
                start = heading.start()
                continuation = False
            for chunk in _split_text(body[start:]):
                found.append(Passage(doc.id, doc.title, doc.sha256, article, page, link, chunk,
                                     continuation=continuation, article_start_page=article_start_page))
            if attachment:
                article = None
                article_start_page = None
                in_attachment = True
                for chunk in _split_text(attachment):
                    found.append(Passage(doc.id, doc.title, doc.sha256, None, page, link, chunk, "adjunto"))
            context = result.get("table_heading", table_heading(result["transcription"]))
            for table in result["tables_html"]:
                for chunk in _table_passages(table, context):
                    found.append(Passage(doc.id, doc.title, doc.sha256, None, page, link, chunk, "tabla"))
    return found
