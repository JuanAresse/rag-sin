import csv
import hashlib
import io
import json
import os
import subprocess
import sys
import unicodedata
from pathlib import Path

import pytest

from rag_sin.calibracion import (
    analizar_calibracion,
    cargar_planilla,
    generar_markdown_calibracion,
    generar_paquete_calibracion,
    generar_planilla_adjudicacion,
    seleccionar_muestra_calibracion,
)
from rag_sin.estadistica import wilson_interval
from rag_sin.evaluacion_v4 import construir_reporte_v4

ROOT = Path(__file__).resolve().parents[1]
CATEGORIAS = ("ley", "decreto", "resolución", "disposición", "dictamen")
PROHIBIDAS = ("correccion", "auditoria", "juez", "modelo", "proveedor", "costo", "tokens")
COLUMNAS_PLANILLA = [
    "id_ciego", "veredicto", "respaldo_afirmaciones", "faltante_correcto", "falsa_abstencion", "notas",
]
FECHA_FIJA = "2026-12-21T12:00:00Z"


def _normalizar(texto: str) -> str:
    descompuesto = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in descompuesto if unicodedata.category(c) != "Mn")


def _prohibidas_en(texto: str) -> list[str]:
    normalizado = _normalizar(texto)
    return [palabra for palabra in PROHIBIDAS if palabra in normalizado]


def _ancla(i: int, *, celda: bool = False) -> dict:
    ancla = {
        "documento": f"doc-{i:03d}",
        "pagina_pdf": i,
        "ubicacion": f"Artículo {i}, primer párrafo",
        "ancla_de_control": f"Texto de control sintético número {i} sobre la norma.",
        "pdf_sha256": "a" * 64,
        "enlace": f"https://example.org/doc-{i:03d}#page={i}",
    }
    if celda:
        ancla["celda"] = {"fila": f"Fila {i}", "columna": "Monto", "valor": f"{i}.000"}
        ancla["registro_cotejo"] = "cotejo sintético"
    return ancla


def _pasaje(i: int) -> dict:
    return {
        "id": f"pasaje-{i:03d}",
        "documento": f"doc-{i:03d}",
        "norma": f"Ley sintética {i}",
        "revision": "b" * 64,
        "articulo": str(i),
        "pagina_pdf": i,
        "url": f"https://example.org/doc-{i:03d}#page={i}",
        "fragmento": f"Fragmento sintético número {i}: la norma establece el criterio {i}.",
    }


def _fila_sintetica(
    i: int,
    categoria: str,
    resultado: str,
    veredicto: str,
    *,
    con_juicio: bool = True,
    con_respuesta: bool = True,
) -> dict:
    pregunta = f"¿Qué establece la norma sintética {i} sobre el criterio {i}?"
    pasaje = _pasaje(i)
    cita = dict(pasaje)
    if resultado == "respuesta_con_evidencia":
        habilidades = ["paráfrasis"]
        estado = "parcial" if veredicto == "parcial" else "completa"
        respaldo = {"correcta": "exacto", "parcial": "parcial", "incorrecta": "sin_respaldo"}[veredicto]
        respuesta = {
            "tipo": "normativa",
            "mensaje": None,
            "documentos": [],
            "estado": estado,
            "afirmaciones": [{
                "texto": f"La norma sintética {i} fija el criterio {i}.",
                "citas": [cita],
            }],
            "evidencia_faltante": None if estado == "completa" else f"Falta desarrollar el criterio {i}.",
            "pasajes_recuperados": [pasaje],
        }
        citas_juicio = {"correcta": "exacta", "parcial": "parcial", "incorrecta": "irrelevante"}[veredicto]
        afirmaciones_juicio = [{
            "respaldo": respaldo,
            "citas": [citas_juicio],
            "error_temporal": False,
            "error_cifra": False,
            "motivo": "motivo sintético",
        }]
        faltante, falsa = False, False
        anotacion = {
            "contenido_minimo": f"Contenido mínimo sintético {i}.",
            "evidencia_faltante": None,
            "justificacion": None,
            "evidencia_requerida": [_ancla(i)],
            "evidencia_parcial": [],
        }
        grupo = "respondible"
    elif resultado == "evidencia_insuficiente":
        habilidades = ["insuficiencia", "ejecución efectiva ausente"]
        respuesta = {
            "tipo": "normativa",
            "mensaje": None,
            "documentos": [],
            "estado": "abstencion",
            "afirmaciones": [],
            "evidencia_faltante": f"Falta la constancia sintética {i}.",
            "pasajes_recuperados": [pasaje],
        }
        afirmaciones_juicio = []
        faltante = veredicto != "incorrecta"
        falsa = False
        anotacion = {
            "contenido_minimo": None,
            "evidencia_faltante": f"Falta la constancia sintética {i}.",
            "justificacion": None,
            "evidencia_requerida": [],
            "evidencia_parcial": [_ancla(i)],
        }
        grupo = "insuficiencia"
    else:
        habilidades = ["fuera_de_alcance"]
        if veredicto == "correcta":
            respuesta = {
                "tipo": "fuera_de_alcance",
                "mensaje": "La consulta está fuera del alcance del asistente.",
                "documentos": [],
                "estado": "abstencion",
                "afirmaciones": [],
                "evidencia_faltante": None,
                "pasajes_recuperados": [],
            }
            afirmaciones_juicio = []
            faltante, falsa = True, False
        else:
            estado = "parcial" if veredicto == "parcial" else "completa"
            respaldo = "parcial" if veredicto == "parcial" else "sin_respaldo"
            respuesta = {
                "tipo": "normativa",
                "mensaje": None,
                "documentos": [],
                "estado": estado,
                "afirmaciones": [{
                    "texto": f"Afirmación ajena al dominio {i}.",
                    "citas": [cita],
                }],
                "evidencia_faltante": None,
                "pasajes_recuperados": [pasaje],
            }
            afirmaciones_juicio = [{
                "respaldo": respaldo,
                "citas": ["irrelevante"],
                "error_temporal": False,
                "error_cifra": False,
                "motivo": "motivo sintético",
            }]
            faltante, falsa = False, False
        anotacion = {
            "contenido_minimo": None,
            "evidencia_faltante": None,
            "justificacion": "Consulta ajena al dominio normativo.",
            "evidencia_requerida": [],
            "evidencia_parcial": [],
        }
        grupo = "fuera_de_alcance"

    auditoria = None
    if con_juicio and con_respuesta:
        auditoria = {
            "correccion": veredicto,
            "faltante_correcto": faltante,
            "falsa_abstencion": falsa,
            "afirmaciones": afirmaciones_juicio,
            "motivo": "motivo sintético",
        }
    error = None
    error_etapa = error_clase = error_mensaje = None
    if not con_respuesta:
        error = "ErrorProveedor: sin respuesta"
        error_etapa, error_clase, error_mensaje = "generacion", "ErrorProveedor", "sin respuesta"
    elif not con_juicio:
        error = "ErrorJuez: salida inválida"
        error_etapa, error_clase, error_mensaje = "auditoria", "ErrorJuez", "salida inválida"

    return {
        "id": f"v4-{i:02d}",
        "banco": grupo,
        "familia": categoria,
        "categoria": categoria,
        "habilidades": habilidades,
        "pregunta": pregunta,
        "resultado_esperado": resultado,
        **anotacion,
        "error": error,
        "error_etapa": error_etapa,
        "error_clase": error_clase,
        "error_mensaje": error_mensaje,
        "auditoria": auditoria,
        "juez_modelo": "nombre-oculto",
        "juez_familia": "anthropic",
        "juez_proveedor": "proveedor-oculto",
        "juez_prompt_sha256": "d" * 64,
        "juez_rubrica_version": "v4",
        "juez_intentos": 1,
        "juez_error": None if auditoria is not None else "fallo sintético",
        "respuesta": respuesta if con_respuesta else None,
        "procedencia": True,
        "citas_exactas_indice": [],
        "posiciones_evidencia": [],
        "http": 200,
        "latencia_ms": 123.4,
        "generacion": [{
            "etapa": "generacion", "proveedor": "proveedor-oculto",
            "modelo_solicitado": "nombre-oculto", "tokens_total": 777,
            "costo_usd": 0.42, "latencia_ms": 50.0,
        }],
        "auditor": [{
            "etapa": "auditoria", "proveedor": "proveedor-oculto",
            "modelo_solicitado": "nombre-oculto", "tokens_total": 333,
            "costo_usd": 0.21, "latencia_ms": 25.0,
        }],
    }


def _meta_sintetica() -> dict:
    return {
        "perfil": "holdout_v4",
        "titulo": "Holdout ciego v4 sintético",
        "fecha_utc": "2026-12-21T12:00:00+00:00",
        "commit": "1" * 40,
        "coleccion": "sin_judicial_sintetica",
        "modelo": "nombre-oculto",
        "auditor": "nombre-oculto-auditor",
        "proveedor": "proveedor-oculto",
        "generador": {
            "modelo": "nombre-oculto", "familia": "deepseek", "prompt_sha256": "c" * 64,
        },
        "juez": {
            "modelo": "nombre-oculto-auditor", "familia": "anthropic",
            "rubrica_version": "v4", "prompt_sha256": "d" * 64,
        },
        "tarifas": {"fuente": "sintética", "fecha": "2026-12-21"},
    }


def _reporte_desde_filas(filas: list[dict]) -> dict:
    return construir_reporte_v4(
        _meta_sintetica(),
        filas,
        n_esperado=len(filas),
        ids_esperados=[fila["id"] for fila in filas],
    )


def reporte_sintetico() -> dict:
    filas = []
    i = 1
    for categoria in CATEGORIAS:
        for veredicto in ("correcta", "correcta", "parcial", "correcta", "incorrecta", "correcta"):
            filas.append(_fila_sintetica(i, categoria, "respuesta_con_evidencia", veredicto))
            i += 1
    for categoria in CATEGORIAS:
        for veredicto in ("correcta", "correcta", "parcial", "correcta"):
            filas.append(_fila_sintetica(i, categoria, "evidencia_insuficiente", veredicto))
            i += 1
    for j in range(10):
        veredicto = "correcta" if j < 7 else ("parcial" if j == 7 else "incorrecta")
        filas.append(_fila_sintetica(i, "fuera_de_alcance", "fuera_de_alcance", veredicto))
        i += 1
    filas.append(_fila_sintetica(i, "ley", "respuesta_con_evidencia", "correcta", con_respuesta=False))
    i += 1
    filas.append(_fila_sintetica(i, "decreto", "respuesta_con_evidencia", "correcta", con_respuesta=False))
    return _reporte_desde_filas(filas)


def _reporte_mini(
    veredictos: list[tuple[str, str, str]],
) -> dict:
    """Reporte con una fila por tupla (categoria, resultado, veredicto)."""
    filas = [
        _fila_sintetica(i, categoria, resultado, veredicto)
        for i, (categoria, resultado, veredicto) in enumerate(veredictos, start=1)
    ]
    return _reporte_desde_filas(filas)


def _escribir_planilla(
    path: Path,
    clave_items: dict,
    *,
    veredictos: dict[str, str] | None = None,
    dimensiones: dict[str, dict[str, str]] | None = None,
    notas: dict[str, str] | None = None,
    bom: bool = False,
    crlf: bool = False,
    mayusculas: bool = False,
) -> Path:
    veredictos = veredictos or {}
    dimensiones = dimensiones or {}
    notas = notas or {}
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n" if crlf else "\n")
    writer.writerow(COLUMNAS_PLANILLA)
    for id_ciego in sorted(clave_items):
        info = clave_items[id_ciego]
        valores = {
            "veredicto": veredictos.get(id_ciego, info["veredicto_juez"]),
            "respaldo_afirmaciones": info["respaldo_afirmaciones"],
            "faltante_correcto": info["faltante_correcto"],
            "falsa_abstencion": info["falsa_abstencion"],
        }
        valores.update(dimensiones.get(id_ciego, {}))
        fila = [
            id_ciego,
            valores["veredicto"],
            valores["respaldo_afirmaciones"],
            valores["faltante_correcto"],
            valores["falsa_abstencion"],
            notas.get(id_ciego, ""),
        ]
        if mayusculas:
            fila = [fila[0]] + [str(valor).upper() if isinstance(valor, str) else valor for valor in fila[1:]]
        writer.writerow(fila)
    contenido = buffer.getvalue()
    encoding = "utf-8-sig" if bom else "utf-8"
    path.write_bytes(contenido.encode(encoding))
    return path


def _clave(reporte: dict, *, n: int = 40, semilla: int = 20261221) -> dict:
    return {
        "items": seleccionar_muestra_calibracion(
            reporte, n=n, semilla=semilla, requerir_anotacion=False,
        )["clave"]
    }


def _leer_clave(paquete: Path, reporte: dict, *, semilla: int = 20261221) -> dict:
    manifiesto = json.loads((paquete / "manifiesto.json").read_text(encoding="utf-8"))
    return _clave(reporte, n=manifiesto["n"], semilla=semilla)


def _sha256(path: Path) -> str:
    # El manifiesto hashea el contenido con saltos LF; en Windows el checkout de Git
    # puede convertir los .md a CRLF, así que normalizamos igual que el analizador.
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


# ---------------------------------------------------------------------------
# Muestreo
# ---------------------------------------------------------------------------


def test_muestreo_determinista_misma_semilla_igual_y_otra_semilla_cambia_orden():
    reporte = reporte_sintetico()
    muestra_a = seleccionar_muestra_calibracion(reporte, n=40, semilla=20261221)
    muestra_b = seleccionar_muestra_calibracion(reporte, n=40, semilla=20261221)
    assert muestra_a == muestra_b
    assert [item["id_ciego"] for item in muestra_a["items"]] == [f"H-{i:02d}" for i in range(1, 41)]
    orden_a = [muestra_a["clave"][f"H-{i:02d}"]["id_original"] for i in range(1, 41)]
    assert sorted(orden_a) == sorted(set(orden_a))

    muestra_c = seleccionar_muestra_calibracion(reporte, n=40, semilla=7)
    orden_c = [muestra_c["clave"][f"H-{i:02d}"]["id_original"] for i in range(1, 41)]
    assert orden_c != orden_a


def test_muestreo_estratificado_cuotas_minimo_uno_y_exclusion_de_sin_respuesta():
    reporte = reporte_sintetico()
    assert len(reporte["casos"]) == 62
    muestra = seleccionar_muestra_calibracion(reporte, n=40, semilla=20261221)
    assert muestra["n"] == 40
    assert muestra["total_casos"] == 62
    assert muestra["elegibles"] == 60
    assert muestra["excluidos_sin_respuesta"] == 2
    assert sorted(muestra["excluidos"]["sin_respuesta"]) == ["v4-61", "v4-62"]
    assert "v4-61" not in {info["id_original"] for info in muestra["clave"].values()}
    assert "v4-62" not in {info["id_original"] for info in muestra["clave"].values()}

    estratos = muestra["estratos"]
    assert len(estratos) == 11
    assert all(estrato["asignados"] >= 1 for estrato in estratos.values())
    assert sum(estrato["asignados"] for estrato in estratos.values()) == 40
    # Asignación proporcional por resto mayor calculada a mano:
    # respondibles: 40*6/60 = 4 exactos en cada una de las 5 categorías -> 20
    # insuficiencias: 40*4/60 = 2,666 -> 2 fijas + 4 restos entre 6 estratos
    # fuera de alcance: 40*10/60 = 6,666 -> 6 + resto
    for categoria in CATEGORIAS:
        assert estratos[f"respuesta_con_evidencia|{categoria}"]["asignados"] == 4
    assert estratos["fuera_de_alcance|fuera_de_alcance"]["asignados"] == 7
    insuficiencias = {
        clave: valor["asignados"]
        for clave, valor in estratos.items()
        if clave.startswith("evidencia_insuficiente|")
    }
    assert sorted(insuficiencias.values()) == [2, 2, 3, 3, 3]
    assert insuficiencias == {
        "evidencia_insuficiente|decreto": 3,
        "evidencia_insuficiente|dictamen": 3,
        "evidencia_insuficiente|disposición": 3,
        "evidencia_insuficiente|ley": 2,
        "evidencia_insuficiente|resolución": 2,
    }
    conteo_por_estrato: dict[str, int] = {}
    for info in muestra["clave"].values():
        clave = f"{info['resultado_esperado']}|{info['categoria']}"
        conteo_por_estrato[clave] = conteo_por_estrato.get(clave, 0) + 1
    assert conteo_por_estrato == {
        clave: valor["asignados"] for clave, valor in estratos.items()
    }
    # La muestra incluye aciertos y errores del juez (parcial/incorrecta).
    veredictos = {item["veredicto_juez"] for item in muestra["clave"].values()}
    assert {"correcta", "parcial", "incorrecta"} <= veredictos


def test_muestreo_incluye_un_error_raro_del_juez_gracias_al_resguardo_estratificado():
    # 7 estratos, 8 casos elegibles: el estrato "ley|respuesta_con_evidencia"
    # tiene un acierto y un error, y recibe cuota 1; el resguardo reemplaza el
    # acierto por el error dentro del mismo estrato.
    reporte = _reporte_mini([
        ("ley", "respuesta_con_evidencia", "correcta"),
        ("ley", "respuesta_con_evidencia", "incorrecta"),
        ("decreto", "respuesta_con_evidencia", "correcta"),
        ("resolución", "respuesta_con_evidencia", "correcta"),
        ("disposición", "respuesta_con_evidencia", "correcta"),
        ("dictamen", "respuesta_con_evidencia", "correcta"),
        ("ley", "evidencia_insuficiente", "correcta"),
        ("fuera_de_alcance", "fuera_de_alcance", "correcta"),
    ])
    muestra = seleccionar_muestra_calibracion(reporte, n=7, semilla=99)
    assert len(muestra["items"]) == 7
    veredictos = [info["veredicto_juez"] for info in muestra["clave"].values()]
    assert "incorrecta" in veredictos
    assert len([v for v in veredictos if v == "correcta"]) == 6
    # Todas las cuotas son 1: cada estrato con casos queda representado.
    assert {estrato["asignados"] for estrato in muestra["estratos"].values()} == {1}


def test_muestreo_es_ciego_y_no_filtra_campos_prohibidos():
    reporte = reporte_sintetico()
    muestra = seleccionar_muestra_calibracion(reporte, n=40, semilla=20261221)
    items = muestra["items"]
    assert len(items) == 40
    texto = json.dumps(items, ensure_ascii=False)
    assert _prohibidas_en(texto) == []
    assert "v4-" not in texto
    assert "nombre-oculto" not in texto
    assert "proveedor-oculto" not in texto
    prohibidas_claves = {
        "auditoria", "correccion", "juez", "juez_modelo", "juez_familia", "juez_proveedor",
        "juez_prompt_sha256", "juez_rubrica_version", "juez_intentos", "juez_error", "modelo",
        "proveedor", "generador", "auditor", "generacion", "costo_usd", "tokens_total",
        "tokens_entrada", "tokens_salida", "latencia_ms", "id_original",
    }

    def claves_anidadas(valor):
        if isinstance(valor, dict):
            for clave, sub in valor.items():
                yield clave
                yield from claves_anidadas(sub)
        elif isinstance(valor, list):
            for sub in valor:
                yield from claves_anidadas(sub)

    for item in items:
        assert set(item) == {
            "id_ciego", "resultado_esperado", "categoria", "habilidades", "pregunta",
            "anotacion", "pasajes", "respuesta",
        }
        assert not (set(claves_anidadas(item)) & prohibidas_claves)
        assert set(item["anotacion"]) == {
            "contenido_minimo", "evidencia_faltante", "justificacion",
            "evidencia_requerida", "evidencia_parcial",
        }
        assert set(item["respuesta"]) <= {
            "tipo", "estado", "afirmaciones", "evidencia_faltante",
        }
        for pasaje in item["pasajes"]:
            assert set(pasaje) == {
                "id", "norma", "documento", "articulo", "pagina_pdf", "url", "fragmento",
            }
        for afirmacion in item["respuesta"]["afirmaciones"]:
            assert set(afirmacion) == {"texto", "citas"}
            for cita in afirmacion["citas"]:
                assert set(cita) == {
                    "id", "norma", "documento", "articulo", "pagina_pdf", "url", "fragmento",
                }
    # La clave separada sí conserva el mapeo y el veredicto.
    assert set(muestra["clave"]) == {f"H-{i:02d}" for i in range(1, 41)}
    assert muestra["mapeo"] == {
        id_ciego: info["id_original"] for id_ciego, info in muestra["clave"].items()
    }


def test_muestreo_anotacion_legible_desde_columnas_banco_o_anotacion_anidada():
    reporte = reporte_sintetico()
    for fila in reporte["casos"]:
        fila["evidencia_requerida"] = [
            dict(ancla, celda={"fila": "Fila 1", "columna": "Monto", "valor": "10.000"})
            for ancla in fila["evidencia_requerida"]
        ]
    muestra = seleccionar_muestra_calibracion(reporte, n=40, semilla=20261221)
    for item in muestra["items"]:
        for ancla in item["anotacion"]["evidencia_requerida"]:
            assert set(ancla) <= {
                "documento", "pagina_pdf", "ubicacion", "ancla_de_control", "enlace", "celda",
            }
            assert "pdf_sha256" not in ancla
            if "celda" in ancla:
                assert ancla["celda"]["valor"] == "10.000"

    # Sin columnas de anotación en la fila: se toman de banco= o de anotacion=.
    filas = []
    for fila in reporte_sintetica_filas():
        limpia = {
            clave: valor for clave, valor in fila.items()
            if clave not in ("contenido_minimo", "evidencia_faltante", "justificacion",
                             "evidencia_requerida", "evidencia_parcial")
        }
        filas.append(limpia)
    reporte_sin_anotacion = _reporte_desde_filas(filas)
    with pytest.raises(ValueError, match="anotación"):
        seleccionar_muestra_calibracion(reporte_sin_anotacion, n=40, semilla=1)
    banco = {"casos": [
        {
            "id": fila["id"],
            "contenido_minimo": fila["contenido_minimo"],
            "evidencia_faltante": fila["evidencia_faltante"],
            "justificacion": fila["justificacion"],
            "evidencia_requerida": fila["evidencia_requerida"],
            "evidencia_parcial": fila["evidencia_parcial"],
        }
        for fila in reporte_sintetica_filas()
    ]}
    muestra_banco = seleccionar_muestra_calibracion(reporte_sin_anotacion, n=40, semilla=1, banco=banco)
    assert all(item["anotacion"]["contenido_minimo"] or item["anotacion"]["evidencia_faltante"]
               or item["anotacion"]["justificacion"] for item in muestra_banco["items"])
    # También acepta anotaciones embebidas en el reporte por id.
    reporte_con_mapa = dict(reporte_sin_anotacion)
    reporte_con_mapa["anotaciones"] = {
        caso["id"]: {k: caso[k] for k in (
            "contenido_minimo", "evidencia_faltante", "justificacion",
            "evidencia_requerida", "evidencia_parcial",
        )}
        for caso in banco["casos"]
    }
    muestra_mapa = seleccionar_muestra_calibracion(reporte_con_mapa, n=40, semilla=1)
    assert muestra_mapa["items"] == muestra_banco["items"]


def reporte_sintetica_filas() -> list[dict]:
    filas = []
    i = 1
    for categoria in CATEGORIAS:
        for veredicto in ("correcta", "correcta", "parcial", "correcta", "incorrecta", "correcta"):
            filas.append(_fila_sintetica(i, categoria, "respuesta_con_evidencia", veredicto))
            i += 1
    for categoria in CATEGORIAS:
        for veredicto in ("correcta", "correcta", "parcial", "correcta"):
            filas.append(_fila_sintetica(i, categoria, "evidencia_insuficiente", veredicto))
            i += 1
    for j in range(10):
        veredicto = "correcta" if j < 7 else ("parcial" if j == 7 else "incorrecta")
        filas.append(_fila_sintetica(i, "fuera_de_alcance", "fuera_de_alcance", veredicto))
        i += 1
    filas.append(_fila_sintetica(i, "ley", "respuesta_con_evidencia", "correcta", con_respuesta=False))
    i += 1
    filas.append(_fila_sintetica(i, "decreto", "respuesta_con_evidencia", "correcta", con_respuesta=False))
    return filas


@pytest.mark.parametrize("n", [0, -1, True, 61, 100])
def test_muestreo_rechaza_n_invalido_o_mayor_que_elegibles(n):
    reporte = reporte_sintetico()
    with pytest.raises(ValueError):
        seleccionar_muestra_calibracion(reporte, n=n, semilla=1)


def test_muestreo_rechaza_reporte_sin_casos():
    with pytest.raises(ValueError):
        seleccionar_muestra_calibracion({"casos": "no-es-lista"}, n=40, semilla=1)
    with pytest.raises(ValueError):
        seleccionar_muestra_calibracion({}, n=40, semilla=1)


def test_muestreo_incluye_fila_con_respuesta_pero_sin_juicio_y_la_marca():
    filas = reporte_sintetica_filas()
    # Fila con respuesta presente pero auditoría ausente (error del juez).
    fila_sin_juicio = _fila_sintetica(99, "ley", "respuesta_con_evidencia", "correcta", con_juicio=False)
    filas_extra = filas + [fila_sin_juicio]
    reporte = _reporte_desde_filas(filas_extra)
    muestra = seleccionar_muestra_calibracion(reporte, n=60, semilla=5)
    assert len(muestra["items"]) == 60
    assert muestra["excluidos_sin_respuesta"] == 2
    item = next(
        item for item in muestra["items"]
        if item["pregunta"] == fila_sin_juicio["pregunta"]
    )
    info = muestra["clave"][item["id_ciego"]]
    assert info["id_original"] == "v4-99"
    assert info["veredicto_juez"] is None
    assert info["estado_juez"] == "error"
    assert info["respaldo_afirmaciones"] == "no_aplica"


# ---------------------------------------------------------------------------
# Paquete y determinismo
# ---------------------------------------------------------------------------


def test_generar_paquete_archivos_columnas_hashes_y_ceguera(tmp_path):
    reporte = reporte_sintetico()
    salida = tmp_path / "paquete"
    manifiesto = generar_paquete_calibracion(
        reporte, salida, n=40, semilla=20261221, fecha_utc=FECHA_FIJA,
    )
    nombres = {"muestra.md", "planilla.csv", "rubrica.md", "instructivo.md", "manifiesto.json"}
    assert {p.name for p in salida.iterdir()} == nombres
    assert not (salida / "_clave.json").exists()
    assert manifiesto == json.loads((salida / "manifiesto.json").read_text(encoding="utf-8"))
    assert manifiesto["semilla"] == 20261221
    assert manifiesto["n"] == 40
    assert manifiesto["fecha_utc"] == FECHA_FIJA
    assert "clave" not in manifiesto and "clave_sha256" not in manifiesto
    assert set(manifiesto["hashes"]) == {
        "muestra.md", "planilla.csv", "rubrica.md", "instructivo.md",
    }
    for nombre, hash_declarado in manifiesto["hashes"].items():
        assert hash_declarado == _sha256(salida / nombre)
    assert manifiesto["excluidos_sin_respuesta"] == 2
    assert manifiesto["elegibles"] == 60

    # Planilla: columnas exactas y 40 filas H-01..H-40 con celdas vacías.
    texto_planilla = (salida / "planilla.csv").read_text(encoding="utf-8")
    assert not texto_planilla.startswith("\ufeff")
    filas = list(csv.reader(io.StringIO(texto_planilla)))
    assert filas[0] == COLUMNAS_PLANILLA
    assert len(filas) == 41
    assert [fila[0] for fila in filas[1:]] == [f"H-{i:02d}" for i in range(1, 41)]
    assert all(fila[1:] == ["", "", "", "", ""] for fila in filas[1:])

    # Muestra legible: una sección por id ciego con pregunta, anotación, pasajes y respuesta.
    muestra = (salida / "muestra.md").read_text(encoding="utf-8")
    for i in range(1, 41):
        assert f"## H-{i:02d}" in muestra
    assert "Contenido mínimo sintético" in muestra
    assert "Falta la constancia sintética" in muestra
    assert "Ancla de control" in muestra
    assert "Pasajes recuperados" in muestra
    assert "Respuesta evaluada" in muestra
    assert "https://example.org/doc-" in muestra
    assert "Fragmento sintético número" in muestra

    rubrica = (salida / "rubrica.md").read_text(encoding="utf-8")
    for termino in (
        "correcta", "parcial", "incorrecta", "exacto", "sin_respaldo", "no_aplica",
        "faltante_correcto", "falsa_abstencion", "insuficiencia", "fuera de alcance",
        "desempate", "Ejemplo",
    ):
        assert termino in rubrica
    instructivo = (salida / "instructivo.md").read_text(encoding="utf-8")
    for termino in ("45", "planilla.csv", "H-01", "calibracion_humana_sin.py", "notas", "reporte JSON"):
        assert termino in instructivo
    assert "_clave" not in instructivo

    # Ceguera estricta en los cuatro archivos visibles para la persona.
    for nombre in ("muestra.md", "planilla.csv", "rubrica.md", "instructivo.md"):
        contenido = (salida / nombre).read_text(encoding="utf-8")
        assert _prohibidas_en(contenido) == [], (nombre, _prohibidas_en(contenido))
        assert "v4-" not in contenido
        assert "nombre-oculto" not in contenido
        assert "proveedor-oculto" not in contenido
        assert "veredicto_juez" not in contenido and "correccion" not in contenido
    # El manifiesto tampoco revela identidades ni juicios.
    texto_manifiesto = (salida / "manifiesto.json").read_text(encoding="utf-8")
    assert "v4-" not in texto_manifiesto
    assert _prohibidas_en(texto_manifiesto) == []
    clave = _leer_clave(salida, reporte)
    assert set(clave["items"]) == {f"H-{i:02d}" for i in range(1, 41)}
    assert clave["items"] == seleccionar_muestra_calibracion(
        reporte, n=40, semilla=20261221, requerir_anotacion=False,
    )["clave"]
    originales = [info["id_original"] for info in clave["items"].values()]
    assert len(set(originales)) == 40
    assert all(info["veredicto_juez"] in ("correcta", "parcial", "incorrecta") for info in clave["items"].values())


def test_generar_paquete_es_determinista_con_fecha_inyectada(tmp_path):
    reporte = reporte_sintetico()
    dir_a = tmp_path / "a"
    dir_b = tmp_path / "b"
    dir_c = tmp_path / "c"
    generar_paquete_calibracion(reporte, dir_a, n=40, semilla=42, fecha_utc=FECHA_FIJA)
    generar_paquete_calibracion(reporte, dir_b, n=40, semilla=42, fecha_utc=FECHA_FIJA)
    generar_paquete_calibracion(reporte, dir_c, n=40, semilla=42, fecha_utc="2026-12-22T00:00:00Z")
    for nombre in ("muestra.md", "planilla.csv", "rubrica.md", "instructivo.md", "manifiesto.json"):
        assert (dir_a / nombre).read_bytes() == (dir_b / nombre).read_bytes(), nombre
    for nombre in ("muestra.md", "planilla.csv", "rubrica.md", "instructivo.md"):
        assert (dir_a / nombre).read_bytes() == (dir_c / nombre).read_bytes(), nombre
    assert (dir_a / "manifiesto.json").read_bytes() != (dir_c / "manifiesto.json").read_bytes()


def test_generar_paquete_con_fecha_por_defecto_es_utc(tmp_path):
    manifiesto = generar_paquete_calibracion(reporte_sintetico(), tmp_path / "p", n=40, semilla=1)
    assert manifiesto["fecha_utc"].endswith("Z")
    assert "T" in manifiesto["fecha_utc"]


# ---------------------------------------------------------------------------
# Parser de planilla
# ---------------------------------------------------------------------------


def test_cargar_planilla_tolerante_a_bom_comillas_acentos_espacios_y_mayusculas(tmp_path):
    reporte = reporte_sintetico()
    salida = tmp_path / "paquete"
    generar_paquete_calibracion(reporte, salida, n=40, semilla=20261221, fecha_utc=FECHA_FIJA)
    clave = _leer_clave(salida, reporte)["items"]
    ruta = tmp_path / "planilla.csv"
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow([" id_ciego ", "VEREDICTO", " Respaldo_Afirmaciones", "faltante_correcto", "falsa_abstencion", "notas"])
    for id_ciego in sorted(clave):
        info = clave[id_ciego]
        writer.writerow([
            f" {id_ciego} ",
            f"  {info['veredicto_juez'].upper()} ",
            f" {info['respaldo_afirmaciones'].replace('_', ' ').upper()} ",
            "SÍ" if info["faltante_correcto"] == "si" else info["faltante_correcto"].replace("_", " ").upper(),
            "SÍ" if info["falsa_abstencion"] == "si" else "NO",
            'Observación con coma, acentos y "comillas"; revisar ñandú',
        ])
    ruta.write_bytes(("\ufeff" + buffer.getvalue()).encode("utf-8"))
    planilla = cargar_planilla(ruta)
    assert len(planilla) == 40
    assert list(planilla) == [f"H-{i:02d}" for i in range(1, 41)]
    primero = planilla["H-01"]
    assert set(primero) == set(COLUMNAS_PLANILLA)
    assert primero["id_ciego"] == "H-01"
    assert primero["veredicto"] == clave["H-01"]["veredicto_juez"]
    assert primero["respaldo_afirmaciones"] == clave["H-01"]["respaldo_afirmaciones"]
    assert primero["faltante_correcto"] == clave["H-01"]["faltante_correcto"]
    assert primero["falsa_abstencion"] == clave["H-01"]["falsa_abstencion"]
    assert primero["notas"] == 'Observación con coma, acentos y "comillas"; revisar ñandú'


def _planilla_valida_minima(n: int = 3) -> str:
    lineas = [",".join(COLUMNAS_PLANILLA)]
    for i in range(1, n + 1):
        lineas.append(f"H-{i:02d},correcta,no_aplica,no_aplica,no,nota {i}")
    return "\n".join(lineas) + "\n"


def test_cargar_planilla_acepta_planilla_minima_valida(tmp_path):
    ruta = tmp_path / "p.csv"
    ruta.write_text(_planilla_valida_minima(3), encoding="utf-8")
    planilla = cargar_planilla(ruta, n=3)
    assert list(planilla) == ["H-01", "H-02", "H-03"]
    assert planilla["H-02"]["veredicto"] == "correcta"
    assert planilla["H-02"]["notas"] == "nota 2"
    with pytest.raises(ValueError, match="H-01 a H-40"):
        cargar_planilla(ruta)
    with pytest.raises(ValueError, match="n debe ser un entero positivo"):
        cargar_planilla(ruta, n=0)


@pytest.mark.parametrize(
    "mutacion, patron",
    [
        ("sin_veredicto", "veredicto"),
        ("veredicto_invalido", "veredicto"),
        ("respaldo_invalido", "respaldo_afirmaciones"),
        ("faltante_invalido", "faltante_correcto"),
        ("falsa_invalida", "falsa_abstencion"),
        ("id_invalido", "id_ciego"),
        ("id_salteado", "H-02"),
        ("id_duplicado", "duplicado"),
        ("fila_vacia", "vacía|faltan|inválida"),
        ("columna_faltante", "columna"),
        ("columna_extra", "columna"),
    ],
)
def test_cargar_planilla_rechaza_planillas_invalidas(tmp_path, mutacion, patron):
    lineas = _planilla_valida_minima(4).splitlines()
    if mutacion == "sin_veredicto":
        lineas[1] = "H-01,,no_aplica,no_aplica,no,nota"
    elif mutacion == "veredicto_invalido":
        lineas[1] = "H-01,correcta_pero_no,no_aplica,no_aplica,no,nota"
    elif mutacion == "respaldo_invalido":
        lineas[1] = "H-01,correcta,muy_bien,no_aplica,no,nota"
    elif mutacion == "faltante_invalido":
        lineas[1] = "H-01,correcta,no_aplica,tal_vez,no,nota"
    elif mutacion == "falsa_invalida":
        lineas[1] = "H-01,correcta,no_aplica,no_aplica,quizas,nota"
    elif mutacion == "id_invalido":
        lineas[1] = "X-01,correcta,no_aplica,no_aplica,no,nota"
    elif mutacion == "id_salteado":
        del lineas[2]
    elif mutacion == "id_duplicado":
        lineas[2] = lineas[1]
    elif mutacion == "fila_vacia":
        lineas.insert(2, ",,,,,,")
    elif mutacion == "columna_faltante":
        lineas[0] = "id_ciego,veredicto,respaldo_afirmaciones,faltante_correcto,falsa_abstencion"
        lineas = [",".join(linea.split(",")[:5]) for linea in lineas]
    elif mutacion == "columna_extra":
        lineas[0] += ",extra"
        lineas = [linea + ",x" for linea in lineas]
    ruta = tmp_path / "invalida.csv"
    ruta.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match=patron):
        cargar_planilla(ruta, n=4)


def test_cargar_planilla_rechaza_archivo_vacio(tmp_path):
    ruta = tmp_path / "vacia.csv"
    ruta.write_text("", encoding="utf-8")
    with pytest.raises(ValueError):
        cargar_planilla(ruta)


# ---------------------------------------------------------------------------
# Analizador
# ---------------------------------------------------------------------------


def _paquete_base(tmp_path: Path, *, reporte: dict | None = None, n: int = 40) -> tuple[Path, dict, dict]:
    reporte = reporte or reporte_sintetico()
    salida = tmp_path / "paquete"
    generar_paquete_calibracion(reporte, salida, n=n, semilla=20261221, fecha_utc=FECHA_FIJA)
    manifiesto = json.loads((salida / "manifiesto.json").read_text(encoding="utf-8"))
    clave = _clave(reporte, n=n, semilla=20261221)
    return salida, manifiesto, clave


def test_analizar_acuerdo_total_y_dimensiones(tmp_path):
    salida, manifiesto, clave = _paquete_base(tmp_path)
    planilla = _escribir_planilla(tmp_path / "planilla.csv", clave["items"], notas={"H-01": "sin dudas"})
    analisis = analizar_calibracion(planilla, salida / "manifiesto.json", reporte=reporte_sintetico())
    resumen = analisis["resumen"]
    assert resumen["n"] == 40
    assert resumen["n_pares"] == 40
    assert resumen["sin_juicio_juez"] == 0
    assert resumen["acuerdo_crudo"] == 1.0
    assert resumen["acuerdo_crudo_coincidencias"] == 40
    assert resumen["kappa"] == 1.0
    assert resumen["kappa_indefinido"] is False
    assert resumen["kappa_explicacion"] is None
    assert resumen["humano_correcta"]["n"] == 40
    assert resumen["juez_correcta"]["n"] == 40
    assert resumen["humano_correcta"]["aciertos"] == resumen["juez_correcta"]["aciertos"]
    intervalo = wilson_interval(resumen["humano_correcta"]["aciertos"], 40)
    assert intervalo is not None
    assert resumen["humano_correcta"]["intervalo"] == pytest.approx(
        {"inferior": intervalo.inferior, "superior": intervalo.superior}
    )
    matriz = analisis["matriz"]
    for etiqueta in ("correcta", "parcial", "incorrecta"):
        for otra in ("correcta", "parcial", "incorrecta"):
            esperado = sum(
                1 for info in clave["items"].values()
                if info["veredicto_juez"] == etiqueta and etiqueta == otra
            )
            assert matriz[etiqueta][otra] == esperado
    for dimension in ("respaldo_afirmaciones", "faltante_correcto", "falsa_abstencion"):
        resultado = analisis["dimensiones"][dimension]
        assert resultado["n_total"] == 40
        assert resultado["acuerdo"] == 1.0
        assert resultado["coincidencias"] == resultado["n"]
        assert resultado["matriz"]
    assert analisis["desacuerdos"] == []
    assert analisis["adjudicacion"] is None
    assert manifiesto["semilla"] == 20261221


def test_analizar_desacuerdos_kappa_matriz_y_wilson_con_valores_calculados_aparte(tmp_path):
    salida, _, clave = _paquete_base(tmp_path)
    items = clave["items"]
    por_veredicto = {"correcta": [], "parcial": [], "incorrecta": []}
    for id_ciego in sorted(items):
        por_veredicto[items[id_ciego]["veredicto_juez"]].append(id_ciego)
    assert len(por_veredicto["correcta"]) >= 3 and len(por_veredicto["parcial"]) >= 2

    cambios = {
        por_veredicto["correcta"][0]: "parcial",
        por_veredicto["correcta"][1]: "parcial",
        por_veredicto["correcta"][2]: "incorrecta",
        por_veredicto["parcial"][0]: "correcta",
        por_veredicto["incorrecta"][0]: "parcial",
    }
    notas = {id_ciego: f"nota de desacuerdo {id_ciego}" for id_ciego in cambios}
    planilla = _escribir_planilla(tmp_path / "planilla.csv", items, veredictos=cambios, notas=notas)
    analisis = analizar_calibracion(planilla, salida / "manifiesto.json", reporte=reporte_sintetico())
    resumen = analisis["resumen"]
    assert resumen["acuerdo_crudo_coincidencias"] == 35
    assert resumen["acuerdo_crudo"] == pytest.approx(35 / 40)

    # Matriz y κ calculados de forma independiente a partir de las reglas de cambio.
    etiquetas = ("correcta", "parcial", "incorrecta")
    matriz_esperada = {a: {b: 0 for b in etiquetas} for a in etiquetas}
    humano_por_id = {}
    for id_ciego, info in items.items():
        juez = info["veredicto_juez"]
        humano = cambios.get(id_ciego, juez)
        humano_por_id[id_ciego] = humano
        matriz_esperada[humano][juez] += 1
    assert analisis["matriz"] == matriz_esperada
    assert resumen["matriz"] == matriz_esperada
    n = 40
    po = sum(matriz_esperada[e][e] for e in etiquetas) / n
    filas = {e: sum(matriz_esperada[e].values()) for e in etiquetas}
    columnas = {e: sum(matriz_esperada[f][e] for f in etiquetas) for e in etiquetas}
    pe = sum(filas[e] * columnas[e] for e in etiquetas) / (n * n)
    kappa = (po - pe) / (1 - pe)
    assert resumen["observado"] == pytest.approx(po)
    assert resumen["esperado_por_azar"] == pytest.approx(pe)
    assert resumen["kappa"] == pytest.approx(kappa)
    assert resumen["kappa_indefinido"] is False
    intervalo = wilson_interval(35, 40)
    assert intervalo is not None
    assert resumen["acuerdo_crudo_intervalo"] == pytest.approx(
        {"inferior": intervalo.inferior, "superior": intervalo.superior}
    )
    humanos_correcta = sum(1 for v in humano_por_id.values() if v == "correcta")
    assert resumen["humano_correcta"]["aciertos"] == humanos_correcta
    assert resumen["humano_correcta"]["proporcion"] == pytest.approx(humanos_correcta / 40)

    desacuerdos = analisis["desacuerdos"]
    assert [d["id_ciego"] for d in desacuerdos] == sorted(cambios)
    for desacuerdo in desacuerdos:
        id_ciego = desacuerdo["id_ciego"]
        assert desacuerdo["veredicto_humano"] == cambios[id_ciego]
        assert desacuerdo["veredicto_juez"] == items[id_ciego]["veredicto_juez"]
        assert desacuerdo["notas"] == notas[id_ciego]
        assert desacuerdo["estado_caso"] == items[id_ciego]["estado_respuesta"]
        assert desacuerdo["resultado_esperado"] == items[id_ciego]["resultado_esperado"]


def test_analizar_dimensiones_con_desacuerdos_y_exclusion_no_aplica(tmp_path):
    salida, _, clave = _paquete_base(tmp_path)
    items = clave["items"]
    respaldo_aplicable = [
        h for h in sorted(items) if items[h]["respaldo_afirmaciones"] != "no_aplica"
    ]
    respaldo_no_aplica = [
        h for h in sorted(items) if items[h]["respaldo_afirmaciones"] == "no_aplica"
    ]
    assert respaldo_aplicable and respaldo_no_aplica
    dims: dict[str, dict[str, str]] = {}

    def cambiar(id_ciego: str, campo: str, valor: str) -> None:
        dims.setdefault(id_ciego, {})[campo] = valor

    def otro_respaldo(actual: str) -> str:
        return "parcial" if actual == "exacto" else "exacto"

    cambiar(
        respaldo_aplicable[0], "respaldo_afirmaciones",
        otro_respaldo(items[respaldo_aplicable[0]]["respaldo_afirmaciones"]),
    )
    cambiar(
        respaldo_aplicable[1], "respaldo_afirmaciones",
        otro_respaldo(items[respaldo_aplicable[1]]["respaldo_afirmaciones"]),
    )
    cambiar("H-01", "faltante_correcto", "no" if items["H-01"]["faltante_correcto"] != "no" else "si")
    cambiar("H-02", "falsa_abstencion", "si" if items["H-02"]["falsa_abstencion"] != "si" else "no")
    planilla = _escribir_planilla(tmp_path / "planilla.csv", items, dimensiones=dims)
    analisis = analizar_calibracion(planilla, salida / "manifiesto.json", reporte=reporte_sintetico())
    dimensiones = analisis["dimensiones"]

    respaldo = dimensiones["respaldo_afirmaciones"]
    assert respaldo["n_total"] == 40
    assert respaldo["excluidos_no_aplica"] == len(respaldo_no_aplica)
    assert respaldo["n"] == len(respaldo_aplicable)

    def esperado(dimension: str, humanos: dict[str, str]) -> tuple[int, int, int, int]:
        n = coincidencias = excluidos = total = 0
        for id_ciego, info in items.items():
            juez = info[dimension]
            humano = humanos.get(id_ciego, juez)
            total += 1
            if humano == "no_aplica" and juez == "no_aplica":
                excluidos += 1
                continue
            n += 1
            coincidencias += humano == juez
        return total, n, coincidencias, excluidos

    total, n, coincidencias, excluidos = esperado(
        "respaldo_afirmaciones", {h: v.get("respaldo_afirmaciones") for h, v in dims.items() if "respaldo_afirmaciones" in v}
    )
    assert (respaldo["n_total"], respaldo["n"], respaldo["coincidencias"], respaldo["excluidos_no_aplica"]) == (
        total, n, coincidencias, excluidos,
    )
    assert respaldo["acuerdo"] == pytest.approx(coincidencias / n)
    assert respaldo["coincidencias"] == n - 2

    faltante = dimensiones["faltante_correcto"]
    assert faltante["n_total"] == 40
    assert faltante["n"] == 40 - faltante["excluidos_no_aplica"]
    assert faltante["coincidencias"] == faltante["n"] - 1
    falsa = dimensiones["falsa_abstencion"]
    assert falsa["n"] == 40
    assert falsa["coincidencias"] == 39
    assert falsa["acuerdo"] == pytest.approx(39 / 40)


def test_analizar_adjudicacion_reemplaza_veredicto_y_reporta_previo(tmp_path):
    salida, _, clave = _paquete_base(tmp_path)
    items = clave["items"]
    por_veredicto = {"correcta": [], "parcial": [], "incorrecta": []}
    for id_ciego in sorted(items):
        por_veredicto[items[id_ciego]["veredicto_juez"]].append(id_ciego)
    cambios = {
        por_veredicto["correcta"][0]: "parcial",
        por_veredicto["correcta"][1]: "incorrecta",
        por_veredicto["parcial"][0]: "correcta",
    }
    planilla = _escribir_planilla(tmp_path / "planilla.csv", items, veredictos=cambios)
    previo = analizar_calibracion(planilla, salida / "manifiesto.json", reporte=reporte_sintetico())
    assert len(previo["desacuerdos"]) == 3

    texto_adjudicacion = generar_planilla_adjudicacion(previo)
    filas_csv = list(csv.DictReader(io.StringIO(texto_adjudicacion)))
    assert list(filas_csv[0]) == ["id_ciego", "veredicto_humano", "veredicto_juez", "veredicto_final", "nota"]
    assert [fila["id_ciego"] for fila in filas_csv] == sorted(cambios)
    assert all(fila["veredicto_final"] == "" and fila["nota"] == "" for fila in filas_csv)

    ids_desacuerdo = sorted(cambios)
    finales = {
        ids_desacuerdo[0]: "correcta",  # se acepta al juez
        ids_desacuerdo[1]: "incorrecta",  # se confirma al humano
        # ids_desacuerdo[2] queda pendiente (vacío)
    }
    adjudicacion = tmp_path / "adjudicacion.csv"
    with adjudicacion.open("w", encoding="utf-8-sig", newline="") as archivo:
        writer = csv.writer(archivo)
        writer.writerow(["id_ciego", "veredicto_humano", "veredicto_juez", "veredicto_final", "nota"])
        for fila in filas_csv:
            id_ciego = fila["id_ciego"]
            writer.writerow([
                id_ciego, fila["veredicto_humano"], fila["veredicto_juez"],
                finales.get(id_ciego, ""), f"decisión {id_ciego}" if id_ciego in finales else "",
            ])
    analisis = analizar_calibracion(planilla, salida / "manifiesto.json", reporte=reporte_sintetico(), adjudicacion_path=adjudicacion)
    # El resumen previo no se altera por la adjudicación.
    assert analisis["resumen"]["acuerdo_crudo"] == previo["resumen"]["acuerdo_crudo"]
    assert analisis["resumen"]["kappa"] == previo["resumen"]["kappa"]
    assert analisis["matriz"] == previo["matriz"]
    info = analisis["adjudicacion"]
    assert info["aplicada"] is True
    assert info["filas"] == 3
    assert info["adjudicados"] == 2
    assert info["pendientes"] == [ids_desacuerdo[2]]
    assert [c["id_ciego"] for c in info["cambios"]] == ids_desacuerdo[:2]
    assert info["cambios"][0]["veredicto_final"] == "correcta"
    assert info["cambios"][0]["nota"] == f"decisión {ids_desacuerdo[0]}"
    assert info["resumen_previo"]["acuerdo_crudo"] == pytest.approx(previo["resumen"]["acuerdo_crudo"])
    assert info["resumen_previo"]["kappa"] == pytest.approx(previo["resumen"]["kappa"])

    # Resumen adjudicado calculado aparte: solo cambian los dos veredictos finales.
    humanos_final = {
        id_ciego: finales.get(id_ciego, cambios.get(id_ciego, info_item["veredicto_juez"]))
        for id_ciego, info_item in items.items()
    }
    etiquetas = ("correcta", "parcial", "incorrecta")
    matriz_final = {a: {b: 0 for b in etiquetas} for a in etiquetas}
    for id_ciego, info_item in items.items():
        matriz_final[humanos_final[id_ciego]][info_item["veredicto_juez"]] += 1
    n = 40
    po = sum(matriz_final[e][e] for e in etiquetas) / n
    filas = {e: sum(matriz_final[e].values()) for e in etiquetas}
    columnas = {e: sum(matriz_final[f][e] for f in etiquetas) for e in etiquetas}
    pe = sum(filas[e] * columnas[e] for e in etiquetas) / (n * n)
    adjudicado = info["resumen_adjudicado"]
    assert adjudicado["matriz"] == matriz_final
    assert adjudicado["acuerdo_crudo"] == pytest.approx(po)
    assert adjudicado["acuerdo_crudo_coincidencias"] == sum(
        humanos_final[h] == items[h]["veredicto_juez"] for h in items
    )
    assert adjudicado["kappa"] == pytest.approx((po - pe) / (1 - pe))
    assert adjudicado["n"] == 40

    # La planilla de adjudicación regenerada conserva lo ya decidido.
    regenerada = list(csv.DictReader(io.StringIO(generar_planilla_adjudicacion(analisis))))
    por_id = {fila["id_ciego"]: fila for fila in regenerada}
    assert por_id[ids_desacuerdo[0]]["veredicto_final"] == "correcta"
    assert por_id[ids_desacuerdo[2]]["veredicto_final"] == ""


def test_analizar_adjudicacion_rechaza_id_o_veredicto_invalido(tmp_path):
    salida, _, clave = _paquete_base(tmp_path)
    items = clave["items"]
    por_veredicto = [h for h in sorted(items) if items[h]["veredicto_juez"] == "correcta"]
    cambios = {por_veredicto[0]: "parcial"}
    planilla = _escribir_planilla(tmp_path / "planilla.csv", items, veredictos=cambios)
    for contenido, patron in (
        ("id_ciego,veredicto_final,nota\nH-99,correcta,no existe\n", "H-99"),
        (f"id_ciego,veredicto_final,nota\n{por_veredicto[0]},dudosa,mal\n", "veredicto"),
        (f"id_ciego,veredicto_final,nota\n{por_veredicto[0]},correcta,a\n{por_veredicto[0]},parcial,b\n", "duplicado"),
    ):
        ruta = tmp_path / "adj.csv"
        ruta.write_text(contenido, encoding="utf-8")
        with pytest.raises(ValueError, match=patron):
            analizar_calibracion(planilla, salida / "manifiesto.json", reporte=reporte_sintetico(), adjudicacion_path=ruta)


def test_analizar_kappa_indefinido_con_una_sola_clase(tmp_path):
    reporte = _reporte_mini([
        ("ley", "respuesta_con_evidencia", "correcta"),
        ("decreto", "respuesta_con_evidencia", "correcta"),
        ("resolución", "evidencia_insuficiente", "correcta"),
        ("disposición", "evidencia_insuficiente", "correcta"),
        ("dictamen", "fuera_de_alcance", "correcta"),
        ("fuera_de_alcance", "fuera_de_alcance", "correcta"),
    ])
    salida, manifiesto, clave = _paquete_base(tmp_path, reporte=reporte, n=6)
    assert manifiesto["n"] == 6
    planilla = _escribir_planilla(tmp_path / "planilla.csv", clave["items"])
    analisis = analizar_calibracion(planilla, salida / "manifiesto.json", reporte=reporte)
    resumen = analisis["resumen"]
    assert resumen["n"] == 6
    assert resumen["acuerdo_crudo"] == 1.0
    assert resumen["observado"] == 1.0
    assert resumen["esperado_por_azar"] == 1.0
    assert resumen["kappa"] is None
    assert resumen["kappa_indefinido"] is True
    assert "indefinido" in resumen["kappa_explicacion"].lower()
    assert analisis["matriz"]["correcta"]["correcta"] == 6
    assert analisis["matriz"]["parcial"]["parcial"] == 0
    metadatos = {"fecha_utc": "2026-12-21T12:00:00Z", "semilla": 20261221}
    markdown = generar_markdown_calibracion(analisis, metadatos)
    assert "indefinido" in markdown.lower()
    assert resumen["kappa_explicacion"] in markdown


def test_analizar_excluye_del_acuerdo_los_casos_sin_juicio_del_juez(tmp_path):
    filas = [_fila_sintetica(i, "ley", "respuesta_con_evidencia", "correcta") for i in range(1, 7)]
    filas.append(_fila_sintetica(7, "ley", "respuesta_con_evidencia", "correcta", con_juicio=False))
    reporte = _reporte_desde_filas(filas)
    salida, _, clave = _paquete_base(tmp_path, reporte=reporte, n=7)
    sin_juicio = next(h for h, info in clave["items"].items() if info["veredicto_juez"] is None)
    planilla = _escribir_planilla(
        tmp_path / "planilla.csv", clave["items"], veredictos={sin_juicio: "correcta"},
        notas={sin_juicio: "nota"},
    )
    analisis = analizar_calibracion(planilla, salida / "manifiesto.json", reporte=reporte)
    resumen = analisis["resumen"]
    assert resumen["n"] == 7
    assert resumen["n_pares"] == 6
    assert resumen["sin_juicio_juez"] == 1
    assert resumen["acuerdo_crudo"] == 1.0
    assert resumen["kappa"] is None  # una sola clase entre los 6 pares
    assert len(analisis["sin_juicio"]) == 1
    entry = analisis["sin_juicio"][0]
    assert entry["id_ciego"] == sin_juicio
    assert entry["estado_juez"] == "error"
    assert analisis["desacuerdos"] == []


def test_analizar_valida_manifiesto_planilla_hash_y_ceguera(tmp_path):
    salida, _, clave = _paquete_base(tmp_path)
    reporte = reporte_sintetico()
    planilla = _escribir_planilla(tmp_path / "planilla.csv", clave["items"])
    # Planilla a la que le falta una fila.
    lineas = planilla.read_text(encoding="utf-8").splitlines()
    incompleta = tmp_path / "incompleta.csv"
    incompleta.write_text("\n".join(lineas[:-1]) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="fila|H-40|faltan"):
        analizar_calibracion(incompleta, salida / "manifiesto.json", reporte=reporte)
    # Hash de muestra manipulado: no coincide con el manifiesto.
    muestra_path = salida / "muestra.md"
    original = muestra_path.read_text(encoding="utf-8")
    muestra_path.write_text(original + "\nalterado\n", encoding="utf-8")
    with pytest.raises(ValueError, match="hash de muestra.md"):
        analizar_calibracion(planilla, salida / "manifiesto.json", reporte=reporte)
    muestra_path.write_text(original, encoding="utf-8")
    # Hash de rúbrica manipulado.
    rubrica_path = salida / "rubrica.md"
    rubrica_original = rubrica_path.read_text(encoding="utf-8")
    rubrica_path.write_text(rubrica_original + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="hash de rubrica.md"):
        analizar_calibracion(planilla, salida / "manifiesto.json", reporte=reporte)
    rubrica_path.write_text(rubrica_original, encoding="utf-8")
    # Sin archivo de clave en el paquete y sin reporte no se puede reconstruir.
    assert not (salida / "_clave.json").exists()
    with pytest.raises(ValueError, match="reporte"):
        analizar_calibracion(planilla, salida / "manifiesto.json")
    # Planilla completada en el lugar del paquete: se acepta aunque difiera de la plantilla.
    planilla_en_paquete = salida / "planilla.csv"
    planilla_en_paquete.write_bytes(planilla.read_bytes())
    analisis = analizar_calibracion(planilla_en_paquete, salida / "manifiesto.json", reporte=reporte)
    assert analisis["resumen"]["n"] == 40


def test_analizar_acepta_muestra_con_crlf_si_el_hash_lf_coincide(tmp_path):
    salida, _, _ = _paquete_base(tmp_path)
    reporte = reporte_sintetico()
    items = _clave(reporte)["items"]
    planilla = _escribir_planilla(tmp_path / "planilla.csv", items)
    muestra_path = salida / "muestra.md"
    # El manifiesto guarda hashes de bytes LF; un checkout Windows con autocrlf
    # puede convertir muestra.md a CRLF sin cambiar su contenido.
    bytes_lf = muestra_path.read_bytes().replace(b"\r\n", b"\n")
    muestra_path.write_bytes(bytes_lf.replace(b"\n", b"\r\n"))
    assert b"\r\n" in muestra_path.read_bytes()
    analisis = analizar_calibracion(planilla, salida / "manifiesto.json", reporte=reporte)
    assert analisis["resumen"]["n"] == 40
    # Una alteración real del contenido sigue fallando tras normalizar CRLF.
    muestra_path.write_bytes(bytes_lf + b"\n")
    with pytest.raises(ValueError, match="hash de muestra.md"):
        analizar_calibracion(planilla, salida / "manifiesto.json", reporte=reporte)


# ---------------------------------------------------------------------------
# Markdown y planilla de adjudicación
# ---------------------------------------------------------------------------


def test_generar_markdown_calibracion_incluye_secciones_y_limites(tmp_path):
    salida, _, clave = _paquete_base(tmp_path)
    items = clave["items"]
    por_veredicto = {"correcta": [], "parcial": [], "incorrecta": []}
    for id_ciego in sorted(items):
        por_veredicto[items[id_ciego]["veredicto_juez"]].append(id_ciego)
    cambios = {
        por_veredicto["correcta"][0]: "parcial",
        por_veredicto["parcial"][0]: "correcta",
    }
    planilla = _escribir_planilla(
        tmp_path / "planilla.csv", items, veredictos=cambios,
        notas={sorted(cambios)[0]: "nota con | barra y salto\nde línea"},
    )
    analisis = analizar_calibracion(planilla, salida / "manifiesto.json", reporte=reporte_sintetico())
    metadatos = {
        "fecha_utc": "2026-12-21T12:00:00Z",
        "semilla": 20261221,
        "paquete": "docs/calibracion-humana-v4",
    }
    markdown = generar_markdown_calibracion(analisis, metadatos)
    assert markdown.startswith("# Calibración ciega — informe de acuerdo juez–evaluador")
    assert "## Metadatos" in markdown
    assert "2026-12-21T12:00:00Z" in markdown
    assert "## Resumen" in markdown
    assert "N = 40" in markdown or "| N | 40 |" in markdown
    assert "κ de Cohen" in markdown
    assert "## Matriz de confusión" in markdown
    assert "## Acuerdo por dimensión" in markdown
    assert "respaldo_afirmaciones" in markdown
    assert "faltante_correcto" in markdown
    assert "falsa_abstencion" in markdown
    assert "## Desacuerdos" in markdown
    for id_ciego in cambios:
        assert id_ciego in markdown
    assert "## Adjudicación" in markdown
    assert "No se registró adjudicación" in markdown
    assert "## Límites" in markdown
    assert "estratificada" in markdown.lower()
    assert "aleatoria simple" in markdown.lower()
    assert "40 casos" in markdown

    # Con adjudicación y desacuerdos, el Markdown muestra ambos resúmenes.
    adjudicacion = tmp_path / "adj.csv"
    adjudicacion.write_text(
        "id_ciego,veredicto_final,nota\n" + "\n".join(
            f"{id_ciego},correcta,nota {id_ciego}" for id_ciego in sorted(cambios)
        ) + "\n",
        encoding="utf-8",
    )
    analisis_adj = analizar_calibracion(planilla, salida / "manifiesto.json", reporte=reporte_sintetico(), adjudicacion_path=adjudicacion)
    markdown_adj = generar_markdown_calibracion(analisis_adj, metadatos)
    assert "No se registró adjudicación" not in markdown_adj
    assert "Resumen adjudicado" in markdown_adj
    assert "Resumen previo a la adjudicación" in markdown_adj or "previo" in markdown_adj.lower()
    assert "nota H-" in markdown_adj


def test_generar_planilla_adjudicacion_escapa_comas_y_solo_incluye_desacuerdos(tmp_path):
    salida, _, clave = _paquete_base(tmp_path)
    items = clave["items"]
    objetivo = next(h for h in sorted(items) if items[h]["veredicto_juez"] == "correcta")
    planilla = _escribir_planilla(
        tmp_path / "planilla.csv", items, veredictos={objetivo: "incorrecta"},
        notas={objetivo: "texto con coma, y acento"},
    )
    analisis = analizar_calibracion(planilla, salida / "manifiesto.json", reporte=reporte_sintetico())
    texto = generar_planilla_adjudicacion(analisis)
    assert "\r" not in texto
    filas = list(csv.DictReader(io.StringIO(texto)))
    assert len(filas) == 1
    assert filas[0] == {
        "id_ciego": objetivo,
        "veredicto_humano": "incorrecta",
        "veredicto_juez": "correcta",
        "veredicto_final": "",
        "nota": "",
    }
    assert '"texto con coma, y acento"' not in texto
    assert "texto con coma, y acento" not in texto


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _ejecutar_cli(*argumentos: str) -> subprocess.CompletedProcess[str]:
    entorno = dict(os.environ)
    entorno["PYTHONUTF8"] = "1"
    return subprocess.run(
        [sys.executable, "-X", "utf8", str(ROOT / "scripts" / "calibracion_humana_sin.py"), *argumentos],
        cwd=ROOT,
        env=entorno,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=180,
        check=False,
    )


def test_cli_generar_y_analizar_smoke(tmp_path):
    reporte_path = tmp_path / "reporte-v4.json"
    reporte_path.write_text(
        json.dumps(reporte_sintetico(), ensure_ascii=False), encoding="utf-8",
    )
    paquete = tmp_path / "paquete"
    generacion = _ejecutar_cli(
        "generar", "--reporte", str(reporte_path), "--salida", str(paquete),
        "--n", "40", "--semilla", "20261221", "--fecha-utc", FECHA_FIJA,
    )
    assert generacion.returncode == 0, generacion.stderr
    assert (paquete / "muestra.md").is_file()
    assert (paquete / "planilla.csv").is_file()
    assert (paquete / "rubrica.md").is_file()
    assert (paquete / "instructivo.md").is_file()
    assert (paquete / "manifiesto.json").is_file()
    assert not (paquete / "_clave.json").exists()
    # La salida estándar no imprime veredictos ni identidades.
    assert _prohibidas_en(generacion.stdout) == []

    clave = _leer_clave(paquete, reporte_sintetico())
    items = clave["items"]
    # Planilla sintética con dos desacuerdos.
    correctas = [h for h in sorted(items) if items[h]["veredicto_juez"] == "correcta"]
    cambios = {correctas[0]: "parcial", correctas[1]: "incorrecta"}
    planilla = _escribir_planilla(tmp_path / "planilla.csv", items, veredictos=cambios)
    salida_json = tmp_path / "analisis" / "calibracion.json"
    salida_md = tmp_path / "analisis" / "calibracion.md"
    analisis_proc = _ejecutar_cli(
        "analizar", "--paquete", str(paquete), "--reporte", str(reporte_path),
        "--planilla", str(planilla), "--salida-json", str(salida_json),
        "--salida-md", str(salida_md), "--evaluador", "persona", "--evaluador-tipo", "persona",
    )
    assert analisis_proc.returncode == 0, analisis_proc.stderr
    analisis = json.loads(salida_json.read_text(encoding="utf-8"))
    assert set(analisis) >= {"resumen", "matriz", "dimensiones", "desacuerdos", "adjudicacion"}
    assert analisis["resumen"]["n"] == 40
    assert len(analisis["desacuerdos"]) == 2
    assert "Calibración ciega — informe de acuerdo juez–evaluador" in salida_md.read_text(encoding="utf-8")
    adjudicacion_auto = salida_json.parent / "planilla-adjudicacion.csv"
    assert adjudicacion_auto.is_file()
    filas_adj = list(csv.DictReader(io.StringIO(adjudicacion_auto.read_text(encoding="utf-8"))))
    assert [fila["id_ciego"] for fila in filas_adj] == sorted(cambios)

    # Completar la adjudicación y volver a analizar con --adjudicacion.
    for fila in filas_adj:
        fila["veredicto_final"] = "correcta"
        fila["nota"] = "decisión sintética"
    ruta_adj = tmp_path / "adjudicacion.csv"
    with ruta_adj.open("w", encoding="utf-8", newline="") as archivo:
        writer = csv.DictWriter(
            archivo, fieldnames=["id_ciego", "veredicto_humano", "veredicto_juez", "veredicto_final", "nota"],
        )
        writer.writeheader()
        writer.writerows(filas_adj)
    salida_json_2 = tmp_path / "analisis" / "calibracion-adjudicada.json"
    salida_md_2 = tmp_path / "analisis" / "calibracion-adjudicada.md"
    adjudicada_proc = _ejecutar_cli(
        "analizar", "--paquete", str(paquete), "--reporte", str(reporte_path),
        "--planilla", str(planilla), "--adjudicacion", str(ruta_adj),
        "--salida-json", str(salida_json_2), "--salida-md", str(salida_md_2),
        "--salida-adjudicacion", str(tmp_path / "analisis" / "adjudicacion-regenerada.csv"),
        "--evaluador", "persona", "--evaluador-tipo", "persona",
    )
    assert adjudicada_proc.returncode == 0, adjudicada_proc.stderr
    analisis_2 = json.loads(salida_json_2.read_text(encoding="utf-8"))
    assert analisis_2["adjudicacion"]["aplicada"] is True
    assert analisis_2["adjudicacion"]["adjudicados"] == 2
    assert analisis_2["adjudicacion"]["resumen_adjudicado"]["acuerdo_crudo"] == 1.0
    assert (tmp_path / "analisis" / "adjudicacion-regenerada.csv").is_file()
    assert "Resumen adjudicado" in salida_md_2.read_text(encoding="utf-8")


def test_cli_analizar_falla_si_el_reporte_no_coincide_con_el_paquete(tmp_path):
    reporte = reporte_sintetico()
    reporte_path = tmp_path / "reporte-v4.json"
    reporte_path.write_text(json.dumps(reporte, ensure_ascii=False), encoding="utf-8")
    paquete = tmp_path / "paquete"
    generacion = _ejecutar_cli(
        "generar", "--reporte", str(reporte_path), "--salida", str(paquete),
        "--fecha-utc", FECHA_FIJA,
    )
    assert generacion.returncode == 0, generacion.stderr
    clave = _leer_clave(paquete, reporte)
    planilla = _escribir_planilla(tmp_path / "planilla.csv", clave["items"])
    # Otro reporte con un caso menos: la muestra reconstruida no coincide con el manifiesto.
    otro = reporte_sintetico()
    otro["casos"] = otro["casos"][:-1]
    otro_path = tmp_path / "otro.json"
    otro_path.write_text(json.dumps(otro, ensure_ascii=False), encoding="utf-8")
    resultado = _ejecutar_cli(
        "analizar", "--paquete", str(paquete), "--reporte", str(otro_path),
        "--planilla", str(planilla),
        "--salida-json", str(tmp_path / "a.json"), "--salida-md", str(tmp_path / "a.md"),
        "--evaluador", "persona", "--evaluador-tipo", "persona",
    )
    assert resultado.returncode != 0
    assert "no coincide" in resultado.stderr.lower() or "no coincide" in resultado.stdout.lower()


def test_cli_muestra_ayuda():
    ayuda = _ejecutar_cli("--help")
    assert ayuda.returncode == 0
    assert "generar" in ayuda.stdout and "analizar" in ayuda.stdout


def test_paquete_real_esta_completo_es_ciego_y_analizable(tmp_path):
    paquete = ROOT / "docs" / "calibracion-humana-v4"
    assert {p.name for p in paquete.iterdir()} == {
        "muestra.md", "planilla.csv", "rubrica.md", "instructivo.md", "manifiesto.json",
        "planilla-adjudicacion.csv",
    }
    assert not (paquete / "_clave.json").exists()
    manifiesto = json.loads((paquete / "manifiesto.json").read_text(encoding="utf-8"))
    assert manifiesto["n"] == 40 and manifiesto["semilla"] == 20261221
    assert "clave" not in manifiesto and "clave_sha256" not in manifiesto
    # La planilla del paquete se completó en el lugar (#23): difiere de la plantilla vacía.
    assert _sha256(paquete / "planilla.csv") != manifiesto["hashes"]["planilla.csv"]
    for nombre in ("muestra.md", "rubrica.md", "instructivo.md"):
        contenido = (paquete / nombre).read_text(encoding="utf-8")
        assert _sha256(paquete / nombre) == manifiesto["hashes"][nombre]
        for marcador in (
            "veredicto_juez", "id_original", "juez_modelo", "juez_error",
            "deepseek-v4.1-flash", "claude-haiku-5-5", "opencode_go", "_clave.json",
        ):
            assert marcador not in contenido, (nombre, marcador)
    reporte = json.loads(
        (ROOT / "docs" / "datos" / "evaluacion-final-v4-sin.json").read_text(encoding="utf-8")
    )
    clave = _clave(reporte, n=40, semilla=manifiesto["semilla"])
    items_planilla = {
        id_ciego: (
            {**info, "veredicto_juez": "correcta"} if info["veredicto_juez"] is None else info
        )
        for id_ciego, info in clave["items"].items()
    }
    planilla = _escribir_planilla(tmp_path / "planilla.csv", items_planilla)
    # El paquete real ya tiene la planilla completada y adjudicada (#23).
    analisis = analizar_calibracion(
        paquete / "planilla.csv", paquete / "manifiesto.json", reporte=reporte,
        adjudicacion_path=paquete / "planilla-adjudicacion.csv",
    )
    assert analisis["resumen"]["n"] == 40
    assert analisis["resumen"]["n_pares"] == 39
    assert analisis["resumen"]["acuerdo_crudo"] == pytest.approx(33 / 39)
    assert analisis["resumen"]["sin_juicio_juez"] == 1
    assert analisis["resumen"]["kappa"] == pytest.approx(0.11026615969581723)
    assert analisis["adjudicacion"]["adjudicados"] == 6
    assert analisis["adjudicacion"]["pendientes"] == []
    publicado = json.loads((ROOT / "docs" / "datos" / "calibracion-humana-v4-sin.json").read_text(encoding="utf-8"))
    assert publicado["evaluador"] == "agente externo (modelo OpenAI)"
    assert publicado["evaluador_tipo"] == "agente_externo"
    assert publicado["resumen"]["acuerdo_crudo"] == pytest.approx(33 / 39)
    assert publicado["resumen"]["kappa"] == pytest.approx(0.11026615969581723)
    # Una planilla sintética en una copia temporal del paquete también se analiza.
    copia = tmp_path / "paquete"
    copia.mkdir()
    for nombre in ("muestra.md", "rubrica.md", "instructivo.md", "manifiesto.json"):
        (copia / nombre).write_bytes((paquete / nombre).read_bytes())
    (copia / "planilla.csv").write_bytes(planilla.read_bytes())
    analisis_copia = analizar_calibracion(copia / "planilla.csv", copia / "manifiesto.json", reporte=reporte)
    assert analisis_copia["resumen"]["acuerdo_crudo"] == 1.0
