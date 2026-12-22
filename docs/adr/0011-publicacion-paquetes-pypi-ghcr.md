# Publicación de `rag-sin-mcp`: dos distribuciones PyPI e imagen GHCR propia

## Contexto

`rag-sin-mcp` está implementado en `rag_sin/mcp_server.py` y comparte el servicio de consulta con FastAPI (ADR 0009). El proyecto raíz `rag-sin` ya declara el script de consola `rag-sin-mcp = "rag_sin.mcp_server:main"` y el extra `[mcp] = ["mcp>=2.3,<3"]`. Para que `uvx rag-sin-mcp` funcione sin extras hace falta una distribución en PyPI llamada `rag-sin-mcp` que declare `mcp` como dependencia base. El MCP Registry oficial exige `mcp-name: io.github.JuanAresse/rag-sin-mcp` en el README que se publica en PyPI y el label `io.modelcontextprotocol.server.name=io.github.JuanAresse/rag-sin-mcp` en la imagen OCI. La imagen actual de `ghcr.io/juanaresse/rag-sin` corresponde a la API, no al servidor MCP.

## Decisión

- **Dos distribuciones PyPI desde el mismo repo**, publicadas por `.github/workflows/publish-mcp-pypi.yaml` con Trusted Publishing (OIDC, environment `pypi`, sin tokens) al pushear un tag `mcp-v*` (primero `mcp-v0.1.0`):
  1. `rag-sin` (proyecto raíz, `pyproject.toml`): librería, API y servidor MCP; única fuente de verdad del código `rag_sin`.
  2. `rag-sin-mcp` (`packages/rag-sin-mcp/pyproject.toml`): distribución envoltorio con `dependencies = ["rag-sin==0.1.0", "mcp>=2.3,<3"]`, script `rag-sin-mcp` (delegado a `rag_sin.mcp_server:main`) y `README.md` con `<!-- mcp-name: io.github.JuanAresse/rag-sin-mcp -->`. El job de publicación de `rag-sin-mcp` depende de que `rag-sin` se haya publicado antes.
- **Sin duplicar código:** el paquete `rag_sin` vive solo en la raíz y se publica en la distribución `rag-sin`; el envoltorio no incluye copia de `rag_sin`. `mcp` sigue siendo extra `[mcp]` en el proyecto raíz (instalaciones locales e imágenes) y es dependencia base en `rag-sin-mcp` (para `uvx rag-sin-mcp`).
- **Imagen GHCR propia:** `ghcr.io/juanaresse/rag-sin-mcp`, construida desde `deploy/mcp.Dockerfile` (no root, `stdio` por defecto, label `io.modelcontextprotocol.server.name=io.github.JuanAresse/rag-sin-mcp`), publicada por `.github/workflows/release-mcp-image.yaml` con tags `0.1.0`, `<sha>` y `latest`. La imagen de la API (`ghcr.io/juanaresse/rag-sin`) no cambia.
- **Metadata MCP:** `packages/rag-sin-mcp/server.json` (schema `2025-12-11`; `name: io.github.JuanAresse/rag-sin-mcp`; paquetes `pypi` `rag-sin-mcp` y `oci` `ghcr.io/juanaresse/rag-sin-mcp:0.1.0`; transporte `stdio`) y `glama.json` en la raíz (`maintainers: ["JuanAresse"]`).
- **Versiones sincronizadas:** `pyproject.toml` raíz, `packages/rag-sin-mcp/pyproject.toml`, `server.json` e `IMAGE_VERSION` del workflow de imagen comparten versión (`0.1.0`); `tests/test_empaquetado_pypi.py` verifica que no divergan.

## Alternativas consideradas

- **Un solo paquete `rag-sin-mcp` que empaquete `rag_sin` desde la raíz:** el sdist de un subdirectorio no puede incluir de forma portable código fuera de su directorio de proyecto (se probó: el wheel construido desde el sdist falla) y duplicaría el código fuente.
- **Publicar solo `rag-sin` y usar `uvx --from rag-sin rag-sin-mcp`:** no cumple `uvx rag-sin-mcp` sin `--from`.
- **Dependencia directa `rag-sin @ git+https://…` en `rag-sin-mcp`:** dependencia de URL directa, no publicable de forma fiable en PyPI y no reproducible para `uvx`.
- **Repo separado para el servidor MCP:** descartado en ADR 0009 (el adaptador es delgado y comparte modelos y pruebas con `rag_sin`).

## Consecuencias

- Publicar requiere **dos pending publishers** en PyPI (`rag-sin` y `rag-sin-mcp`) apuntando al mismo repo (`JuanAresse/rag-sin`), workflow (`publish-mcp-pypi.yaml`) y environment (`pypi`), y publicar `rag-sin` antes que `rag-sin-mcp` (lo garantiza el orden de jobs del workflow).
- `uvx rag-sin-mcp` instala `rag-sin-mcp`, que instala `rag-sin` y `mcp`; `pip install -r` desde un checkout y `pip install -c deploy/constraints.txt '.[mcp]'` siguen funcionando igual.
- Un cambio de versión debe actualizar a la vez `pyproject.toml`, `packages/rag-sin-mcp/pyproject.toml`, `server.json` e `IMAGE_VERSION`; el test de empaquetado lo detecta si no se hace.
- El tag `mcp-v0.1.0` y la aprobación de los environments `pypi` son pasos humanos del owner; la visibilidad pública del paquete GHCR también se confirma en GitHub Packages. Todo es gratuito (ADR 0003 del programa).
