"""Genera una traza OTel GenAI de ejemplo sanitizada con proveedor falso.

Usa un índice sintético pequeño con un embedding falso determinista (sin red,
sin fastembed real, sin claves) y el proveedor falso para ejecutar una consulta
al servicio y una auditoría del juez. Guarda la traza exportada en JSON
sanitizado (sin pregunta, pasajes ni respuesta) y una captura PNG del árbol de
spans.

Uso:
    python -X utf8 scripts/traza_ejemplo_sin.py
    python -X utf8 scripts/traza_ejemplo_sin.py --otlp-endpoint http://127.0.0.1:4318

El perfil Compose ``observability`` levanta el colector OTLP y Jaeger:
    docker compose --profile observability up -d otel-collector jaeger
    python -X utf8 scripts/traza_ejemplo_sin.py --otlp-endpoint http://127.0.0.1:4318
    # UI de Jaeger: http://127.0.0.1:16686
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PIL import Image, ImageDraw, ImageFont
from qdrant_client import QdrantClient

from rag_sin import observabilidad
from rag_sin.corpus import Passage
from rag_sin.dense import DenseIndex
from rag_sin.index import Index
from rag_sin.juez import Juez
from rag_sin.providers import FakeProvider
from rag_sin.servicio import ServicioConsulta

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_JSON = ROOT / "docs" / "datos" / "traza-ejemplo-v4-sin.json"
DEFAULT_PNG = ROOT / "docs" / "traza-ejemplo-v4-sin.png"

PREGUNTA = "¿Dónde funciona el juzgado de Gobernador Crespo?"
TEXTO_RESPUESTA = "El juzgado funciona en Gobernador Crespo."
TEXTO_PASAJE = "Artículo 2. El juzgado funcionará en la sede de Gobernador Crespo."
PASAJES = [
    Passage("14500", "Ley 14.500", "rev-ley", "1", 1, "https://example.org/14500#page=1",
            "Artículo 1. Créase el juzgado de Gobernador Crespo en el distrito judicial."),
    Passage("14500", "Ley 14.500", "rev-ley", "2", 2, "https://example.org/14500#page=2",
            TEXTO_PASAJE),
    Passage("233-2024", "Decreto 233/2024", "rev-dec", "1", 1, "https://example.org/233#page=1",
            "Artículo 1. Reglaméntase la habilitación del juzgado de Gobernador Crespo."),
    Passage("25-2020", "Resolución 25/2020", "rev-res", "3", 4, "https://example.org/25#page=4",
            "Planilla anexa. Juzgado de paz | Total | 1.200.000", kind="tabla"),
]

_USO_GENERACION = {"prompt_tokens": 1240, "completion_tokens": 86, "total_tokens": 1326}
_USO_JUEZ = {"prompt_tokens": 900, "completion_tokens": 120, "total_tokens": 1020}


def _embed_sintetico(textos):
    for texto in textos:
        relacionado = "Gobernador Crespo" in texto or "juzgado" in texto
        yield [1.0, 0.0] if relacionado else [0.0, 1.0]


def _crear_escenario(client: QdrantClient) -> tuple[ServicioConsulta, Juez, FakeProvider]:
    base = Index(client)
    base.publish(PASAJES)
    densa = DenseIndex(client, _embed_sintetico, size=2)
    densa.prepare(base.alias)
    indice = Index(client, dense=densa)
    proveedor = FakeProvider(
        responses={PREGUNTA: {
            "estado": "completa",
            "afirmaciones": [{"texto": TEXTO_RESPUESTA, "evidencias": ["P1"]}],
            "evidencia_faltante": None,
        }},
        usage=_USO_GENERACION,
    )
    proveedor_juez = FakeProvider(usage=_USO_JUEZ)
    servicio = ServicioConsulta(indice, answer=proveedor.answer)
    juez = Juez(proveedor_juez, modelo_generador=proveedor.generation_model)
    return servicio, juez, proveedor


def _valor_json(valor: Any) -> Any:
    if isinstance(valor, (list, tuple)):
        return [_valor_json(item) for item in valor]
    if valor is None or isinstance(valor, (bool, int, float, str)):
        return valor
    return str(valor)


def _etiqueta_traza(spans: list[Any]) -> str:
    for span in spans:
        atributos = dict(span.attributes or {})
        if atributos.get("rag_sin.operation.name") == "responder_con_citas":
            return "consulta"
        if atributos.get("rag_sin.call.etapa") == "auditoria":
            return "auditoria"
    return "traza"


def _construir_registro(spans_crudos: list[Any]) -> dict[str, Any]:
    por_traza: dict[int, list[Any]] = {}
    for span in spans_crudos:
        por_traza.setdefault(span.context.trace_id, []).append(span)
    orden_trazas = sorted(
        por_traza.items(),
        key=lambda item: (min(span.start_time for span in item[1]), _etiqueta_traza(item[1])),
    )
    spans_salida: list[dict[str, Any]] = []
    contador = 0
    for _, spans_traza in orden_trazas:
        etiqueta = _etiqueta_traza(spans_traza)
        por_id = {span.context.span_id: span for span in spans_traza}
        hijos: dict[int | None, list[Any]] = {}
        for span in spans_traza:
            padre_span = span.parent.span_id if span.parent is not None else None
            clave = padre_span if padre_span in por_id else None
            hijos.setdefault(clave, []).append(span)
        for lista in hijos.values():
            lista.sort(key=lambda span: (span.start_time, span.end_time, span.name))
        ordenados: list[Any] = []
        pila: list[Any] = list(reversed(hijos.get(None, [])))
        while pila:
            actual = pila.pop()
            ordenados.append(actual)
            pila.extend(reversed(hijos.get(actual.context.span_id, [])))
        ids: dict[int, str] = {}
        for span in ordenados:
            contador += 1
            ids[span.context.span_id] = f"s{contador:02d}"
        for span in ordenados:
            padre = ids.get(span.parent.span_id) if span.parent is not None else None
            atributos = {
                str(clave): _valor_json(valor)
                for clave, valor in sorted((span.attributes or {}).items())
            }
            spans_salida.append({
                "id": ids[span.context.span_id],
                "padre": padre,
                "traza": etiqueta,
                "nombre": span.name,
                "clase": span.kind.name,
                "duracion_ms": round((span.end_time - span.start_time) / 1_000_000, 3),
                "estado": span.status.status_code.name,
                "atributos": atributos,
            })
    recurso_crudo = dict(spans_crudos[0].resource.attributes) if spans_crudos else {}
    recurso = {
        clave: _valor_json(recurso_crudo[clave])
        for clave in ("service.name", "service.version")
        if clave in recurso_crudo
    }
    return {
        "esquema": "traza-ejemplo-v4-sin/1",
        "generado_por": "scripts/traza_ejemplo_sin.py",
        "proveedor": "fake",
        "nota": (
            "Traza sintética sanitizada con proveedor falso e índice simulado; "
            "sin pregunta, pasajes, respuesta ni claves."
        ),
        "semconv_genai": {
            "version": observabilidad.SEMCONV_GENAI_VERSION,
            "release": observabilidad.SEMCONV_GENAI_RELEASE_DATE,
            "commit": observabilidad.SEMCONV_GENAI_COMMIT,
            "semconv_version": observabilidad.SEMCONV_VERSION,
            "schema_url": observabilidad.SCHEMA_URL,
        },
        "recurso": recurso,
        "spans": spans_salida,
    }


def _verificar_sin_contenido(registro: dict[str, Any]) -> None:
    serializado = json.dumps(registro, ensure_ascii=False, default=str)
    for prohibido in (PREGUNTA, TEXTO_RESPUESTA, TEXTO_PASAJE, "Artículo 1. Créase"):
        if prohibido in serializado:
            raise RuntimeError("La traza de ejemplo contiene contenido no sanitizado")


def _fuente(tamano: int, *, negrita: bool = False):
    if negrita:
        candidatos = (
            "C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "/Library/Fonts/Arial Bold.ttf",
        )
    else:
        candidatos = (
            "C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "/Library/Fonts/Arial.ttf",
        )
    for candidato in candidatos:
        if Path(candidato).exists():
            return ImageFont.truetype(candidato, tamano)
    try:
        return ImageFont.load_default(size=tamano)
    except TypeError:  # pragma: no cover - Pillow anterior a 10.1
        return ImageFont.load_default()


def _resumen_atributos(atributos: dict[str, Any]) -> str:
    preferidos = (
        "gen_ai.operation.name", "gen_ai.agent.name", "gen_ai.provider.name",
        "gen_ai.request.model", "gen_ai.response.model", "gen_ai.usage.input_tokens",
        "gen_ai.usage.output_tokens", "gen_ai.response.finish_reasons",
        "gen_ai.retrieval.top_k", "gen_ai.output.type", "rag_sin.operation.name",
        "rag_sin.call.etapa", "rag_sin.retrieval.limite", "rag_sin.retrieval.candidatos",
        "rag_sin.retrieval.candidatos_lexicos", "rag_sin.retrieval.candidatos_densos",
        "rag_sin.retrieval.resultados", "rag_sin.retrieval.estrategia",
        "rag_sin.retrieval.rrf_k", "rag_sin.validation.afirmaciones_recibidas",
        "rag_sin.validation.afirmaciones_aceptadas", "rag_sin.validation.citas_validadas",
        "rag_sin.validation.citas_reemplazadas", "rag_sin.validation.citas_rechazadas",
        "rag_sin.validation.salida_invalida_abstencion", "rag_sin.validation.estado",
        "rag_sin.result.estado", "rag_sin.result.afirmaciones",
        "rag_sin.result.pasajes_recuperados", "error.type",
    )
    partes = []
    for clave in preferidos:
        if clave in atributos:
            valor = atributos[clave]
            if isinstance(valor, list):
                valor = ",".join(str(item) for item in valor)
            partes.append(f"{clave}={valor}")
    return " · ".join(partes)


def _color_span(nombre: str, estado: str) -> tuple[int, int, int]:
    if estado == "ERROR":
        return (78, 32, 40)
    if nombre.startswith("invoke_agent"):
        return (30, 58, 92)
    if nombre.startswith("gen_ai.retrieval"):
        return (27, 74, 62)
    if nombre.startswith("rag_sin.retrieval"):
        return (36, 52, 68)
    if nombre.startswith("rag_sin.validation"):
        return (68, 46, 92)
    if nombre.startswith("chat "):
        return (92, 62, 28)
    return (45, 48, 56)


def _dibujar_png(registro: dict[str, Any], ruta: Path) -> None:
    spans = list(registro.get("spans", []))
    ancho = 1480
    margen = 44
    cabecera = 118
    pie = 48
    alto_fila = 56
    alto = cabecera + max(1, len(spans)) * alto_fila + pie
    imagen = Image.new("RGB", (ancho, alto), (17, 20, 26))
    dibujo = ImageDraw.Draw(imagen)
    fuente_titulo = _fuente(26, negrita=True)
    fuente_sub = _fuente(14)
    fuente_span = _fuente(17)
    fuente_attr = _fuente(12)

    dibujo.text((margen, 24), "Traza OTel GenAI de ejemplo — rag-sin", font=fuente_titulo, fill=(240, 243, 248))
    semconv = registro.get("semconv_genai", {})
    subtitulo = (
        f"Proveedor falso, índice sintético · semconv-genai v{semconv.get('version', '')} "
        f"(release {semconv.get('release', '')}, commit {semconv.get('commit', '')}) · "
        f"{semconv.get('schema_url', '')}"
    )
    dibujo.text((margen, 62), subtitulo, font=fuente_sub, fill=(150, 164, 184))
    recurso = registro.get("recurso", {})
    dibujo.text(
        (margen, 84),
        f"service.name={recurso.get('service.name', '')} · service.version={recurso.get('service.version', '')} · "
        "sin contenido por defecto (solo conteos, modelos, tokens y duraciones)",
        font=fuente_sub, fill=(150, 164, 184),
    )

    por_id = {span["id"]: span for span in spans}
    for indice, span in enumerate(spans):
        profundidad = 0
        padre = span.get("padre")
        while padre in por_id and profundidad < 32:
            profundidad += 1
            padre = por_id[padre].get("padre")
        x = margen + profundidad * 30
        y = cabecera + indice * alto_fila
        fondo = _color_span(span["nombre"], span.get("estado", "UNSET"))
        dibujo.rounded_rectangle((x, y, ancho - margen, y + alto_fila - 8), radius=8, fill=fondo)
        dibujo.rectangle((x, y, x + 5, y + alto_fila - 8), fill=(94, 168, 255))
        prefijo = "" if profundidad == 0 else "|- "
        titulo = (
            f"{prefijo}{span['nombre']}  ·  {span['duracion_ms']:.2f} ms  ·  "
            f"{span['clase']}  ·  traza {span['traza']}"
        )
        if span.get("estado") == "ERROR":
            titulo += "  ·  ERROR"
        dibujo.text((x + 16, y + 7), titulo, font=fuente_span, fill=(242, 245, 250))
        detalle = _resumen_atributos(dict(span.get("atributos", {})))
        if len(detalle) > 170:
            detalle = detalle[:167] + "..."
        dibujo.text((x + 16, y + 29), detalle, font=fuente_attr, fill=(190, 202, 218))

    dibujo.text(
        (margen, alto - 34),
        "Datos sintéticos reproducibles: python -X utf8 scripts/traza_ejemplo_sin.py · "
        "JSON sanitizado en docs/datos/traza-ejemplo-v4-sin.json",
        font=fuente_sub, fill=(150, 164, 184),
    )
    ruta.parent.mkdir(parents=True, exist_ok=True)
    imagen.save(ruta, format="PNG")


def version_servicio(env: dict[str, str] | None = None) -> str:
    """service.version: SIN_SERVICE_VERSION, commit Git actual o versión del paquete."""
    source = os.environ if env is None else env
    explicita = source.get("SIN_SERVICE_VERSION", "").strip()
    if explicita:
        return explicita
    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, stderr=subprocess.DEVNULL,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        commit = ""
    if re.fullmatch(r"[0-9a-fA-F]{40}", commit):
        return commit
    return observabilidad.version_paquete()


def generar_salida(
    ruta_json: Path | str = DEFAULT_JSON,
    ruta_png: Path | str = DEFAULT_PNG,
    *,
    exportar_otlp: bool = False,
    otlp_endpoint: str | None = None,
    service_version: str | None = None,
) -> dict[str, Any]:
    """Ejecuta la consulta y la auditoría de ejemplo, y guarda JSON y PNG."""
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    destino_json = Path(ruta_json)
    destino_png = Path(ruta_png)
    entorno: dict[str, str] = {
        "SIN_OTEL_ENABLED": "1",
        "OTEL_SERVICE_NAME": observabilidad.SERVICE_NAME_DEFAULT,
        "SIN_SERVICE_VERSION": service_version or version_servicio(),
        "SIN_OTEL_CAPTURE_CONTENT": "0",
    }
    for nombre in (
        "OTEL_EXPORTER_OTLP_ENDPOINT", "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT",
        "OTEL_EXPORTER_OTLP_PROTOCOL", "OTEL_EXPORTER_OTLP_TRACES_PROTOCOL",
        "OTEL_EXPORTER_OTLP_HEADERS", "OTEL_EXPORTER_OTLP_TRACES_HEADERS",
    ):
        if valor := os.environ.get(nombre, "").strip():
            entorno[nombre] = valor
    if otlp_endpoint:
        entorno["OTEL_EXPORTER_OTLP_ENDPOINT"] = otlp_endpoint
    usar_otlp = exportar_otlp or bool(otlp_endpoint)

    memoria = InMemorySpanExporter()
    if not observabilidad.configurar_otel(entorno, exporter=memoria, exportar_otlp=usar_otlp):
        raise RuntimeError("No se pudo activar la observabilidad para la traza de ejemplo")
    try:
        with closing(QdrantClient(":memory:")) as client:
            servicio, juez, _ = _crear_escenario(client)
            resultado = servicio.responder_con_citas(PREGUNTA)
            caso = {
                "id": "ejemplo-1",
                "pregunta": PREGUNTA,
                "resultado_esperado": "respuesta_con_evidencia",
            }
            juez.auditar(caso, resultado.model_dump(), grupo="ejemplo")
        observabilidad.forzar_flush(2000)
        spans_crudos = list(memoria.get_finished_spans())
    finally:
        observabilidad.apagar_otel()

    registro = _construir_registro(spans_crudos)
    _verificar_sin_contenido(registro)
    destino_json.parent.mkdir(parents=True, exist_ok=True)
    destino_json.write_text(json.dumps(registro, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    _dibujar_png(registro, destino_png)
    return registro


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", type=Path, default=DEFAULT_JSON, help="Ruta del JSON sanitizado")
    parser.add_argument("--png", type=Path, default=DEFAULT_PNG, help="Ruta de la captura PNG")
    parser.add_argument(
        "--exportar-otlp", action="store_true",
        help="Además del exportador en memoria, envía la traza por OTLP al colector configurado",
    )
    parser.add_argument(
        "--otlp-endpoint", default=None,
        help="Endpoint OTLP (p. ej. http://127.0.0.1:4318); implica --exportar-otlp",
    )
    parser.add_argument(
        "--service-version", default=None,
        help="service.version de la traza (por defecto SIN_SERVICE_VERSION o el commit Git actual)",
    )
    argumentos = parser.parse_args(argv)
    registro = generar_salida(
        ruta_json=argumentos.json,
        ruta_png=argumentos.png,
        exportar_otlp=argumentos.exportar_otlp,
        otlp_endpoint=argumentos.otlp_endpoint,
        service_version=argumentos.service_version,
    )
    trazas = sorted({span["traza"] for span in registro["spans"]})
    print(f"Traza de ejemplo generada: {len(registro['spans'])} spans ({', '.join(trazas)})")
    print(f"JSON: {argumentos.json}")
    print(f"PNG:  {argumentos.png}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
