import argparse
import json
import shutil
from pathlib import Path

import pytest

from rag_sin import pagina
from rag_sin.reporte import generar_markdown_v4
from scripts import eval_sin
from scripts import evaluar_final_compose_sin as compose_launcher

ROOT = Path(__file__).resolve().parents[1]


def _prop(n, aciertos):
    return {
        "n": n,
        "aciertos": aciertos,
        "proporcion": None if n == 0 else aciertos / n,
        "intervalo": None,
    }


def _reporte_minimo(*, degradada=True, n=2, aciertos=1):
    casos = [
        {
            "id": f"v4-{i:02d}", "banco": "respondible", "resultado_esperado": "respuesta_con_evidencia",
            "categoria": "ley", "habilidades": ["paráfrasis"], "error": None,
            "auditoria": {"correccion": "correcta" if i <= aciertos else "parcial"},
        }
        for i in range(1, n + 1)
    ]
    errores = [{"id": "v4-99", "etapa": "auditoria", "clase": "ErrorJuez", "mensaje": "x"}] if degradada else []
    if degradada:
        casos[0] = {**casos[0], "error": "ErrorJuez: x", "auditoria": None}
        aciertos = max(aciertos - 1, 0)
    return {
        "perfil": "holdout_v4",
        "proveedor": "fake",
        "condiciones": {},
        "resumen": {
            "casos": n,
            "errores": len(errores),
            "correccion": {"correcta": aciertos},
            "primaria": _prop(n, aciertos),
            "secundarias": {},
        },
        "degradada": degradada,
        "motivos_degradada": ["errores=1"] if degradada else [],
        "completa": True,
        "errores": errores,
        "por_grupo": {"respondible": {"primaria": _prop(n, aciertos)}},
        "por_categoria": {"ley": {"primaria": _prop(n, aciertos)}},
        "por_resultado_esperado": {"respuesta_con_evidencia": {"primaria": _prop(n, aciertos)}},
        "por_habilidad": {"paráfrasis": {"primaria": _prop(n, aciertos)}},
        "casos": casos,
    }


def _escribir(path: Path, datos):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def _raiz_minima(tmp_path: Path) -> Path:
    raiz = tmp_path / "repo"
    for rel in (
        "docs/evaluacion-bancos/preregistro-v4.json",
        "docs/evaluacion-bancos/preregistro-v4.md",
        "docs/evaluacion-bancos/banco-final.json",
        "docs/evaluacion-bancos/banco-final-v2.json",
        "docs/evaluacion-bancos/banco-final-v3.json",
        "docs/evaluacion-bancos/manifiesto-v3.json",
        "docs/datos/registro-evaluacion-desarrollo-sin.json",
        "docs/datos/corpus-cierre-sin.json.gz",
    ):
        destino = raiz / rel
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / rel, destino)
    return raiz


# ---------------------------------------------------------------------------
# Verificaciones offline
# ---------------------------------------------------------------------------


def test_verificar_preregistro_publicado_real_coincide_con_el_archivo():
    resumen = eval_sin.verificar_preregistro_publicado(ROOT)
    prereg = json.loads((ROOT / "docs/evaluacion-bancos/preregistro-v4.json").read_text(encoding="utf-8"))
    assert resumen["n"] == prereg["n"]
    assert resumen["commit"] == prereg["commit"]
    assert resumen["banco_sha256"] == prereg["banco_sha256"]
    estratos = prereg["estratos"]["por_categoria_resultado"]
    assert resumen["respondibles"] == sum(v for k, v in estratos.items() if k.endswith("respuesta_con_evidencia"))
    assert resumen["insuficiencias"] == sum(v for k, v in estratos.items() if k.endswith("evidencia_insuficiente"))
    assert resumen["fuera_de_alcance"] == sum(v for k, v in estratos.items() if k.endswith("fuera_de_alcance"))


def test_verificar_preregistro_publicado_detecta_manipulaciones(tmp_path):
    raiz = _raiz_minima(tmp_path)
    assert eval_sin.verificar_preregistro_publicado(raiz)["n"] > 0
    ruta = raiz / "docs/evaluacion-bancos/preregistro-v4.json"
    original = json.loads(ruta.read_text(encoding="utf-8"))

    manipulaciones = [
        ("hash_previo", lambda p: p["bancos_previos_sha256"].__setitem__("banco-final.json", "0" * 64), "hash"),
        ("prompt", lambda p: p["prompts"].__setitem__("juez_sha256", "0" * 64), "prompt"),
        ("modelo", lambda p: p["modelos"].__setitem__("juez", "otro-modelo"), "modelo juez"),
        ("n", lambda p: p.__setitem__("n", p["n"] - 2), "n="),
        ("estratos", lambda p: p["estratos"]["por_categoria_resultado"].__setitem__("ley|respuesta_con_evidencia", 1),
         "estratos"),
        ("coleccion", lambda p: p.__setitem__("coleccion", "otra"), "coleccion"),
        ("commit", lambda p: p.__setitem__("commit", "xyz"), "commit"),
        ("fecha", lambda p: p.__setitem__("fecha_utc", "2026-12-21T00:00:00"), "zona horaria"),
        ("tarifa", lambda p: p["tarifas"]["modelos"]["deepseek-v4.1-flash"].__setitem__(
            "output_usd_per_million", 0.99), "tarifa"),
        ("reintentos", lambda p: p["configuracion"].__setitem__("reintentos_juez", 1), "reintentos_juez"),
    ]
    for _nombre, mutar, patron in manipulaciones:
        datos = json.loads(json.dumps(original))
        mutar(datos)
        _escribir(ruta, datos)
        with pytest.raises(eval_sin.ErrorEval, match=patron):
            eval_sin.verificar_preregistro_publicado(raiz)
    _escribir(ruta, original)
    (raiz / "docs/evaluacion-bancos/preregistro-v4.md").unlink()
    with pytest.raises(eval_sin.ErrorEval, match="resumen Markdown"):
        eval_sin.verificar_preregistro_publicado(raiz)


def test_verificar_reportes_publicados_json_y_markdown_consistentes(tmp_path):
    raiz = tmp_path / "repo"
    datos = raiz / "docs" / "datos"
    reporte = _reporte_minimo()
    ruta_json = datos / "evaluacion-final-v4-sin.json"
    _escribir(ruta_json, reporte)
    assert eval_sin.verificar_reportes_publicados(raiz) == [
        "docs/datos/evaluacion-final-v4-sin.json: reporte consistente."
    ]
    ruta_json.with_suffix(".md").write_text(generar_markdown_v4(reporte), encoding="utf-8")
    assert "reporte y Markdown consistentes" in eval_sin.verificar_reportes_publicados(raiz)[0]

    ruta_json.with_suffix(".md").write_text("# otro reporte\n", encoding="utf-8")
    with pytest.raises(eval_sin.ErrorEval, match="no coincide con el JSON"):
        eval_sin.verificar_reportes_publicados(raiz)

    ruta_json.with_suffix(".md").write_text(generar_markdown_v4(reporte), encoding="utf-8")
    incoherente = json.loads(json.dumps(reporte))
    incoherente["degradada"] = False
    _escribir(ruta_json, incoherente)
    with pytest.raises(eval_sin.ErrorEval, match="no es coherente"):
        eval_sin.verificar_reportes_publicados(raiz)

    incoherente = json.loads(json.dumps(reporte))
    incoherente["por_grupo"]["respondible"]["primaria"]["n"] = 99
    _escribir(ruta_json, incoherente)
    with pytest.raises(eval_sin.ErrorEval, match="por_grupo"):
        eval_sin.verificar_reportes_publicados(raiz)

    incoherente = json.loads(json.dumps(reporte))
    incoherente["resumen"]["primaria"]["aciertos"] = 99
    _escribir(ruta_json, incoherente)
    with pytest.raises(eval_sin.ErrorEval, match="aciertos"):
        eval_sin.verificar_reportes_publicados(raiz)


def test_verificar_banco_v4_publicado_si_existe(tmp_path):
    raiz = _raiz_minima(tmp_path)
    assert "todavía no está" in eval_sin.verificar_banco_v4_publicado_si_existe(raiz)
    banco_path = raiz / "docs" / "evaluacion-bancos" / "banco-holdout-v4.json"
    _escribir(banco_path, {"revision_corpus": "x", "sha256_instantanea": "y", "casos": []})
    with pytest.raises(eval_sin.ErrorEval, match="SHA-256 no coincide"):
        eval_sin.verificar_banco_v4_publicado_si_existe(raiz)


def test_verificar_reporte_legacy_v3_consistente_e_inconsistente(tmp_path):
    raiz = tmp_path / "repo"
    legacy = {
        "casos": [
            {"id": "a", "banco": "regresion", "auditoria": {"correccion": "correcta"}, "error": None},
            {"id": "b", "banco": "final", "auditoria": {"correccion": "parcial"}, "error": None},
        ],
        "resumen": {"casos": 2, "correccion": {"correcta": 1, "parcial": 1}},
    }
    _escribir(raiz / "docs" / "datos" / pagina.LEGACY_V3, legacy)
    mensajes = eval_sin.verificar_reportes_publicados(raiz)
    assert "reporte histórico v3 consistente" in mensajes[0]
    legacy["resumen"]["correccion"]["correcta"] = 2
    _escribir(raiz / "docs" / "datos" / pagina.LEGACY_V3, legacy)
    with pytest.raises(eval_sin.ErrorEval, match="correccion.correcta"):
        eval_sin.verificar_reportes_publicados(raiz)


def test_reproducir_regenera_pagina_y_verifica_sin_red(tmp_path, capsys):
    salida = tmp_path / "site"
    pasos = eval_sin.reproducir(ROOT, salida_dir=salida)
    texto = "\n".join(pasos)
    assert "Banco abierto v1 verificado" in texto
    assert "Banco abierto v3 verificado" in texto
    assert "Pre-registro v4 publicado verificado" in texto
    assert "Página estática regenerada" in texto
    assert "Página estática al día" in texto
    assert (salida / "index.html").is_file()
    assert (salida / "style.css").is_file()
    assert (salida / "datos.json").is_file()
    # Segunda ejecución: la página recién generada está al día.
    assert eval_sin.verificar_pagina_al_dia(ROOT, salida_dir=salida)[0].startswith("Página estática al día")
    (salida / "index.html").write_text("manipulada", encoding="utf-8")
    with pytest.raises(eval_sin.ErrorEval, match="no está al día"):
        eval_sin.verificar_pagina_al_dia(ROOT, salida_dir=salida)


def test_verificar_pagina_al_dia_detecta_faltantes(tmp_path):
    raiz = tmp_path / "repo"
    with pytest.raises(eval_sin.ErrorEval, match="falta index.html"):
        eval_sin.verificar_pagina_al_dia(raiz)
    eval_sin.regenerar_pagina(raiz)
    assert eval_sin.verificar_pagina_al_dia(raiz)[0].startswith("Página estática al día")
    (raiz / "site" / "datos.json").unlink()
    with pytest.raises(eval_sin.ErrorEval, match="falta datos.json"):
        eval_sin.verificar_pagina_al_dia(raiz)


def _raiz_informes(tmp_path: Path) -> Path:
    raiz = tmp_path / "repo"
    for rel in (
        "docs/datos/evaluacion-final-v4-sin.json",
        "docs/datos/evaluacion-limpia-v4-sin.json",
        "docs/datos/evaluacion-limpia-confirmacion-v4-sin.json",
        "docs/datos/evaluacion-mcp-sin.json",
        "docs/datos/evaluacion-mcp-sin-preliminar.json",
        "docs/datos/evaluacion-final-v3-sin.json",
        "docs/calibracion-humana-v4/manifiesto.json",
        "docs/evaluacion-final-v4-sin.md",
        "docs/evaluacion-limpia-v4-sin.md",
        "docs/evaluacion-limpia-confirmacion-v4-sin.md",
        "docs/evaluacion-mcp-sin.md",
    ):
        destino = raiz / rel
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / rel, destino)
    return raiz


def test_informes_v4_generados_coinciden_con_archivos_commiteados(tmp_path):
    from rag_sin import informes

    mensajes = eval_sin.verificar_informes_publicados(ROOT)
    assert len(mensajes) == 4
    assert any("evaluacion-final-v4-sin.md" in m for m in mensajes)
    generados = informes.generar_informes()
    assert set(generados) == {
        "docs/evaluacion-final-v4-sin.md",
        "docs/evaluacion-limpia-v4-sin.md",
        "docs/evaluacion-limpia-confirmacion-v4-sin.md",
        "docs/evaluacion-mcp-sin.md",
    }
    for relativa, texto in generados.items():
        assert texto.encode("utf-8") == (ROOT / relativa).read_bytes().replace(b"\r\n", b"\n")
    # Un cambio manual en un número rompe la verificación con diff claro.
    raiz = _raiz_informes(tmp_path)
    ruta = raiz / "docs" / "evaluacion-limpia-v4-sin.md"
    original = ruta.read_text(encoding="utf-8")
    ruta.write_text(original.replace("119/140", "999/140", 1), encoding="utf-8")
    with pytest.raises(eval_sin.ErrorEval, match="difiere del generado"):
        eval_sin.verificar_informes_publicados(raiz)
    # El comando de regeneración repara el archivo.
    assert eval_sin.regenerar_informes_publicados(raiz)
    assert eval_sin.verificar_informes_publicados(raiz)
    assert "999/140" not in ruta.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# Dry-run fake
# ---------------------------------------------------------------------------


def test_construir_banco_sintetico_es_valido_y_determinista(tmp_path):
    banco_a = eval_sin.construir_banco_sintetico(ROOT)
    banco_b = eval_sin.construir_banco_sintetico(ROOT)
    assert banco_a == banco_b
    assert len(banco_a["casos"]) == 56
    ruta = tmp_path / "banco.json"
    _escribir(ruta, banco_a)
    _, resumen = eval_sin.verificador.verificar_banco_v4(ruta)
    assert resumen["total"] == 56
    assert (resumen["respondibles"], resumen["insuficiencias"], resumen["fuera_de_alcance"]) == (30, 20, 6)


def test_ejecutar_fake_produce_json_md_y_pagina_sin_tocar_publicados(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(ROOT)
    workdir = tmp_path / "fuera-del-repo" / "fake"
    salida = eval_sin.ejecutar_fake(workdir=workdir, root=ROOT)
    assert salida["perfil"] == "holdout_v4"
    assert salida["temporal"] is False
    assert salida["casos"] == 56
    assert salida["primaria"]["n"] == 56
    assert salida["primaria"]["aciertos"] == 56
    assert salida["degradada"] is False
    json_path = Path(salida["json"])
    md_path = Path(salida["md"])
    pagina_path = Path(salida["pagina"])
    assert json_path.is_file() and md_path.is_file() and pagina_path.is_file()
    reporte = json.loads(json_path.read_text(encoding="utf-8"))
    assert reporte["completa"] is True
    assert len(reporte["casos"]) == 56
    assert md_path.read_text(encoding="utf-8").startswith("# Evaluación RAG del SIN — Holdout ciego v4")
    html = pagina_path.read_text(encoding="utf-8")
    assert "Holdout ciego v4" in html
    assert '<td class="num">56</td><td class="num">56</td>' in html
    assert "Pendiente de calibración con evaluador externo (#23)" in html
    assert "Pendiente de evaluación MCP (#24)" in html
    # El JSON y el Markdown sintéticos son coherentes con su página.
    assert eval_sin.verificar_consistencia_reporte_v4(reporte, "holdout") is None


def test_ejecutar_fake_rechaza_workdir_en_docs_o_site(tmp_path):
    with pytest.raises(eval_sin.ErrorEval, match="docs/ ni site"):
        eval_sin.ejecutar_fake(workdir=ROOT / "docs" / "datos", root=ROOT)
    with pytest.raises(eval_sin.ErrorEval, match="docs/ ni site"):
        eval_sin.ejecutar_fake(workdir=ROOT / "site", root=ROOT)


# ---------------------------------------------------------------------------
# Corrida real: validación de clave, salida y argumentos
# ---------------------------------------------------------------------------


def test_construir_args_run_holdout_y_limpio():
    assert eval_sin.construir_args_run(
        holdout_v4="banco.json", preregistro="pre.json", output="out.json",
        workers=1, reintentos_juez=2, url="http://q:6333", alias="a", rates=(0.1, 0.2, 0.3),
        nueva_version=True,
    ) == [
        "--holdout-v4", "banco.json", "--preregistro", "pre.json", "--output", "out.json",
        "--workers", "1", "--reintentos-juez", "2", "--url", "http://q:6333", "--alias", "a",
        "--rates", "0.1", "0.2", "0.3", "--nueva-version",
    ]
    assert eval_sin.construir_args_run(perfil="limpio", output="limpio.json") == [
        "--perfil", "limpio", "--output", "limpio.json",
    ]


@pytest.mark.parametrize("kwargs, patron", [
    ({}, "requiere --holdout-v4"),
    ({"holdout_v4": "b.json"}, "requiere --preregistro"),
    ({"preregistro": "p.json", "perfil": "limpio"}, "solo se usa con --holdout-v4"),
    ({"holdout_v4": "b.json", "preregistro": "p.json", "perfil": "limpio"}, "no se combina"),
    ({"perfil": "otro"}, "--perfil"),
    ({"holdout_v4": "b.json", "preregistro": "p.json", "nueva_version": False, "workers": 0}, "workers"),
    ({"holdout_v4": "b.json", "preregistro": "p.json", "reintentos_juez": 3}, "reintentos-juez"),
    ({"perfil": "limpio", "nueva_version": True}, "nueva-version"),
    ({"perfil": "limpio", "rates": (1.0, 2.0)}, "tres valores"),
])
def test_construir_args_run_rechaza_combinaciones(kwargs, patron):
    kwargs.setdefault("output", "out.json")
    with pytest.raises(eval_sin.ErrorEval, match=patron):
        eval_sin.construir_args_run(**kwargs)


def test_validar_salida_run_no_permite_docs_datos_ni_sobrescribir(tmp_path):
    raiz = tmp_path / "repo"
    (raiz / "docs" / "datos").mkdir(parents=True)
    with pytest.raises(eval_sin.ErrorEval, match="docs/datos"):
        eval_sin.validar_salida_run(raiz / "docs" / "datos" / "resultado.json", root=raiz, holdout=True)
    salida = tmp_path / "holdout.json"
    assert eval_sin.validar_salida_run(salida, root=raiz, holdout=True) == salida.resolve()
    salida.write_text("{}", encoding="utf-8")
    with pytest.raises(eval_sin.ErrorEval, match="corrida única no se sobrescribe"):
        eval_sin.validar_salida_run(salida, root=raiz, holdout=True)
    assert eval_sin.validar_salida_run(
        salida, root=raiz, holdout=True, permitir_existente=True
    ) == salida.resolve()
    with pytest.raises(eval_sin.ErrorEval, match="corrida limpia no admite"):
        eval_sin.validar_salida_run(salida, root=raiz, holdout=False)


def test_validar_entorno_corrida_pide_opencode_go_y_clave():
    with pytest.raises(eval_sin.ErrorEval, match="pendiente de clave OpenCode Go"):
        eval_sin.validar_entorno_corrida({})
    with pytest.raises(eval_sin.ErrorEval, match="pendiente de clave OpenCode Go"):
        eval_sin.validar_entorno_corrida({"SIN_PROVIDER": "opencode_go"})
    with pytest.raises(eval_sin.ErrorEval, match="requiere SIN_PROVIDER=opencode_go"):
        eval_sin.validar_entorno_corrida({"SIN_PROVIDER": "fake"})
    config = eval_sin.validar_entorno_corrida(
        {"SIN_PROVIDER": "opencode_go", "OPENCODE_API_KEY": "sk-prueba"}
    )
    assert config.provider == "opencode_go"
    assert eval_sin.validar_entorno_corrida({"SIN_PROVIDER": "fake"}, exigir_opencode_go=False).provider == "fake"


def _namespace_run(**overrides):
    parser = eval_sin._construir_parser()
    base = ["run", "--holdout-v4", "banco.json", "--preregistro", "pre.json", "--output", "salida.json"]
    args = parser.parse_args(base)
    for clave, valor in overrides.items():
        setattr(args, clave, valor)
    return args


def test_ejecutar_run_sin_clave_falla_con_mensaje_claro(tmp_path, capsys):
    args = _namespace_run(output=tmp_path / "out.json", holdout_v4=tmp_path / "banco.json",
                          preregistro=tmp_path / "pre.json")
    with pytest.raises(eval_sin.ErrorEval, match="pendiente de clave OpenCode Go"):
        eval_sin.ejecutar_run(args, env={"SIN_PROVIDER": "opencode_go"})
    codigo = eval_sin.main([
        "run", "--holdout-v4", str(tmp_path / "banco.json"), "--preregistro", str(tmp_path / "pre.json"),
        "--output", str(tmp_path / "out.json"),
    ])
    assert codigo == 2
    assert "pendiente de clave OpenCode Go" in capsys.readouterr().err


def test_ejecutar_run_construye_comando_y_no_imprime_claves(tmp_path, capsys):
    llamadas = []

    def runner(comando, *, cwd, env):
        llamadas.append((comando, cwd, env))
        return 7

    raiz = tmp_path / "repo"
    raiz.mkdir()
    salida = tmp_path / "out" / "holdout.json"
    args = _namespace_run(
        holdout_v4=tmp_path / "banco.json", preregistro=tmp_path / "pre.json", output=salida,
        workers=1, reintentos_juez=2, url=None, alias=None, nueva_version=False, rates=None, perfil=None,
    )
    env = {"SIN_PROVIDER": "opencode_go", "OPENCODE_API_KEY": "sk-secreta-no-imprimir"}
    codigo = eval_sin.ejecutar_run(args, root=raiz, env=env, runner=runner)
    assert codigo == 7
    comando, cwd, env_pasado = llamadas[0]
    assert cwd == raiz
    assert comando[:4] == [eval_sin.sys.executable, "-X", "utf8", "scripts/evaluar_respuestas_sin.py"]
    assert "--holdout-v4" in comando and str(salida.resolve()) in comando
    assert "--workers" in comando and "--reintentos-juez" in comando
    assert env_pasado["OPENCODE_API_KEY"] == "sk-secreta-no-imprimir"
    assert "sk-secreta-no-imprimir" not in capsys.readouterr().out


def test_ejecutar_run_rechaza_salida_publicada_o_existente(tmp_path, monkeypatch):
    raiz = tmp_path / "repo"
    (raiz / "docs" / "datos").mkdir(parents=True)
    args = _namespace_run(
        holdout_v4=tmp_path / "banco.json", preregistro=tmp_path / "pre.json",
        output=raiz / "docs" / "datos" / "holdout.json",
    )
    env = {"SIN_PROVIDER": "opencode_go", "OPENCODE_API_KEY": "sk-prueba"}
    with pytest.raises(eval_sin.ErrorEval, match="docs/datos"):
        eval_sin.ejecutar_run(args, root=raiz, env=env, runner=lambda *a, **k: pytest.fail("no debe correr"))
    existente = tmp_path / "existente.json"
    existente.write_text("{}", encoding="utf-8")
    args = _namespace_run(
        holdout_v4=tmp_path / "banco.json", preregistro=tmp_path / "pre.json", output=existente,
    )
    with pytest.raises(eval_sin.ErrorEval, match="no se sobrescribe"):
        eval_sin.ejecutar_run(args, root=raiz, env=env, runner=lambda *a, **k: pytest.fail("no debe correr"))


# ---------------------------------------------------------------------------
# Compose: run-compose y lanzador
# ---------------------------------------------------------------------------


def test_construir_args_run_compose_modos_y_validaciones():
    assert eval_sin.construir_args_run_compose({}) == [
        "--final", "--version-banco", "3", "--url", "http://qdrant:6333",
        "--workers", "8", "--output", "/eval-out/evaluacion-final-v3.json",
    ]
    assert eval_sin.construir_args_run_compose({"SIN_EVAL_MODE": "limpio", "SIN_EVAL_ARGS": "--workers 1"}) == [
        "--perfil", "limpio", "--url", "http://qdrant:6333", "--workers", "2",
        "--output", "/eval-out/evaluacion-limpia-v4.json", "--workers", "1",
    ]
    holdout = eval_sin.construir_args_run_compose({
        "SIN_EVAL_MODE": "holdout-v4",
        "SIN_QDRANT_URL": "http://q:6333",
        "SIN_EVAL_BANCO": "/eval-in/banco-v4.json",
        "SIN_EVAL_OUTPUT": "/eval-out/sub/holdout.json",
        "SIN_EVAL_ARGS": "--reintentos-juez 1",
    })
    assert holdout == [
        "--holdout-v4", "/eval-in/banco-v4.json",
        "--preregistro", "docs/evaluacion-bancos/preregistro-v4.json",
        "--url", "http://q:6333", "--workers", "1", "--output", "/eval-out/sub/holdout.json",
        "--reintentos-juez", "1",
    ]
    personalizado = eval_sin.construir_args_run_compose({
        "SIN_EVAL_MODE": "holdout",
        "SIN_EVAL_BANCO": "/eval-in/b.json",
        "SIN_EVAL_PREREGISTRO": "/eval-in/pre.json",
    })
    assert "--preregistro" in personalizado
    assert "/eval-in/pre.json" in personalizado
    with pytest.raises(eval_sin.ErrorEval, match="SIN_EVAL_BANCO"):
        eval_sin.construir_args_run_compose({"SIN_EVAL_MODE": "holdout-v4"})
    with pytest.raises(eval_sin.ErrorEval, match="SIN_EVAL_MODE inválido"):
        eval_sin.construir_args_run_compose({"SIN_EVAL_MODE": "otro"})
    with pytest.raises(eval_sin.ErrorEval, match="SIN_EVAL_ARGS inválido"):
        eval_sin.construir_args_run_compose({"SIN_EVAL_ARGS": "'sin cerrar"})


def test_ejecutar_run_compose_valida_clave_y_lanza_evaluador(tmp_path, capsys):
    llamadas = []

    def runner(comando, *, cwd, env):
        llamadas.append((comando, cwd, env))
        return 0

    with pytest.raises(eval_sin.ErrorEval, match="pendiente de clave OpenCode Go"):
        eval_sin.ejecutar_run_compose(
            env={"SIN_EVAL_MODE": "holdout-v4", "SIN_EVAL_BANCO": "/eval-in/b.json", "SIN_PROVIDER": "opencode_go"},
            root=tmp_path, runner=runner,
        )
    assert llamadas == []
    # final-v3 legado permite proveedor falso sin clave.
    assert eval_sin.ejecutar_run_compose(env={}, root=tmp_path, runner=runner) == 0
    comando, _, _ = llamadas[-1]
    assert comando[3:] == [
        "scripts/evaluar_respuestas_sin.py", "--final", "--version-banco", "3",
        "--url", "http://qdrant:6333", "--workers", "8",
        "--output", "/eval-out/evaluacion-final-v3.json",
    ]
    codigo = eval_sin.ejecutar_run_compose(
        env={
            "SIN_EVAL_MODE": "limpio", "SIN_PROVIDER": "opencode_go",
            "OPENCODE_API_KEY": "sk-prueba",
        },
        root=tmp_path, runner=runner,
    )
    assert codigo == 0
    assert "--perfil" in llamadas[-1][0] and "limpio" in llamadas[-1][0]
    assert "sk-prueba" not in capsys.readouterr().out


def test_plan_compose_legacy_por_defecto(tmp_path):
    plan = compose_launcher.construir_plan_compose(root=tmp_path, commit="c" * 40)
    assert plan.modo == "final-v3"
    assert plan.comando == ["docker", "compose", "--profile", "eval", "run", "--rm", "--build", "eval"]
    assert plan.entorno["SIN_EVAL_MODE"] == "final-v3"
    assert plan.entorno["SIN_EVAL_OUTPUT"] == "/eval-out/evaluacion-final-v3.json"
    assert plan.entorno["SIN_EVAL_COMMIT"] == "c" * 40
    assert plan.entorno["SIN_EVAL_BANCO"] == ""
    assert plan.entorno["SIN_EVAL_PREREGISTRO"] == ""
    assert plan.salida_host == tmp_path / ".data" / "cierre-sin" / "evaluacion-final-v3.json"


def test_plan_compose_holdout_monta_banco_y_preregistro_en_solo_lectura(tmp_path):
    raiz = tmp_path / "repo"
    raiz.mkdir()
    banco = tmp_path / "privado" / "banco-v4.json"
    _escribir(banco, {"casos": []})
    plan = compose_launcher.construir_plan_compose(
        modo="holdout-v4", banco=banco, workers=1, reintentos_juez=2, commit="d" * 40, root=raiz,
    )
    assert plan.modo == "holdout-v4"
    assert plan.comando == [
        "docker", "compose", "--profile", "eval", "run", "--rm", "--build",
        "-v", f"{banco.resolve()}:/eval-in/banco-v4.json:ro",
        "eval",
    ]
    assert plan.entorno["SIN_EVAL_MODE"] == "holdout-v4"
    assert plan.entorno["SIN_EVAL_BANCO"] == "/eval-in/banco-v4.json"
    assert plan.entorno["SIN_EVAL_PREREGISTRO"] == "docs/evaluacion-bancos/preregistro-v4.json"
    assert plan.entorno["SIN_EVAL_OUTPUT"] == "/eval-out/holdout-v4.json"
    assert plan.entorno["SIN_EVAL_ARGS"] == "--workers 1 --reintentos-juez 2"
    assert plan.salida_host == raiz / ".data" / "cierre-sin" / "holdout-v4.json"

    prereg = tmp_path / "privado" / "preregistro-v4.json"
    _escribir(prereg, {})
    plan2 = compose_launcher.construir_plan_compose(
        modo="holdout", banco=banco, preregistro=prereg, output=".data/cierre-sin/holdout/custom.json",
        root=raiz,
    )
    assert f"{prereg.resolve()}:/eval-in/preregistro-v4.json:ro" in plan2.comando
    assert plan2.entorno["SIN_EVAL_PREREGISTRO"] == "/eval-in/preregistro-v4.json"
    assert plan2.entorno["SIN_EVAL_OUTPUT"] == "/eval-out/holdout/custom.json"


def test_plan_compose_limpio_y_validaciones(tmp_path):
    raiz = tmp_path / "repo"
    raiz.mkdir()
    plan = compose_launcher.construir_plan_compose(modo="limpio", workers=2, root=raiz)
    assert plan.modo == "limpio"
    assert plan.entorno["SIN_EVAL_MODE"] == "limpio"
    assert plan.entorno["SIN_EVAL_OUTPUT"] == "/eval-out/evaluacion-limpia-v4.json"
    assert plan.entorno["SIN_EVAL_ARGS"] == "--workers 2"
    with pytest.raises(ValueError, match="modo inválido"):
        compose_launcher.construir_plan_compose(modo="raro", root=raiz)
    with pytest.raises(ValueError, match="requiere --holdout-v4"):
        compose_launcher.construir_plan_compose(modo="holdout-v4", root=raiz)
    with pytest.raises(ValueError, match="no existe el banco"):
        compose_launcher.construir_plan_compose(modo="holdout-v4", banco=tmp_path / "no.json", root=raiz)
    banco = tmp_path / "b.json"
    _escribir(banco, {})
    with pytest.raises(ValueError, match="solo se usa con --mode holdout-v4"):
        compose_launcher.construir_plan_compose(modo="limpio", banco=banco, root=raiz)
    with pytest.raises(ValueError, match="dentro de .data/cierre-sin"):
        compose_launcher.construir_plan_compose(modo="limpio", output=tmp_path / "fuera.json", root=raiz)
    with pytest.raises(ValueError, match="dentro de .data/cierre-sin"):
        compose_launcher.construir_plan_compose(modo="limpio", output=raiz / "docs" / "datos" / "x.json", root=raiz)
    with pytest.raises(ValueError, match="workers"):
        compose_launcher.construir_plan_compose(modo="limpio", workers=0, root=raiz)
    with pytest.raises(ValueError, match="reintentos-juez"):
        compose_launcher.construir_plan_compose(modo="limpio", reintentos_juez=5, root=raiz)
    assert compose_launcher.normalizar_modo(None) == "final-v3"
    assert compose_launcher.normalizar_modo("V3") == "final-v3"


# ---------------------------------------------------------------------------
# Calibración (#22): delegación o mensaje claro
# ---------------------------------------------------------------------------


def test_calibracion_sin_script_indica_requiere_ticket_22(tmp_path, capsys):
    codigo = eval_sin.ejecutar_calibracion("generar", [], root=tmp_path)
    assert codigo == 2
    assert "requiere el ticket #22" in capsys.readouterr().err
    codigo = eval_sin.ejecutar_calibracion("analizar", ["--paquete", "x"], root=tmp_path)
    assert codigo == 2
    assert "requiere el ticket #22" in capsys.readouterr().err


def test_calibracion_delega_en_el_script_cuando_existe(tmp_path, capfd):
    script = tmp_path / "scripts" / "calibracion_humana_sin.py"
    script.parent.mkdir(parents=True)
    script.write_text(
        "import sys\nprint('delegado', *sys.argv[1:])\nraise SystemExit(0)\n", encoding="utf-8"
    )
    codigo = eval_sin.ejecutar_calibracion("analizar", ["--paquete", "x"], root=tmp_path)
    assert codigo == 0
    assert "delegado analizar --paquete x" in capfd.readouterr().out


def test_main_calibracion_delega_y_quita_separador(monkeypatch):
    llamadas = []
    monkeypatch.setattr(
        eval_sin, "ejecutar_calibracion",
        lambda accion, resto: llamadas.append((accion, list(resto))) or 0,
    )
    assert eval_sin.main(["calibracion-generar", "--reporte", "r.json"]) == 0
    assert eval_sin.main(["calibracion-analizar", "--", "--paquete", "x"]) == 0
    assert llamadas == [
        ("generar", ["--reporte", "r.json"]),
        ("analizar", ["--paquete", "x"]),
    ]


def test_main_verify_y_page_funcionan(capsys, tmp_path):
    # `page` en la raíz real regenera site/ de forma determinista.
    assert eval_sin.main(["page"]) == 0
    assert "index:" in capsys.readouterr().out
    assert eval_sin.main(["verify"]) == 0
    salida = capsys.readouterr().out
    assert "Pre-registro v4 verificado" in salida
    assert "Página estática al día" in salida
    # `fake` con workdir inválido devuelve 2 con error claro.
    codigo = eval_sin.main(["fake", "--workdir", str(ROOT / "docs" / "datos")])
    assert codigo == 2
    assert "docs/ ni site" in capsys.readouterr().err


def test_parser_run_acepta_argumentos_del_evaluador():
    parser = eval_sin._construir_parser()
    args = parser.parse_args([
        "run", "--holdout-v4", "b.json", "--preregistro", "p.json", "--output", "o.json",
        "--workers", "1", "--reintentos-juez", "2", "--nueva-version", "--rates", "0.1", "0.2", "0.3",
    ])
    assert isinstance(args, argparse.Namespace)
    assert args.holdout_v4 == Path("b.json")
    assert args.rates == [0.1, 0.2, 0.3]
