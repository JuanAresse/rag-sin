# Servidor MCP `rag-sin-mcp`

`rag-sin-mcp` expone el RAG del SIN de Santa Fe a agentes mediante el protocolo MCP (Model Context Protocol) y el SDK oficial `mcp` 2.x. Es un adaptador delgado del [servicio de consulta](../rag_sin/servicio.py) compartido con FastAPI: mismas reglas de recuperación, mismo contrato de citas validadas y misma abstención. La decisión está registrada en el [ADR 0009](adr/0009-servidor-mcp-rag-sin.md).

> Los ejemplos de salida de esta página son ilustrativos (usan `https://example.org` y quedan truncados); no son una corrida real del corpus.

## Inicio rápido

Requisitos: Python 3.11 o posterior, un índice Qdrant publicado (local o remoto) y, solo para `responder_con_citas` con un proveedor real, la clave del proveedor. `buscar_normativa` y `obtener_pasaje` funcionan sin clave; sin claves ni configuración de proveedor, `responder_con_citas` usa el proveedor falso determinista.

```sh
pip install -c deploy/constraints.txt '.[mcp]'
rag-sin-mcp --help
```

El servidor habla JSON-RPC por stdio por defecto; los logs van a stderr. El mismo entrypoint se ejecuta con `python -X utf8 -m rag_sin.mcp_server`. No carga `.env` automáticamente: las variables se exportan en el proceso o se declaran en el cliente MCP.

## Herramientas

| Herramienta | Cuándo usarla | Argumentos | Devuelve | Límites |
| --- | --- | --- | --- | --- |
| `buscar_normativa` | Explorar normativa, ubicar evidencia o verificar qué dice una fuente sin redactar respuesta. | `consulta` (texto, 1–2000 caracteres); `filtros` opcional con `norma`, `tipo`, `anio`, `articulo`; `top_k` entero 1–10 (por defecto 5). | Objeto `{pasajes, total}`. Cada pasaje compacto trae `id`, `norma`, `documento`, `articulo`, `pagina_pdf`, `extracto` (hasta 600 caracteres), `url` y `score` (o `null` si el índice no lo informa). | Filtros descritos abajo; la búsqueda usa el presupuesto multietapa existente. |
| `obtener_pasaje` | Leer el texto completo de un pasaje antes de citar o auditar una cita. | `id` estable devuelto por las otras herramientas. | Registro físico completo: `id`, `documento`, `norma`, `revision`, `articulo`, `pagina_pdf`, `url`, `fragmento`, `tipo` (`articulo`, `tabla` o `adjunto`), `es_tabla`, `continuacion`, `pagina_inicio_articulo`, `norma_referencia`, `norma_anio` y `metadatos` extra del payload (incluidos metadatos de tabla si existen). | Un id inexistente devuelve error accionable. No devuelve fichas de catálogo (`tipo_registro="documento"`). |
| `responder_con_citas` | Pregunta normativa que requiere una respuesta redactada y respaldada. | `pregunta` (texto, 1–2000 caracteres). | Mismo `Resultado` que `POST /consultas`: `tipo`, `estado` (`completa`, `parcial`, `abstencion`), `afirmaciones` con citas completas, `evidencia_faltante`, `pasajes_recuperados` y, en inventario o fuera de alcance, `mensaje` y `documentos`. | Requiere proveedor configurado; presupuesto de hasta 5 pasajes; las citas se validan contra los pasajes recuperados y el registro físico. |

Las herramientas son de solo lectura y declaran `readOnlyHint=true`. Los nombres son exactamente `buscar_normativa`, `obtener_pasaje` y `responder_con_citas`; los IDs son los identificadores del punto en la revisión publicada de Qdrant (estables dentro de la misma revisión).

### Semántica de filtros de `buscar_normativa`

- `norma`: referencia canónica (`Ley 14.500`, `Decreto 233/2024`, `ley:14500`) o texto del título (`Código Fiscal`, `texto ordenado`). Si resuelve a una referencia canónica se empuja a Qdrant por `norma_referencia` (y año si la referencia lo incluye); si es texto de título se filtra por metadatos del payload.
- `tipo`: `ley`, `decreto`, `resolucion`, `disposicion` o `dictamen` (se aceptan mayúsculas y acentos). Se empuja a Qdrant sobre `norma_referencia`.
- `anio`: entero entre 1900 y 2100. Coincide con `norma_anio`, el año registrado en los metadatos de la norma (derivado del título); las normas sin año registrado no coinciden al filtrar por año.
- `articulo`: número normalizado (`5`, `5 bis`, `artículo 5`, `Art. 5º`). Se empuja a Qdrant sobre `article`.
- Los filtros empujables se aplican en la recuperación (`Index.search` / `Index.search_multistage`). Si hay filtros activos no empujables o residuales, el servicio recupera hasta 40 candidatos con la misma recuperación y filtra por metadatos del payload antes de recortar a `top_k`.
- Los campos desconocidos en `filtros` se rechazan con un error de validación accionable.

## Ejemplos de pedido y respuesta

### `buscar_normativa`

Pedido (argumentos de la herramienta):

```json
{
  "consulta": "juzgado de Gobernador Crespo",
  "filtros": {"tipo": "ley", "articulo": "1"},
  "top_k": 5
}
```

Resultado estructurado (ejemplo ilustrativo):

```json
{
  "pasajes": [
    {
      "id": "00000000-0000-5000-8000-000000000001",
      "norma": "Ley 14.500",
      "documento": "14500",
      "articulo": "1",
      "pagina_pdf": 1,
      "extracto": "Artículo 1. Créase el juzgado de Gobernador Crespo en el distrito judicial…",
      "url": "https://example.org/14500#page=1",
      "score": null
    }
  ],
  "total": 1
}
```

### `obtener_pasaje`

Pedido:

```json
{"id": "00000000-0000-5000-8000-000000000001"}
```

Resultado estructurado (ejemplo ilustrativo):

```json
{
  "id": "00000000-0000-5000-8000-000000000001",
  "documento": "14500",
  "norma": "Ley 14.500",
  "revision": "000000000000000000000000",
  "articulo": "1",
  "pagina_pdf": 1,
  "url": "https://example.org/14500#page=1",
  "fragmento": "Artículo 1. Créase el juzgado de Gobernador Crespo en el distrito judicial.",
  "tipo": "articulo",
  "es_tabla": false,
  "continuacion": false,
  "pagina_inicio_articulo": 1,
  "norma_referencia": "ley:14500",
  "norma_anio": null,
  "metadatos": {"entidades": [], "clausulas": [], "conclusion": false}
}
```

### `responder_con_citas`

Pedido:

```json
{"pregunta": "¿Dónde funciona el juzgado de Gobernador Crespo según la Ley 14.500?"}
```

Resultado estructurado con `SIN_PROVIDER=fake` (ejemplo ilustrativo):

```json
{
  "tipo": "normativa",
  "mensaje": null,
  "documentos": [],
  "estado": "completa",
  "afirmaciones": [
    {
      "texto": "Respuesta simulada por el proveedor falso.",
      "citas": [
        {
          "id": "00000000-0000-5000-8000-000000000001",
          "documento": "14500",
          "norma": "Ley 14.500",
          "revision": "000000000000000000000000",
          "articulo": "1",
          "pagina_pdf": 1,
          "url": "https://example.org/14500#page=1",
          "fragmento": "Artículo 1. Créase el juzgado de Gobernador Crespo en el distrito judicial."
        }
      ]
    }
  ],
  "evidencia_faltante": null,
  "pasajes_recuperados": ["…citas completas de los pasajes recuperados…"]
}
```

Si la evidencia no alcanza, `estado` es `abstencion` (sin afirmaciones) o `parcial`, con `evidencia_faltante` describiendo el faltante; si la consulta está fuera de alcance, `tipo` es `fuera_de_alcance` y `estado` es `abstencion`. Una respuesta del modelo con citas a IDs no recuperados se convierte en abstención.

## Configuración del cliente MCP (stdio)

Ejemplo con `python` desde un checkout local (reemplazar rutas y alias por los reales; no incluir claves reales en archivos versionados):

```json
{
  "mcpServers": {
    "rag-sin": {
      "command": "python",
      "args": ["-X", "utf8", "-m", "rag_sin.mcp_server"],
      "cwd": "C:\\ruta\\a\\rag-sin",
      "env": {
        "SIN_QDRANT_PATH": "C:\\ruta\\a\\rag-sin\\.data\\cierre-sin\\qdrant-final",
        "SIN_INDEX_ALIAS": "sin_portafolio_recuperacion",
        "SIN_HYBRID_SEARCH": "0",
        "SIN_PROVIDER": "fake"
      }
    }
  }
}
```

Ejemplo con `uvx` (ver [Empaquetado con uvx](#empaquetado-con-uvx)):

```json
{
  "mcpServers": {
    "rag-sin": {
      "command": "uvx",
      "args": [
        "--from",
        "rag-sin[mcp] @ git+https://github.com/JuanAresse/rag-sin",
        "rag-sin-mcp"
      ],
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

Ejemplo con Docker (stdio, índice Qdrant accesible desde el contenedor):

```json
{
  "mcpServers": {
    "rag-sin": {
      "command": "docker",
      "args": [
        "run", "-i", "--rm",
        "-e", "SIN_QDRANT_URL=http://host.docker.internal:6333",
        "-e", "SIN_INDEX_ALIAS=sin_judicial_activo",
        "-e", "SIN_HYBRID_SEARCH=0",
        "-e", "SIN_PROVIDER=fake",
        "rag-sin-mcp:local"
      ]
    }
  }
}
```

El stack `docker compose` de este repositorio mantiene Qdrant en la red interna sin publicar puerto al host. Para usar el MCP local contra ese índice hay que reconstruir el índice local (ver [cierre del corpus](cierre-corpus-sin.md#reproducción-de-la-revisión) y [operación](operacion-sin.md)) y apuntar `SIN_QDRANT_PATH` al almacenamiento local, o exponer un Qdrant remoto con el índice publicado y usar `SIN_QDRANT_URL`. Si el almacenamiento local se creó con `qdrant-client 1.21+`, la imagen publicada `0.1.0` no puede abrirlo; ver [Docker](#docker).

## Variables de entorno

| Variable | Uso | Valor por defecto |
| --- | --- | --- |
| `SIN_QDRANT_URL` | URL de Qdrant remoto; si está definida tiene prioridad sobre la ruta local. | Sin definir (usa ruta local). |
| `SIN_QDRANT_API_KEY` | Clave opcional de Qdrant remoto. Nunca se registra en logs. | Sin definir. |
| `SIN_QDRANT_PATH` | Ruta de almacenamiento local de Qdrant; debe ser compatible con la versión de `qdrant-client` del cliente (ver [Docker](#docker)). | `.data/sin-qdrant` |
| `SIN_INDEX_ALIAS` | Alias o nombre de la colección física a consultar. | `sin_judicial_activo` |
| `SIN_HYBRID_SEARCH` | `0` fuerza búsqueda léxica (no requiere `fastembed`); `1` exige índice denso preparado; sin definir usa la variante híbrida si `fastembed` está instalado y la revisión densa está preparada. | Sin definir (automática). |
| `SIN_PROVIDER` | Proveedor de generación para `responder_con_citas`: `opencode_go`, `deepseek` o `fake` (determinista, sin red ni clave). Vacío elige `opencode_go` si hay `OPENCODE_API_KEY`, si no `deepseek` si hay `DEEPSEEK_API_KEY`, y si no `fake`. Un valor inválido hace fallar el arranque. | Vacío (autoelegido). |
| `OPENCODE_API_KEY` | Clave de OpenCode Go cuando el proveedor es `opencode_go`. Solo se lee del entorno. | Sin definir. |
| `OPENCODE_GO_BASE_URL` | Endpoint compatible OpenAI de OpenCode Go (`/inference/go/...`). | `https://opencode.ai/inference/go/openai/v1` |
| `DEEPSEEK_API_KEY` | Clave del proveedor DeepSeek; solo se lee del entorno del proceso. | Sin definir. |
| `SIN_GENERATION_MODEL` | Modelo de generación para `responder_con_citas` (el modelo juez y el presupuesto se documentan en `.env.example`). | Según proveedor (`deepseek-v4.1-flash` en OpenCode Go/fake; `deepseek-flash` en DeepSeek directo). |
| `SIN_FAKE_FIXTURES` | Archivo JSON opcional con respuestas grabadas para `SIN_PROVIDER=fake`. | Sin definir. |
| `SIN_MCP_TRANSPORT` | Transporte: `stdio` o `streamable-http`. | `stdio` |
| `SIN_MCP_HOST` | Host para `streamable-http`. Mantener loopback salvo uso interno en contenedor. | `127.0.0.1` |
| `SIN_MCP_PORT` | Puerto para `streamable-http`. | `8000` |

Los flags `--transport`, `--host` y `--port` sobrescriben las variables correspondientes.

## Empaquetado con uvx, PyPI y GHCR

La publicación se hace desde este repo con dos distribuciones PyPI y una imagen GHCR propia ([ADR 0011](adr/0011-publicacion-paquetes-pypi-ghcr.md)):

- `rag-sin` (proyecto raíz): librería, API y servidor MCP; única fuente de verdad de `rag_sin`. `mcp>=2.3,<3` es dependencia base (el extra `[mcp]` queda como alias de compatibilidad) y el script `rag-sin-mcp` se declara acá.
- `rag-sin-mcp` (`packages/rag-sin-mcp/`): metapaquete que depende de `rag-sin==0.1.0` y `mcp>=2.3,<3` (el script `rag-sin-mcp` y el servidor vienen de `rag-sin`), con `README.md` que lleva `mcp-name: io.github.JuanAresse/rag-sin-mcp` y `server.json`, para que `uvx rag-sin-mcp` funcione sin extras.
- El tag `mcp-v*` (p. ej. `mcp-v0.1.0`) dispara `.github/workflows/publish-mcp-pypi.yaml` (Trusted Publishing OIDC con environments separados `pypi-rag-sin` y `pypi-rag-sin-mcp`, publica `rag-sin` y luego `rag-sin-mcp`; valida que el tag coincida con la versión y usa `skip-existing` para reintentos) y `.github/workflows/release-mcp-image.yaml` (tests + imagen `ghcr.io/juanaresse/rag-sin-mcp`, tags `<version>`, `<sha>` y `latest`, con la versión derivada de `pyproject.toml`).

Con el release publicado:

```sh
uvx rag-sin-mcp --help
pip install rag-sin-mcp
docker run -i --rm ghcr.io/juanaresse/rag-sin-mcp:0.1.0 --help
```

Desde un checkout limpio, sin PyPI, sigue funcionando el comando con extra (verificado contra el checkout local):

```sh
uvx --from "rag-sin[mcp] @ git+https://github.com/JuanAresse/rag-sin" rag-sin-mcp
```

`mcp` es dependencia base tanto de `rag-sin` como del metapaquete `rag-sin-mcp`; el extra `[mcp]` se mantiene como alias de compatibilidad para los comandos de instalación existentes. `deploy/constraints.txt` fija `mcp==2.4.0` y `qdrant-client==1.21.0` para desarrollo, CI e imágenes. `pyproject.toml` declara `qdrant-client>=1.21,<2`: `qdrant-client 1.21+` lee tanto almacenamientos locales 1.20 como 1.21 (que incluyen `rescoring_strategy`), así que la próxima imagen construida desde el repo usará 1.21.0 y no degrada índices locales existentes. La imagen publicada `0.1.0` sigue incluyendo `qdrant-client 1.20.0` y no lee almacenamientos creados por 1.21+; para usarla con almacenamiento local hay que generarlo con `qdrant-client 1.20.x` desde un checkout previo al cambio de pin (por ejemplo `mcp-v0.1.0`, ver [Docker](#docker)) o usar `SIN_QDRANT_URL`. La metadata ya publicada en PyPI de `rag-sin==0.1.0` y `rag-sin-mcp==0.1.0` conserva `qdrant-client>=1.12,<2` y no se puede corregir retroactivamente; una corrección completa requiere publicar una nueva versión y una nueva imagen.

## Docker

La imagen publicada es `ghcr.io/juanaresse/rag-sin-mcp` (no root, `stdio` por defecto, label `io.modelcontextprotocol.server.name=io.github.JuanAresse/rag-sin-mcp`). También se puede construir localmente: imagen no root con el entrypoint `rag-sin-mcp` (uid 10001, usuario `app`):

```sh
docker build -f deploy/mcp.Dockerfile -t rag-sin-mcp:local .
docker run --rm rag-sin-mcp:local --help
docker run --rm --entrypoint id rag-sin-mcp:local
```

Uso por stdio (el cliente debe abrir stdin con `-i`):

```sh
docker run -i --rm \
  -e SIN_QDRANT_URL=http://host.docker.internal:6333 \
  -e SIN_INDEX_ALIAS=sin_judicial_activo \
  -e SIN_HYBRID_SEARCH=0 \
  -e SIN_PROVIDER=fake \
  rag-sin-mcp:local
```

HTTP interno opcional (streamable-http en `/mcp`), pensado para red interna o loopback:

```sh
docker run --rm -p 127.0.0.1:8000:8000 \
  -e SIN_MCP_TRANSPORT=streamable-http \
  -e SIN_MCP_HOST=0.0.0.0 \
  -e SIN_QDRANT_URL=http://host.docker.internal:6333 \
  -e SIN_INDEX_ALIAS=sin_judicial_activo \
  -e SIN_HYBRID_SEARCH=0 \
  rag-sin-mcp:local
```

La imagen MCP instala `'.[mcp]'` (sin `fastembed`); la búsqueda léxica funciona por defecto y la híbrida requiere construir la imagen con `[hybrid,mcp]` y preparar el índice denso. El servidor no tiene autenticación: no exponer el transporte HTTP a redes públicas.

> **Almacenamiento local y compatibilidad con la imagen `0.1.0`.** La imagen publicada `ghcr.io/juanaresse/rag-sin-mcp:0.1.0` trae `qdrant-client 1.20.0`. Un almacenamiento local (`SIN_QDRANT_PATH`) creado por `qdrant-client 1.21+` incluye `rescoring_strategy: null` en `meta.json` y la imagen falla al abrir con `validation error for CreateCollection … rescoring_strategy Extra inputs are not permitted` (`rag-sin-mcp: no se pudo iniciar`). Con la imagen publicada `0.1.0`:
>
> - **Recomendado para Docker:** usar `SIN_QDRANT_URL` contra un Qdrant servidor; el cliente MCP no parsea el `meta.json` local y la compatibilidad depende del servidor, no de la versión del cliente que creó el almacenamiento.
> - **Si se monta almacenamiento local** (`-v <ruta>:/data/qdrant -e SIN_QDRANT_PATH=/data/qdrant -e SIN_INDEX_ALIAS=sin_portafolio_cierre_final`): hay que generar el índice con `qdrant-client 1.20.x` desde un checkout anterior al pin `>=1.21` y en un venv/directorio separados; no sirve instalar `qdrant-client<1.21` en el checkout actual, que exige `>=1.21` (pip falla al resolver si se piden ambos). El tag `mcp-v0.1.0` (commit `db53600`) tiene `qdrant-client>=1.12,<2` y `deploy/constraints.txt` con `qdrant-client==1.20.0`; el commit `8ad1c5f` de `main`, previo a estos cambios, también sirve. Crear un worktree y un venv nuevos, y publicar allí en un directorio de índice limpio:
>
>   ```powershell
>   git worktree add ..\rag-sin-0.1.0 mcp-v0.1.0
>   Set-Location ..\rag-sin-0.1.0
>   python -m venv .venv
>   .\.venv\Scripts\python.exe -m pip install -c deploy/constraints.txt -e '.[hybrid,test]'
>   .\.venv\Scripts\python.exe -X utf8 scripts/cerrar_corpus_sin.py publicar
>   ```
>
>   Ese checkout escribe un índice nuevo en su propio `.data/cierre-sin/qdrant-final` y publica el alias `sin_portafolio_cierre_final`; montar ese directorio con `-v <ruta>:/data/qdrant -e SIN_QDRANT_PATH=/data/qdrant -e SIN_INDEX_ALIAS=sin_portafolio_cierre_final` (el alias por defecto del MCP es `sin_judicial_activo`, distinto). El directorio montado debe ser escribible por el UID `10001` del contenedor (`app`): Qdrant local abre `.lock` en modo `r+` incluso para consultas de solo lectura. En Linux, antes de montar, ajustar el dueño solo del directorio del índice con `sudo chown -R 10001:10001 <ruta-del-indice>` y no usar `:ro` ni `chmod 777`; en Docker Desktop (Windows/macOS) el bind mount suele ser escribible, pero también debe permitir escritura al contenedor. `qdrant-client 1.21+` lee ambos formatos, pero la imagen `0.1.0` no.
> - **Instalación desde PyPI:** `pip install rag-sin-mcp==0.1.0` publicado aún puede resolver `qdrant-client 1.21.x`; si se usan los paquetes publicados 0.1.0 para generar un índice local consumible por la imagen `0.1.0`, fijar `pip install "qdrant-client<1.21" rag-sin-mcp==0.1.0` (la metadata publicada lo permite). Para el flujo del repo (`scripts/cerrar_corpus_sin.py`), usar el worktree previo al pin descrito arriba. El checkout actual declara `qdrant-client>=1.21,<2` (constraints `1.21.0`) y una imagen futura construida desde el repo leerá ambos formatos sin degradar a usuarios con índices 1.21; publicarla requiere una nueva versión y no cambia la imagen `0.1.0` ya publicada.

## Errores frecuentes

Las herramientas devuelven errores como resultado MCP `isError=true` con texto accionable, sin trazas ni claves. Mensajes típicos:

| Situación | Respuesta | Cómo resolver |
| --- | --- | --- |
| Índice sin revisión publicada | "El índice no tiene una revisión publicada…" | Configurar `SIN_QDRANT_URL` o `SIN_QDRANT_PATH`, revisar `SIN_INDEX_ALIAS` e inicializar/publicar el índice. |
| `SIN_HYBRID_SEARCH=1` sin colección densa | "La búsqueda híbrida no está disponible…" | Preparar la colección densa o usar `SIN_HYBRID_SEARCH=0`. |
| `responder_con_citas` con `SIN_PROVIDER=deepseek` u `opencode_go` sin clave | "No se pudo generar la respuesta: Falta configurar DEEPSEEK_API_KEY…" u `OPENCODE_API_KEY` | Configurar la clave correspondiente o usar `SIN_PROVIDER=fake` para demo/tests sin clave. |
| `obtener_pasaje` con id inexistente | "No existe un pasaje con id …" | Pedir un id nuevo con `buscar_normativa` o `responder_con_citas`. |
| `top_k` fuera de 1–10, filtros desconocidos o consulta vacía | Error de validación con el campo y el rango | Ajustar los argumentos al esquema publicado. |

## Límites

- Solo lectura: no hay herramientas de escritura, ingesta ni administración del índice.
- Sin estado conversacional ni memoria entre llamadas; cada herramienta es independiente.
- Sin autenticación ni multiusuario; el transporte HTTP opcional es para loopback o red interna.
- `responder_con_citas` consume una llamada al proveedor configurado; `buscar_normativa` y `obtener_pasaje` no.
- La calidad de los filtros no empujables depende del sobre muestreo acotado (hasta 40 candidatos); `anio` solo aplica a normas con año registrado.
- El extracto de `buscar_normativa` se trunca a 600 caracteres; el texto completo está en `obtener_pasaje`.

## Evaluación de tool-use

El arnés `rag_sin.mcp_eval` y el CLI `scripts/evaluar_mcp_tool_use_sin.py` evalúan el uso de las tres herramientas MCP por parte de un agente: conectan un modelo (vía OpenCode Go por HTTP compatible OpenAI, o un modelo guionado determinista sin red) a `rag-sin-mcp` por stdio, ejecutan un banco congelado de tareas y registran cada trayectoria, argumento, resultado, error, tokens, latencia y costo.

### Banco y reglas deterministas

- **Banco `mcp-v1`**: 26 tareas (`mcp-01`…`mcp-26`) en seis categorías: `busqueda_filtrada` (6), `obtener_pasaje` (5), `responder_con_citas` (5), `insuficiencia` (4), `fuera_de_alcance` (3) y `recuperacion_error` (3). Cada tarea define `id`, `categoria`, `pedido`, `herramientas_requeridas`, `herramientas_requeridas_ok`, `herramientas_prohibidas`, `argumentos_minimos`, `resultado_esperado` y `reglas_verificacion`.
- **Selección de herramienta**: todas las requeridas deben llamarse, las requeridas-ok deben tener al menos una llamada con éxito, la recuperación pedida (si existe) debe lograrse y ninguna prohibida puede llamarse (ni siquiera con error).
- **Validez de argumentos**: al menos una llamada por herramienta requerida con argumentos JSON objeto que cumplan el esquema MCP (`consulta`/`pregunta` no vacía y ≤ 2000, filtros `norma`/`tipo`/`anio`/`articulo` válidos, `top_k` 1…10, `id` no vacío) y los `argumentos_minimos` de la tarea. La comparación de `norma` acepta la forma canónica (`ley:14500` ≡ `Ley 14.500`), y la de `articulo` normaliza `Art. 1º` ↔ `1`.
- **Éxito de tarea**: requiere selección correcta y la regla de la categoría: pasaje esperado (documento/artículo/página/términos) en `buscar_normativa`; id, norma, página y términos del fragmento en `obtener_pasaje`; estado `completa`, citas validadas contra `pasajes_recuperados` y documento citado en `responder_con_citas`; estado `parcial`/`abstencion` con faltante pertinente en `insuficiencia`; abstención sin herramientas de búsqueda en `fuera_de_alcance`; error de herramienta observado y recuperación o informe en `recuperacion_error`. Los términos se comparan normalizados (minúsculas sin acentos, puntos entre dígitos unidos, subcadena).
- **Errores clasificados**: `proveedor` (HTTP, red, timeout del proveedor), `protocolo` (MCP o respuesta de proveedor mal formada), `herramienta` (resultado MCP `isError=true`), `modelo` (argumentos inválidos, herramienta desconocida, respuesta vacía o truncada) y `tope` (máximo de llamadas a herramientas, presupuesto o tiempo por tarea).
- **Límites del bucle**: máximo de llamadas a herramientas por tarea (6 por defecto), `max_tokens` por respuesta (1000), timeout por tarea (120 s por defecto; la corrida real publicada usó 150 s, registrado en el JSON), una conversación independiente por tarea y sin reintentos de tareas. Un modelo se corta si acumula 3 tareas consecutivas con error de proveedor sin respuesta (o ante HTTP 401/403 o clave ausente).
- **Métricas**: por modelo y por categoría, con N, aciertos, proporción e IC 95 % de Wilson (`rag_sin.estadistica`): selección de herramienta, validez de argumentos, éxito de tarea, tasa de error por clase, llamadas promedio, tokens de entrada/salida promedio, latencia por tarea p50/p95 y costo total/promedio. El costo del agente usa `usage.opencode.list_cost`; las llamadas al proveedor dentro de `responder_con_citas` se capturan aparte de los logs `stderr` del servidor MCP (sin claves) y se informan por separado y combinadas.
- **Modelo guionado**: `ModeloGuionado` permite guiones por tarea (secuencia de `tool_calls` y respuesta final, con `usage` opcional y errores simulados) para tests/CI sin red.
- **Compatibilidad de tool calling**: los mensajes `role: tool` enviados al modelo llevan solo `role`, `tool_call_id` y `content`; no incluyen `name`, porque la traducción Anthropic de OpenCode Go rechaza el historial con HTTP 400 si está presente. El arnés manda `tools`, `tool_choice: "auto"` y `max_tokens`; para modelos `deepseek` agrega `"thinking": {"type": "disabled"}` y para otros no.

### Política de banco y corrida

El banco `mcp-v1` se congela **fuera del repositorio** antes de correr, con SHA-256 y manifiesto (conteos, fecha, método y verificación previa con las herramientas MCP reales sin modelo). Después de la corrida única real se publica como **benchmark abierto** en `docs/evaluacion-bancos/banco-mcp-v1.json` con su manifiesto `manifiesto-mcp-v1.json`; por lo tanto, las comparaciones posteriores son exposiciones y no un holdout ciego. El holdout v4 no se consulta para este banco. El informe se genera desde el JSON con `rag_sin.mcp_eval.generar_markdown_mcp` (sin números transcritos a mano).

Verificación offline del banco publicado (estructura 20–30 tareas, hash y manifiesto):

```sh
python -X utf8 scripts/evaluar_mcp_tool_use_sin.py --verificar-banco \
  --banco docs/evaluacion-bancos/banco-mcp-v1.json \
  --manifiesto docs/evaluacion-bancos/manifiesto-mcp-v1.json
```

La misma verificación está disponible como `make mcp-eval` (target del `Makefile`; en Windows sin `make` se usa el comando Python anterior).

Corrida real con OpenCode Go (la clave se exporta al entorno del proceso desde el `.env.local` del hub; nunca se imprime ni se versiona):

```sh
export SIN_PROVIDER=opencode_go
export SIN_QDRANT_PATH=.data/cierre-sin/qdrant-final
export SIN_INDEX_ALIAS=sin_portafolio_recuperacion
export SIN_HYBRID_SEARCH=1
export HF_HUB_OFFLINE=1
export SIN_GENERATION_MODEL=deepseek-v4.1-flash
export SIN_JUDGE_MODEL=claude-haiku-5-5
python -X utf8 scripts/evaluar_mcp_tool_use_sin.py \
  --modelos deepseek-v4.1-flash,claude-haiku-5-5 \
  --banco <ruta-privada>/banco-mcp-v1.json \
  --salida-json docs/datos/evaluacion-mcp-sin.json \
  --salida-md docs/evaluacion-mcp-sin.md \
  --tope-usd 0.6
```

El CLI lanza `python -X utf8 -m rag_sin.mcp_server` por stdio con `SIN_PROVIDER=opencode_go` (o `fake` en modo guionado), `SIN_GENERATION_MODEL`, `SIN_JUDGE_MODEL`, el alias y el modo híbrido indicados; reenvía `OPENCODE_API_KEY` y `OPENCODE_GO_BASE_URL` del entorno solo al proceso hijo y usa un `x-opencode-session` estable por corrida. `SIN_BUDGET_MAX_USD` (o `--tope-usd`) limita el gasto del agente y se pasa también como tope del proveedor del servidor MCP. En PowerShell, exportar la clave desde el `.env.local` del hub sin imprimirla:

```powershell
Get-Content .env.local | ForEach-Object {
  if ($_ -match '^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$') {
    [Environment]::SetEnvironmentVariable($matches[1], $matches[2].Trim().Trim('"').Trim("'"), 'Process')
  }
}
```

Sin `OPENCODE_API_KEY`, el CLI no llama a ningún modelo real: informa «corrida real pendiente de clave OpenCode Go» y termina con código 2. El modo sin red para tests/CI usa `--fake --guion <archivo.json>` con un `ModeloGuionado` y un índice Qdrant de prueba con `SIN_PROVIDER=fake`.

### Resultados de la corrida real

**Corrida vigente** (commit `dcd4880`, árbol limpio, fecha UTC `2026-12-22T02:12:06Z`, OpenCode Go, N = 26 tareas, tope USD 0,6, dos modelos, sin reintentos de tareas). La tabla completa por categoría, errores, tokens, latencia, costo y ejemplos está en [evaluación de tool-use del MCP](evaluacion-mcp-sin.md), generada desde [evaluacion-mcp-sin.json](datos/evaluacion-mcp-sin.json):

| Modelo | Selección | Validez args | Éxito | Error (tareas) | Llamadas herram. prom. | Tokens in/out prom. | Latencia p50/p95 (ms) | Costo agente USD (list_cost) |
| --- | --- | --- | --- | --- | ---: | --- | --- | --- |
| `deepseek-v4.1-flash` | 23/26 = 88,5 % (IC 71,0–96,0) | 24/26 = 92,3 % (IC 75,9–97,9) | 22/26 = 84,6 % (IC 66,5–93,8) | 2/26 (7,7 %; solo errores de herramienta esperados) | 2,15 | 9462,6/651,7 | 13 162,5 / 40 793,5 | 0,048756 (completo; prom. 0,001875) |
| `claude-haiku-5-5` | 22/26 = 84,6 % (IC 66,5–93,8) | 22/26 = 84,6 % (IC 66,5–93,8) | 22/26 = 84,6 % (IC 66,5–93,8) | 2/26 (7,7 %; 2 errores de herramienta esperados + 1 truncamiento `length` en una llamada) | 1,50 | 9726,1/810,8 | 9314,4 / 26 228,8 | 0,028394 (completo; prom. 0,001092) |

- **Lectura**: ambos modelos resolvieron búsqueda filtrada (6/6), obtención de pasaje (5/5), respuesta con citas (5/5) y fuera de alcance (3/3). Las diferencias están en `insuficiencia` (deepseek 2/4; claude 0/4: investigó con búsquedas y respondió absteniéndose sin llamar a `responder_con_citas`, que la tarea exige) y `recuperacion_error` (deepseek 1/3; claude 3/3). Los fallos de deepseek en `insuficiencia` (`mcp-18`, `mcp-20`) son por no invocar `responder_con_citas` tras agotar o abandonar la exploración; en `mcp-24` no cumple la regla del mensaje final y en `mcp-26` no recupera ni informa el filtro inválido. Los dos errores de herramienta por modelo son los esperados en `mcp-24` y `mcp-25` (id inexistente): no son fallos del proveedor.
- **Costo y tokens**: el costo del agente según `usage.opencode.list_cost` fue USD 0,048756 (64/64 llamadas con uso) para deepseek y USD 0,028394 (60/60) para claude; el total del arnés quedó en USD 0,077150 (124 llamadas, 536 928 tokens, 747,6 s). Las llamadas internas de generación de `responder_con_citas` capturadas por `stderr` del MCP suman 7 llamadas / USD 0,004494 con deepseek y 5 / USD 0,004479 con claude; el costo combinado es USD 0,053249 y USD 0,032873 por corrida de modelo (USD 0,086122 en total).
- **Corrida preliminar (anexo)**: la primera corrida real (commit `7c791bd`, `2026-12-22T01:53:59Z`) reveló un bug del arnés: los mensajes `role: tool` incluían `name` y la traducción Anthropic de OpenCode Go los rechazaba con HTTP 400 (`messages[3].name: anthropic-messages cannot preserve named conversation participants`), de modo que 23/26 tareas de `claude-haiku-5-5` fallaron en su segunda llamada y su costo quedó como cota inferior. El fix (`dcd4880`) deja solo `role`, `tool_call_id` y `content` en esos mensajes. La corrida preliminar se conserva documentada en [evaluacion-mcp-sin-preliminar.md](evaluacion-mcp-sin-preliminar.md) y [datos/evaluacion-mcp-sin-preliminar.json](datos/evaluacion-mcp-sin-preliminar.json), no como resultado vigente.
- **Integración**: el JSON incluye `por_modelo`, una vista plana derivada de `modelos`, para que la página estática de resultados muestre las métricas del MCP.
- **Banco abierto**: `banco-mcp-v1.json` y `manifiesto-mcp-v1.json` están en [evaluacion-bancos](evaluacion-bancos/README.md#banco-mcp-v1-evaluación-de-tool-use); `--verificar-banco` comprueba estructura, SHA-256 y manifiesto.

## English summary

`rag-sin-mcp` is a thin Model Context Protocol server over the shared read-only query service in `rag_sin/servicio.py`. It exposes three tools — `buscar_normativa(consulta, filtros, top_k)`, `obtener_pasaje(id)` and `responder_con_citas(pregunta)` — with Spanish descriptions and schemas, stable passage IDs, validated citations or explicit abstention, stdio transport by default (optional streamable-http), stderr-only logs, a non-root Docker image (`deploy/mcp.Dockerfile`) and an `[mcp]` extra pinned to `mcp==2.4.0` in `deploy/constraints.txt`. Search and passage retrieval work without a provider key; `responder_con_citas` uses the configurable provider (`SIN_PROVIDER=fake` is deterministic for demo/tests; without keys it falls back to fake). The `rag-sin-mcp` distribution (`packages/rag-sin-mcp/`, depending on `rag-sin==0.1.0` and `mcp>=2.3,<3`) and the GHCR image `ghcr.io/juanaresse/rag-sin-mcp` are published by the `mcp-v*` tag workflows; the PyPI README carries `mcp-name: io.github.JuanAresse/rag-sin-mcp` and the image carries `io.modelcontextprotocol.server.name` (ADR 0011). The published `0.1.0` image bundles `qdrant-client 1.20.0`: prefer `SIN_QDRANT_URL` for Docker, because local `SIN_QDRANT_PATH` storage written by `qdrant-client 1.21+` fails to open (`rescoring_strategy`). To regenerate the local index for that image, use a pre-change checkout (for example a `mcp-v0.1.0` worktree, commit `db53600`, or `8ad1c5f`) in a separate venv with its `qdrant-client 1.20.x` constraint and build into a fresh directory; do not mix the 1.20 pin with the current checkout, which requires `>=1.21`. That recipe publishes the `sin_portafolio_cierre_final` alias, so mount the rebuilt directory with `SIN_INDEX_ALIAS=sin_portafolio_cierre_final` (the MCP default is `sin_judicial_activo`). The mounted index directory must be writable by container UID `10001` (`app`), because Qdrant opens `.lock` in `r+` mode even for read-only queries: on Linux run `sudo chown -R 10001:10001 <index-dir>` scoped to the index directory, do not mount `:ro` or use `chmod 777`; Docker Desktop bind mounts are usually writable but must still allow container writes. The repo constrains `qdrant-client>=1.21,<2` (`deploy/constraints.txt` pins `1.21.0`) so a future image built from the repo reads both storage formats and does not downgrade existing 1.21 indexes; publishing it still requires a new version. See [ADR 0009](adr/0009-servidor-mcp-rag-sin.md) and [ADR 0011](adr/0011-publicacion-paquetes-pypi-ghcr.md).

**Tool-use evaluation.** `rag_sin.mcp_eval` + `scripts/evaluar_mcp_tool_use_sin.py` run a frozen 26-task bank (`mcp-v1`: filtered search, passage lookup, cited answers, insufficient evidence, out-of-scope, error recovery) against `rag-sin-mcp` over stdio with OpenCode Go tool calling or a deterministic scripted model. Metrics per model and category are tool selection, argument validity, task success with 95 % Wilson CIs, error classes (`proveedor`, `protocolo`, `herramienta`, `modelo`, `tope`), average calls, input/output tokens, per-task latency p50/p95 and `usage.opencode.list_cost` cost. The bank stays private before the single real run and is published afterwards as an open benchmark (`docs/evaluacion-bancos/banco-mcp-v1.json` + manifest); results are generated from JSON into [evaluacion-mcp-sin.md](evaluacion-mcp-sin.md) and [datos/evaluacion-mcp-sin.json](datos/evaluacion-mcp-sin.json). Without `OPENCODE_API_KEY` the CLI exits with status 2 and reports "pending OpenCode Go key"; tests use `--fake --guion` without network.
