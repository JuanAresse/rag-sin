import asyncio
import json

import pytest
from mcp import Client
from qdrant_client import QdrantClient

from rag_sin.corpus import Passage
from rag_sin.index import Index
from rag_sin.mcp_server import crear_servidor
from rag_sin.servicio import ServicioConsulta

PASAJES = [
    Passage("14500", "Ley 14.500", "rev-ley", "1", 1, "https://example.org/14500#page=1",
            "Artículo 1. Créase el juzgado de Gobernador Crespo en el distrito judicial."),
    Passage("14500", "Ley 14.500", "rev-ley", "2", 2, "https://example.org/14500#page=2",
            "Artículo 2. El juzgado funcionará en la sede de Gobernador Crespo."),
    Passage("233-2024", "Decreto 233/2024", "rev-dec", "1", 1, "https://example.org/233#page=1",
            "Artículo 1. Reglaméntase la habilitación del juzgado de Gobernador Crespo."),
    Passage("25-2020", "Resolución 25/2020", "rev-res", "3", 4, "https://example.org/25#page=4",
            "Planilla anexa. Juzgado de paz | Total | 1.200.000", kind="tabla"),
]


def answer_falso(_question, evidence):
    return {
        "estado": "completa",
        "afirmaciones": [{
            "texto": "El juzgado funciona en Gobernador Crespo.",
            "evidencias": [evidence[0]["id"]],
        }],
        "evidencia_faltante": None,
    }


@pytest.fixture
def qdrant():
    client = QdrantClient(":memory:")
    yield client
    client.close()


@pytest.fixture
def indice(qdrant):
    index = Index(qdrant)
    index.publish(PASAJES)
    return index


@pytest.fixture
def servidor(indice):
    return crear_servidor(ServicioConsulta(indice, answer=answer_falso))


def resultado_json(resultado):
    assert resultado.is_error is False, resultado.content
    return resultado.structured_content


def texto_error(resultado):
    assert resultado.is_error is True
    textos = [bloque.text for bloque in resultado.content if getattr(bloque, "type", None) == "text"]
    mensaje = "\n".join(textos)
    assert "Traceback" not in mensaje
    assert "DEEPSEEK_API_KEY=" not in mensaje
    return mensaje


def test_listar_herramientas_expone_esquemas_y_descripciones(servidor):
    async def correr():
        async with Client(servidor) as client:
            return await client.list_tools()

    listado = asyncio.run(correr())
    herramientas = {herramienta.name: herramienta for herramienta in listado.tools}
    assert list(herramientas) == ["buscar_normativa", "obtener_pasaje", "responder_con_citas"]

    buscar = herramientas["buscar_normativa"]
    assert "Usala primero" in (buscar.description or "")
    assert "máximo 10" in (buscar.description or "")
    assert buscar.annotations and buscar.annotations.read_only_hint is True
    assert buscar.input_schema["required"] == ["consulta"]
    propiedades = buscar.input_schema["properties"]
    assert propiedades["top_k"]["default"] == 5
    assert propiedades["top_k"]["maximum"] == 10
    assert propiedades["top_k"]["minimum"] == 1
    filtros = propiedades["filtros"]
    assert "$ref" in filtros or "anyOf" in filtros
    defs = buscar.input_schema.get("$defs", {})
    esquema_filtros = defs.get("FiltrosBusqueda") or filtros
    propiedades_filtros = esquema_filtros.get("properties", {})
    assert set(propiedades_filtros) == {"norma", "tipo", "anio", "articulo"}
    tipo = propiedades_filtros["tipo"]
    assert any(opcion.get("enum") == ["ley", "decreto", "resolucion", "disposicion", "dictamen"]
               for opcion in tipo.get("anyOf", [tipo]))
    assert esquema_filtros.get("additionalProperties") is False
    assert buscar.output_schema and buscar.output_schema.get("type") == "object"

    obtener = herramientas["obtener_pasaje"]
    assert "registro físico completo" in (obtener.description or "")
    assert obtener.annotations and obtener.annotations.read_only_hint is True
    assert obtener.input_schema["required"] == ["id"]

    responder = herramientas["responder_con_citas"]
    assert "citas validadas" in (responder.description or "")
    assert "se abstiene" in (responder.description or "")
    assert "fuera_de_alcance" in (responder.description or "")
    assert responder.annotations and responder.annotations.read_only_hint is True
    assert responder.input_schema["required"] == ["pregunta"]


def test_buscar_normativa_devuelve_pasajes_compactos_por_protocolo(servidor):
    async def correr():
        async with Client(servidor) as client:
            return await client.call_tool(
                "buscar_normativa", {"consulta": "juzgado Gobernador Crespo"},
            )

    datos = resultado_json(asyncio.run(correr()))
    assert set(datos) == {"pasajes", "total"}
    assert 1 <= datos["total"] <= 5
    assert len(datos["pasajes"]) == datos["total"]
    pasaje = datos["pasajes"][0]
    assert set(pasaje) == {"id", "norma", "documento", "articulo", "pagina_pdf", "extracto", "url", "score"}
    assert pasaje["id"]
    assert pasaje["norma"]
    assert pasaje["pagina_pdf"] >= 1


def test_buscar_normativa_aplica_filtros_y_topes(servidor):
    async def correr():
        async with Client(servidor) as client:
            filtrado = await client.call_tool("buscar_normativa", {
                "consulta": "juzgado Gobernador Crespo",
                "filtros": {"tipo": "decreto", "anio": 2024, "articulo": "1", "norma": "Decreto 233/2024"},
            })
            tope = await client.call_tool("buscar_normativa", {
                "consulta": "juzgado Gobernador Crespo", "top_k": 1,
            })
            excedido = await client.call_tool("buscar_normativa", {
                "consulta": "juzgado", "top_k": 11,
            })
            vacio = await client.call_tool("buscar_normativa", {
                "consulta": "juzgado", "filtros": {"tipo": "dictamen"},
            })
            return filtrado, tope, excedido, vacio

    filtrado, tope, excedido, vacio = asyncio.run(correr())
    datos = resultado_json(filtrado)
    assert {pasaje["norma"] for pasaje in datos["pasajes"]} == {"Decreto 233/2024"}
    assert datos["total"] == 1
    assert resultado_json(tope)["total"] == 1
    mensaje = texto_error(excedido)
    assert "less than or equal to 10" in mensaje or "top_k" in mensaje
    assert resultado_json(vacio) == {"pasajes": [], "total": 0}


def test_buscar_normativa_rechaza_filtros_invalidos_sin_trazas(servidor):
    async def correr():
        async with Client(servidor) as client:
            return await client.call_tool("buscar_normativa", {
                "consulta": "juzgado", "filtros": {"tipo": "ordenanza"},
            })

    mensaje = texto_error(asyncio.run(correr()))
    assert "tipo debe ser ley, decreto, resolucion, disposicion o dictamen" in mensaje


def test_obtener_pasaje_encontrado_y_no_encontrado(servidor):
    async def correr():
        async with Client(servidor) as client:
            busqueda = await client.call_tool("buscar_normativa", {
                "consulta": "planilla juzgado paz", "filtros": {"tipo": "resolucion"},
            })
            id_pasaje = busqueda.structured_content["pasajes"][0]["id"]
            encontrado = await client.call_tool("obtener_pasaje", {"id": id_pasaje})
            faltante = await client.call_tool("obtener_pasaje", {
                "id": "00000000-0000-0000-0000-000000000000",
            })
            return id_pasaje, encontrado, faltante

    id_pasaje, encontrado, faltante = asyncio.run(correr())
    datos = resultado_json(encontrado)
    assert datos["id"] == id_pasaje
    assert datos["documento"] == "25-2020"
    assert datos["norma"] == "Resolución 25/2020"
    assert datos["revision"] == "rev-res"
    assert datos["pagina_pdf"] == 4
    assert datos["url"] == "https://example.org/25#page=4"
    assert datos["fragmento"] == "Planilla anexa. Juzgado de paz | Total | 1.200.000"
    assert datos["tipo"] == "tabla"
    assert datos["es_tabla"] is True
    assert "metadatos" in datos
    mensaje = texto_error(faltante)
    assert "No existe un pasaje con id" in mensaje
    assert "buscar_normativa" in mensaje


def test_responder_con_citas_devuelve_citas_validadas(servidor):
    async def correr():
        async with Client(servidor) as client:
            respuesta = await client.call_tool("responder_con_citas", {
                "pregunta": "¿Dónde funciona el juzgado de Gobernador Crespo?",
            })
            datos = respuesta.structured_content
            cita = datos["afirmaciones"][0]["citas"][0]
            fisico = await client.call_tool("obtener_pasaje", {"id": cita["id"]})
            return datos, cita, fisico

    datos, cita, fisico = asyncio.run(correr())
    assert datos["estado"] == "completa"
    assert datos["tipo"] == "normativa"
    assert set(cita) == {"id", "documento", "norma", "revision", "articulo", "pagina_pdf", "url", "fragmento"}
    pasaje = resultado_json(fisico)
    for campo in ("documento", "norma", "revision", "articulo", "pagina_pdf", "url", "fragmento"):
        assert cita[campo] == pasaje[campo]
    assert datos["pasajes_recuperados"]


def test_responder_con_citas_se_abstiene_con_proveedor_falso(indice, monkeypatch):
    monkeypatch.setenv("SIN_PROVIDER", "fake")
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    servidor = crear_servidor(ServicioConsulta(indice))

    async def correr():
        async with Client(servidor) as client:
            return await client.call_tool("responder_con_citas", {"pregunta": "xyzzy qwerty"})

    datos = resultado_json(asyncio.run(correr()))
    assert datos["estado"] == "abstencion"
    assert datos["afirmaciones"] == []
    assert datos["evidencia_faltante"]
    assert "proveedor falso" in datos["evidencia_faltante"]


def test_responder_con_citas_sin_clave_da_error_accionable_y_buscar_sigue_funcionando(indice, monkeypatch):
    monkeypatch.setenv("SIN_PROVIDER", "deepseek")
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    servidor = crear_servidor(ServicioConsulta(indice))

    async def correr():
        async with Client(servidor) as client:
            respuesta = await client.call_tool("responder_con_citas", {
                "pregunta": "¿Dónde funciona el juzgado de Gobernador Crespo?",
            })
            busqueda = await client.call_tool("buscar_normativa", {"consulta": "juzgado"})
            return respuesta, busqueda

    respuesta, busqueda = asyncio.run(correr())
    mensaje = texto_error(respuesta)
    assert "DEEPSEEK_API_KEY" in mensaje
    assert "SIN_PROVIDER=fake" in mensaje
    assert resultado_json(busqueda)["total"] >= 1


def test_indice_vacio_devuelve_error_accionable(qdrant):
    servidor = crear_servidor(ServicioConsulta(Index(qdrant), answer=answer_falso))

    async def correr():
        async with Client(servidor) as client:
            return await client.call_tool("buscar_normativa", {"consulta": "juzgado"})

    mensaje = texto_error(asyncio.run(correr()))
    assert "índice no tiene una revisión publicada" in mensaje
    assert "SIN_QDRANT_PATH" in mensaje


def test_herramientas_no_incluyen_trazas_en_errores_de_argumentos(servidor):
    async def correr():
        async with Client(servidor) as client:
            return await client.call_tool("obtener_pasaje", {})

    mensaje = texto_error(asyncio.run(correr()))
    assert "id" in mensaje
    assert "Traceback" not in mensaje
    json.dumps(mensaje)


def test_main_usa_timeout_proveedor_configurable(monkeypatch):
    import rag_sin.mcp_server as mcp_server

    capturado: dict[str, float] = {}

    class ClienteFalso:
        def __init__(self, *, timeout: float):
            capturado["timeout"] = timeout

        def close(self) -> None:
            return None

    monkeypatch.setenv("SIN_MODEL_TIMEOUT_SEGUNDOS", "7")
    monkeypatch.setattr(mcp_server.httpx, "Client", ClienteFalso)

    def qdrant_roto():
        raise RuntimeError("detener después de crear la sesión")

    monkeypatch.setattr(mcp_server, "qdrant_client", qdrant_roto)
    assert mcp_server.main([]) == 1
    assert capturado == {"timeout": 7.0}
