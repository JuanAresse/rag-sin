import asyncio
import subprocess
import sys
from pathlib import Path

from mcp import Client
from mcp.client.stdio import StdioServerParameters
from qdrant_client import QdrantClient

from rag_sin.corpus import Passage
from rag_sin.index import Index

REPO = Path(__file__).resolve().parents[1]


def test_entrypoint_por_stdio_arranca_y_responde_sin_clave(tmp_path):
    ruta = tmp_path / "qdrant"
    database = QdrantClient(path=str(ruta))
    try:
        index = Index(database)
        index.publish([
            Passage("14500", "Ley 14.500", "rev-ley", "1", 1, "https://example.org/14500#page=1",
                    "Artículo 1. Créase el juzgado de Gobernador Crespo en el distrito judicial."),
            Passage("233-2024", "Decreto 233/2024", "rev-dec", "1", 1, "https://example.org/233#page=1",
                    "Artículo 1. Reglaméntase la habilitación del juzgado de Gobernador Crespo."),
        ])
        alias = index.alias
    finally:
        database.close()

    parametros = StdioServerParameters(
        command=sys.executable,
        args=["-X", "utf8", "-m", "rag_sin.mcp_server"],
        env={
            "SIN_QDRANT_PATH": str(ruta),
            "SIN_INDEX_ALIAS": alias,
            "SIN_HYBRID_SEARCH": "0",
            "SIN_PROVIDER": "fake",
            "PYTHONIOENCODING": "utf-8",
            "PYTHONUTF8": "1",
        },
        cwd=str(REPO),
    )

    async def correr():
        async with Client(parametros) as client:
            herramientas = await client.list_tools()
            busqueda = await client.call_tool("buscar_normativa", {
                "consulta": "juzgado Gobernador Crespo", "filtros": {"tipo": "ley"},
            })
            id_pasaje = busqueda.structured_content["pasajes"][0]["id"]
            pasaje = await client.call_tool("obtener_pasaje", {"id": id_pasaje})
            respuesta = await client.call_tool("responder_con_citas", {
                "pregunta": "¿Dónde funciona el juzgado de Gobernador Crespo?",
            })
            return herramientas, busqueda, id_pasaje, pasaje, respuesta

    herramientas, busqueda, id_pasaje, pasaje, respuesta = asyncio.run(correr())

    assert {herramienta.name for herramienta in herramientas.tools} == {
        "buscar_normativa", "obtener_pasaje", "responder_con_citas",
    }
    datos = busqueda.structured_content
    assert datos["total"] == 1
    assert {item["norma"] for item in datos["pasajes"]} == {"Ley 14.500"}
    assert pasaje.structured_content["id"] == id_pasaje
    assert pasaje.structured_content["fragmento"].startswith("Artículo 1.")
    resultado = respuesta.structured_content
    assert resultado["estado"] == "completa"
    cita = resultado["afirmaciones"][0]["citas"][0]
    assert cita["id"]
    assert cita["norma"] in {"Ley 14.500", "Decreto 233/2024"}


def test_parser_lee_transporte_y_puerto_del_entorno(monkeypatch):
    from rag_sin.mcp_server import _parser

    monkeypatch.setenv("SIN_MCP_TRANSPORT", "streamable-http")
    monkeypatch.setenv("SIN_MCP_HOST", "127.0.0.1")
    monkeypatch.setenv("SIN_MCP_PORT", "8765")
    args = _parser().parse_args([])
    assert args.transport == "streamable-http"
    assert args.host == "127.0.0.1"
    assert args.port == 8765

    sobrescrito = _parser().parse_args(["--transport", "stdio", "--host", "0.0.0.0", "--port", "9000"])
    assert sobrescrito.transport == "stdio"
    assert sobrescrito.host == "0.0.0.0"
    assert sobrescrito.port == 9000


def test_ayuda_del_entrypoint_muestra_transportes():
    proceso = subprocess.run(
        [sys.executable, "-X", "utf8", "-m", "rag_sin.mcp_server", "--help"],
        cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", timeout=60,
    )
    assert proceso.returncode == 0
    assert "stdio" in proceso.stdout
    assert "streamable-http" in proceso.stdout
    assert "rag-sin-mcp" in proceso.stdout
