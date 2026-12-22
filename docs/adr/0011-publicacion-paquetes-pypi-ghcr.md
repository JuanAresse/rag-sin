# Publicación de `rag-sin-mcp`: dos distribuciones PyPI e imagen GHCR propia

## Contexto

`rag-sin-mcp` está implementado en `rag_sin/mcp_server.py` y comparte el servicio de consulta con FastAPI (ADR 0009). El proyecto raíz `rag-sin` ya declara el script de consola `rag-sin-mcp = "rag_sin.mcp_server:main"` y el extra `[mcp] = ["mcp>=2.3,<3"]`. Para que `uvx rag-sin-mcp` funcione sin extras hace falta una distribución en PyPI llamada `rag-sin-mcp` que declare `mcp` como dependencia base. El MCP Registry oficial exige `mcp-name: io.github.JuanAresse/rag-sin-mcp` en el README que se publica en PyPI y el label `io.modelcontextprotocol.server.name=io.github.JuanAresse/rag-sin-mcp` en la imagen OCI. La imagen actual de `ghcr.io/juanaresse/rag-sin` corresponde a la API, no al servidor MCP.

## Decisión

- **Dos distribuciones PyPI desde el mismo repo**, publicadas por `.github/workflows/publish-mcp-pypi.yaml` con Trusted Publishing (OIDC, sin tokens) al pushear un tag `mcp-v*` (primero `mcp-v0.1.0`). Cada job usa un environment de GitHub distinto (`pypi-rag-sin` y `pypi-rag-sin-mcp`) porque PyPI identifica a los pending publishers por `(owner, repo, workflow, environment)` sin incluir el proyecto: dos proyectos nuevos del mismo repo/workflow necesitan environments distintos (limitación abierta en `pypi/warehouse#16920`). El workflow verifica que el tag coincida con la versión de ambos proyectos y usa `skip-existing: true` para que un reintento no falle si `rag-sin` ya quedó publicado:
  1. `rag-sin` (proyecto raíz, `pyproject.toml`): librería, API y servidor MCP; única fuente de verdad del código `rag_sin`. `mcp>=2.3,<3` pasa a ser dependencia base (además del extra `[mcp]`, que se conserva como alias de compatibilidad) para que `pip install rag-sin` no deje un script `rag-sin-mcp` roto por falta de `mcp`.
  2. `rag-sin-mcp` (`packages/rag-sin-mcp/pyproject.toml`): **metapaquete** sin módulos propios que depende de `rag-sin==0.1.0` y `mcp>=2.3,<3`, con `README.md` que lleva `<!-- mcp-name: io.github.JuanAresse/rag-sin-mcp -->` y `server.json`. El script `rag-sin-mcp` lo aporta `rag-sin` (dependencia); no se duplica el entry point en dos distribuciones (evita conflictos al instalar/desinstalar). El job de publicación de `rag-sin-mcp` depende de que `rag-sin` se haya publicado antes.
- **Sin duplicar código:** el paquete `rag_sin` vive solo en la raíz y se publica en la distribución `rag-sin`; el metapaquete no incluye copia de `rag_sin`.
- **Imagen GHCR propia:** `ghcr.io/juanaresse/rag-sin-mcp`, construida desde `deploy/mcp.Dockerfile` (no root, `stdio` por defecto, label `io.modelcontextprotocol.server.name=io.github.JuanAresse/rag-sin-mcp`), publicada por `.github/workflows/release-mcp-image.yaml` con tags `<version>`, `<sha>` y `latest`. El workflow deriva la versión de `pyproject.toml`, valida que coincida con el tag `mcp-v*`, corre ruff/mypy/pytest antes de publicar y solo usa `latest` desde el tag. La imagen de la API (`ghcr.io/juanaresse/rag-sin`) no cambia.
- **Metadata MCP:** `packages/rag-sin-mcp/server.json` (schema `2025-12-11`; `name: io.github.JuanAresse/rag-sin-mcp`; paquetes `pypi` `rag-sin-mcp` y `oci` `ghcr.io/juanaresse/rag-sin-mcp:0.1.0`; transporte `stdio`; mismas variables de entorno en ambos paquetes). El `glama.json` y los listados (Glama, MCP Registry, awesome-mcp-servers, Cline) quedan para el ticket de listados (06), después de publicar los paquetes.
- **Versiones sincronizadas:** `pyproject.toml` raíz, `packages/rag-sin-mcp/pyproject.toml` y `server.json` comparten versión (`0.1.0`); `release-mcp-image.yaml` y los tags de imagen la derivan de `pyproject.toml`. `tests/test_empaquetado_pypi.py` verifica que no divergan.

## Alternativas consideradas

- **Un solo paquete `rag-sin-mcp` que empaquete `rag_sin` desde la raíz:** el sdist de un subdirectorio no puede incluir de forma portable código fuera de su directorio de proyecto (se probó: el wheel construido desde el sdist falla) y duplicaría el código fuente.
- **Publicar solo `rag-sin` y usar `uvx --from rag-sin rag-sin-mcp`:** no cumple `uvx rag-sin-mcp` sin `--from`.
- **Dependencia directa `rag-sin @ git+https://…` en `rag-sin-mcp`:** dependencia de URL directa, no publicable de forma fiable en PyPI y no reproducible para `uvx`.
- **Wrapper con su propio módulo y entry point `rag-sin-mcp`:** duplicaría el script en dos distribuciones instaladas a la vez (conflicto al instalar/desinstalar) y añadiría un módulo sin lógica; el metapaquete lo evita.
- **Repo separado para el servidor MCP:** descartado en ADR 0009 (el adaptador es delgado y comparte modelos y pruebas con `rag_sin`).

## Consecuencias

- Publicar requiere **dos pending publishers** en PyPI (`rag-sin` con environment `pypi-rag-sin`; `rag-sin-mcp` con environment `pypi-rag-sin-mcp`) apuntando al mismo repo (`JuanAresse/rag-sin`) y workflow (`publish-mcp-pypi.yaml`), dos environments de GitHub con required reviewers, y publicar `rag-sin` antes que `rag-sin-mcp` (lo garantiza el orden de jobs del workflow, con `skip-existing` para reintentos).
- `uvx rag-sin-mcp` instala el metapaquete `rag-sin-mcp`, que instala `rag-sin` (que aporta el script `rag-sin-mcp` y `rag_sin`) y `mcp`; `pip install -c deploy/constraints.txt '.[mcp]'` y las instalaciones locales siguen funcionando igual.
- Un cambio de versión debe actualizar a la vez `pyproject.toml` y `packages/rag-sin-mcp/pyproject.toml`, y `server.json`; el test de empaquetado lo detecta si no se hace. Los workflows de publicación validan el tag `mcp-v<version>`.
- El tag `mcp-v0.1.0` y la aprobación de los environments `pypi` son pasos humanos del owner; la visibilidad pública del paquete GHCR y el `mcp-publisher publish` al MCP Registry (con `login github` de Juan) también. Todo es gratuito (ADR 0003 del programa).
