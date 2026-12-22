"""Comprobaciones offline del empaquetado PyPI/GHCR de rag-sin y rag-sin-mcp."""
from __future__ import annotations

import json
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MCP = ROOT / "packages" / "rag-sin-mcp"
SERVER_NAME = "io.github.JuanAresse/rag-sin-mcp"


def _toml(path: Path) -> dict:
    return tomllib.loads(path.read_text(encoding="utf-8"))


def _version() -> str:
    return _toml(ROOT / "pyproject.toml")["project"]["version"]


def test_proyecto_raiz_tiene_metadata_pypi_y_script_mcp():
    data = _toml(ROOT / "pyproject.toml")["project"]

    assert data["name"] == "rag-sin"
    assert data["readme"] == "README.md"
    assert data["license"] == "MIT"
    assert data["scripts"]["rag-sin-mcp"] == "rag_sin.mcp_server:main"
    assert data["optional-dependencies"]["mcp"] == ["mcp>=2.3,<3"]
    assert data["urls"]["Repository"] == "https://github.com/JuanAresse/rag-sin"
    assert (ROOT / "LICENSE").exists()


def test_distribucion_mcp_depende_de_rag_sin_y_mcp_y_expone_script():
    root = _toml(ROOT / "pyproject.toml")["project"]
    data = _toml(MCP / "pyproject.toml")["project"]

    assert data["name"] == "rag-sin-mcp"
    assert data["version"] == root["version"]
    assert data["readme"] == "README.md"
    assert data["license"] == "MIT"
    assert f"rag-sin=={root['version']}" in data["dependencies"]
    assert "mcp>=2.3,<3" in data["dependencies"]
    assert data["scripts"]["rag-sin-mcp"] == "rag_sin_mcp.__main__:main"
    assert (MCP / "src" / "rag_sin_mcp" / "__init__.py").exists()
    assert (MCP / "src" / "rag_sin_mcp" / "__main__.py").exists()
    assert (MCP / "LICENSE").exists()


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
    assert packages["pypi"]["transport"] == {"type": "stdio"}
    assert packages["oci"]["transport"] == {"type": "stdio"}

    pypi_env = {item["name"]: item for item in packages["pypi"]["environmentVariables"]}
    assert {"SIN_QDRANT_URL", "SIN_QDRANT_PATH", "SIN_INDEX_ALIAS", "SIN_HYBRID_SEARCH", "SIN_PROVIDER"} <= set(pypi_env)
    assert pypi_env["OPENCODE_API_KEY"]["isSecret"] is True
    assert pypi_env["DEEPSEEK_API_KEY"]["isSecret"] is True
    assert pypi_env["SIN_QDRANT_PATH"]["isSecret"] is False


def test_imagen_y_workflows_publican_nombre_verificado():
    version = _version()
    dockerfile = (ROOT / "deploy" / "mcp.Dockerfile").read_text(encoding="utf-8")
    assert f'io.modelcontextprotocol.server.name="{SERVER_NAME}"' in dockerfile
    assert "USER app" in dockerfile

    image_workflow = (ROOT / ".github" / "workflows" / "release-mcp-image.yaml").read_text(encoding="utf-8")
    assert "ghcr.io/juanaresse/rag-sin-mcp" in image_workflow
    assert f"IMAGE_VERSION: {version}" in image_workflow
    assert '"mcp-v*"' in image_workflow
    assert "deploy/mcp.Dockerfile" in image_workflow

    pypi_workflow = (ROOT / ".github" / "workflows" / "publish-mcp-pypi.yaml").read_text(encoding="utf-8")
    assert '"mcp-v*"' in pypi_workflow
    assert "environment: pypi" in pypi_workflow
    assert "id-token: write" in pypi_workflow
    assert "pypa/gh-action-pypi-publish" in pypi_workflow
    assert "packages/rag-sin-mcp" in pypi_workflow
    assert "publish-rag-sin-mcp:" in pypi_workflow
    assert "needs: publish-rag-sin" in pypi_workflow
    assert "packages-dir: dist/rag-sin/" in pypi_workflow
    assert "packages-dir: dist/rag-sin-mcp/" in pypi_workflow


def test_glama_declara_mantenedor():
    data = json.loads((ROOT / "glama.json").read_text(encoding="utf-8"))
    assert data == {"maintainers": ["JuanAresse"]}
