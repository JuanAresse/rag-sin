"""Comprobaciones offline del empaquetado PyPI/GHCR de rag-sin y rag-sin-mcp."""
from __future__ import annotations

import json
import shutil
import tomllib
from importlib.metadata import version
from pathlib import Path

import pytest
from qdrant_client import QdrantClient, models

ROOT = Path(__file__).resolve().parents[1]
MCP = ROOT / "packages" / "rag-sin-mcp"
SERVER_NAME = "io.github.JuanAresse/rag-sin-mcp"
QDRANT_120_FIXTURE = ROOT / "tests" / "fixtures" / "qdrant-format-120"
ALIAS_CIERRE = "sin_portafolio_cierre_final"


def _toml(path: Path) -> dict:
    return tomllib.loads(path.read_text(encoding="utf-8"))


def _version() -> str:
    return _toml(ROOT / "pyproject.toml")["project"]["version"]


def test_proyecto_raiz_tiene_metadata_pypi_y_mcp_como_dependencia_base():
    data = _toml(ROOT / "pyproject.toml")["project"]

    assert data["name"] == "rag-sin"
    assert data["readme"] == "README.md"
    assert data["license"] == "MIT"
    assert data["scripts"]["rag-sin-mcp"] == "rag_sin.mcp_server:main"
    assert "mcp>=2.3,<3" in data["dependencies"]
    assert data["optional-dependencies"]["mcp"] == ["mcp>=2.3,<3"]
    assert data["urls"]["Repository"] == "https://github.com/JuanAresse/rag-sin"
    assert (ROOT / "LICENSE").exists()


def test_qdrant_client_repo_usa_1_21_compatible_con_ambos_formatos():
    data = _toml(ROOT / "pyproject.toml")["project"]
    constraints = (ROOT / "deploy" / "constraints.txt").read_text(encoding="utf-8").splitlines()

    # La imagen publicada 0.1.0 trae qdrant-client 1.20.0 y no lee el
    # almacenamiento local con `rescoring_strategy` que escribe 1.21+.
    # El repo avanza a 1.21+ (lee ambos formatos) para futuras imágenes.
    assert "qdrant-client>=1.21,<2" in data["dependencies"]
    assert "qdrant-client==1.21.0" in constraints


def _leer_point_por_alias(ruta: Path) -> tuple[str, dict]:
    cliente = QdrantClient(path=str(ruta))
    try:
        alias = next(
            entrada for entrada in cliente.get_aliases().aliases
            if entrada.alias_name == ALIAS_CIERRE
        )
        punto = cliente.query_points(
            collection_name=ALIAS_CIERRE,
            query=[0.1, 0.2, 0.3, 0.4],
            limit=1,
        ).points[0]
        return alias.collection_name, punto.payload or {}
    finally:
        cliente.close()


def test_qdrant_client_pin_abre_formatos_locales_120_y_121(tmp_path):
    instalada = version("qdrant-client")
    if tuple(int(parte) for parte in instalada.split(".")[:2]) < (1, 21):
        pytest.skip(
            f"qdrant-client {instalada} instalado; este test requiere el pin >=1.21 "
            "de deploy/constraints.txt"
        )

    indice_120 = tmp_path / "qdrant-120"
    shutil.copytree(QDRANT_120_FIXTURE, indice_120)
    meta_120 = json.loads((indice_120 / "meta.json").read_text(encoding="utf-8"))
    assert all("rescoring_strategy" not in config for config in meta_120["collections"].values())

    indice_121 = tmp_path / "qdrant-121"
    escritor = QdrantClient(path=str(indice_121))
    try:
        escritor.create_collection(
            collection_name="sin_judicial_fixture_121",
            vectors_config=models.VectorParams(size=4, distance=models.Distance.COSINE),
        )
        escritor.upsert(
            collection_name="sin_judicial_fixture_121",
            points=[
                models.PointStruct(
                    id=2,
                    vector=[0.1, 0.2, 0.3, 0.4],
                    payload={"documento": "fixture-121", "texto": "indice local formato 1.21"},
                )
            ],
        )
        escritor.update_collection_aliases(
            change_aliases_operations=[
                models.CreateAliasOperation(
                    create_alias=models.CreateAlias(
                        collection_name="sin_judicial_fixture_121",
                        alias_name=ALIAS_CIERRE,
                    )
                )
            ]
        )
    finally:
        escritor.close()
    meta_121 = json.loads((indice_121 / "meta.json").read_text(encoding="utf-8"))
    assert all("rescoring_strategy" in config for config in meta_121["collections"].values())

    for indice, coleccion, documento in (
        (indice_120, "sin_judicial_fixture_120", "fixture-120"),
        (indice_121, "sin_judicial_fixture_121", "fixture-121"),
    ):
        resuelta, payload = _leer_point_por_alias(indice)
        assert resuelta == coleccion
        assert payload["documento"] == documento


def test_metapaquete_mcp_depende_de_rag_sin_y_mcp_sin_duplicar_script():
    root = _toml(ROOT / "pyproject.toml")["project"]
    data = _toml(MCP / "pyproject.toml")["project"]
    tool = _toml(MCP / "pyproject.toml")["tool"]["setuptools"]

    assert data["name"] == "rag-sin-mcp"
    assert data["version"] == root["version"]
    assert data["readme"] == "README.md"
    assert data["license"] == "MIT"
    assert f"rag-sin=={root['version']}" in data["dependencies"]
    assert "mcp>=2.3,<3" in data["dependencies"]
    # El script rag-sin-mcp lo aporta rag-sin; el metapaquete no lo duplica.
    assert "scripts" not in data
    assert tool["packages"] == []
    assert not (MCP / "src").exists()
    assert (MCP / "LICENSE").exists()


def test_raiz_empaqueta_web_y_fuentes_locales():
    data = _toml(ROOT / "pyproject.toml")["tool"]["setuptools"]["package-data"]["rag_sin"]
    assert "web/*" in data
    assert "web/fonts/*" in data


def test_readme_pypi_lleva_mcp_name_y_version():
    readme = (MCP / "README.md").read_text(encoding="utf-8")

    assert f"mcp-name: {SERVER_NAME}" in readme
    assert _version() in readme
    assert f"rag-sin=={_version()}" in readme


def test_server_json_cumple_contrato_del_registry_y_versiones():
    server = json.loads((MCP / "server.json").read_text(encoding="utf-8"))
    version = _version()

    assert server["name"] == SERVER_NAME
    assert server["version"] == version
    assert 0 < len(server["description"]) <= 100
    assert server["repository"] == {
        "url": "https://github.com/JuanAresse/rag-sin",
        "source": "github",
    }

    packages = {pkg["registryType"]: pkg for pkg in server["packages"]}
    assert set(packages) == {"pypi", "oci"}
    assert packages["pypi"]["identifier"] == "rag-sin-mcp"
    assert packages["pypi"]["version"] == version
    assert packages["oci"]["identifier"] == f"ghcr.io/juanaresse/rag-sin-mcp:{version}"
    # El registry rechaza 'version' en paquetes OCI: la versión va solo en el tag del identifier.
    assert "version" not in packages["oci"]
    assert packages["pypi"]["transport"] == {"type": "stdio"}
    assert packages["oci"]["transport"] == {"type": "stdio"}

    pypi_env = {item["name"]: item for item in packages["pypi"]["environmentVariables"]}
    oci_env = {item["name"]: item for item in packages["oci"]["environmentVariables"]}
    assert set(pypi_env) == set(oci_env)
    assert {
        "SIN_QDRANT_URL",
        "SIN_QDRANT_PATH",
        "SIN_QDRANT_API_KEY",
        "SIN_INDEX_ALIAS",
        "SIN_HYBRID_SEARCH",
        "SIN_PROVIDER",
        "OPENCODE_API_KEY",
        "DEEPSEEK_API_KEY",
        "SIN_GENERATION_MODEL",
    } <= set(pypi_env)
    assert pypi_env["OPENCODE_API_KEY"]["isSecret"] is True
    assert pypi_env["DEEPSEEK_API_KEY"]["isSecret"] is True
    assert pypi_env["SIN_QDRANT_PATH"]["isSecret"] is False


def test_imagen_y_workflows_publican_nombre_verificado():
    dockerfile = (ROOT / "deploy" / "mcp.Dockerfile").read_text(encoding="utf-8")
    assert f'io.modelcontextprotocol.server.name="{SERVER_NAME}"' in dockerfile
    assert "USER app" in dockerfile
    assert "README.md LICENSE" in dockerfile
    api_dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "README.md LICENSE" in api_dockerfile

    image_workflow = (ROOT / ".github" / "workflows" / "release-mcp-image.yaml").read_text(encoding="utf-8")
    assert "ghcr.io/juanaresse/rag-sin-mcp" in image_workflow
    assert "steps.version.outputs.version" in image_workflow
    assert "deploy/mcp.Dockerfile" in image_workflow
    assert '"mcp-v*"' in image_workflow
    assert 'GITHUB_REF_NAME' in image_workflow
    assert "IMAGE_VERSION:" not in image_workflow
    assert "ruff check ." in image_workflow
    assert "pytest -q --cov=rag_sin --cov-fail-under=80" in image_workflow

    pypi_workflow = (ROOT / ".github" / "workflows" / "publish-mcp-pypi.yaml").read_text(encoding="utf-8")
    assert '"mcp-v*"' in pypi_workflow
    assert "environment: pypi-rag-sin\n" in pypi_workflow
    assert "environment: pypi-rag-sin-mcp\n" in pypi_workflow
    assert pypi_workflow.count("environment: ") == 2
    assert "id-token: write" in pypi_workflow
    assert "pypa/gh-action-pypi-publish@7245906fb61fa33a13554f9d5fb856fe61758086" in pypi_workflow
    assert "skip-existing: true" in pypi_workflow
    assert "Verify tag matches package versions" in pypi_workflow
    assert "packages/rag-sin-mcp" in pypi_workflow
    assert "publish-rag-sin-mcp:" in pypi_workflow
    assert "needs: publish-rag-sin" in pypi_workflow
    assert "packages-dir: dist/rag-sin/" in pypi_workflow
    assert "packages-dir: dist/rag-sin-mcp/" in pypi_workflow
    assert "tomllib" in pypi_workflow
