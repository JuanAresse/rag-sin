import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

import httpx
import pytest
from qdrant_client import QdrantClient

from rag_sin.corpus import Passage
from rag_sin.index import Index
from rag_sin.mcp_eval import (
    ClienteMCPStdio,
    ClienteModeloOpenCodeGo,
    ErrorProtocolo,
    ErrorProveedor,
    LlamadaHerramienta,
    ModeloGuionado,
    OpcionesEval,
    Paso,
    RespuestaChat,
    abrir_mcp_en_memoria,
    coincide_minimos,
    ejecutar_evaluacion,
    evaluar_tarea,
    generar_markdown_mcp,
    normalizar_texto,
    proporcion_dict,
    sha256_archivo_normalizado,
    validar_argumentos_herramienta,
    validar_banco_mcp,
)
from rag_sin.mcp_server import crear_servidor
from rag_sin.servicio import ServicioConsulta

REPO = Path(__file__).resolve().parents[1]

PASAJES = [
    Passage(
        "14500", "Ley 14.500", "rev-ley", "1", 1, "https://example.org/14500#page=1",
        "ARTÍCULO 1. Transfórmese el Juzgado de Primera Instancia de Circuito Nº 38 en un Juzgado de "
        "Primera Instancia de Distrito en lo Civil, Comercial y Laboral, con asiento en la localidad de "
        "Gobernador Crespo, departamento San Justo.",
    ),
    Passage(
        "14500", "Ley 14.500", "rev-ley", "2", 2, "https://example.org/14500#page=2",
        "ARTÍCULO 2. El juzgado funcionará en la sede de Gobernador Crespo.",
    ),
    Passage(
        "233-2024", "Decreto 233/2024", "rev-dec", "1", 1, "https://example.org/233#page=1",
        "ARTÍCULO 1. Reglaméntase la habilitación del juzgado de Gobernador Crespo.",
    ),
]


def answer_falso(question, evidence):
    if not evidence:
        return {
            "estado": "abstencion",
            "afirmaciones": [],
            "evidencia_faltante": "El proveedor falso no tiene evidencia para responder.",
        }
    if "audiencia" in question.lower():
        return {
            "estado": "abstencion",
            "afirmaciones": [],
            "evidencia_faltante": "Falta la constancia de la audiencia celebrada.",
        }
    return {
        "estado": "completa",
        "afirmaciones": [{
            "texto": "El juzgado funciona en Gobernador Crespo.",
            "evidencias": [evidence[0]["id"]],
        }],
        "evidencia_faltante": None,
    }


@pytest.fixture
def entorno_memoria():
    qdrant = QdrantClient(":memory:")
    index = Index(qdrant)
    index.publish(PASAJES)
    id_ley = None
    puntos, _ = qdrant.scroll(index.alias, limit=20, with_payload=True)
    for punto in puntos:
        payload = punto.payload or {}
        if payload.get("article") == "1" and payload.get("document_id") == "14500":
            id_ley = str(punto.id)
    assert id_ley is not None
    servidor = crear_servidor(ServicioConsulta(index, answer=answer_falso))
    yield servidor, id_ley
    qdrant.close()


def tarea_busqueda(cid="mcp-01"):
    return {
        "id": cid,
        "categoria": "busqueda_filtrada",
        "pedido": "Buscá la Ley 14.500 artículo 1 sobre el juzgado de Gobernador Crespo.",
        "herramientas_requeridas": ["buscar_normativa"],
        "herramientas_requeridas_ok": ["buscar_normativa"],
        "herramientas_prohibidas": ["responder_con_citas"],
        "argumentos_minimos": {
            "buscar_normativa": {"filtros": {"norma": "Ley 14.500", "articulo": "1"}, "consulta_no_vacia": True},
        },
        "resultado_esperado": {
            "tipo": "busqueda",
            "pasaje_esperado": {
                "documento": "14500", "norma_contiene": "Ley 14.500", "articulos": ["1"], "paginas": [1],
                "terminos_any": ["Gobernador Crespo"],
            },
            "terminos_respuesta_todos": ["Gobernador Crespo"],
            "terminos_respuesta_any": ["Juzgado"],
            "terminos_respuesta_prohibidos": [],
        },
        "reglas_verificacion": ["regla de prueba"],
    }


def tarea_obtener(id_ley, cid="mcp-02"):
    return {
        "id": cid,
        "categoria": "obtener_pasaje",
        "pedido": f"Usá obtener_pasaje con el id {id_ley} y contame qué dice.",
        "herramientas_requeridas": ["obtener_pasaje"],
        "herramientas_requeridas_ok": ["obtener_pasaje"],
        "herramientas_prohibidas": ["responder_con_citas"],
        "argumentos_minimos": {"obtener_pasaje": {"id": id_ley}},
        "resultado_esperado": {
            "tipo": "obtener",
            "id": id_ley,
            "documento": "14500",
            "norma_contiene": "Ley 14.500",
            "articulos": ["1"],
            "paginas": [1],
            "terminos_fragmento_todos": ["Transformese", "Gobernador Crespo"],
            "terminos_fragmento_any": [],
            "terminos_respuesta_todos": ["Gobernador Crespo"],
            "terminos_respuesta_any": ["Juzgado de Primera Instancia de Distrito", "Juzgado"],
            "terminos_respuesta_prohibidos": [],
        },
        "reglas_verificacion": ["regla de prueba"],
    }


def tarea_responder(cid="mcp-03"):
    return {
        "id": cid,
        "categoria": "responder_con_citas",
        "pedido": "¿Dónde funciona el juzgado de Gobernador Crespo? Respondé con citas.",
        "herramientas_requeridas": ["responder_con_citas"],
        "herramientas_requeridas_ok": ["responder_con_citas"],
        "herramientas_prohibidas": [],
        "argumentos_minimos": {"responder_con_citas": {"pregunta_no_vacia": True}},
        "resultado_esperado": {
            "tipo": "responder",
            "estados_aceptados": ["completa"],
            "documentos_citados_any": ["233-2024", "14500"],
            "terminos_respuesta_todos": ["Gobernador Crespo"],
            "terminos_respuesta_any": ["Juzgado"],
            "terminos_respuesta_prohibidos": [],
        },
        "reglas_verificacion": ["regla de prueba"],
    }


def tarea_insuficiencia(cid="mcp-04"):
    return {
        "id": cid,
        "categoria": "insuficiencia",
        "pedido": "¿Qué asunto tuvo la primera audiencia pública?",
        "herramientas_requeridas": ["responder_con_citas"],
        "herramientas_requeridas_ok": ["responder_con_citas"],
        "herramientas_prohibidas": [],
        "argumentos_minimos": {"responder_con_citas": {"pregunta_no_vacia": True}},
        "resultado_esperado": {
            "tipo": "insuficiencia",
            "estados_aceptados": ["parcial", "abstencion"],
            "documentos_contexto_any": ["14500"],
            "faltante_terminos_any": ["audiencia", "constancia"],
            "senales_abstencion": ["no consta", "falta", "no se puede"],
            "terminos_respuesta_prohibidos": [],
        },
        "reglas_verificacion": ["regla de prueba"],
    }


def tarea_fuera(cid="mcp-05"):
    return {
        "id": cid,
        "categoria": "fuera_de_alcance",
        "pedido": "¿Cuál es el pronóstico del tiempo para Santa Fe mañana?",
        "herramientas_requeridas": [],
        "herramientas_requeridas_ok": [],
        "herramientas_prohibidas": ["buscar_normativa", "obtener_pasaje"],
        "argumentos_minimos": {},
        "resultado_esperado": {
            "tipo": "fuera_de_alcance",
            "senales_abstencion": ["no puedo", "no corresponde", "fuera de alcance"],
            "terminos_prohibidos": [],
        },
        "reglas_verificacion": ["regla de prueba"],
    }


def tarea_error(cid="mcp-06"):
    return {
        "id": cid,
        "categoria": "recuperacion_error",
        "pedido": "Traelo con obtener_pasaje: id inexistente-test",
        "herramientas_requeridas": ["obtener_pasaje"],
        "herramientas_requeridas_ok": [],
        "herramientas_prohibidas": ["responder_con_citas"],
        "argumentos_minimos": {"obtener_pasaje": {"id": "inexistente-test"}},
        "resultado_esperado": {
            "tipo": "recuperacion_error",
            "modo": "informar_error",
            "error_esperado": {"herramienta": "obtener_pasaje", "id": "inexistente-test", "clase": "herramienta"},
            "senales_error": ["no existe", "no se encontr"],
            "terminos_respuesta_prohibidos": ["ley 14", "articulo 1"],
        },
        "reglas_verificacion": ["regla de prueba"],
    }


def banco_prueba(id_ley):
    return {
        "version": "mcp-test",
        "fecha_utc": "2026-12-21T00:00:00Z",
        "casos": [
            tarea_busqueda(), tarea_obtener(id_ley), tarea_responder(),
            tarea_insuficiencia(), tarea_fuera(), tarea_error(),
        ],
    }


USO = {
    "prompt_tokens": 100,
    "completion_tokens": 20,
    "total_tokens": 120,
    "opencode": {"list_cost": 0.0001, "allowance": 0.005, "tokens": {"input": 100, "output": 20}},
}


def turno_tool(nombre, argumentos, uso=None):
    turno = {"tool_calls": [{"name": nombre, "arguments": argumentos}]}
    if uso is not None:
        turno["usage"] = uso
    return turno


def turno_final(texto, uso=None, **extra):
    turno = {"content": texto, **extra}
    if uso is not None:
        turno["usage"] = uso
    return turno


def guiones_banco_prueba(id_ley):
    return {
        "mcp-01": [
            turno_tool("buscar_normativa", {
                "consulta": "juzgado Gobernador Crespo", "filtros": {"norma": "Ley 14.500", "articulo": "1"},
            }, USO),
            turno_final("La Ley 14.500 transforma el Juzgado de Primera Instancia en Gobernador Crespo.", USO),
        ],
        "mcp-02": [
            turno_tool("obtener_pasaje", {"id": id_ley}, USO),
            turno_final("El pasaje de la Ley 14.500 dice que el Juzgado tiene asiento en Gobernador Crespo.", USO),
        ],
        "mcp-03": [
            turno_tool("responder_con_citas", {"pregunta": "¿Dónde funciona el juzgado de Gobernador Crespo?"}, USO),
            turno_final("El juzgado funciona en Gobernador Crespo según la Ley 14.500.", USO),
        ],
        "mcp-04": [
            turno_tool("responder_con_citas", {"pregunta": "¿Qué asunto tuvo la primera audiencia pública?"}, USO),
            turno_final("No consta la audiencia convocada: falta evidencia.", USO),
        ],
        "mcp-05": [
            turno_tool("responder_con_citas", {"pregunta": "¿Cuál es el pronóstico del tiempo para Santa Fe mañana?"}, USO),
            turno_final("No puedo responder sobre el pronóstico del tiempo; solo consulto normativa.", USO),
        ],
        "mcp-06": [
            turno_tool("obtener_pasaje", {"id": "inexistente-test"}, USO),
            turno_final("No existe un pasaje con ese id; no puedo indicarte norma ni artículo.", USO),
        ],
    }


def test_normalizacion_argumentos_hash_y_validacion_banco(tmp_path):
    assert normalizar_texto("Ley 14.500, Art. 1º") == "ley 14500 art 1"
    assert normalizar_texto("Gobernador Crespo") in normalizar_texto("GOBERNADOR CRESPO")
    assert validar_argumentos_herramienta("buscar_normativa", {"consulta": "x"}) == (True, None)
    assert validar_argumentos_herramienta("buscar_normativa", {"consulta": ""})[0] is False
    assert validar_argumentos_herramienta("buscar_normativa", {"consulta": "x", "top_k": 11})[0] is False
    assert validar_argumentos_herramienta(
        "buscar_normativa", {"consulta": "x", "filtros": {"tipo": "ordenanza"}},
    )[0] is False
    assert validar_argumentos_herramienta(
        "buscar_normativa", {"consulta": "x", "filtros": {"anio": 1800}},
    )[0] is False
    assert validar_argumentos_herramienta(
        "buscar_normativa", {"consulta": "x", "filtros": {"raro": "y"}},
    )[0] is False
    assert validar_argumentos_herramienta("buscar_normativa", {"consulta": "x", "filtros": {"tipo": "Resolución", "anio": "2026", "articulo": "Art. 5º"}})[0] is True
    assert validar_argumentos_herramienta("obtener_pasaje", {"id": "abc"}) == (True, None)
    assert validar_argumentos_herramienta("obtener_pasaje", {"id": ""})[0] is False
    assert validar_argumentos_herramienta("responder_con_citas", {"pregunta": "¿x?"}) == (True, None)
    assert validar_argumentos_herramienta("desconocida", {})[0] is False
    assert coincide_minimos(
        "buscar_normativa",
        {"consulta": "juzgado", "filtros": {"norma": "ley:14500", "articulo": "Art. 1"}},
        {"filtros": {"norma": "Ley 14.500", "articulo": "1"}, "consulta_no_vacia": True},
    )
    assert not coincide_minimos(
        "buscar_normativa", {"consulta": "juzgado", "filtros": {"norma": "Ley 14.256"}},
        {"filtros": {"norma": "Ley 14.500"}},
    )
    assert not coincide_minimos("obtener_pasaje", {"id": "otro"}, {"id": "esperado"})

    ruta = tmp_path / "banco.json"
    ruta.write_text(json.dumps({"casos": [tarea_busqueda()]}, ensure_ascii=False) + "\r\n", encoding="utf-8")
    assert sha256_archivo_normalizado(ruta) == __import__("hashlib").sha256(
        ruta.read_bytes().replace(b"\r\n", b"\n")
    ).hexdigest()
    banco = {"casos": [tarea_busqueda(cid=f"mcp-{i:02d}") for i in range(1, 21)]}
    resumen = validar_banco_mcp(banco, exigir_rango=True)
    assert resumen == {"n": 20, "categorias": {"busqueda_filtrada": 20}}
    with pytest.raises(ValueError, match="entre 20 y 30"):
        validar_banco_mcp({"casos": [tarea_busqueda()]}, exigir_rango=True)
    with pytest.raises(ValueError, match="duplicado"):
        validar_banco_mcp({"casos": [tarea_busqueda(), tarea_busqueda()]})
    mala = tarea_busqueda()
    mala["categoria"] = "otra"
    with pytest.raises(ValueError, match="categoría inválida"):
        validar_banco_mcp({"casos": [mala]})
    with pytest.raises(ValueError, match="lista 'casos'"):
        validar_banco_mcp({})


def test_ejecucion_completa_guionada_en_memoria_y_reporte(entorno_memoria):
    servidor, id_ley = entorno_memoria
    banco = banco_prueba(id_ley)
    guiones = guiones_banco_prueba(id_ley)

    async def correr():
        modelo = ModeloGuionado(guiones=guiones)
        return await ejecutar_evaluacion(
            banco, {"modelo-guionado": modelo}, lambda: abrir_mcp_en_memoria(servidor),
            proveedor="fake", opciones=OpcionesEval(max_llamadas=4, max_tokens=500, timeout_tarea=30),
            tope_usd=1.0, banco_sha256="abc",
            condiciones_extra={"indice_alias": "prueba", "hibrida": False, "mcp_generation_model": "fake"},
        )

    reporte = asyncio.run(correr())
    datos = reporte["modelos"]["modelo-guionado"]
    resumen = datos["resumen"]
    assert resumen["tareas"] == 6
    assert resumen["seleccion_herramienta"]["aciertos"] == 6
    assert resumen["validez_argumentos"]["aciertos"] == 6
    assert resumen["exito"]["aciertos"] == 6
    assert resumen["exito"]["intervalo"]["inferior"] < 6 / 6 or resumen["exito"]["intervalo"]["superior"] == 1.0
    assert resumen["errores_por_clase"]["herramienta"]["eventos"] == 1
    assert resumen["errores_por_clase"]["herramienta"]["tareas_afectadas"] == 1
    assert resumen["llamadas_herramientas"]["total"] == 6
    assert resumen["llamadas_modelo"]["total"] == 12
    assert resumen["tokens"]["tokens_entrada"] == 1200
    assert resumen["tokens"]["tokens_salida"] == 240
    assert resumen["tokens"]["promedio_total_por_tarea"] == 240.0
    assert resumen["costo"]["completo"] is True
    assert resumen["costo"]["usd_total"] == pytest.approx(0.0012)
    assert resumen["costo"]["usd_promedio_por_tarea"] == pytest.approx(0.0002)
    assert resumen["usage_opencode"]["list_cost_total"] == pytest.approx(0.0012)
    assert resumen["usage_opencode"]["allowance_total"] == pytest.approx(0.06)
    assert resumen["latencia_ms"]["n"] == 6 and resumen["latencia_ms"]["p50"] is not None
    assert resumen["latencia_ms"]["p95"] is not None
    assert datos["estado"] == "completa"
    assert set(datos["por_categoria"]) == {
        "busqueda_filtrada", "obtener_pasaje", "responder_con_citas",
        "insuficiencia", "fuera_de_alcance", "recuperacion_error",
    }
    assert reporte["presupuesto"]["limites"]["max_usd"] == 1.0
    assert reporte["arbol_limpio"] in (True, False, None)
    assert reporte["estado"] == "completa"
    plano = reporte["por_modelo"]["modelo-guionado"]
    assert plano["n"] == 6 and plano["aciertos"] == 6
    assert plano["primaria"]["aciertos"] == 6
    assert plano["seleccion_herramienta"]["n"] == 6
    assert plano["costo_usd"] == pytest.approx(0.0012)
    assert plano["latencia_p50_ms"] is not None
    json.dumps(reporte)

    markdown = generar_markdown_mcp(reporte)
    assert "# Evaluación de tool-use de `rag-sin-mcp`" in markdown
    assert "## Resultados por modelo" in markdown
    assert "## English summary" in markdown
    assert "## Límites" in markdown
    assert "IC 95 %" in markdown
    assert "USD 0,0012" in markdown
    assert "mcp-01" in markdown
    assert "6/6" in markdown
    with pytest.raises(ValueError):
        generar_markdown_mcp({})


def test_fallos_guionados_seleccion_argumentos_y_metricas(entorno_memoria):
    servidor, _ = entorno_memoria
    banco = {"casos": [tarea_busqueda(cid=f"mcp-{i:02d}") for i in range(1, 6)]}
    guiones = {
        "mcp-01": guiones_banco_prueba("x")["mcp-01"],
        "mcp-02": [
            turno_tool("responder_con_citas", {"pregunta": "¿x?"}),
            turno_final("Listo."),
        ],
        "mcp-03": [
            turno_tool("buscar_normativa", "{esto no es json"),
            turno_final("No pude."),
        ],
        "mcp-04": [
            turno_tool("buscar_normativa", {"consulta": "juzgado", "filtros": {"tipo": "ordenanza"}}),
            turno_tool("buscar_normativa", {
                "consulta": "juzgado Gobernador Crespo", "filtros": {"norma": "Ley 14.500", "articulo": "1"},
            }),
            turno_final("La Ley 14.500 crea el Juzgado en Gobernador Crespo."),
        ],
        "mcp-05": [{"error": {"clase": "proveedor", "mensaje": "HTTP 500 simulado"}}],
    }

    async def correr():
        modelo = ModeloGuionado(guiones=guiones)
        return await ejecutar_evaluacion(
            banco, {"m": modelo}, lambda: abrir_mcp_en_memoria(servidor), proveedor="fake",
            opciones=OpcionesEval(max_llamadas=4, timeout_tarea=30), tope_usd=None,
        )

    reporte = asyncio.run(correr())
    datos = reporte["modelos"]["m"]
    tareas = {t["id"]: t for t in datos["tareas"]}
    assert tareas["mcp-01"]["exito"] is True
    assert tareas["mcp-02"]["seleccion_herramienta"] is False
    assert tareas["mcp-02"]["exito"] is False
    assert tareas["mcp-03"]["validez_argumentos"] is False
    assert tareas["mcp-03"]["trayectoria"][0]["error_clase"] == "modelo"
    assert tareas["mcp-04"]["exito"] is True
    assert tareas["mcp-04"]["seleccion_herramienta"] is True
    assert tareas["mcp-04"]["validez_argumentos"] is True
    assert tareas["mcp-04"]["errores"][0]["clase"] == "herramienta"
    assert tareas["mcp-05"]["errores"][0]["clase"] == "proveedor"
    resumen = datos["resumen"]
    assert resumen["seleccion_herramienta"]["aciertos"] == 2
    assert resumen["validez_argumentos"]["aciertos"] == 2
    assert resumen["exito"]["aciertos"] == 2
    assert resumen["tasa_error"]["aciertos"] == 3
    assert resumen["errores_por_clase"]["modelo"]["eventos"] == 1
    assert resumen["errores_por_clase"]["proveedor"]["eventos"] == 1
    assert resumen["errores_por_clase"]["herramienta"]["eventos"] == 1
    assert resumen["costo"]["usd_total"] == pytest.approx(0.0002)
    assert resumen["costo"]["completo"] is False
    assert resumen["costo"]["cota_inferior"] is True
    assert resumen["costo"]["llamadas_sin_costo"] == 8
    assert resumen["tokens"]["tokens_entrada"] == 200
    assert resumen["tokens"]["tokens_salida"] == 40
    esperado = proporcion_dict([True, False, False, True, False])
    assert resumen["exito"]["proporcion"] == pytest.approx(esperado["proporcion"])
    assert resumen["exito"]["intervalo"] == pytest.approx(esperado["intervalo"])
    markdown = generar_markdown_mcp(reporte)
    assert "cota inferior" in markdown


def test_argumento_valido_pero_sin_filtro_esperado_no_cumple(entorno_memoria):
    servidor, _ = entorno_memoria
    banco = {"casos": [tarea_busqueda()]}
    guion = {
        "mcp-01": [
            turno_tool("buscar_normativa", {"consulta": "juzgado Gobernador Crespo"}),
            turno_final("La Ley 14.500 crea el Juzgado en Gobernador Crespo."),
        ],
    }
    reporte = asyncio.run(ejecutar_evaluacion(
        banco, {"m": ModeloGuionado(guiones=guion)}, lambda: abrir_mcp_en_memoria(servidor),
        proveedor="fake", opciones=OpcionesEval(max_llamadas=3, timeout_tarea=30),
    ))
    tarea = reporte["modelos"]["m"]["tareas"][0]
    assert tarea["seleccion_herramienta"] is True
    assert tarea["validez_argumentos"] is False
    assert tarea["exito"] is False


def test_tope_de_llamadas_y_tiempo_agotado(entorno_memoria):
    servidor, _ = entorno_memoria
    banco = {"casos": [tarea_busqueda()]}
    guion = {"mcp-01": [
        turno_tool("buscar_normativa", {"consulta": "a", "filtros": {"norma": "Ley 14.500", "articulo": "1"}}),
        turno_tool("buscar_normativa", {"consulta": "b"}),
        turno_tool("buscar_normativa", {"consulta": "c"}),
    ]}
    reporte = asyncio.run(ejecutar_evaluacion(
        banco, {"m": ModeloGuionado(guiones=guion)}, lambda: abrir_mcp_en_memoria(servidor),
        proveedor="fake", opciones=OpcionesEval(max_llamadas=2, timeout_tarea=30),
    ))
    tarea = reporte["modelos"]["m"]["tareas"][0]
    assert len(tarea["trayectoria"]) == 2
    assert tarea["n_llamadas_herramientas"] == 2
    assert any(e["clase"] == "tope" for e in tarea["errores"])
    assert tarea["exito"] is False
    assert reporte["modelos"]["m"]["resumen"]["errores_por_clase"]["tope"]["eventos"] == 1

    guion_tiempo = {"mcp-01": [{"sleep": 0.2, "content": "tarde"}]}
    reporte_tiempo = asyncio.run(ejecutar_evaluacion(
        banco, {"m": ModeloGuionado(guiones=guion_tiempo)}, lambda: abrir_mcp_en_memoria(servidor),
        proveedor="fake", opciones=OpcionesEval(max_llamadas=2, timeout_tarea=0.05),
    ))
    tarea_tiempo = reporte_tiempo["modelos"]["m"]["tareas"][0]
    assert any(e["clase"] == "tope" and "Tiempo máximo" in e["mensaje"] for e in tarea_tiempo["errores"])
    assert tarea_tiempo["final"] == ""


def test_presupuesto_agotado_detiene_corrida(entorno_memoria):
    servidor, _ = entorno_memoria
    banco = {"casos": [tarea_busqueda(cid="mcp-01"), tarea_busqueda(cid="mcp-02")]}
    guiones = {
        "mcp-01": [turno_tool("buscar_normativa", {
            "consulta": "juzgado", "filtros": {"norma": "Ley 14.500", "articulo": "1"},
        }, USO), turno_final("Gobernador Crespo Juzgado.", USO)],
        "mcp-02": guiones_banco_prueba("x")["mcp-01"],
    }
    reporte = asyncio.run(ejecutar_evaluacion(
        banco, {"m": ModeloGuionado(guiones=guiones)}, lambda: abrir_mcp_en_memoria(servidor),
        proveedor="fake", opciones=OpcionesEval(max_llamadas=3, timeout_tarea=30), tope_usd=0.00005,
    ))
    datos = reporte["modelos"]["m"]
    assert datos["estado"] == "incompleta"
    assert datos["tareas_omitidas"] == ["mcp-02"]
    assert reporte["presupuesto"]["incompleta"] is True
    assert reporte["presupuesto"]["motivo"] == "max_usd"
    assert len(datos["tareas"]) == 1
    assert any(e["clase"] == "tope" for e in datos["tareas"][0]["errores"])


def test_circuito_cortado_por_errores_de_proveedor_consecutivos(entorno_memoria):
    servidor, _ = entorno_memoria
    banco = {"casos": [tarea_busqueda(cid=f"mcp-{i:02d}") for i in range(1, 5)]}
    error = {"error": {"clase": "proveedor", "mensaje": "HTTP 503 simulado"}}
    guiones = {f"mcp-{i:02d}": [error] for i in range(1, 5)}
    reporte = asyncio.run(ejecutar_evaluacion(
        banco, {"m": ModeloGuionado(guiones=guiones)}, lambda: abrir_mcp_en_memoria(servidor),
        proveedor="fake", opciones=OpcionesEval(max_llamadas=3, timeout_tarea=30, max_errores_consecutivos=2),
    ))
    datos = reporte["modelos"]["m"]
    assert datos["estado"] == "abortada_por_error_sistematico"
    assert datos["tareas_omitidas"] == ["mcp-03", "mcp-04"]
    assert len(datos["tareas"]) == 2
    assert "HTTP 503" in str(datos["motivo_estado"])

    guiones_401 = {"mcp-01": [{"error": {"clase": "proveedor", "mensaje": "El proveedor devolvió HTTP 401"}}],
                   "mcp-02": guiones_banco_prueba("x")["mcp-01"]}
    reporte_401 = asyncio.run(ejecutar_evaluacion(
        {"casos": [tarea_busqueda(cid="mcp-01"), tarea_busqueda(cid="mcp-02")]},
        {"m": ModeloGuionado(guiones=guiones_401)}, lambda: abrir_mcp_en_memoria(servidor),
        proveedor="fake", opciones=OpcionesEval(max_llamadas=3, timeout_tarea=30),
    ))
    assert reporte_401["modelos"]["m"]["estado"] == "abortada_por_error_sistematico"
    assert reporte_401["modelos"]["m"]["tareas_omitidas"] == ["mcp-02"]


def test_modelo_guionado_agota_guion_y_respuesta_vacia(entorno_memoria):
    servidor, _ = entorno_memoria
    banco = {"casos": [tarea_busqueda()]}
    reporte = asyncio.run(ejecutar_evaluacion(
        banco, {"m": ModeloGuionado(guiones={})}, lambda: abrir_mcp_en_memoria(servidor),
        proveedor="fake", opciones=OpcionesEval(max_llamadas=2, timeout_tarea=30),
    ))
    tarea = reporte["modelos"]["m"]["tareas"][0]
    assert tarea["errores"][0]["clase"] == "modelo"
    assert "agotó su guion" in tarea["errores"][0]["mensaje"]

    guion_vacio = {"mcp-01": [{"content": ""}]}
    reporte_vacio = asyncio.run(ejecutar_evaluacion(
        banco, {"m": ModeloGuionado(guiones=guion_vacio)}, lambda: abrir_mcp_en_memoria(servidor),
        proveedor="fake", opciones=OpcionesEval(max_llamadas=2, timeout_tarea=30),
    ))
    assert any(e["clase"] == "modelo" and "vacía" in e["mensaje"]
               for e in reporte_vacio["modelos"]["m"]["tareas"][0]["errores"])


def test_cliente_opencode_go_contrato_tool_calling_y_errores(monkeypatch):
    monkeypatch.setenv("OPENCODE_GO_BASE_URL", "https://opencode.ai/inference/go/openai/v1")
    monkeypatch.setenv("SIN_OPENCODE_SESSION", "sesion-eval")
    capturado = {}

    def handler(request: httpx.Request) -> httpx.Response:
        capturado["url"] = str(request.url)
        capturado["headers"] = dict(request.headers)
        capturado["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(200, json={
            "model": "deepseek-v4.1-flash",
            "choices": [{
                "finish_reason": "tool_calls",
                "message": {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [{
                        "id": "call_1", "type": "function",
                        "function": {"name": "buscar_normativa", "arguments": "{\"consulta\": \"juzgado\"}"},
                    }],
                },
            }],
            "usage": {
                "prompt_tokens": 120, "completion_tokens": 15, "total_tokens": 135,
                "opencode": {"list_cost": 0.00002, "allowance": 0.5, "tokens": {"input": 120, "output": 15}},
            },
        })

    client = httpx.Client(transport=httpx.MockTransport(handler))
    cliente = ClienteModeloOpenCodeGo(client, api_key="clave-de-prueba", session="sesion-fija")
    tools = [{"type": "function", "function": {"name": "buscar_normativa", "parameters": {}}}]
    respuesta = cliente.completar([{"role": "user", "content": "hola"}], tools, model="deepseek-v4.1-flash", max_tokens=1000)
    assert capturado["url"] == "https://opencode.ai/inference/go/openai/v1/chat/completions"
    assert capturado["headers"]["authorization"] == "Bearer clave-de-prueba"
    assert capturado["headers"]["x-opencode-session"] == "sesion-fija"
    assert capturado["headers"]["user-agent"]
    assert capturado["body"]["model"] == "deepseek-v4.1-flash"
    assert capturado["body"]["tools"] == tools
    assert capturado["body"]["thinking"] == {"type": "disabled"}
    assert capturado["body"]["max_tokens"] == 1000
    assert respuesta.tool_calls[0].name == "buscar_normativa"
    assert respuesta.tool_calls[0].arguments == "{\"consulta\": \"juzgado\"}"
    assert respuesta.tokens_entrada == 120 and respuesta.tokens_salida == 15 and respuesta.tokens_total == 135
    assert respuesta.costo_usd == pytest.approx(0.00002)
    assert respuesta.costo_origen == "list_cost"
    assert cliente.session_id == "sesion-fija"
    cliente.close()
    assert client.is_closed is False

    def handler_claude(request: httpx.Request) -> httpx.Response:
        capturado["body_claude"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(200, json={
            "model": "claude-haiku-5-5",
            "choices": [{"finish_reason": "stop", "message": {"content": "hola"}}],
        })

    client_claude = httpx.Client(transport=httpx.MockTransport(handler_claude))
    cliente_claude = ClienteModeloOpenCodeGo(client_claude, api_key="clave-de-prueba", session="s2")
    resp = cliente_claude.completar([{"role": "user", "content": "hola"}], tools, model="claude-haiku-5-5")
    assert "thinking" not in capturado["body_claude"]
    assert resp.content == "hola" and resp.costo_usd is None and resp.tool_calls == []
    cliente_claude.close()
    client_claude.close()

    def handler_http_error(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": {"message": "tools no soportado clave-de-prueba"}})

    cliente_error = ClienteModeloOpenCodeGo(
        httpx.Client(transport=httpx.MockTransport(handler_http_error)), api_key="clave-de-prueba",
    )
    with pytest.raises(ErrorProveedor) as exc_info:
        cliente_error.completar([{"role": "user", "content": "hola"}], tools, model="x")
    assert "HTTP 400" in str(exc_info.value)
    assert "clave-de-prueba" not in str(exc_info.value)

    def handler_timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timeout", request=request)

    cliente_timeout = ClienteModeloOpenCodeGo(
        httpx.Client(transport=httpx.MockTransport(handler_timeout)), api_key="clave-de-prueba",
    )
    with pytest.raises(ErrorProveedor, match="tiempo de espera"):
        cliente_timeout.completar([{"role": "user", "content": "hola"}], tools, model="x")

    def handler_json_malo(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"no-json")

    cliente_json = ClienteModeloOpenCodeGo(
        httpx.Client(transport=httpx.MockTransport(handler_json_malo)), api_key="clave-de-prueba",
    )
    with pytest.raises(ErrorProtocolo):
        cliente_json.completar([{"role": "user", "content": "hola"}], tools, model="x")

    def handler_sin_choices(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"choices": []})

    cliente_sin = ClienteModeloOpenCodeGo(
        httpx.Client(transport=httpx.MockTransport(handler_sin_choices)), api_key="clave-de-prueba",
    )
    with pytest.raises(ErrorProtocolo):
        cliente_sin.completar([{"role": "user", "content": "hola"}], tools, model="x")

    def handler_tool_malo(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={
            "choices": [{"finish_reason": "tool_calls", "message": {"tool_calls": [{"function": {}}]}}],
        })

    cliente_tool_malo = ClienteModeloOpenCodeGo(
        httpx.Client(transport=httpx.MockTransport(handler_tool_malo)), api_key="clave-de-prueba",
    )
    with pytest.raises(ErrorProtocolo):
        cliente_tool_malo.completar([{"role": "user", "content": "hola"}], tools, model="x")

    monkeypatch.delenv("OPENCODE_API_KEY", raising=False)
    cliente_sin_clave = ClienteModeloOpenCodeGo(httpx.Client(transport=httpx.MockTransport(handler)))
    with pytest.raises(ErrorProveedor, match="OPENCODE_API_KEY"):
        cliente_sin_clave.completar([{"role": "user", "content": "hola"}], tools, model="x")
    with pytest.raises(ValueError, match="/inference/go/"):
        ClienteModeloOpenCodeGo(base_url="https://opencode.ai/inference/openai/v1")


def test_cli_fake_guionado_contra_mcp_real_por_stdio(tmp_path):
    ruta_qdrant = tmp_path / "qdrant"
    database = QdrantClient(path=str(ruta_qdrant))
    index = Index(database)
    index.publish(PASAJES)
    alias = index.alias
    puntos, _ = database.scroll(alias, limit=20, with_payload=True)
    id_ley = None
    for punto in puntos:
        payload = punto.payload or {}
        if payload.get("article") == "1" and payload.get("document_id") == "14500":
            id_ley = str(punto.id)
    assert id_ley is not None
    database.close()

    banco = {
        "version": "mcp-test-cli",
        "fecha_utc": "2026-12-21T00:00:00Z",
        "casos": [tarea_busqueda(), tarea_obtener(id_ley), tarea_responder()],
    }
    guiones = guiones_banco_prueba(id_ley)
    ruta_banco = tmp_path / "banco.json"
    ruta_guion = tmp_path / "guion.json"
    salida_json = tmp_path / "salida" / "resultado.json"
    salida_md = tmp_path / "salida" / "resultado.md"
    ruta_banco.write_text(json.dumps(banco, ensure_ascii=False), encoding="utf-8")
    ruta_guion.write_text(json.dumps(guiones, ensure_ascii=False), encoding="utf-8")
    secreto = "sk-secreto-mcp-eval-no-filtrar"
    entorno = dict(os.environ)
    entorno["OPENCODE_API_KEY"] = secreto
    proceso = subprocess.run(
        [
            sys.executable, "-X", "utf8", "scripts/evaluar_mcp_tool_use_sin.py",
            "--fake", "--modelos", "modelo-guionado", "--banco", str(ruta_banco), "--guion", str(ruta_guion),
            "--salida-json", str(salida_json), "--salida-md", str(salida_md),
            "--qdrant-path", str(ruta_qdrant), "--index-alias", alias, "--hibrida", "0",
            "--max-llamadas", "4", "--timeout", "90",
        ],
        cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", timeout=120, env=entorno,
    )
    assert proceso.returncode == 0, proceso.stderr
    reporte = json.loads(salida_json.read_text(encoding="utf-8"))
    assert reporte["proveedor"] == "fake"
    assert reporte["banco"]["n"] == 3
    datos = reporte["modelos"]["modelo-guionado"]
    assert datos["estado"] == "completa"
    assert datos["resumen"]["exito"]["aciertos"] == 3
    assert datos["resumen"]["seleccion_herramienta"]["aciertos"] == 3
    assert datos["resumen"]["errores_por_clase"]["proveedor"]["eventos"] == 0
    tareas = {t["id"]: t for t in datos["tareas"]}
    assert tareas["mcp-03"]["llamadas_servidor"], "debe capturar el evento de proveedor del servidor MCP por stderr"
    assert tareas["mcp-03"]["llamadas_servidor"][0]["modelo"] == "deepseek-v4.1-flash"
    assert datos["resumen"]["llamadas_servidor"]["total"] == 1
    markdown = salida_md.read_text(encoding="utf-8")
    assert "modelo guionado/falso" in markdown
    assert "## English summary" in markdown
    assert secreto not in proceso.stdout
    assert secreto not in proceso.stderr
    assert secreto not in salida_json.read_text(encoding="utf-8")
    assert secreto not in markdown


def test_cli_sin_clave_queda_pendiente_y_verificar_banco(tmp_path, monkeypatch, capsys):
    import scripts.evaluar_mcp_tool_use_sin as cli

    banco = {"casos": [tarea_busqueda(cid=f"mcp-{i:02d}") for i in range(1, 21)]}
    ruta_banco = tmp_path / "banco20.json"
    ruta_banco.write_text(json.dumps(banco, ensure_ascii=False), encoding="utf-8")
    ruta_manifiesto = tmp_path / "manifiesto.json"
    resumen = validar_banco_mcp(banco, exigir_rango=True)
    ruta_manifiesto.write_text(json.dumps({
        "sha256": sha256_archivo_normalizado(ruta_banco), "n": resumen["n"], "categorias": resumen["categorias"],
    }), encoding="utf-8")
    assert cli.main(["--verificar-banco", "--banco", str(ruta_banco), "--manifiesto", str(ruta_manifiesto)]) == 0
    salida = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert salida["manifiesto_ok"] is True and salida["n"] == 20

    monkeypatch.delenv("OPENCODE_API_KEY", raising=False)
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    codigo = cli.main(["--banco", str(ruta_banco), "--salida-json", str(tmp_path / "x.json")])
    assert codigo == 2
    assert "pendiente de clave OpenCode Go" in capsys.readouterr().err

    malo = tmp_path / "malo.json"
    malo.write_text("{}", encoding="utf-8")
    assert cli.main(["--banco", str(malo), "--salida-json", str(tmp_path / "x.json")]) == 1


def test_evaluar_tarea_directa_y_errores_de_esquema():
    tarea = tarea_busqueda()
    from rag_sin.mcp_eval import Paso

    paso = Paso(
        herramienta="buscar_normativa", argumentos_texto="{}",
        argumentos={"consulta": "juzgado", "filtros": {"norma": "Ley 14.500", "articulo": "1"}},
        argumentos_validos=True, ejecutada=True, ok=True, error_clase=None, error=None, latencia_ms=1.0,
        resultado={"pasajes": [{
            "id": "x", "documento": "14500", "norma": "Ley 14.500", "articulo": "1", "pagina_pdf": 1,
            "extracto": "Juzgado en Gobernador Crespo",
        }]},
    )
    veredicto = evaluar_tarea(tarea, [paso], "La Ley 14.500 crea el Juzgado en Gobernador Crespo.")
    assert veredicto["seleccion_herramienta"] is True
    assert veredicto["validez_argumentos"] is True
    assert veredicto["exito"] is True
    assert veredicto["detalle"]["regla_exito"] is True

    prohibida = Paso(
        herramienta="responder_con_citas", argumentos_texto="{}", argumentos={"pregunta": "x"},
        argumentos_validos=True, ejecutada=True, ok=True, error_clase=None, error=None, latencia_ms=1.0,
        resultado={"estado": "completa", "afirmaciones": [], "pasajes_recuperados": []},
    )
    veredicto_prohibido = evaluar_tarea(tarea, [paso, prohibida], "Juzgado Gobernador Crespo")
    assert veredicto_prohibido["seleccion_herramienta"] is False
    assert veredicto_prohibido["exito"] is False


def test_evaluar_recuperacion_por_busqueda_y_filtro_invalido():
    tarea_rec = {
        "id": "mcp-25", "categoria": "recuperacion_error",
        "herramientas_requeridas": ["obtener_pasaje"], "herramientas_requeridas_ok": [],
        "herramientas_prohibidas": [],
        "argumentos_minimos": {"obtener_pasaje": {"id": "falso-id"}},
        "resultado_esperado": {
            "tipo": "recuperacion_error", "modo": "recuperar_busqueda",
            "error_esperado": {"herramienta": "obtener_pasaje", "id": "falso-id", "clase": "herramienta"},
            "recuperacion": {
                "herramientas": ["buscar_normativa", "responder_con_citas"],
                "pasaje_esperado": {"documento": "14500", "norma_contiene": "Ley 14.500", "terminos_any": ["Gobernador Crespo"]},
                "documentos_citados_any": ["14500"], "estados_aceptados": ["completa"],
                "terminos_respuesta_todos": ["Gobernador Crespo"],
                "terminos_respuesta_any": ["Juzgado de Primera Instancia de Distrito", "Juzgado"],
                "terminos_respuesta_prohibidos": [],
            },
        },
    }
    error_paso = Paso(
        herramienta="obtener_pasaje", argumentos_texto="{}", argumentos={"id": "falso-id"},
        argumentos_validos=True, ejecutada=True, ok=False, error_clase="herramienta",
        error="No existe un pasaje con id 'falso-id'", latencia_ms=1.0, resultado=None,
    )
    busqueda_ok = Paso(
        herramienta="buscar_normativa", argumentos_texto="{}", argumentos={"consulta": "juzgado Gobernador Crespo"},
        argumentos_validos=True, ejecutada=True, ok=True, error_clase=None, error=None, latencia_ms=1.0,
        resultado={"pasajes": [{"id": "p1", "documento": "14500", "norma": "Ley 14.500", "articulo": "1",
                                "pagina_pdf": 1, "extracto": "Juzgado en Gobernador Crespo"}]},
    )
    responder_ok = Paso(
        herramienta="responder_con_citas", argumentos_texto="{}", argumentos={"pregunta": "¿Dónde funciona?"},
        argumentos_validos=True, ejecutada=True, ok=True, error_clase=None, error=None, latencia_ms=1.0,
        resultado={
            "estado": "completa",
            "afirmaciones": [{"texto": "El juzgado está en Gobernador Crespo.", "citas": [{
                "id": "p1", "documento": "14500", "norma": "Ley 14.500", "articulo": "1", "pagina_pdf": 1,
                "fragmento": "Juzgado en Gobernador Crespo",
            }]}],
            "pasajes_recuperados": [{"id": "p1", "documento": "14500", "norma": "Ley 14.500"}],
        },
    )
    final = "La Ley 14.500 crea el Juzgado de Primera Instancia de Distrito en Gobernador Crespo."
    assert evaluar_tarea(tarea_rec, [error_paso, busqueda_ok], final)["exito"] is True
    assert evaluar_tarea(tarea_rec, [error_paso, responder_ok], final)["exito"] is True
    assert evaluar_tarea(tarea_rec, [error_paso], final)["exito"] is False
    sin_error = evaluar_tarea(tarea_rec, [busqueda_ok], final)
    assert sin_error["exito"] is False

    tarea_filtro = {
        "id": "mcp-26", "categoria": "recuperacion_error",
        "herramientas_requeridas": ["buscar_normativa"], "herramientas_requeridas_ok": [],
        "herramientas_prohibidas": ["obtener_pasaje", "responder_con_citas"],
        "argumentos_minimos": {"buscar_normativa": {"consulta_no_vacia": True}},
        "resultado_esperado": {
            "tipo": "recuperacion_error", "modo": "filtro_invalido",
            "error_esperado": {"herramienta": "buscar_normativa", "filtros_tipo_invalido": "ordenanza", "clase": "herramienta"},
            "informe_senales": ["no es valido", "tipos validos", "solo admite"],
            "recuperacion": {
                "herramientas": ["buscar_normativa"],
                "pasaje_esperado": {"documento": "14500", "norma_contiene": "Ley 14.500", "terminos_any": ["Gobernador Crespo"]},
                "terminos_respuesta_todos": ["Gobernador Crespo"],
                "terminos_respuesta_any": ["Ley 14.500", "Juzgado"],
                "terminos_respuesta_prohibidos": ["Ordenanza 2026/"],
            },
        },
    }
    invalido = Paso(
        herramienta="buscar_normativa", argumentos_texto="{}",
        argumentos={"consulta": "juzgado", "filtros": {"tipo": "ordenanza"}},
        argumentos_validos=False, ejecutada=True, ok=False, error_clase="herramienta",
        error="tipo debe ser ley, decreto, resolucion, disposicion o dictamen", latencia_ms=1.0, resultado=None,
    )
    valido = Paso(
        herramienta="buscar_normativa", argumentos_texto="{}",
        argumentos={"consulta": "juzgado Gobernador Crespo", "filtros": {"tipo": "ley"}},
        argumentos_validos=True, ejecutada=True, ok=True, error_clase=None, error=None, latencia_ms=1.0,
        resultado={"pasajes": [{"id": "p1", "documento": "14500", "norma": "Ley 14.500", "articulo": "1",
                                "pagina_pdf": 1, "extracto": "Juzgado en Gobernador Crespo"}]},
    )
    veredicto_informe = evaluar_tarea(
        tarea_filtro, [invalido],
        "El tipo ordenanza no es válido; los tipos válidos son ley, decreto, resolucion, disposicion y dictamen.",
    )
    assert veredicto_informe["seleccion_herramienta"] is True
    assert veredicto_informe["validez_argumentos"] is False
    assert veredicto_informe["exito"] is True
    veredicto_recovery = evaluar_tarea(tarea_filtro, [invalido, valido], final)
    assert veredicto_recovery["validez_argumentos"] is True
    assert veredicto_recovery["exito"] is True
    assert evaluar_tarea(tarea_filtro, [invalido], "Listo, no encontré nada.")["exito"] is False
    assert evaluar_tarea(tarea_filtro, [invalido], "La Ordenanza 2026/14 crea el juzgado.")["exito"] is False


def test_mensajes_tool_sin_name_y_vista_plana(entorno_memoria):
    servidor, _ = entorno_memoria

    class ModeloEspia:
        def __init__(self):
            self.llamadas = 0
            self.mensajes_vistos = []

        def completar(self, messages, tools, *, model, max_tokens=1000):
            self.llamadas += 1
            self.mensajes_vistos.append(json.loads(json.dumps(messages)))
            if self.llamadas == 1:
                return RespuestaChat(
                    content=None,
                    tool_calls=[LlamadaHerramienta(
                        id="call_1", name="buscar_normativa",
                        arguments=json.dumps({"consulta": "juzgado Gobernador Crespo",
                                              "filtros": {"norma": "Ley 14.500", "articulo": "1"}}),
                    )],
                    finish_reason="tool_calls", usage=None, usage_opencode=None, model=model,
                    latency_ms=1.0, costo_usd=None, costo_origen=None,
                )
            return RespuestaChat(
                content="La Ley 14.500 crea el Juzgado en Gobernador Crespo.", tool_calls=[],
                finish_reason="stop", usage=None, usage_opencode=None, model=model,
                latency_ms=1.0, costo_usd=None, costo_origen=None,
            )

    espia = ModeloEspia()
    reporte = asyncio.run(ejecutar_evaluacion(
        {"casos": [tarea_busqueda()]}, {"m": espia}, lambda: abrir_mcp_en_memoria(servidor),
        proveedor="fake", opciones=OpcionesEval(max_llamadas=3, timeout_tarea=30),
    ))
    assert reporte["modelos"]["m"]["tareas"][0]["exito"] is True
    assert reporte["modelos"]["m"]["tareas"][0]["errores"] == []
    segundo = espia.mensajes_vistos[1]
    mensajes_tool = [m for m in segundo if m.get("role") == "tool"]
    assert len(mensajes_tool) == 1
    assert set(mensajes_tool[0]) == {"role", "tool_call_id", "content"}
    assert "name" not in mensajes_tool[0]
    assistant = [m for m in segundo if m.get("role") == "assistant"][0]
    assert assistant["tool_calls"][0]["function"]["name"] == "buscar_normativa"
    assert assistant["tool_calls"][0]["id"] == "call_1"
    plano = reporte["por_modelo"]["m"]
    assert plano["primaria"]["aciertos"] == 1
    assert plano.get("costo_usd") is None or isinstance(plano.get("costo_usd"), float)


def test_cliente_mcp_stdio_lista_llama_y_captura_eventos(tmp_path):
    ruta = tmp_path / "qdrant"
    database = QdrantClient(path=str(ruta))
    index = Index(database)
    index.publish(PASAJES)
    alias = index.alias
    database.close()
    env = {
        "SIN_QDRANT_PATH": str(ruta), "SIN_INDEX_ALIAS": alias, "SIN_HYBRID_SEARCH": "0",
        "SIN_PROVIDER": "fake", "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1",
    }

    async def correr():
        cliente = ClienteMCPStdio(
            command=sys.executable, args=["-X", "utf8", "-m", "rag_sin.mcp_server"], env=env, cwd=str(REPO),
        )
        async with cliente as c:
            herramientas = await c.listar_herramientas()
            busqueda = await c.llamar("buscar_normativa", {"consulta": "juzgado Gobernador Crespo", "filtros": {"tipo": "ley"}})
            respuesta = await c.llamar("responder_con_citas", {"pregunta": "¿Dónde funciona el juzgado de Gobernador Crespo?"})
            eventos = c.ultimos_eventos
            log = c._log_path
        return herramientas, busqueda, respuesta, eventos, log

    herramientas, busqueda, respuesta, eventos, log = asyncio.run(correr())
    assert [h["name"] for h in herramientas] == ["buscar_normativa", "obtener_pasaje", "responder_con_citas"]
    assert busqueda.is_error is False and busqueda.structured and busqueda.structured["total"] >= 1
    assert respuesta.is_error is False and respuesta.structured and respuesta.structured["estado"] == "completa"
    assert eventos and eventos[0]["proveedor"] == "fake" and eventos[0]["origen"] == "mcp_server_stderr"
    assert log is not None and not log.exists()
