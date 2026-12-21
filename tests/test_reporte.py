import json
from pathlib import Path

import pytest

from rag_sin.estadistica import IntervaloConfianza, Proporcion
from rag_sin.reporte import (
    CasoNormalizado,
    condiciones_markdown,
    etiqueta_grupo,
    formatear_intervalo,
    formatear_porcentaje,
    generar_reporte_markdown,
    normalizar_casos,
    resumen_global,
    resumen_por_categoria,
    resumen_por_grupo,
    resumen_por_habilidad,
    resumen_por_resultado_esperado,
    tabla_global,
    tabla_markdown,
    tabla_por_categoria,
    tabla_por_grupo,
    tabla_por_habilidad,
    tabla_por_resultado_esperado,
)

RAIZ = Path(__file__).resolve().parents[1]
FIXTURE = RAIZ / "tests" / "fixtures" / "evaluacion-normalizada.json"
JSON_V3 = RAIZ / "docs" / "datos" / "evaluacion-final-v3-sin.json"


@pytest.fixture
def datos_normalizados():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def datos_v3():
    return json.loads(JSON_V3.read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    ("grupo", "esperado"),
    [
        ("final", "dev"),
        ("regresion", "regresion"),
        ("insuficiencia", "dev (insuficiencia)"),
        ("dev", "dev"),
        ("holdout", "holdout"),
    ],
)
def test_etiqueta_grupo_mapea_los_grupos_historicos(grupo, esperado):
    assert etiqueta_grupo(grupo) == esperado


def test_normalizar_casos_mapea_grupos_y_conserva_los_campos(datos_normalizados):
    casos = normalizar_casos(datos_normalizados)
    assert [caso.id for caso in casos] == ["c1", "c2", "c3", "c4", "c5", "c6"]
    assert [caso.grupo for caso in casos] == [
        "dev",
        "dev",
        "regresion",
        "dev (insuficiencia)",
        "dev (insuficiencia)",
        "regresion",
    ]
    assert [caso.correcta for caso in casos] == [True, False, True, True, True, False]
    assert casos[0].categoria == "ley"
    assert casos[0].resultado_esperado == "respuesta_con_evidencia"
    assert casos[0].habilidades == ("paráfrasis", "relación entre normas")
    assert casos[3].resultado_esperado == "evidencia_insuficiente"
    assert all(isinstance(caso, CasoNormalizado) for caso in casos)


def test_resumen_global_y_tabla_global(datos_normalizados):
    resumen = resumen_global(datos_normalizados)
    assert (resumen.n, resumen.aciertos) == (6, 4)
    assert resumen.proporcion == pytest.approx(4 / 6)
    assert resumen.intervalo is not None
    assert round(resumen.intervalo.inferior, 4) == 0.3000
    assert round(resumen.intervalo.superior, 4) == 0.9032
    assert tabla_global(datos_normalizados) == "\n".join(
        [
            "| Ámbito | N | Aciertos | Proporción | IC 95 % (Wilson) |",
            "| --- | ---: | ---: | ---: | ---: |",
            "| Global | 6 | 4 | 66,7 % | 30,0 %–90,3 % |",
        ]
    )


def test_resumen_y_tabla_por_grupo_usan_etiquetas_dev_regresion(datos_normalizados):
    grupos = resumen_por_grupo(datos_normalizados)
    assert list(grupos) == ["dev", "regresion", "dev (insuficiencia)"]
    assert (grupos["dev"].n, grupos["dev"].aciertos) == (2, 1)
    assert (grupos["regresion"].n, grupos["regresion"].aciertos) == (2, 1)
    assert (grupos["dev (insuficiencia)"].n, grupos["dev (insuficiencia)"].aciertos) == (2, 2)
    assert grupos["dev (insuficiencia)"].intervalo is not None
    assert round(grupos["dev (insuficiencia)"].intervalo.inferior, 4) == 0.3424
    assert tabla_por_grupo(datos_normalizados) == "\n".join(
        [
            "| Grupo | N | Aciertos | Proporción | IC 95 % (Wilson) |",
            "| --- | ---: | ---: | ---: | ---: |",
            "| dev | 2 | 1 | 50,0 % | 9,5 %–90,5 % |",
            "| regresion | 2 | 1 | 50,0 % | 9,5 %–90,5 % |",
            "| dev (insuficiencia) | 2 | 2 | 100,0 % | 34,2 %–100,0 % |",
        ]
    )


def test_resumen_y_tabla_por_categoria_sin(datos_normalizados):
    categorias = resumen_por_categoria(datos_normalizados)
    assert list(categorias) == ["ley", "decreto"]
    assert (categorias["ley"].n, categorias["ley"].aciertos) == (4, 3)
    assert (categorias["decreto"].n, categorias["decreto"].aciertos) == (2, 1)
    assert categorias["ley"].intervalo is not None
    assert round(categorias["ley"].intervalo.inferior, 4) == 0.3006
    assert round(categorias["ley"].intervalo.superior, 4) == 0.9544
    assert tabla_por_categoria(datos_normalizados) == "\n".join(
        [
            "| Categoría SIN | N | Aciertos | Proporción | IC 95 % (Wilson) |",
            "| --- | ---: | ---: | ---: | ---: |",
            "| ley | 4 | 3 | 75,0 % | 30,1 %–95,4 % |",
            "| decreto | 2 | 1 | 50,0 % | 9,5 %–90,5 % |",
        ]
    )


def test_resumen_y_tabla_por_resultado_esperado(datos_normalizados):
    resultados = resumen_por_resultado_esperado(datos_normalizados)
    assert list(resultados) == ["respuesta_con_evidencia", "evidencia_insuficiente"]
    assert (resultados["respuesta_con_evidencia"].n, resultados["respuesta_con_evidencia"].aciertos) == (4, 2)
    assert (resultados["evidencia_insuficiente"].n, resultados["evidencia_insuficiente"].aciertos) == (2, 2)
    assert tabla_por_resultado_esperado(datos_normalizados) == "\n".join(
        [
            "| Resultado esperado | N | Aciertos | Proporción | IC 95 % (Wilson) |",
            "| --- | ---: | ---: | ---: | ---: |",
            "| respuesta_con_evidencia | 4 | 2 | 50,0 % | 15,0 %–85,0 % |",
            "| evidencia_insuficiente | 2 | 2 | 100,0 % | 34,2 %–100,0 % |",
        ]
    )


def test_resumen_y_tabla_por_habilidad_cuentan_cada_habilidad(datos_normalizados):
    habilidades = resumen_por_habilidad(datos_normalizados)
    assert list(habilidades) == ["insuficiencia", "paráfrasis", "relación entre normas"]
    assert (habilidades["insuficiencia"].n, habilidades["insuficiencia"].aciertos) == (2, 2)
    assert (habilidades["paráfrasis"].n, habilidades["paráfrasis"].aciertos) == (3, 2)
    assert (habilidades["relación entre normas"].n, habilidades["relación entre normas"].aciertos) == (2, 1)
    assert tabla_por_habilidad(datos_normalizados) == "\n".join(
        [
            "| Habilidad | N | Aciertos | Proporción | IC 95 % (Wilson) |",
            "| --- | ---: | ---: | ---: | ---: |",
            "| insuficiencia | 2 | 2 | 100,0 % | 34,2 %–100,0 % |",
            "| paráfrasis | 3 | 2 | 66,7 % | 20,8 %–93,9 % |",
            "| relación entre normas | 2 | 1 | 50,0 % | 9,5 %–90,5 % |",
        ]
    )


def test_resultado_esperado_y_correcta_se_derivan_de_la_auditoria_si_faltan():
    datos = {
        "casos": [
            {"id": "r1", "banco": "regresion", "error": None, "auditoria": {"correccion": "correcta"}},
            {"id": "i1", "banco": "insuficiencia", "error": None, "auditoria": {"correccion": "correcta"}},
        ]
    }
    resultados = resumen_por_resultado_esperado(datos)
    assert list(resultados) == ["respuesta_con_evidencia", "evidencia_insuficiente"]
    assert (resultados["respuesta_con_evidencia"].n, resultados["respuesta_con_evidencia"].aciertos) == (1, 1)
    assert (resultados["evidencia_insuficiente"].n, resultados["evidencia_insuficiente"].aciertos) == (1, 1)


def test_caso_con_error_cuenta_en_n_pero_no_como_acierto():
    datos = {
        "casos": [
            {"id": "e1", "banco": "regresion", "error": "HTTPStatusError", "auditoria": None},
            {"id": "e2", "banco": "final", "error": None, "auditoria": {"correccion": "correcta"}},
            {"id": "e3", "banco": "final", "error": None, "auditoria": {"correccion": "parcial"}},
        ]
    }
    global_ = resumen_global(datos)
    assert (global_.n, global_.aciertos) == (3, 1)
    grupos = resumen_por_grupo(datos)
    assert (grupos["regresion"].n, grupos["regresion"].aciertos) == (1, 0)
    assert (grupos["dev"].n, grupos["dev"].aciertos) == (2, 1)


def test_helpers_formatean_porcentajes_e_intervalos():
    assert formatear_porcentaje(0.5) == "50,0 %"
    assert formatear_porcentaje(137 / 140) == "97,9 %"
    assert formatear_porcentaje(137 / 140, decimales=2) == "97,86 %"
    assert formatear_porcentaje(None) == "—"
    assert formatear_intervalo(IntervaloConfianza(0.938895, 0.992686)) == "93,9 %–99,3 %"
    assert formatear_intervalo(IntervaloConfianza(0.0, 1.0), decimales=0) == "0 %–100 %"
    assert formatear_intervalo(None) == "—"


def test_tabla_markdown_y_resumen_global_vacios_no_inventan_proporcion():
    assert resumen_global({"casos": []}) == Proporcion(n=0, aciertos=0, proporcion=None, intervalo=None)
    texto = tabla_markdown([("Vacío", Proporcion(n=0, aciertos=0, proporcion=None, intervalo=None))])
    assert "| Vacío | 0 | 0 | — | — |" in texto


def test_reporte_normalizado_incluye_condiciones_y_todas_las_tablas(datos_normalizados):
    reporte = generar_reporte_markdown(datos_normalizados, titulo="Evaluación de prueba")
    assert reporte.startswith("# Evaluación de prueba\n")
    assert "## Condiciones" in reporte
    assert "- **Banco:** dev/regresión (fixture normalizado)" in reporte
    assert "- **Modelo:** proveedor-falso" in reporte
    for seccion in (
        "## Resumen global",
        "## Por grupo (dev/regresión)",
        "## Por categoría SIN",
        "## Por resultado esperado",
        "## Por habilidad",
    ):
        assert seccion in reporte
    assert "| Global | 6 | 4 | 66,7 % | 30,0 %–90,3 % |" in reporte
    assert "| dev (insuficiencia) | 2 | 2 | 100,0 % | 34,2 %–100,0 % |" in reporte
    assert "| paráfrasis | 3 | 2 | 66,7 % | 20,8 %–93,9 % |" in reporte


def test_condiciones_del_json_real_incluyen_metadatos_y_configuracion(datos_v3):
    texto = condiciones_markdown(datos_v3)
    assert "**Colección:** sin_judicial_fc6504b8a67a5cc9311bce2c" in texto
    assert "**Modelo:** deepseek-flash" in texto
    assert "**Auditor:** deepseek-flash" in texto
    assert "**Configuración:**" in texto
    assert "hibrida=sí" in texto
    assert condiciones_markdown({"casos": []}) == ""


def test_reporte_desde_json_real_v3_coincide_con_los_resumenes_guardados(datos_v3):
    guardado = datos_v3["resumen"]
    global_ = resumen_global(datos_v3)
    assert global_.n == guardado["casos"]
    assert global_.aciertos == guardado["correccion"]["correcta"]
    assert global_.intervalo is not None
    assert round(global_.intervalo.inferior, 4) == 0.9389
    assert round(global_.intervalo.superior, 4) == 0.9927

    grupos = resumen_por_grupo(datos_v3)
    assert list(grupos) == ["dev", "regresion", "dev (insuficiencia)"]
    equivalencias = {"dev": "final", "regresion": "regresion", "dev (insuficiencia)": "insuficiencia"}
    for etiqueta, clave in equivalencias.items():
        esperado = datos_v3["por_banco"][clave]
        assert grupos[etiqueta].n == esperado["casos"]
        assert grupos[etiqueta].aciertos == esperado["correccion"].get("correcta", 0)
    assert grupos["dev"].intervalo is not None
    assert round(grupos["dev"].intervalo.inferior, 4) == 0.8350
    assert round(grupos["dev"].intervalo.superior, 4) == 0.9862
    assert grupos["regresion"].intervalo is not None
    assert round(grupos["regresion"].intervalo.inferior, 4) == 0.9325
    assert round(grupos["regresion"].intervalo.superior, 4) == 0.9978
    assert grupos["dev (insuficiencia)"].intervalo is not None
    assert round(grupos["dev (insuficiencia)"].intervalo.inferior, 4) == 0.8389
    assert round(grupos["dev (insuficiencia)"].intervalo.superior, 4) == 1.0

    categorias = resumen_por_categoria(datos_v3)
    assert set(categorias) == set(datos_v3["por_categoria"])
    for categoria, esperado in datos_v3["por_categoria"].items():
        assert categorias[categoria].n == esperado["casos"]
        assert categorias[categoria].aciertos == esperado["correccion"].get("correcta", 0)
    dictamen = categorias["dictamen"]
    assert (dictamen.n, dictamen.aciertos) == (12, 10)
    assert dictamen.intervalo is not None
    assert round(dictamen.intervalo.inferior, 4) == 0.5520
    assert round(dictamen.intervalo.superior, 4) == 0.9530
    ley = categorias["ley"]
    assert ley.intervalo is not None
    assert round(ley.intervalo.inferior, 4) == 0.7575
    assert round(ley.intervalo.superior, 4) == 1.0

    esperados = resumen_por_resultado_esperado(datos_v3)
    assert list(esperados) == ["respuesta_con_evidencia", "evidencia_insuficiente"]
    respondibles = datos_v3["por_banco"]["final"]["casos"] + datos_v3["por_banco"]["regresion"]["casos"]
    respondibles_correctos = (
        datos_v3["por_banco"]["final"]["correccion"].get("correcta", 0)
        + datos_v3["por_banco"]["regresion"]["correccion"].get("correcta", 0)
    )
    assert (esperados["respuesta_con_evidencia"].n, esperados["respuesta_con_evidencia"].aciertos) == (
        respondibles,
        respondibles_correctos,
    )
    assert esperados["respuesta_con_evidencia"].intervalo is not None
    assert round(esperados["respuesta_con_evidencia"].intervalo.inferior, 4) == 0.9291
    assert round(esperados["respuesta_con_evidencia"].intervalo.superior, 4) == 0.9915
    insuficiencias = esperados["evidencia_insuficiente"]
    assert (insuficiencias.n, insuficiencias.aciertos) == (
        datos_v3["por_banco"]["insuficiencia"]["casos"],
        datos_v3["por_banco"]["insuficiencia"]["correccion"].get("correcta", 0),
    )
    assert insuficiencias.intervalo is not None
    assert round(insuficiencias.intervalo.inferior, 4) == 0.8389
    assert round(insuficiencias.intervalo.superior, 4) == 1.0

    habilidades = resumen_por_habilidad(datos_v3)
    assert set(habilidades) == set(datos_v3["por_habilidad"])
    for habilidad, esperado in datos_v3["por_habilidad"].items():
        assert habilidades[habilidad].n == esperado["casos"]
        assert habilidades[habilidad].aciertos == esperado["correccion"].get("correcta", 0)
    relacion = habilidades["relación entre normas"]
    assert (relacion.n, relacion.aciertos) == (1, 0)
    assert relacion.intervalo is not None
    assert round(relacion.intervalo.inferior, 4) == 0.0
    assert round(relacion.intervalo.superior, 4) == 0.7935
    exacta = habilidades["identificación exacta"]
    assert exacta.intervalo is not None
    assert round(exacta.intervalo.inferior, 4) == 0.8046
    assert round(exacta.intervalo.superior, 4) == 0.9929

    reporte = generar_reporte_markdown(datos_v3)
    assert "**Colección:** sin_judicial_fc6504b8a67a5cc9311bce2c" in reporte
    assert "| Global | 140 | 137 | 97,9 % | 93,9 %–99,3 % |" in reporte
    assert "| dev | 40 | 38 | 95,0 % | 83,5 %–98,6 % |" in reporte
    assert "| regresion | 80 | 79 | 98,8 % | 93,3 %–99,8 % |" in reporte
    assert "| dev (insuficiencia) | 20 | 20 | 100,0 % | 83,9 %–100,0 % |" in reporte
    assert "| dictamen | 12 | 10 | 83,3 % | 55,2 %–95,3 % |" in reporte
    assert "| respuesta_con_evidencia | 120 | 117 | 97,5 % | 92,9 %–99,1 % |" in reporte
    assert "| insuficiencia | 20 | 20 | 100,0 % | 83,9 %–100,0 % |" in reporte
    assert "| final |" not in reporte
    assert "| insuficiencia | 20 | 20 | 100,0 % |" in reporte


@pytest.mark.parametrize(
    "datos",
    [
        {},
        {"casos": "no-lista"},
        {"casos": [{"grupo": "final", "correcta": True}]},
        {"casos": [{"id": "x", "grupo": "final", "correcta": "sí"}]},
        {"casos": [{"id": "x", "grupo": "final", "auditoria": "texto"}]},
        {"casos": [{"id": "x", "grupo": "final", "habilidades": "paráfrasis", "correcta": True}]},
        {"casos": [{"id": "x", "grupo": "final", "categoria": 3, "correcta": True}]},
    ],
)
def test_normalizar_casos_rechaza_estructuras_invalidas(datos):
    with pytest.raises(ValueError):
        normalizar_casos(datos)
