"""Chequeo de consistencia de la documentación v4 contra los JSON reales.

Sin red: verifica que las cifras clave formateadas de los JSON publicados
(holdout v4, corridas limpias y evaluación MCP) aparezcan en README.md,
README.es.md y site/index.html, que la página esté al día, que los enlaces
relativos existan, y que el write-up, el resumen EN y las notas de release
mantengan extensión, cifras trazables y estado de publicación en LinkedIn.
"""

from __future__ import annotations

import hashlib
import json
import re
import urllib.parse
from pathlib import Path

from rag_sin.estadistica import IntervaloConfianza
from rag_sin.reporte import formatear_intervalo, formatear_porcentaje
from scripts import eval_sin

ROOT = Path(__file__).resolve().parents[1]
DATOS = ROOT / "docs" / "datos"
READMES = ("README.md", "README.es.md")
VIDEO_V4_ASSETS = {
    "rag-sin-v4-demo-2min.mp4": "5c6a23f4cd901b4db3c9f681da606842a3ab6590f78f87fd3e88f6b6a195f346",
    # Hash del SRT con LF normalizado: Git versiona el archivo con LF aunque en Windows el checkout use CRLF.
    "rag-sin-v4-demo-2min.srt": "471c47b164f19438a1cb65f0720269be7430999af744d8c71180e1bd7015bea8",
    "rag-sin-v4-poster.png": "d6995c3e5c2f84d261de2d27665fd55a164906dd5c4ffb12dfc430cd310998d6",
}


def _cargar(nombre: str) -> dict:
    return json.loads((DATOS / nombre).read_text(encoding="utf-8"))


def _pct(proporcion: float) -> str:
    return formatear_porcentaje(proporcion)


def _intervalo(proporcion: dict) -> str:
    datos = proporcion["intervalo"]
    return formatear_intervalo(IntervaloConfianza(datos["inferior"], datos["superior"]))


def _usd(valor: float, decimales: int) -> str:
    texto = f"{valor:,.{decimales}f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"USD {texto}"


def _dec(valor: float, decimales: int) -> str:
    return f"{valor:,.{decimales}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def _ms(valor: float) -> str:
    return _dec(valor, 1) + " ms"


def _fraccion(proporcion: dict) -> str:
    aciertos = proporcion["aciertos"] if "aciertos" in proporcion else proporcion["eventos"]
    return f"{aciertos}/{proporcion['n']}"


def _cifras_reporte_v4(datos: dict) -> list[str]:
    """Cifras formateadas que todo README debe mostrar para un reporte v4."""
    resumen = datos["resumen"]
    primaria = resumen["primaria"]
    cifras = [
        _fraccion(primaria),
        _pct(primaria["proporcion"]),
        _intervalo(primaria),
    ]
    for secundaria in resumen["secundarias"].values():
        if secundaria.get("n"):
            cifras.extend([
                _fraccion(secundaria),
                _pct(secundaria["proporcion"]),
                _intervalo(secundaria),
            ])
    tasa = resumen["tasa_error"]
    cifras.extend([_fraccion(tasa), _pct(tasa["proporcion"]), _intervalo(tasa)])
    cifras.append(_usd(resumen["costo"]["usd"], 4))
    cifras.append(_ms(resumen["latencia_api_ms"]["p50"]))
    cifras.append(_ms(resumen["latencia_api_ms"]["p95"]))
    return cifras


def _cifras_mcp(datos: dict) -> list[str]:
    cifras: list[str] = []
    for modelo, fila in datos["por_modelo"].items():
        for clave in ("seleccion_herramienta", "validez_argumentos", "primaria", "errores"):
            proporcion = fila[clave]
            cifras.extend([_fraccion(proporcion), _pct(proporcion["proporcion"]), _intervalo(proporcion)])
        combinado = datos["modelos"][modelo]["resumen"]["costo_combinado"]["usd_total"]
        cifras.append(_usd(combinado, 4))
        cifras.append(_ms(fila["latencia_p50_ms"]))
        cifras.append(_ms(fila["latencia_p95_ms"]))
    return cifras


def _cifras_reporte_para_html(datos: dict) -> list[str]:
    """Cifras que renderiza site/index.html para un reporte v4."""
    resumen = datos["resumen"]
    primaria = resumen["primaria"]
    cifras = [_pct(primaria["proporcion"]), _intervalo(primaria)]
    for secundaria in resumen["secundarias"].values():
        if secundaria.get("n"):
            cifras.extend([_pct(secundaria["proporcion"]), _intervalo(secundaria)])
    cifras.extend([
        f"{resumen['errores']}/{primaria['n']}",
        _pct(resumen["tasa_error"]["proporcion"]),
        _intervalo(resumen["tasa_error"]),
        _usd(resumen["costo"]["usd"], 6),
        _ms(resumen["latencia_api_ms"]["p50"]),
        _ms(resumen["latencia_api_ms"]["p95"]),
    ])
    return cifras


def _texto(ruta: str) -> str:
    return (ROOT / ruta).read_text(encoding="utf-8")


def test_readmes_muestran_cifras_clave_formateadas_desde_json():
    holdout = _cargar("evaluacion-final-v4-sin.json")
    confirmacion = _cargar("evaluacion-limpia-confirmacion-v4-sin.json")
    primera = _cargar("evaluacion-limpia-v4-sin.json")
    mcp = _cargar("evaluacion-mcp-sin.json")

    esperadas = (
        _cifras_reporte_v4(holdout)
        + _cifras_reporte_v4(confirmacion)
        + _cifras_reporte_v4(primera)
        + _cifras_mcp(mcp)
    )
    # Cifras concretas de control (calculadas aparte contra los JSON).
    for control in ("53/60", "88,3 %", "77,8 %–94,2 %", "26/30", "17/20", "10/10",
                    "132/140", "94,3 %", "89,1 %–97,1 %", "108/120", "114/120",
                    "119/140", "85,0 %", "78,2 %–90,0 %", "16/140", "11,4 %",
                    "22/26", "84,6 %", "66,5 %–93,8 %", "23/26", "88,5 %",
                    "USD 0,1451", "USD 0,3156", "USD 0,2640", "USD 0,0532", "USD 0,0329"):
        assert control in esperadas, f"control no derivado de los JSON: {control}"

    calibracion = _cargar("calibracion-humana-v4-sin.json")["resumen"]
    calibracion_esperadas = (
        f"{calibracion['acuerdo_crudo_coincidencias']}/{calibracion['n_pares']}",
        _pct(calibracion["acuerdo_crudo"]),
        _dec(calibracion["kappa"], 3),
    )
    for readme in READMES:
        texto = _texto(readme)
        faltantes = sorted({cifra for cifra in esperadas if cifra not in texto})
        assert not faltantes, f"{readme} no muestra cifras derivadas de los JSON: {faltantes}"
        for cifra in calibracion_esperadas:
            assert cifra in texto, f"{readme} no muestra la cifra de calibración {cifra}"
        assert "agente externo" in texto.lower() or "external" in texto.lower()
        assert "no es calibración humana" in texto.lower() or "not human calibration" in texto.lower()
        assert "degrad" in texto.lower()
    assert "approve and publish the v4.0.0" not in _texto("README.md")
    assert "aprobar y publicar la release/tag v4.0.0" not in _texto("README.es.md")


def test_pagina_muestra_cifras_vigentes_y_no_la_preliminar():
    holdout = _cargar("evaluacion-final-v4-sin.json")
    confirmacion = _cargar("evaluacion-limpia-confirmacion-v4-sin.json")
    mcp = _cargar("evaluacion-mcp-sin.json")
    html = _texto("site/index.html")

    esperadas = (
        _cifras_reporte_para_html(holdout)
        + _cifras_reporte_para_html(confirmacion)
    )
    # La confirmación es la corrida limpia vigente en la página, no la primera.
    for control in ("88,3 %", "77,8 %–94,2 %", "94,3 %", "89,1 %–97,1 %", "85,0 %",
                    "USD 0,145099", "USD 0,315635", "2/60", "2/140"):
        assert control in esperadas, control
    for fila in mcp["por_modelo"].values():
        for clave in ("seleccion_herramienta", "validez_argumentos", "primaria", "errores"):
            proporcion = fila[clave]
            esperadas.extend([
                _fraccion(proporcion),
                _pct(proporcion["proporcion"]),
                _intervalo(proporcion),
            ])
    for fila in mcp["modelos"].values():
        resumen = fila["resumen"]
        esperadas.append(_usd(resumen["costo"]["usd_total"], 6))
        esperadas.append(_usd(resumen["costo_combinado"]["usd_total"], 6))
        # En la página la latencia MCP se muestra con 3 decimales, sin unidad.
        p50_mcp = _dec(resumen["latencia_ms"]["p50"], 3)
        p95_mcp = _dec(resumen["latencia_ms"]["p95"], 3)
        assert f"<strong>Latencia p50 (ms):</strong> {p50_mcp}" in html
        assert f"<strong>Latencia p95 (ms):</strong> {p95_mcp}" in html
    # En el HTML los porcentajes y los IC llevan espacio antes del % y los
    # importes de costo se muestran con 6 decimales.
    for cifra in esperadas:
        if cifra.endswith(" ms") or cifra.startswith("USD ") or "%" in cifra:
            assert cifra in html, f"site/index.html no muestra {cifra!r}"
    # Las celdas de la tabla primaria del holdout y de la confirmación.
    assert '<td class="num">60</td><td class="num">53</td><td class="num">88,3 %</td>' in html
    assert '<td class="num">140</td><td class="num">132</td><td class="num">94,3 %</td>' in html
    assert '<td class="num">30</td><td class="num">26</td><td class="num">86,7 %</td>' in html
    assert '<td class="num">120</td><td class="num">108</td><td class="num">90,0 %</td>' in html
    assert "2/60 (3,3 %; IC 95 % 0,9 %–11,4 %)" in html
    assert "2/140 (1,4 %; IC 95 % 0,4 %–5,1 %)" in html
    # Resultados MCP vigentes (no la corrida preliminar con 3/26).
    assert "<strong>Selección de herramienta:</strong> 23/26 (88,5 %; IC 95 % 71,0 %–96,0 %)" in html
    assert "<strong>Selección de herramienta:</strong> 22/26 (84,6 %; IC 95 % 66,5 %–93,8 %)" in html
    assert "mcp-v1 — 26 tareas" in html
    assert re.search(r"(?<!\d)3/26\b", html) is None and "11,5 %" not in html
    # Calibración con agente externo (no humana) publicada desde el JSON.
    calibracion = _cargar("calibracion-humana-v4-sin.json")["resumen"]
    assert "Calibración ciega con agente externo (no humana)" in html
    assert f"{_pct(calibracion['acuerdo_crudo'])} ({calibracion['acuerdo_crudo_coincidencias']}/{calibracion['n_pares']})" in html
    assert _dec(calibracion["kappa"], 3) in html
    assert "agente externo (modelo OpenAI)" in html
    assert "Blind calibration with an external agent (not human, #23; evaluator: agente externo (modelo OpenAI))" in html
    assert "pendiente de calibración con evaluador externo (#23)" not in html.lower()


def test_pagina_esta_al_dia_y_reportes_son_consistentes():
    assert eval_sin.verificar_pagina_al_dia(ROOT)
    mensajes = eval_sin.verificar_reportes_publicados(ROOT)
    assert any("evaluacion-final-v4-sin.json" in mensaje for mensaje in mensajes)
    assert any("evaluacion-limpia-confirmacion-v4-sin.json" in mensaje for mensaje in mensajes)
    assert any("evaluacion-limpia-v4-sin.json" in mensaje for mensaje in mensajes)


def _enlaces_markdown(texto: str) -> list[str]:
    return re.findall(r"\]\(([^)\s]+)\)", texto)


def _destinos_relativos(documento: str) -> list[tuple[str, Path]]:
    ruta_doc = ROOT / documento
    destinos: list[tuple[str, Path]] = []
    for destino in _enlaces_markdown(ruta_doc.read_text(encoding="utf-8")):
        if destino.startswith(("http://", "https://", "mailto:", "#")):
            continue
        limpio = destino.split("#", 1)[0].split("?", 1)[0]
        if not limpio:
            continue
        destinos.append((destino, (ruta_doc.parent / limpio).resolve()))
    return destinos


def test_enlaces_relativos_existen_en_readmes_y_documentos_v4():
    documentos = [
        "README.md",
        "README.es.md",
        "docs/README.md",
        "docs/evaluacion-final-v4-sin.md",
        "docs/en/evaluation.md",
        "docs/release-notes-v4.0.0.md",
        "docs/demostracion-v4-sin.md",
        "docs/writeups/lo-que-aprendi-rompiendo-mi-eval.md",
        "docs/writeups/lo-que-aprendi-rompiendo-mi-eval-en.md",
    ]
    rotos: list[str] = []
    for documento in documentos:
        for destino, ruta in _destinos_relativos(documento):
            if not ruta.exists():
                rotos.append(f"{documento}: {destino}")
    assert not rotos, "enlaces relativos rotos: " + "; ".join(rotos)


def test_readmes_enlazan_informes_v4_y_documentos_de_cierre():
    requeridos = [
        "docs/evaluacion-final-v4-sin.md",
        "docs/evaluacion-limpia-confirmacion-v4-sin.md",
        "docs/evaluacion-limpia-v4-sin.md",
        "docs/evaluacion-mcp-sin.md",
        "docs/evaluacion-mcp-sin-preliminar.md",
        "docs/calibracion-humana.md",
        "docs/calibracion-humana-v4/",
        "docs/evaluacion-bancos/README.md",
        "docs/evaluacion-bancos/preregistro-v4.json",
        "docs/evaluacion-bancos/banco-final-v4.json",
        "docs/observabilidad.md",
        "docs/pagina-resultados.md",
        "docs/despliegue-publico.md",
        "docs/demostracion-v4-sin.md",
        "docs/rag-sin-v4-demo-2min.mp4",
        "docs/rag-sin-v4-demo-2min.srt",
        "docs/rag-sin-v4-poster.png",
        "docs/release-notes-v4.0.0.md",
        "docs/writeups/lo-que-aprendi-rompiendo-mi-eval.md",
        "docs/writeups/lo-que-aprendi-rompiendo-mi-eval-en.md",
        "docs/en/evaluation.md",
        "site/index.html",
        "docs/README.md",
        "GLOSSARY.md",
        "docs/adr/0009-servidor-mcp-rag-sin.md",
        "docs/adr/0010-juez-independiente-y-otel-genai.md",
    ]
    for readme in READMES:
        enlazados = {destino.split("#", 1)[0] for destino in _enlaces_markdown(_texto(readme))}
        faltan = [ruta for ruta in requeridos if ruta not in enlazados]
        assert not faltan, f"{readme} no enlaza: {faltan}"
    indice = _texto("docs/README.md")
    for ruta in ("writeups/lo-que-aprendi-rompiendo-mi-eval.md", "writeups/lo-que-aprendi-rompiendo-mi-eval-en.md",
                 "release-notes-v4.0.0.md", "evaluacion-mcp-sin.md", "evaluacion-limpia-confirmacion-v4-sin.md",
                 "evaluacion-final-v4-sin.md", "calibracion-humana.md"):
        assert f"]({ruta})" in indice, f"docs/README.md no enlaza {ruta}"


def _urls(texto: str) -> list[str]:
    return re.findall(r"https?://[^\s>)\]]+", texto)


def _comprobar_urls_del_repo(texto: str, documento: str) -> None:
    """Solo permite URLs del repo que apunten a archivos existentes."""
    for url in _urls(texto):
        match = re.fullmatch(
            r"https://github\.com/JuanAresse/rag-sin/(?:blob|tree)/main/(.+)", url.rstrip(".,;:")
        )
        assert match, f"{documento}: URL no verificable o inventada: {url}"
        ruta = urllib.parse.unquote(match.group(1)).split("#", 1)[0].rstrip("/")
        assert (ROOT / ruta).exists(), f"{documento}: URL a archivo inexistente: {url}"


def test_writeup_es_tiene_extension_resultados_y_enlaces_verificables():
    documento = "docs/writeups/lo-que-aprendi-rompiendo-mi-eval.md"
    texto = _texto(documento)
    palabras = len(texto.split())
    assert 800 <= palabras <= 1500, f"write-up ES tiene {palabras} palabras"
    assert "# Lo que aprendí rompiendo mi propio eval" in texto
    assert "## Tres resultados incómodos" in texto
    for numero in ("### 1.", "### 2.", "### 3."):
        assert numero in texto
    assert "post de LinkedIn" in texto and "publicado por el owner el 23/12/2026" in texto
    assert "versión del repo" in texto and "sin publicación en Dev.to" in texto
    assert "no se realizó" not in texto and "OK del owner" not in texto
    assert "no calibración humana" in texto.lower()
    calibracion = _cargar("calibracion-humana-v4-sin.json")["resumen"]
    par = f"{calibracion['acuerdo_crudo_coincidencias']}/{calibracion['n_pares']}"
    assert par in texto and _dec(calibracion["kappa"], 3) in texto
    _comprobar_urls_del_repo(texto, documento)

    holdout = _cargar("evaluacion-final-v4-sin.json")["resumen"]["primaria"]
    confirmacion = _cargar("evaluacion-limpia-confirmacion-v4-sin.json")["resumen"]["primaria"]
    primera = _cargar("evaluacion-limpia-v4-sin.json")["resumen"]["primaria"]
    mcp = _cargar("evaluacion-mcp-sin.json")
    preliminar = _cargar("evaluacion-mcp-sin-preliminar.json")
    for proporcion in (holdout, confirmacion, primera):
        assert _fraccion(proporcion) in texto
        assert _pct(proporcion["proporcion"]) in texto
    assert _intervalo(holdout) in texto and _intervalo(confirmacion) in texto
    # Éxito MCP vigente (ambos modelos) y éxito de la corrida preliminar.
    for modelo in ("deepseek-v4.1-flash", "claude-haiku-5-5"):
        exito = mcp["por_modelo"][modelo]["primaria"]
        assert _fraccion(exito) in texto and _pct(exito["proporcion"]) in texto
    exito_preliminar = preliminar["modelos"]["claude-haiku-5-5"]["resumen"]["exito"]
    assert _fraccion(exito_preliminar) in texto and _pct(exito_preliminar["proporcion"]) in texto
    for fragmento in ("16 errores", "2 errores de 140", "2/4", "0/4", "1/3", "3/3", "0,8839"):
        assert fragmento in texto, f"falta en el write-up: {fragmento}"


def test_resumen_en_tiene_extension_y_estado_de_publicacion_en_linkedin():
    documento = "docs/writeups/lo-que-aprendi-rompiendo-mi-eval-en.md"
    texto = _texto(documento)
    palabras = len(texto.split())
    assert 150 <= palabras <= 250, f"resumen EN tiene {palabras} palabras"
    assert "linkedin post published by the owner on 2026-12-23" in texto.lower()
    assert "repository version only" in texto.lower()
    assert "not yet published" not in texto.lower()
    assert "owner approval" not in texto.lower()
    assert "external" in texto.lower() and "not a human" in texto.lower()
    calibracion = _cargar("calibracion-humana-v4-sin.json")["resumen"]
    assert f"{calibracion['acuerdo_crudo_coincidencias']}/{calibracion['n_pares']}" in texto
    assert _dec(calibracion["kappa"], 3) in texto
    for fragmento in ("53/60", "88,3 %", "77,8 %–94,2 %", "132/140", "94,3 %",
                      "16/140", "2/140", "22/26", "3/26"):
        assert fragmento in texto, f"falta en el resumen EN: {fragmento}"
    _comprobar_urls_del_repo(texto, documento)


def test_video_v4_publicado_en_repo_y_sin_guion_obsoleto():
    for nombre, esperado in VIDEO_V4_ASSETS.items():
        archivo = ROOT / "docs" / nombre
        assert archivo.is_file(), nombre
        datos = archivo.read_bytes()
        if nombre.endswith(".srt"):
            datos = datos.replace(b"\r\n", b"\n")
        assert hashlib.sha256(datos).hexdigest() == esperado
    assert "recording and editing are a pending human step" not in _texto("README.md")
    assert "la grabación y la edición son un paso humano pendiente" not in _texto("README.es.md")
    guion = _texto("docs/demostracion-v4-sin.md")
    assert "Estado: publicado" in guion
    assert "Cuidado al grabar" not in guion


def test_notas_de_release_v4_publicadas():
    documento = "docs/release-notes-v4.0.0.md"
    texto = _texto(documento)
    assert "# Notas de release v4.0.0" in texto
    assert "release v4.0.0 publicada" in texto
    assert "tag `v4.0.0` y la release de GitHub fueron creados" in texto
    assert "NO se crearon" not in texto
    assert "requieren aprobación del owner" in texto  # solo página/demo
    assert "post de LinkedIn del write-up v4 fue publicado por el owner el 23/12/2026" in texto
    assert "la publicación del write-up queda como paso humano" not in texto
    assert "no calibración humana" in texto.lower()
    calibracion = _cargar("calibracion-humana-v4-sin.json")["resumen"]
    assert f"{calibracion['acuerdo_crudo_coincidencias']}/{calibracion['n_pares']}" in texto
    assert _dec(calibracion["kappa"], 3) in texto
    assert "aprobación del owner" in texto
    holdout = _cargar("evaluacion-final-v4-sin.json")
    confirmacion = _cargar("evaluacion-limpia-confirmacion-v4-sin.json")
    primera = _cargar("evaluacion-limpia-v4-sin.json")
    mcp = _cargar("evaluacion-mcp-sin.json")
    for datos in (holdout, confirmacion, primera):
        primaria = datos["resumen"]["primaria"]
        assert _fraccion(primaria) in texto
        assert _pct(primaria["proporcion"]) in texto
        assert _intervalo(primaria) in texto
        assert _usd(datos["resumen"]["costo"]["usd"], 4) in texto
        assert _ms(datos["resumen"]["latencia_api_ms"]["p50"]) in texto
        assert _ms(datos["resumen"]["latencia_api_ms"]["p95"]) in texto
    for modelo, fila in mcp["por_modelo"].items():
        exito = fila["primaria"]
        assert _fraccion(exito) in texto and _pct(exito["proporcion"]) in texto
        combinado = mcp["modelos"][modelo]["resumen"]["costo_combinado"]["usd_total"]
        assert _usd(combinado, 6) in texto
    assert "3/26" in texto and "11,5 %" in texto  # anexo preliminar explícito
    assert "0,8839" in texto and "3,00" in texto  # ledger de presupuesto de la Fase B
    _comprobar_urls_del_repo(texto, documento)


def test_reportes_v4_migrados_reclasifican_desalineaciones_y_tarifas():
    holdout = _cargar("evaluacion-final-v4-sin.json")
    confirmacion = _cargar("evaluacion-limpia-confirmacion-v4-sin.json")
    primera = _cargar("evaluacion-limpia-v4-sin.json")
    nota = (
        "22/12/2026: se reclasificaron como error los intentos de auditoría desalineados "
        "(antes quedaban como ok); métricas y totales recalculados."
    )
    for datos, total, formato in ((holdout, 12, 12), (confirmacion, 22, 22), (primera, 16, 11)):
        resumen = datos["resumen"]
        assert resumen["fallos_proveedor"]["total"] == total
        assert resumen["fallos_auditoria_formato"] == formato
        assert "tarifas_usd_millon" not in datos
        assert datos["tarifas"]["fuente"] == "usage.opencode.list_cost verificado 2026-12-21"
        assert set(datos["tarifas"]["modelos"]) == {"deepseek-v4.1-flash", "claude-haiku-5-5"}
        assert datos["nota_revision"] == nota
        assert "tarifas_usd_millon" not in datos
    assert holdout["resumen"]["primaria"]["aciertos"] == 53
    assert confirmacion["resumen"]["primaria"]["aciertos"] == 132
    assert primera["resumen"]["primaria"]["aciertos"] == 119
    assert primera["resumen"]["fallos_proveedor"]["por_etapa"] == {"generacion": 5, "auditoria": 11}
    assert "fallos_proveedor=14" not in json.dumps(primera)

    def auditor(casos, case_id):
        return next(caso for caso in casos if caso["id"] == case_id)["auditor"]

    assert [c["resultado"] for c in auditor(holdout["casos"], "v4-06")] == ["error", "ok"]
    assert "Auditoría desalineada" in (auditor(holdout["casos"], "v4-06")[0]["error"] or "")
    assert [c["resultado"] for c in auditor(holdout["casos"], "v4-07")] == ["error", "error", "ok"]
    assert [c["resultado"] for c in auditor(confirmacion["casos"], "sin-judicial-15")] == ["error", "error", "error"]
    assert [c["resultado"] for c in auditor(confirmacion["casos"], "v2-30")] == ["error", "ok"]
    assert [c["resultado"] for c in auditor(primera["casos"], "tanda05-08")] == ["error"]
    assert [c["resultado"] for c in auditor(primera["casos"], "v2-56")] == ["error"]


def test_informe_consolidado_y_resumen_en_contienen_todas_las_mediciones():
    for documento in ("docs/evaluacion-final-v4-sin.md", "docs/en/evaluation.md"):
        texto = _texto(documento)
        for datos in (
            _cargar("evaluacion-final-v4-sin.json"),
            _cargar("evaluacion-limpia-confirmacion-v4-sin.json"),
            _cargar("evaluacion-limpia-v4-sin.json"),
        ):
            primaria = datos["resumen"]["primaria"]
            assert _fraccion(primaria) in texto, f"{documento}: falta {_fraccion(primaria)}"
            assert _pct(primaria["proporcion"]) in texto, f"{documento}: falta {_pct(primaria['proporcion'])}"
            assert _intervalo(primaria) in texto, f"{documento}: falta {_intervalo(primaria)}"
        mcp = _cargar("evaluacion-mcp-sin.json")
        for fila in mcp["por_modelo"].values():
            assert _fraccion(fila["primaria"]) in texto
            assert _pct(fila["primaria"]["proporcion"]) in texto
        assert ("pendiente" in texto.lower() or "pending" in texto.lower()) and "#23" in texto
        assert "Anexo de robustez" in texto or "robustness annex" in texto.lower()
        assert "3/26" in texto and "11,5 %" in texto
