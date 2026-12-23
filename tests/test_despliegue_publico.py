import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]


def _docker_compose_disponible() -> bool:
    if shutil.which("docker") is None:
        return False
    try:
        resultado = subprocess.run(
            ["docker", "compose", "version"], capture_output=True, text=True, timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return resultado.returncode == 0


requires_docker = pytest.mark.skipif(
    not _docker_compose_disponible(), reason="docker compose no está disponible",
)


def test_nginx_publico_tiene_limites_estrictos_y_cabeceras_de_seguridad():
    texto = (RAIZ / "deploy" / "nginx.public.conf").read_text(encoding="utf-8")

    assert "limit_req_zone $binary_remote_addr zone=per_ip:10m rate=2r/m;" in texto
    assert "limit_req_zone $server_name zone=queries:1m rate=10r/m;" in texto
    assert "limit_conn_zone $server_name zone=concurrent:1m;" in texto
    assert "limit_req_status 429;" in texto
    assert "limit_conn_status 429;" in texto
    assert "limit_req zone=per_ip burst=1 nodelay;" in texto
    assert "limit_req zone=queries burst=2 nodelay;" in texto
    assert "limit_conn concurrent 2;" in texto
    assert "add_header X-Content-Type-Options nosniff always;" in texto
    assert "add_header X-Frame-Options DENY always;" in texto
    assert "add_header Referrer-Policy no-referrer always;" in texto
    csp = next(line for line in texto.splitlines() if "Content-Security-Policy" in line)
    for directiva in (
        "default-src 'self'", "script-src 'self'", "style-src 'self'",
        "connect-src 'self'", "frame-ancestors 'none'", "object-src 'none'", "base-uri 'none'",
    ):
        assert directiva in csp
    for ruta in ("location = /consultas", "location = / {", "location /web/", "location = /salud", "return 404;"):
        assert ruta in texto
    assert "proxy_pass http://api:8000;" in texto
    assert "server_name _;" in texto


def _zonas_con_clave_no_vacia(texto: str) -> None:
    lineas = texto.splitlines()
    assert any(linea.strip().startswith("server_name ") and linea.strip().endswith(";") for linea in lineas)
    for linea in lineas:
        if "limit_req_zone" in linea or "limit_conn_zone" in linea:
            clave = linea.split()[1]
            assert clave != "$server_name" or any(
                "server_name " in linea and not linea.strip().startswith("#") for linea in lineas
            )
            assert clave.startswith("$")


def test_nginx_local_y_publico_declaran_server_name_y_zonas_con_clave_no_vacia():
    for nombre in ("nginx.public.conf", "nginx.conf"):
        texto = (RAIZ / "deploy" / nombre).read_text(encoding="utf-8")
        assert "limit_req_zone $binary_remote_addr zone=per_ip:10m" in texto
        assert "limit_req_zone $server_name zone=queries:" in texto
        assert "limit_conn_zone $server_name zone=concurrent:" in texto
        assert "server_name _;" in texto
        _zonas_con_clave_no_vacia(texto)


def test_dockerignore_excluye_reportes_y_trazas_de_evaluacion():
    lineas = {
        linea.strip()
        for linea in (RAIZ / ".dockerignore").read_text(encoding="utf-8").splitlines()
        if linea.strip() and not linea.startswith("#")
    }
    for patron in (
        "docs/datos/evaluacion-*-v4-sin.json",
        "docs/datos/evaluacion-mcp-*.json",
        "docs/datos/traza-ejemplo-v4-sin.json",
        "docs/datos/calibracion*",
    ):
        assert patron in lineas
    assert "docs/evaluacion-bancos" in lineas
    # Lo que necesita el inicializador sigue incluido.
    for necesario in (
        "docs/datos/corpus-cierre-sin.json.gz",
        "docs/datos/registro-evaluacion-desarrollo-sin.json",
    ):
        assert necesario not in lineas
    assert "docs/datos" not in lineas


def test_compose_fija_todas_las_imagenes_por_digest():
    for linea in (RAIZ / "compose.yaml").read_text(encoding="utf-8").splitlines():
        limpia = linea.strip()
        if limpia.startswith("image:"):
            assert "@sha256:" in limpia, limpia
            assert len(limpia.split("@sha256:", 1)[1]) == 64, limpia


def test_web_chat_con_historial_local_y_sin_recursos_externos():
    html = (RAIZ / "rag_sin" / "web" / "index.html").read_text(encoding="utf-8")
    app_js = (RAIZ / "rag_sin" / "web" / "app.js").read_text(encoding="utf-8")
    assert 'id="sidebar"' in html
    assert 'id="history"' in html
    assert 'id="thread"' in html
    assert 'id="question"' in html
    assert "localStorage" in app_js
    assert "/consultas" in app_js
    assert "http://" not in html and "https://" not in html


def test_web_actual_es_compatible_con_csp_sin_inline():
    html = (RAIZ / "rag_sin" / "web" / "index.html").read_text(encoding="utf-8")
    app_js = (RAIZ / "rag_sin" / "web" / "app.js").read_text(encoding="utf-8")
    assert "<style" not in html
    assert "style=" not in html
    assert "<script>" not in html
    assert "eval(" not in app_js
    assert "new Function" not in app_js
    assert "innerHTML" not in app_js


def test_web_incluye_fuente_archivo_local_con_licencia():
    web = RAIZ / "rag_sin" / "web"
    fuente = web / "fonts" / "archivo-latin.woff2"
    assert fuente.is_file() and fuente.stat().st_size > 10000
    licencia = (web / "fonts" / "Archivo-OFL.txt").read_text(encoding="utf-8")
    assert "SIL OPEN FONT LICENSE" in licencia
    assert "Archivo" in licencia
    estilo = (web / "style.css").read_text(encoding="utf-8")
    assert "@font-face" in estilo
    assert "fonts/archivo-latin.woff2" in estilo


def test_web_sin_recursos_externos_ni_serif_en_el_icono():
    web = RAIZ / "rag_sin" / "web"
    for nombre in ("index.html", "style.css", "app.js", "favicon.svg"):
        texto = (web / nombre).read_text(encoding="utf-8").replace('xmlns="http://www.w3.org/2000/svg"', "")
        assert "http://" not in texto and "https://" not in texto, nombre
    assert "@import" not in (web / "style.css").read_text(encoding="utf-8")
    favicon = (web / "favicon.svg").read_text(encoding="utf-8")
    assert "Georgia" not in favicon and "Times New Roman" not in favicon


def test_overlay_publico_declara_configuracion_demo_y_nginx_publico():
    texto = (RAIZ / "compose.public.yaml").read_text(encoding="utf-8")
    assert "nginx.public.conf" in texto
    assert "SIN_DEMO_MODE: readonly" in texto
    assert "OPENCODE_API_KEY: ${OPENCODE_API_KEY:-}" in texto
    assert "SIN_PROVIDER: opencode_go" in texto
    assert "!override" in texto
    assert "read_only: true" in texto
    assert "mem_limit:" in texto
    assert "cpus:" in texto
    assert "restart: unless-stopped" in texto
    assert "user:" not in texto


def test_dockerfile_corre_como_no_root():
    dockerfile = (RAIZ / "Dockerfile").read_text(encoding="utf-8")
    assert "USER app" in dockerfile
    assert "useradd" in dockerfile


def test_env_example_documenta_variables_nuevas_sin_clave_real():
    texto = (RAIZ / ".env.example").read_text(encoding="utf-8").replace("\r\n", "\n")
    for variable in (
        "SIN_DEMO_MODE=",
        "SIN_DEMO_MAX_CONSULTAS=",
        "SIN_DEMO_PERIODO_SEGUNDOS=",
        "SIN_DEMO_MAX_TOKENS_SALIDA=",
        "SIN_MODEL_TIMEOUT_SEGUNDOS=",
        "SIN_PUBLIC_BIND=",
        "SIN_PUBLIC_PORT=",
    ):
        assert variable in texto
    assert "OPENCODE_API_KEY=\n" in texto


def test_ci_valida_el_overlay_publico():
    ci = (RAIZ / ".github" / "workflows" / "ci.yaml").read_text(encoding="utf-8")
    assert "docker compose -f compose.yaml -f compose.public.yaml config --quiet" in ci


@requires_docker
def test_compose_publico_es_valido_y_solo_web_publica_un_puerto():
    base = ["docker", "compose", "-f", "compose.yaml", "-f", "compose.public.yaml"]
    entorno = os.environ.copy()
    for variable in ("OPENCODE_API_KEY", "SIN_PUBLIC_BIND", "SIN_PUBLIC_PORT", "SIN_PORT"):
        entorno.pop(variable, None)

    valido = subprocess.run([*base, "config", "--quiet"], cwd=RAIZ, capture_output=True, text=True, env=entorno)
    assert valido.returncode == 0, valido.stderr

    servicios_activos = subprocess.run(
        [*base, "config", "--services"], cwd=RAIZ, capture_output=True, text=True, env=entorno,
    )
    assert servicios_activos.returncode == 0
    assert set(servicios_activos.stdout.split()) == {"qdrant", "index", "api", "web"}

    configuracion = subprocess.run(
        [*base, "config", "--format", "json"], cwd=RAIZ, capture_output=True, text=True, env=entorno,
    )
    assert configuracion.returncode == 0, configuracion.stderr
    servicios = json.loads(configuracion.stdout)["services"]
    assert set(servicios) == {"qdrant", "index", "api", "web"}

    for nombre, servicio in servicios.items():
        puertos = servicio.get("ports", [])
        if nombre == "web":
            assert len(puertos) == 1
            assert puertos[0]["host_ip"] == "0.0.0.0"
            assert puertos[0]["published"] == "8080"
            assert puertos[0]["target"] == 8080
        else:
            assert not puertos, f"{nombre} no debe publicar puertos"

    web = servicios["web"]
    assert web["read_only"] is True
    assert web["restart"] == "unless-stopped"
    volumenes_web = web["volumes"]
    assert len(volumenes_web) == 1
    assert volumenes_web[0]["type"] == "bind"
    assert Path(volumenes_web[0]["source"]).name == "nginx.public.conf"
    assert volumenes_web[0]["target"] == "/etc/nginx/conf.d/default.conf"
    assert volumenes_web[0]["read_only"] is True

    api = servicios["api"]
    entorno_api = api["environment"]
    assert entorno_api["SIN_DEMO_MODE"] == "readonly"
    assert entorno_api["SIN_PROVIDER"] == "opencode_go"
    assert entorno_api["OPENCODE_API_KEY"] == ""
    assert entorno_api["SIN_DEMO_MAX_CONSULTAS"] == "200"
    assert entorno_api["SIN_DEMO_PERIODO_SEGUNDOS"] == "86400"
    assert entorno_api["SIN_DEMO_MAX_TOKENS_SALIDA"] == "900"
    assert entorno_api["SIN_MODEL_TIMEOUT_SEGUNDOS"] == "120"
    assert entorno_api["SIN_GENERATION_MODEL"] == "deepseek-v4.1-flash"
    assert api["read_only"] is True
    assert api["restart"] == "unless-stopped"

    for nombre in ("api", "web"):
        for volumen in servicios[nombre].get("volumes", []):
            if volumen.get("type") == "bind":
                origen = Path(volumen["source"]).resolve()
                assert origen != RAIZ.resolve()
                assert origen.name == "nginx.public.conf"

    for nombre in ("qdrant", "index", "api", "web"):
        servicio = servicios[nombre]
        tiene_limites = bool(servicio.get("mem_limit")) or bool(servicio.get("deploy", {}).get("resources", {}).get("limits"))
        assert tiene_limites, f"{nombre} sin límite de memoria"
        assert servicio.get("cpus") or servicio.get("deploy", {}).get("resources", {}).get("limits", {}).get("cpus"), (
            f"{nombre} sin límite de CPU"
        )
    for nombre in ("qdrant", "api", "web"):
        assert servicios[nombre]["restart"] == "unless-stopped"

    entorno_publico = dict(entorno, SIN_PUBLIC_BIND="127.0.0.1", SIN_PUBLIC_PORT="9099")
    otro = subprocess.run(
        [*base, "config", "--format", "json"], cwd=RAIZ, capture_output=True, text=True, env=entorno_publico,
    )
    assert otro.returncode == 0, otro.stderr
    puerto = json.loads(otro.stdout)["services"]["web"]["ports"][0]
    assert puerto["host_ip"] == "127.0.0.1"
    assert puerto["published"] == "9099"

    entorno_con_clave = dict(entorno, OPENCODE_API_KEY="clave-ficticia-de-prueba")
    con_clave = subprocess.run(
        [*base, "config", "--format", "json"], cwd=RAIZ, capture_output=True, text=True, env=entorno_con_clave,
    )
    assert con_clave.returncode == 0, con_clave.stderr
    assert json.loads(con_clave.stdout)["services"]["api"]["environment"]["OPENCODE_API_KEY"] == "clave-ficticia-de-prueba"


@requires_docker
def test_compose_base_y_perfiles_siguen_validos():
    for argumentos in (
        ["docker", "compose", "config", "--quiet"],
        ["docker", "compose", "--profile", "eval", "config", "--quiet"],
        ["docker", "compose", "--profile", "observability", "config", "--quiet"],
    ):
        resultado = subprocess.run(argumentos, cwd=RAIZ, capture_output=True, text=True)
        assert resultado.returncode == 0, resultado.stderr
