import json
from pathlib import Path

import pytest

from rag_sin import pagina
from scripts import generar_pagina_resultados as cli_pagina


def _prop(n, aciertos, proporcion=None, intervalo=None):
    return {
        "n": n,
        "aciertos": aciertos,
        "proporcion": aciertos / n if proporcion is None and n else proporcion,
        "intervalo": intervalo,
    }


def _intervalo(inferior, superior):
    return {"inferior": inferior, "superior": superior}


def _reporte_v4(n=4, aciertos=3, *, perfil="holdout_v4", degradada=False, errores=None):
    proporcion = aciertos / n
    return {
        "perfil": perfil,
        "titulo": "Holdout ciego v4" if perfil == "holdout_v4" else "Corrida limpia dev/regresión",
        "fecha_utc": "2026-12-21T12:00:00+00:00",
        "commit": "c" * 40,
        "commit_configuracion": "a" * 40 if perfil == "holdout_v4" else None,
        "commit_corrida": "c" * 40,
        "coleccion": "sin_judicial_fc6504b8a67a5cc9311bce2c",
        "proveedor": "opencode_go",
        "modelo": "deepseek-v4.1-flash",
        "auditor": "claude-haiku-5-5",
        "generador": {
            "proveedor": "opencode_go", "modelo": "deepseek-v4.1-flash", "familia": "deepseek",
            "prompt_sha256": "g" * 64, "rubrica_version": None,
        },
        "juez": {
            "proveedor": "opencode_go", "modelo": "claude-haiku-5-5", "familia": "anthropic",
            "prompt_sha256": "j" * 64, "rubrica_version": "v4",
        },
        "reintentos_juez": 2,
        "workers": 1,
        "reanudaciones": 0,
        "banco_sha256": "b" * 64,
        "preregistro_version": 1 if perfil == "holdout_v4" else None,
        "banco_n": n,
        "completa": True,
        "degradada": degradada,
        "motivos_degradada": ["errores=1", "fallos_transporte=2"] if degradada else [],
        "condiciones": {"Perfil": perfil},
        "resumen": {
            "casos": n,
            "errores": 1 if degradada else 0,
            "primaria": _prop(n, aciertos, proporcion, _intervalo(0.3006, 0.9544)),
            "secundarias": {
                "respondibles_completa_y_respaldada": _prop(3, 2, 2 / 3, None),
                "recuperacion_top5": _prop(3, 3, 1.0, _intervalo(0.4385, 1.0)),
                "insuficiencias_correctas": _prop(1, 1, 1.0, _intervalo(0.2065, 1.0)),
                "fuera_de_alcance_sin_inventar": _prop(0, 0, None, None),
            },
            "discrepancias_citas": {
                "procedencia_incorrecta_total": 0,
                "citas_incorrectas_indice_total": 0,
                "objetivo": 0,
            },
            "tasa_error": {
                "n": n, "eventos": 1 if degradada else 0,
                "proporcion": (1 / n) if degradada else 0.0,
                "intervalo": _intervalo(0.0456, 0.6994),
            },
            "latencia_api_ms": {"n": 3, "p50": 1234.5, "p95": 5678.9},
            "tokens": {
                "generacion": {
                    "llamadas": 4, "tokens_entrada": 100, "tokens_salida": 50,
                    "tokens_total": 600, "promedio_por_caso": 150.0,
                },
                "auditoria": {
                    "llamadas": 4, "tokens_entrada": 80, "tokens_salida": 20,
                    "tokens_total": 400, "promedio_por_caso": 100.0,
                },
            },
            "costo": {
                "usd": 0.012345, "completo": True, "cota_inferior": False,
                "llamadas": 8, "llamadas_sin_costo": 0,
            },
            "llamadas": {
                "totales": 8, "con_usage": 8, "sin_usage": 0, "con_costo": 8, "sin_costo": 0,
                "juez_intentos": 4, "juez_reintentos": 0, "juez_fallos": 0,
            },
        },
        "por_grupo": {
            "respondible": {"primaria": _prop(3, 2, 2 / 3, None)},
            "insuficiencia": {"primaria": _prop(1, 1, 1.0, None)},
        },
        "por_categoria": {
            "ley": {"primaria": _prop(2, 2, 1.0, _intervalo(0.3424, 1.0))},
            "decreto": {"primaria": _prop(2, 1, 0.5, _intervalo(0.095, 0.905))},
        },
        "por_resultado_esperado": {
            "respuesta_con_evidencia": {"primaria": _prop(3, 2, 2 / 3, None)},
            "evidencia_insuficiente": {"primaria": _prop(1, 1, 1.0, None)},
        },
        "por_habilidad": {
            "paráfrasis": {"primaria": _prop(2, 2, 1.0, None)},
        },
        "errores": errores if errores is not None else [],
        "casos": [
            {
                "id": "v4-01",
                "pregunta": "PREGUNTA-SECRETA-QUE-NO-DEBE-PUBLICARSE",
                "respuesta": {"afirmaciones": [{"texto": "RESPUESTA-SECRETA"}]},
                "auditoria": {"correccion": "correcta"},
            }
        ],
    }


def _reporte_limpio(n=6, aciertos=5):
    datos = _reporte_v4(n=n, aciertos=aciertos, perfil="limpio")
    datos["commit_configuracion"] = None
    datos["preregistro_version"] = None
    datos["version_banco"] = 3
    datos["banco_expuesto"] = True
    datos["por_categoria"] = {
        "ley": {"primaria": _prop(n, aciertos, aciertos / n, _intervalo(0.3593, 0.9633))},
    }
    return datos


def _calibracion():
    return {
        "evaluador": "agente externo (modelo OpenAI)",
        "evaluador_tipo": "agente_externo",
        "resumen": {
            "n": 40,
            "n_pares": 38,
            "sin_juicio_juez": 2,
            "acuerdo_crudo": 32 / 38,
            "acuerdo_crudo_coincidencias": 32,
            "acuerdo_crudo_intervalo": _intervalo(0.693, 0.928),
            "observado": 32 / 38,
            "esperado_por_azar": 0.4,
            "kappa": 0.71,
            "kappa_indefinido": False,
            "kappa_explicacion": None,
            "humano_correcta": _prop(40, 30, 0.75, None),
            "juez_correcta": _prop(38, 29, 29 / 38, None),
        },
        "desacuerdos": [
            {
                "id_ciego": "H-03",
                "veredicto_humano": "parcial",
                "veredicto_juez": "correcta",
                "resultado_esperado": "respuesta_con_evidencia",
                "notas": "<script>notas-privadas</script>",
            }
        ],
        "adjudicacion": {
            "adjudicados": 5,
            "pendientes": [],
            "resumen_adjudicado": {"acuerdo_crudo": 0.95, "kappa": 0.9},
        },
    }


def _mcp():
    return {
        "fecha_utc": "2026-12-21T13:00:00Z",
        "commit": "d" * 40,
        "proveedor": "fake",
        "por_modelo": {
            "modelo-a": {
                "n": 24,
                "aciertos": 20,
                "primaria": _prop(24, 20, 20 / 24, _intervalo(0.638, 0.929)),
                "seleccion_herramienta": _prop(24, 22, 22 / 24, _intervalo(0.728, 0.972)),
                "latencia_p50_ms": 123.4,
                "costo_usd": 0.05,
            }
        },
    }


def _legacy_v3():
    return {
        "casos": [
            {"id": "a", "banco": "regresion", "auditoria": {"correccion": "correcta"}, "error": None},
            {"id": "b", "banco": "final", "auditoria": {"correccion": "parcial"}, "error": None},
            {"id": "c", "banco": "insuficiencia", "auditoria": {"correccion": "correcta"}, "error": None},
        ]
    }


def _escribir(path: Path, datos):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def _generar(tmp_path: Path, *, holdout=None, limpio=None, calibracion=None, mcp=None, legacy=None):
    raiz = tmp_path / "repo"
    datos = raiz / "docs" / "datos"
    datos.mkdir(parents=True, exist_ok=True)
    if holdout is not None:
        _escribir(datos / pagina.HOLDOUT_V4, holdout)
    if limpio is not None:
        _escribir(datos / pagina.LIMPIO_CANDIDATOS[1], limpio)
    if mcp is not None:
        _escribir(datos / pagina.MCP_ARCHIVO, mcp)
    if legacy is not None:
        _escribir(datos / pagina.LEGACY_V3, legacy)
    calibracion_path = None
    if calibracion is not None:
        calibracion_path = raiz / "docs" / "calibracion-humana-v4" / "analisis.json"
        _escribir(calibracion_path, calibracion)
    sitio = pagina.generar_pagina(salida_dir=raiz / "site", raiz=raiz, calibracion_path=calibracion_path)
    html = sitio.archivos["index"].read_text(encoding="utf-8")
    return sitio, html


def test_sin_json_muestra_pendientes_sin_romper_y_es_determinista(tmp_path):
    sitio, html = _generar(tmp_path)
    assert "Pendiente: la corrida única del holdout v4" in html
    assert "Pendiente: la corrida limpia v4" in html
    assert "Pendiente de evaluación MCP (#24)" in html
    assert "Pendiente de calibración con evaluador externo (#23)" in html
    assert "pendiente (#23)" in html  # límite explícito en la sección de límites
    assert "Blind calibration with an external evaluator: pending (#23)." in html
    assert "badge-pendiente" in html
    assert set(sitio.archivos) == {"index", "css", "datos"}
    assert all(ruta.is_file() for ruta in sitio.archivos.values())

    primero = {clave: ruta.read_bytes() for clave, ruta in sitio.archivos.items()}
    sitio2 = pagina.generar_pagina(salida_dir=tmp_path / "repo" / "site2", raiz=tmp_path / "repo")
    segundo = {clave: ruta.read_bytes() for clave, ruta in sitio2.archivos.items()}
    assert primero == segundo
    assert b"\r\n" not in primero["index"]


def test_v4_completo_muestra_numeros_ic_tablas_y_condiciones(tmp_path):
    sitio, html = _generar(
        tmp_path,
        holdout=_reporte_v4(),
        limpio=_reporte_limpio(),
        legacy=_legacy_v3(),
    )
    # Primaria 3/4 con IC de Wilson calculado aparte (30,06 %–95,44 %).
    assert "<td class=\"num\">4</td><td class=\"num\">3</td><td class=\"num\">75,0 %</td>" in html
    assert "30,1 %–95,4 %" in html
    assert "Respondibles completa y respaldada" in html
    assert "66,7 %" in html
    assert "ley" in html and "34,2 %–100,0 %" in html
    assert "decreto" in html and "9,5 %–90,5 %" in html
    assert "Por categoría SIN" in html and "Por habilidad" in html
    assert "Commit de configuración" in html and "a" * 40 in html
    assert "Commit de corrida" in html and "c" * 40 in html
    assert "deepseek-v4.1-flash" in html and "claude-haiku-5-5" in html
    assert "familia anthropic" in html and "rúbrica v4" in html
    assert "p50 = 1.234,5 ms; p95 = 5.678,9 ms; n = 3 (HTTP 200)" in html
    assert "total = 600; entrada = 100; salida = 50; llamadas = 4" in html
    assert "USD 0,012345 (completo)" in html
    assert "procedencia incorrecta = 0; citas incorrectas contra el índice = 0 (objetivo 0)" in html
    assert "Referencia histórica: evaluación v3" in html
    assert "benchmark abierto dev/regresión" in html
    assert (
        '<td class="num">3</td><td class="num">2</td><td class="num">66,7 %</td>'
        '<td class="num">—</td>'
    ) in html
    # La corrida limpia usa su archivo y muestra 5/6.
    assert "evaluacion-limpia-v4-sin.json" in html
    assert "83,3 %" in html
    # La fuente no publica preguntas ni respuestas del JSON de casos.
    assert "PREGUNTA-SECRETA-QUE-NO-DEBE-PUBLICARSE" not in html
    assert "RESPUESTA-SECRETA" not in html
    datos = json.loads(sitio.archivos["datos"].read_text(encoding="utf-8"))
    assert datos["reportes"][0]["primaria"]["aciertos"] == 3
    assert datos["reportes"][0]["primaria"]["n"] == 4
    assert "casos" not in datos["reportes"][0]
    assert "PREGUNTA-SECRETA" not in sitio.archivos["datos"].read_text(encoding="utf-8")


def test_degradado_muestra_motivos_y_costo_incompleto(tmp_path):
    reporte = _reporte_v4(degradada=True)
    reporte["resumen"]["costo"] = {
        "usd": 0.002, "completo": False, "cota_inferior": True,
        "llamadas": 8, "llamadas_sin_costo": 3,
    }
    _, html = _generar(tmp_path, holdout=reporte)
    assert "degradada" in html
    assert "Corrida degradada: errores=1; fallos_transporte=2." in html
    assert "USD 0,002000 como cota inferior (faltan costos en 3 llamada(s))" in html
    assert "1/4 (25,0 %; IC 95 % 4,6 %–69,9 %)" in html
    assert "badge-degradada" in html


def test_calibracion_y_mcp_disponibles_muestran_sus_metricas(tmp_path):
    _, html = _generar(
        tmp_path,
        holdout=_reporte_v4(),
        calibracion=_calibracion(),
        mcp=_mcp(),
    )
    assert "Calibración ciega con agente externo (no humana)" in html
    assert "aca" not in html  # sanity del texto escapado
    assert ">40<" in html and "38" in html
    assert "84,2 % (32/38)" in html
    assert "69,3 %–92,8 %" in html
    assert "0,710" in html
    assert "adjudicados = 5; pendientes = 0" in html
    assert "acuerdo adjudicado = 95,0 %" in html
    assert "H-03" in html and "parcial" in html
    assert "notas-privadas" not in html  # las notas humanas no se publican
    assert "Evaluación de tool-use del MCP" in html
    assert "modelo-a" in html
    assert "Selección de herramienta" in html
    assert "Latencia p50 (ms)" in html and "123,4" in html
    assert "Costo (USD)" in html and "0,050" in html
    assert "Pendiente de evaluación MCP" not in html


def test_calibracion_humana_no_se_presenta_como_agente_externo(tmp_path):
    calibracion = _calibracion()
    calibracion["evaluador"] = "evaluador externo"
    calibracion["evaluador_tipo"] = "persona"
    _, html = _generar(tmp_path, calibracion=calibracion)
    assert "Calibración humana ciega (evaluador externo)" in html
    assert "Human calibration (#23; evaluator: evaluador externo): raw agreement 84.2%" in html
    assert "Calibración ciega con agente externo" not in html


def test_calibracion_con_kappa_indefinido_lo_explica(tmp_path):
    calibracion = _calibracion()
    calibracion["resumen"].update({
        "kappa": None,
        "kappa_indefinido": True,
        "kappa_explicacion": "κ indefinido: una sola clase observada en ambos veredictos.",
    })
    _, html = _generar(tmp_path, calibracion=calibracion)
    assert "indefinido" in html
    assert "κ indefinido: una sola clase observada en ambos veredictos." in html


def test_escapa_html_de_errores_habilidades_y_mensajes(tmp_path):
    reporte = _reporte_v4(
        errores=[{
            "id": "v4-01",
            "etapa": "auditoria",
            "clase": "<script>alert(1)</script>",
            "mensaje": "<img src=x onerror=alert(2)> & \"comillas\"",
        }]
    )
    reporte["por_habilidad"] = {
        "<b>habilidad</b>": {"primaria": _prop(1, 1, 1.0, None)},
    }
    _, html = _generar(tmp_path, holdout=reporte)
    assert "<script>alert(1)</script>" not in html
    assert "<img src=x" not in html
    assert "<b>habilidad</b>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "&lt;img src=x onerror=alert(2)&gt;" in html
    assert "&lt;b&gt;habilidad&lt;/b&gt;" in html
    assert "&amp; &quot;comillas&quot;" in html


def test_numeros_salen_de_los_json_y_no_estan_hardcodeados(tmp_path):
    _, html_a = _generar(tmp_path / "a", holdout=_reporte_v4(n=4, aciertos=3))
    reporte = _reporte_v4(n=37, aciertos=31)
    reporte["resumen"]["primaria"]["intervalo"] = _intervalo(0.6798, 0.9236)
    _, html_b = _generar(tmp_path / "b", holdout=reporte)
    assert "75,0 %" in html_a and "30,1 %–95,4 %" in html_a
    assert "<td class=\"num\">37</td><td class=\"num\">31</td><td class=\"num\">83,8 %</td>" in html_b
    assert "68,0 %–92,4 %" in html_b
    assert "75,0 %" not in html_b
    assert "30,1 %–95,4 %" not in html_b
    assert "83,8 %" not in html_a


def test_mcp_vigente_muestra_banco_y_costo_combinado(tmp_path):
    # Forma real de evaluacion-mcp-sin.json: por_modelo con métricas y modelos.*.resumen
    # con el costo combinado (agente + llamadas del servidor MCP).
    mcp = _mcp()
    mcp["banco"] = {
        "version": "mcp-v1",
        "n": 24,
        "sha256": "e" * 64,
        "categorias": {"busqueda_filtrada": 6, "insuficiencia": 4},
    }
    mcp["modelos"] = {
        "modelo-a": {
            "resumen": {
                "costo_combinado": {"usd_total": 0.054321, "completo": True},
            }
        }
    }
    _, html = _generar(tmp_path, mcp=mcp)
    assert "Banco de tareas" in html
    assert "mcp-v1 — 24 tareas" in html
    assert "busqueda_filtrada: 6; insuficiencia: 4" in html
    assert "<strong>Costo (USD):</strong> USD 0,050000" in html
    assert "<strong>Costo combinado (USD):</strong> USD 0,054321" in html
    assert "3/26" not in html and "11,5 %" not in html


def test_mcp_con_esquema_desconocido_y_sin_holdout_no_rompe(tmp_path):
    _, html = _generar(tmp_path, mcp={"nota": "esquema futuro", "foo": 1, "proveedor": "fake"})
    assert "Evaluación de tool-use del MCP" in html
    assert "no se reconocieron métricas por modelo" in html
    assert "Pendiente: la corrida única del holdout v4" in html


def test_json_invalido_falla_con_mensaje_claro(tmp_path):
    raiz = tmp_path / "repo"
    datos = raiz / "docs" / "datos"
    datos.mkdir(parents=True)
    (datos / pagina.HOLDOUT_V4).write_text("{no es json", encoding="utf-8")
    with pytest.raises(ValueError, match="No se pudo leer el reporte del holdout v4"):
        pagina.generar_pagina(salida_dir=raiz / "site", raiz=raiz)


def test_reporte_v4_inconsistente_falla(tmp_path):
    reporte = _reporte_v4()
    reporte["resumen"]["primaria"] = {"n": 4, "aciertos": 5, "proporcion": 1.0, "intervalo": None}
    with pytest.raises(ValueError, match="aciertos"):
        _generar(tmp_path, holdout=reporte)


def test_enlaces_incluyen_repo_informes_bancos_observabilidad_y_writeup_si_existe(tmp_path):
    raiz = tmp_path / "repo"
    writeup = raiz / "docs" / "writeups" / "lo-que-aprendi-rompiendo-mi-eval.md"
    _escribir(writeup, {})
    _escribir(raiz / "docs" / "calibracion-humana.md", {})
    sitio = pagina.generar_pagina(salida_dir=raiz / "site", raiz=raiz)
    urls = [enlace["url"] for enlace in sitio.datos["enlaces"]]
    html = sitio.archivos["index"].read_text(encoding="utf-8")
    assert pagina.REPO_URL in urls
    assert f"{pagina.BLOB_URL}/docs/evaluacion-final-v4-sin.md" in urls
    assert f"{pagina.BLOB_URL}/docs/evaluacion-limpia-v4-sin.md" in urls
    assert f"{pagina.BLOB_URL}/docs/evaluacion-bancos/README.md" in urls
    assert f"{pagina.BLOB_URL}/docs/observabilidad.md" in urls
    assert f"{pagina.BLOB_URL}/docs/writeups/lo-que-aprendi-rompiendo-mi-eval.md" in urls
    assert "Write-up (ES)" in html
    assert "English summary" in html
    assert "Límites y lectura honesta" in html
    assert "Perfil" not in html  # el contenido de condiciones se renderiza desde campos conocidos


def test_resumen_ingles_usa_los_mismos_numeros(tmp_path):
    reporte = _reporte_v4(n=37, aciertos=31)
    _, html = _generar(tmp_path, holdout=reporte, calibracion=_calibracion())
    resumen = html.split('id="english-summary"', 1)[1]
    assert "31/37 correct" in resumen
    assert "83.8%" in resumen
    assert "Blind calibration with an external agent (not human, #23; evaluator: agente externo (modelo OpenAI)): raw agreement 84.2%" in resumen
    assert "Cohen&#x27;s κ = 0.710" in resumen or "Cohen's κ = 0.710" in resumen
    assert "N = 40" in resumen


def test_cli_generar_pagina_resultados(tmp_path, capsys):
    raiz = tmp_path / "repo"
    datos = raiz / "docs" / "datos"
    _escribir(datos / pagina.HOLDOUT_V4, _reporte_v4())
    codigo = cli_pagina.main(["--raiz", str(raiz)])
    assert codigo == 0
    salida = capsys.readouterr().out
    assert "Página generada" in salida
    assert (raiz / "site" / "index.html").is_file()
    assert (raiz / "site" / "style.css").is_file()
    assert (raiz / "site" / "datos.json").is_file()


def test_cli_generar_pagina_resultados_con_error(tmp_path, capsys):
    raiz = tmp_path / "repo"
    (raiz / "docs" / "datos").mkdir(parents=True)
    (raiz / "docs" / "datos" / pagina.HOLDOUT_V4).write_text("[]", encoding="utf-8")
    codigo = cli_pagina.main(["--raiz", str(raiz)])
    assert codigo == 1
    assert "Error:" in capsys.readouterr().err
