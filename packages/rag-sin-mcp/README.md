<!-- mcp-name: io.github.JuanAresse/rag-sin-mcp -->

# rag-sin-mcp

Servidor MCP local para **rag-sin**: búsqueda y respuestas con citas verificables sobre normativa pública de Santa Fe (61 PDFs, 1.502 páginas, 4.961 pasajes indexados). Expone el mismo servicio de consulta de solo lectura que la API de rag-sin, con el mismo contrato de citas validadas y abstención. Funciona con clientes compatibles con [Model Context Protocol](https://modelcontextprotocol.io/) por `stdio` (y HTTP interno opcional con Streamable HTTP).

- Repo y código fuente: https://github.com/JuanAresse/rag-sin
- Guía completa del servidor MCP: https://github.com/JuanAresse/rag-sin/blob/main/docs/mcp.md
- Evaluación de tool-use: https://github.com/JuanAresse/rag-sin/blob/main/docs/evaluacion-mcp-sin.md
- Decisión de diseño: https://github.com/JuanAresse/rag-sin/blob/main/docs/adr/0009-servidor-mcp-rag-sin.md
- Licencia: MIT

## Herramientas

| Herramienta | Cuándo usarla | Argumentos | Devuelve | Límites |
| --- | --- | --- | --- | --- |
| `buscar_normativa` | Explorar normativa, ubicar evidencia o verificar qué dice una fuente sin redactar respuesta. | `consulta` (1–2000 caracteres); `filtros` opcional con `norma`, `tipo`, `anio`, `articulo`; `top_k` entero 1–10 (por defecto 5). | `{pasajes, total}`. Cada pasaje trae `id`, `norma`, `documento`, `articulo`, `pagina_pdf`, `extracto` (hasta 600 caracteres), `url` y `score` (o `null`). | No requiere clave de proveedor. |
| `obtener_pasaje` | Leer el texto completo de un pasaje antes de citar o auditar una cita. | `id` estable devuelto por las otras herramientas. | Registro físico completo: `id`, `documento`, `norma`, `revision`, `articulo`, `pagina_pdf`, `url`, `fragmento`, `tipo`, `es_tabla`, `continuacion`, `pagina_inicio_articulo`, `norma_referencia`, `norma_anio` y `metadatos`. | Un id inexistente devuelve un error accionable. No requiere clave. |
| `responder_con_citas` | Pregunta normativa que requiere una respuesta redactada y respaldada. | `pregunta` (1–2000 caracteres). | Mismo `Resultado` que la API: `tipo`, `estado` (`completa`, `parcial`, `abstencion`), `afirmaciones` con citas completas, `evidencia_faltante`, `pasajes_recuperados`. | Usa el proveedor configurado; presupuesto de hasta 5 pasajes; citas validadas contra los pasajes recuperados y el registro físico. |

Las herramientas son de solo lectura (`readOnlyHint=true`). Con `SIN_PROVIDER=fake` (o sin claves ni configuración de proveedor) `responder_con_citas` responde de forma determinista sin red; con `opencode_go` o `deepseek` consume una llamada al proveedor.

## Requisitos

- Python 3.11 o posterior para `uvx`/`pip`, o Docker.
- Un índice de rag-sin publicado en Qdrant (la vía reproducible es `docker compose up` en el repo de rag-sin; ver su README) y `SIN_INDEX_ALIAS` correcto.
- Para `responder_con_citas` con un modelo real: clave del proveedor (`OPENCODE_API_KEY` o `DEEPSEEK_API_KEY`) y `SIN_PROVIDER`; sin claves se usa el proveedor falso.

## Instalación

`rag-sin-mcp` es un metapaquete: depende de `rag-sin==0.1.0` (que aporta el servidor `rag_sin.mcp_server` y el script `rag-sin-mcp`) y de `mcp>=2.3,<3`; este paquete fija esas dependencias base para que `uvx rag-sin-mcp` funcione sin extras y aporta el README que se publica en PyPI.

### PyPI (`uvx` o `pip`)

```sh
uvx rag-sin-mcp --help
# o
pip install rag-sin-mcp
rag-sin-mcp --help
```

### Docker (GHCR)

```sh
docker run -i --rm \
  -e SIN_QDRANT_URL=http://host.docker.internal:6333 \
  -e SIN_INDEX_ALIAS=sin_portafolio_recuperacion \
  -e SIN_HYBRID_SEARCH=0 \
  -e SIN_PROVIDER=fake \
  ghcr.io/juanaresse/rag-sin-mcp:0.1.0
```

La imagen es no root (uid 10001), habla `stdio` por defecto y lleva el label `io.modelcontextprotocol.server.name=io.github.JuanAresse/rag-sin-mcp`. Para HTTP interno opcional: `-e SIN_MCP_TRANSPORT=streamable-http -e SIN_MCP_HOST=0.0.0.0 -p 127.0.0.1:8000:8000`. No tiene autenticación: no exponer el transporte HTTP a redes públicas.

El `docker compose` del repo de rag-sin mantiene Qdrant en la red interna sin publicar el puerto 6333 al host. Para usar esta imagen contra ese índice, apuntar `SIN_QDRANT_URL` a un Qdrant accesible (remoto o un servicio en la misma red de Compose) o montar un almacenamiento local de Qdrant con `-v <ruta>:/data/qdrant -e SIN_QDRANT_PATH=/data/qdrant` (el proceso corre como uid 10001).

### Desde un checkout, sin PyPI

```sh
pip install -c deploy/constraints.txt '.[mcp]'
uvx --from "rag-sin[mcp] @ git+https://github.com/JuanAresse/rag-sin" rag-sin-mcp
docker build -f deploy/mcp.Dockerfile -t rag-sin-mcp:local .
```

## Configuración de cliente MCP (stdio)

```json
{
  "mcpServers": {
    "rag-sin": {
      "command": "uvx",
      "args": ["rag-sin-mcp"],
      "env": {
        "SIN_QDRANT_URL": "http://127.0.0.1:6333",
        "SIN_INDEX_ALIAS": "sin_judicial_activo",
        "SIN_HYBRID_SEARCH": "0",
        "SIN_PROVIDER": "fake"
      }
    }
  }
}
```

Usar placeholders; nunca claves reales en archivos versionados. Para `SIN_QDRANT_PATH`, apuntar al almacenamiento local de Qdrant si no hay servidor.

## Variables de entorno

| Variable | Uso | Secreto |
| --- | --- | --- |
| `SIN_QDRANT_URL` | URL de Qdrant remoto (tiene prioridad sobre la ruta local). | No |
| `SIN_QDRANT_API_KEY` | Clave opcional de Qdrant remoto. | Sí |
| `SIN_QDRANT_PATH` | Ruta de almacenamiento local de Qdrant (por defecto `.data/sin-qdrant`). | No |
| `SIN_INDEX_ALIAS` | Alias o colección del índice versionado (por defecto `sin_judicial_activo`). | No |
| `SIN_HYBRID_SEARCH` | `0` fuerza búsqueda léxica; `1` exige la colección densa; sin definir, híbrida si `fastembed` y la revisión densa están disponibles. | No |
| `SIN_PROVIDER` | `opencode_go`, `deepseek` o `fake`; vacío autoelegido (clave presente o `fake`). | No |
| `OPENCODE_API_KEY` | Clave de OpenCode Go si el proveedor es `opencode_go`. | Sí |
| `DEEPSEEK_API_KEY` | Clave de DeepSeek si el proveedor es `deepseek`. | Sí |
| `SIN_GENERATION_MODEL` | Modelo de generación para `responder_con_citas`. | No |
| `SIN_MCP_TRANSPORT` | `stdio` (por defecto) o `streamable-http`. | No |
| `SIN_MCP_HOST` / `SIN_MCP_PORT` | Host y puerto para `streamable-http` (por defecto `127.0.0.1:8000`). | No |

La lista completa (incluye `OPENCODE_GO_BASE_URL`, `SIN_JUDGE_MODEL`, `SIN_FAKE_FIXTURES`, presupuesto y timeout) está en la [guía del servidor MCP](https://github.com/JuanAresse/rag-sin/blob/main/docs/mcp.md#variables-de-entorno). El servidor no carga `.env` por sí mismo: las variables se exportan en el proceso o se declaran en el cliente MCP.

## Evaluación de tool-use (banco `mcp-v1`, N = 26)

Condiciones de la corrida vigente: fecha UTC **2026-12-22T02:12:06Z**, commit **`dcd4880`**, proveedor OpenCode Go, una corrida por modelo, sin reintentos de tareas, servidor MCP por `stdio`, recuperación híbrida activa, modelo de generación del MCP `deepseek-v4.1-flash`, revisión del índice `sin_judicial_fc6504b8a67a5cc9311bce2c`, tope de 6 llamadas a herramientas y 1000 tokens por respuesta, 150 s por tarea. Banco `mcp-v1`: 26 tareas (6 búsquedas filtradas, 5 obtenciones de pasaje, 5 respuestas con citas, 4 insuficiencias, 3 fuera de alcance, 3 recuperaciones de error). El banco se publicó como benchmark abierto después de la corrida.

| Modelo | Selección de herramienta | Validez de argumentos | Éxito de tarea | Tasa de error | Llamadas herram. prom. | Tokens in/out prom. | Latencia p50/p95 (ms) | Costo combinado USD |
| --- | --- | --- | --- | --- | ---: | --- | --- | ---: |
| `deepseek-v4.1-flash` | 23/26 = 88,5 % (IC 95 % 71,0–96,0) | 24/26 = 92,3 % (75,9–97,9) | 22/26 = 84,6 % (66,5–93,8) | 2/26 = 7,7 % | 2,15 | 9462,6/651,7 | 13162,5/40793,5 | 0,053249 |
| `claude-haiku-5-5` | 22/26 = 84,6 % (IC 95 % 66,5–93,8) | 22/26 = 84,6 % (66,5–93,8) | 22/26 = 84,6 % (66,5–93,8) | 2/26 (7,7 %; incluye 1 truncamiento `length`) | 1,50 | 9726,1/810,8 | 9314,4/26228,8 | 0,032873 |

- **Costo combinado:** agente (`usage.opencode.list_cost`: USD 0,048756 deepseek; USD 0,028394 claude) + llamadas al proveedor dentro de `responder_con_citas` capturadas de `stderr` (USD 0,004494; USD 0,004479).
- **Lectura:** ambos modelos resolvieron búsqueda filtrada (6/6), obtención de pasaje (5/5), respuesta con citas (5/5) y fuera de alcance (3/3). Las diferencias están en insuficiencia (deepseek 2/4; claude 0/4) y recuperación de error (deepseek 1/3; claude 3/3). Los errores de herramienta son los esperados en dos tareas de id inexistente.
- **Corrida preliminar (anexo):** un bug del arnés (campo `name` en mensajes `role=tool`) produjo HTTP 400 en 23/26 tareas de `claude-haiku-5-5`; se corrigió en `dcd4880` y no se usa como resultado vigente.
- **Límites:** N = 26 con dos modelos, una corrida por modelo; los IC 95 % de Wilson son amplios y el resultado no es concluyente. Cada tarea es de un turno (sin memoria multiturno). Las reglas deterministas verifican selección, argumentos, resultados estructurados y señales de abstención; no sustituyen un juicio semántico de la calidad de la respuesta. El banco abierto no es un holdout ciego. Detalle completo, tablas por categoría y trayectorias en el [informe de evaluación](https://github.com/JuanAresse/rag-sin/blob/main/docs/evaluacion-mcp-sin.md).

## Límites

- Solo lectura: no hay herramientas de escritura, ingesta ni administración del índice.
- Sin estado conversacional ni memoria entre llamadas; sin autenticación ni multiusuario; el HTTP interno opcional es para loopback o red interna.
- El corpus es acotado (61 PDFs, 1.502 páginas, 4.961 pasajes de normativa pública de Santa Fe); no es asesoramiento legal ni cubre normativa fuera de ese corpus.
- `responder_con_citas` depende del proveedor configurado y de la recuperación: puede abstenerse o devolver una respuesta parcial; las citas se validan contra registros físicos, pero eso no prueba que la respuesta sea jurídicamente correcta.
- `uvx`/`pip` instalan solo Python: hace falta un índice Qdrant de rag-sin.

## English summary

`rag-sin-mcp` is a local Model Context Protocol server over the shared read-only query service of `rag-sin` (61 PDFs, 1,502 pages, 4,961 indexed passages of Santa Fe public regulations). It exposes three read-only tools — `buscar_normativa(consulta, filtros, top_k)`, `obtener_pasaje(id)` and `responder_con_citas(pregunta)` — over stdio (optional internal streamable HTTP), with validated citations or explicit abstention.

Install with `uvx rag-sin-mcp` or `pip install rag-sin-mcp`; the Docker image is `ghcr.io/juanaresse/rag-sin-mcp:0.1.0` (non-root, stdio). Search and passage lookup work without a provider key; `responder_con_citas` uses `SIN_PROVIDER` (`fake` is deterministic and keyless). A rag-sin Qdrant index is required.

Tool-use evaluation (bank `mcp-v1`, N = 26, commit `dcd4880`, OpenCode Go, one run per model, published bank): task success 22/26 = 84.6 % for both `deepseek-v4.1-flash` and `claude-haiku-5-5`; tool selection 23/26 vs 22/26. Small N, wide Wilson intervals, single-turn deterministic checks, no semantic judgment; see the full report. Limitations: bounded corpus, not legal advice, local single-user server, no write tools.
