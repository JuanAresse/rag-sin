# Servidor MCP `rag-sin-mcp` sobre un servicio de consulta compartido

El RAG del SIN se expone a agentes mediante un servidor MCP propio, `rag-sin-mcp`, implementado como adaptador delgado de un **servicio de consulta** en `rag_sin/servicio.py`. El servicio concentra tres operaciones de solo lectura: `buscar_normativa`, `obtener_pasaje` y `responder_con_citas`. FastAPI y MCP consumen el mismo servicio, el mismo pipeline explícito y el mismo contrato de citas validadas; la API conserva sus endpoints y `create_app(index, answer)` para pruebas y evaluador.

## Herramientas

| Herramienta | Cuándo usarla | Entrada | Salida y límites |
| --- | --- | --- | --- |
| `buscar_normativa` | Explorar normativa, verificar qué dice una fuente o ubicar evidencia sin redactar respuesta. | `consulta` (texto, hasta 2000 caracteres), `filtros` opcionales (`norma`, `tipo`, `anio`, `articulo`) y `top_k` (5 por defecto, máximo 10). | Pasajes compactos con `id` estable, `norma`, `documento`, `articulo`, `pagina_pdf`, `extracto` acotado a 600 caracteres, `url` y `score` si está disponible; en MCP se envuelven en `{pasajes, total}`. |
| `obtener_pasaje` | Leer el registro físico completo de un id antes de citar o para auditar una cita. | `id` devuelto por las otras herramientas. | Registro físico de Qdrant: documento, norma, revisión, artículo, página, URL, `fragmento` completo, `tipo` (`articulo`, `tabla` o `adjunto`), `es_tabla`, continuación y `metadatos` extra del payload (incluidos metadatos de tabla si existen). Un id inexistente devuelve error accionable. |
| `responder_con_citas` | Pregunta normativa que requiere una respuesta redactada con evidencia rastreable. | `pregunta` (hasta 2000 caracteres). | Mismo `Resultado` que `POST /consultas`: estado (`completa`, `parcial`, `abstencion` o `fuera_de_alcance`), afirmaciones con citas completas, `evidencia_faltante` y `pasajes_recuperados`. |

Los identificadores de pasaje son los identificadores del punto en la revisión publicada de Qdrant: son estables para una misma revisión y pueden cambiar si se publica otra revisión. `buscar_normativa` y `obtener_pasaje` no requieren clave de proveedor. `responder_con_citas` usa el proveedor conmutable (`create_provider`): `SIN_PROVIDER=fake` es determinista y sirve para tests y demo sin red ni clave; `deepseek` usa `DEEPSEEK_API_KEY`; `opencode_go` usa `OPENCODE_API_KEY` y el endpoint compatible configurado. Si `SIN_PROVIDER` está vacío se elige `opencode_go` si hay `OPENCODE_API_KEY`, si no `deepseek` si hay `DEEPSEEK_API_KEY`, y si no `fake`. Los modelos por etapa se configuran con `SIN_GENERATION_MODEL` y `SIN_JUDGE_MODEL`; el presupuesto y los fixtures del proveedor falso se documentan en `.env.example` y en [operación](../operacion-sin.md).

Los filtros de `buscar_normativa` se aplican con dos mecanismos documentados: `tipo` (sobre `norma_referencia` con coincidencia de texto), `anio` (sobre `norma_anio`), `articulo` (sobre `article`, normalizado) y `norma` cuando resuelve a una referencia canónica (`ley:14500`, `Decreto 233/2024` con o sin año) se empujan como filtro de Qdrant en la recuperación existente (`Index.search` y `Index.search_multistage` reciben un filtro opcional). El texto de título de `norma` (por ejemplo "texto ordenado") y cualquier resto no empujable se filtra por metadatos del payload después de recuperar hasta 40 candidatos con la misma recuperación multietapa. `anio` solo coincide con normas cuyo año está registrado en los metadatos (`norma_anio`, derivado del título); las normas sin año registrado quedan fuera al filtrar por año.

## Por qué un servicio compartido

Mantener el pipeline y la validación de citas dentro de `api.py` obligaba a duplicar recuperación, contrato de respuesta y reglas de abstención en el servidor MCP, con riesgo de divergencia entre caminos. El servicio en `rag_sin/servicio.py` no importa FastAPI ni MCP: expone modelos Pydantic (`FiltrosBusqueda`, `PasajeCompacto`, `Pasaje`, `Resultado`, `ResultadoBusqueda`), errores explícitos (`PasajeNoEncontrado`, `ValueError`, `IndexEmpty`, `IndexUnavailable`, `DenseUnavailable`, `ProviderError`) y las tres operaciones. `rag_sin/api.py` queda como adaptador HTTP y `rag_sin/mcp_server.py` como adaptador MCP. Los tests de API existentes siguen usando `create_app(index, answer)` y un test de contrato compara la respuesta de la API con la del servicio.

## Transporte y errores

El transporte por defecto es **stdio** (JSON-RPC por stdin/stdout), el más simple para clientes MCP locales y para `docker run -i`. El SDK `mcp` 2.x también soporta **streamable-http**; se expone como opción por `--transport streamable-http` o `SIN_MCP_TRANSPORT=streamable-http`, con `--host`/`--port` o `SIN_MCP_HOST`/`SIN_MCP_PORT` y loopback `127.0.0.1:8000` por defecto para uso interno o en contenedor. El HTTP no tiene autenticación y no debe exponerse a redes públicas; autenticación, multiusuario y herramientas de escritura están fuera de alcance.

Todos los logs van a **stderr** (incluidos los eventos JSON del pipeline, que antes usaban el logger `uvicorn.error`), para no contaminar el canal stdout del transporte stdio. Las herramientas capturan los errores esperados y responden como resultado MCP `isError` con mensajes accionables en español, sin trazas ni secretos; los errores inesperados se registran en el servidor solo por tipo y el cliente recibe un mensaje genérico accionable.

## Empaquetado

- Dependencias MCP en el extra `[mcp]` (`mcp>=2.3,<3`) y versión exacta `mcp==2.4.0` fijada en `deploy/constraints.txt`. Entry point de consola en `[project.scripts]`: `rag-sin-mcp = "rag_sin.mcp_server:main"`.
- Imagen Docker no root en `deploy/mcp.Dockerfile`: misma base `python:3.11-slim` fijada por digest que la API, usuario `app` (uid 10001), instala `'.[mcp]'` con las restricciones y ejecuta `rag-sin-mcp`. Por defecto usa stdio; el HTTP interno se habilita con `SIN_MCP_TRANSPORT=streamable-http` y `SIN_MCP_HOST=0.0.0.0` dentro del contenedor. Desde #24, `Dockerfile` (API) instala también el extra `[otel]` y `compose.yaml` agrega el perfil `observability` y el servicio `eval` configurable por entorno; el adaptador MCP en sí no cambió esas piezas.
- Configuración solo por variables de entorno: `SIN_QDRANT_URL`/`SIN_QDRANT_API_KEY` o `SIN_QDRANT_PATH`, `SIN_INDEX_ALIAS`, `SIN_HYBRID_SEARCH` (`0` fuerza léxica sin fastembed, `1` exige densa, sin definir automática), `SIN_PROVIDER` (`opencode_go`, `deepseek`, `fake`; vacío autoelegido), `OPENCODE_API_KEY`, `DEEPSEEK_API_KEY`, `OPENCODE_GO_BASE_URL`, `SIN_GENERATION_MODEL`, `SIN_JUDGE_MODEL`, `SIN_FAKE_FIXTURES`, presupuesto `SIN_BUDGET_*`, `SIN_MCP_TRANSPORT`, `SIN_MCP_HOST`, `SIN_MCP_PORT`. El servidor no carga `.env` por sí mismo.
- `uvx`: el comando operativo hoy es `uvx --from "rag-sin[mcp] @ git+https://github.com/JuanAresse/rag-sin" rag-sin-mcp` (verificado con `uv` 0.14.0 contra el checkout local). El literal `uvx --from git+https://github.com/JuanAresse/rag-sin rag-sin-mcp` (sin extra) requiere que P5 publique `rag-sin-mcp` con `mcp` como dependencia base y no está verificado; eso queda en el handoff a P5 junto con la publicación en PyPI/GHCR, el `mcp-name` del README y el label OCI del registry MCP.

## Alternativa considerada

Poner toda la lógica dentro de un servidor MCP monolítico o en un proceso separado habría duplicado el pipeline y la validación de citas, o habría obligado a FastAPI a hablar MCP. Un paquete o repositorio aparte para el servidor MCP se descartó en este ticket porque el adaptador es pequeño y comparte modelos y pruebas con `rag_sin`; la decisión de publicar un subpaquete o distribución propia queda para P5 con OK del owner.

## Consecuencias

- Un único contrato de respuesta, citas y abstención para API y agentes; los cambios de recuperación se hacen una vez y se prueban en ambos caminos.
- El servidor MCP sigue siendo de solo lectura y sin estado entre llamadas; depende de un índice Qdrant publicado (local o remoto) y de `SIN_INDEX_ALIAS`.
- La calidad de `buscar_normativa` con filtros no empujables depende del sobre muestreo acotado (hasta 40 candidatos) y del filtrado por payload; el comportamiento y los límites están cubiertos por tests sobre índices de prueba.
- Handoff a P5: verificar disponibilidad de `rag-sin-mcp`, publicar el paquete (PyPI u otro) y la imagen GHCR, agregar el label OCI y el `mcp-name`, y decidir si el paquete publicado incluye `rag_sin` o depende de `rag-sin`. Nada de esto se publica en este ticket.
