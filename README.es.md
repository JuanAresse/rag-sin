# RAG de normativa de Santa Fe

[English](README.md) · **Español**

[![CI](https://github.com/JuanAresse/rag-sin/actions/workflows/ci.yaml/badge.svg?branch=main)](https://github.com/JuanAresse/rag-sin/actions/workflows/ci.yaml) [![Licencia: MIT](https://img.shields.io/badge/Licencia-MIT-blue.svg)](LICENSE)

Un asistente de investigación en español sobre normativa pública oficial de Santa Fe (SIN). Recupera pasajes verificables, redacta respuestas con citas a las páginas físicas de los PDF originales y se abstiene o devuelve respuestas parciales cuando la evidencia disponible no alcanza.

El corpus es un recorte acotado y versionado de la entrega: **61 PDF, 1.502 páginas procesadas y 4.961 pasajes indexados**. La recuperación es híbrida y multietapa con un presupuesto de cinco pasajes; las respuestas las genera DeepSeek Flash y se validan antes de llegar a la API.

## Demostración

[![Recorrido grabado del RAG de normativa de Santa Fe](docs/demo-poster.png)](docs/demo-sin.webm)

[Mirá el recorrido grabado de 2 minutos](docs/demo-sin.webm): seis casos reales en la aplicación local, más pausados y con leyendas en pantalla:

1. **Inventario del corpus:** 61 PDF verificados con enlace al original oficial y páginas procesadas.
2. **Comparación entre normas y versiones:** el texto ordenado de la Ley 10.160 y la transformación dispuesta por la Ley 14.500, con el pasaje citado expandido.
3. **Cifra cotejada en tabla:** gastos de capital de la Administración Central de la Ley 12.396, con el pasaje cotejado y la página física.
4. **Respuesta parcial:** afirmaciones respaldadas más la evidencia faltante explícita.
5. **Abstención:** sin constancia de ejecución presupuestaria de cierre; una autorización legal no se presenta como un hecho probado.
6. **Fuera de alcance:** una consulta ajena al corpus se redirige sin inventar una respuesta.

- [Guion de la demostración](docs/demostracion-sin.md) y [evidencia de la prueba local](docs/datos/prueba-local-v3-sin.json).
- Objetivo de entrega: una instancia local reproducible en `http://localhost:8080` mediante Docker Compose. El proyecto no expone un endpoint público sin autenticación.

## Arquitectura

```mermaid
flowchart LR
    Browser --> Nginx --> FastAPI
    FastAPI --> Pipeline[Pipeline explícito de consultas]
    Pipeline --> Qdrant
    Pipeline --> DeepSeek
    Snapshot[Instantánea verificada del corpus] --> Indexing[Tarea de indexación separada] --> Qdrant
```

- **Ingesta y procedencia:** la instantánea versionada del corpus conserva ficha, SHA-256 del adjunto, página física, URL oficial y cifras de tablas cotejadas. Las cifras de tablas sin verificar quedan fuera del índice. DeepSeek Flash extrae texto y tablas; Tesseract se reserva para el cotejo.
- **Recuperación:** vectores léxicos y de trigramas se fusionan con embeddings densos locales MiniLM multilingüe (FastEmbed), filtros estructurados, reranking y búsquedas complementarias multietapa. Cada pasaje conserva norma, revisión, artículo inferido, página física y URL oficial.
- **Contrato de respuestas y citas:** el modelo debe devolver JSON estructurado con identificadores de evidencia por afirmación. FastAPI valida que cada ID citado haya sido recuperado y reemplaza la cita por el registro físico de Qdrant; una salida inválida se convierte en abstención. Las respuestas parciales y las abstenciones nombran la evidencia faltante.
- **Entrega:** Docker Compose ejecuta Qdrant, una tarea de inicialización, FastAPI y nginx. Solo nginx publica un puerto, enlazado a loopback, con límites de tasa y concurrencia. La imagen de ejecución corre como usuario no root y las imágenes base están fijadas por digest.

## Proveedores de modelos

El acceso a modelos se concentra en una interfaz única de `rag_sin.providers` con dos operaciones de dominio —generar respuestas (`RespuestaModelo`) y auditar (`Audit`)— y registro tipado por llamada (`CallRecord`). Se elige por configuración, sin tocar el pipeline:

| Variable | Valor / comportamiento |
| --- | --- |
| `SIN_PROVIDER` | `opencode_go`, `deepseek` o `fake`. Si está vacío: `opencode_go` si existe `OPENCODE_API_KEY`; si no, `deepseek` con `DEEPSEEK_API_KEY`; si no, `fake`. |
| `OPENCODE_API_KEY` | Clave de OpenCode Go. Se lee del entorno (en el programa, exportada desde `.env.local` del hub) o del `.env` local de Compose; nunca se imprime, registra ni versiona. |
| `OPENCODE_GO_BASE_URL` | Base compatible OpenAI de Go; por defecto `https://opencode.ai/inference/go/openai/v1`. El adaptador usa `/chat/completions` y nunca `/inference/openai/v1`. |
| `SIN_OPENCODE_SESSION` | Identificador estable por conversación/corrida enviado en `x-opencode-session`; si falta, se genera uno por instancia. |
| `DEEPSEEK_API_KEY` | Clave del adaptador legado DeepSeek directo (`https://api.deepseek.com/chat/completions`). |
| `SIN_GENERATION_MODEL` / `SIN_JUDGE_MODEL` | Modelos por etapa. Defaults: `deepseek-v4.1-flash` y `claude-haiku-5-5` en OpenCode Go (y en el falso); `deepseek-flash` en ambas en DeepSeek directo. |
| `SIN_MODEL_RATES` | Tarifas explícitas por modelo en JSON (entrada/salida en USD por millón, con fuente y fecha opcionales). El costo usa `usage.opencode.list_cost` si viene; si no, estas tarifas; si no hay ninguna, queda «no disponible» (nunca 0 ni una estimación). |
| `SIN_BUDGET_MAX_CALLS`, `SIN_BUDGET_MAX_TOKENS`, `SIN_BUDGET_MAX_USD`, `SIN_BUDGET_MAX_SECONDS` | Topes de presupuesto por corrida. Al superarse, la corrida se detiene (`BudgetExceeded`) y se marca incompleta. |
| `SIN_FAKE_FIXTURES` | JSON opcional con respuestas grabadas `{"generation": {...}, "audit": {...}}` para el proveedor falso. |

- **`opencode_go`** registra `usage.opencode` crudo por llamada y toma `list_cost` como costo USD cuando es numérico. Envía `Authorization: Bearer`, `Content-Type`, `User-Agent` propio y `x-opencode-session`. Para modelos de familia `deepseek` (nombre que empieza con `deepseek`) envía `"thinking": {"type": "disabled"}` para conservar la condición «sin razonamiento» heredada de v3; para modelos `claude`, `gpt` o `glm` no envía `thinking` (`claude-haiku-5-5` lo rechaza con HTTP 400). Si un modelo rechaza `response_format` con HTTP 400/422, reintenta una vez sin ese campo y lo registra (`sin_response_format`). Si un modelo exigiera el endpoint Anthropic de Go (`/anthropic/v1`), el adaptador no hace un fallback silencioso: devuelve el error HTTP registrado; al 21/12/2026 `deepseek-v4.1-flash`, `claude-haiku-5-5` y `gpt-5.6-luna` funcionaron por el endpoint OpenAI-compatible.
- **`deepseek`** conserva el contrato legado (`deepseek-flash`, `thinking: disabled`, `response_format` JSON).
- **`fake`** es determinista, sin red ni claves, con respuestas configurables para generación y auditoría; es el default sin claves y permite correr API, evaluador, tests y CI.
- Cada llamada registra etapa, proveedor, endpoint, modelo solicitado y devuelto, tokens de entrada/salida/total, latencia en ms, resultado/error, `usage.opencode` crudo y `costo_usd`.

## Resultados medidos

Los bancos v1, v2 y v3 se denominan explícitamente **benchmark abierto de dev/regresión**: están publicados y expuestos, y no son un holdout ciego. La evaluación final v3 auditó **140 casos**: 80 regresiones históricas (v1 de dev/regresión), las mismas 40 preguntas respondibles del banco v2 de dev/regresión (ya expuesto) y 20 casos nuevos de evidencia insuficiente congelados antes de ajustar la configuración final de generación.

| Métrica | Resultado final | Meta | Contexto |
| --- | ---: | ---: | --- |
| Recuperación de regresiones históricas, evidencia completa top 5 | **80/80** | 80/80 | Dev/regresión v1; revisión física congelada `sin_judicial_fc6504b8a67a5cc9311bce2c` |
| Recuperación de respondibles, evidencia completa top 5 | **34/40** | 34/40 | Banco v2 de dev/regresión, ajustado y luego expuesto; **no es un holdout ciego** |
| Decisiones de insuficiencia con contexto íntegramente respaldado | **20/20** | 19/20 | Banco v3 de dev/regresión (insuficiencias nuevas e independientes); 18 abstenciones puras + 2 respuestas parciales respaldadas |
| Juicios del auditor sobre 140 casos | **137 correctos / 2 parciales / 1 incorrecto** | — | El auditor es DeepSeek Flash, la misma familia de modelo que genera |
| Respuestas respondibles juzgadas completas y respaldadas | **36/40** | — | Control estricto de completitud de respuesta |
| Errores de procedencia de citas y de correspondencia con el índice | **0** | 0 | Validación determinista contra los pasajes recuperados y los registros de Qdrant |

Etiquetas de afirmaciones y citas según el auditor en la corrida v3: 215 afirmaciones con respaldo exacto y 5 parciales; 248 citas exactas, 22 parciales y 2 irrelevantes; no se marcaron errores temporales ni de cifra. Los fallos individuales de completitud y respaldo quedan documentados en el [informe v3](docs/evaluacion-final-v3-sin.md). Los informes históricos v1/v2/v3 conservan intactos sus resultados originales; el reetiquetado como dev/regresión no los reescribe.

### Latencia y costo

| Corrida | Condiciones | API p50 / p95 | Costo variable registrado |
| --- | --- | ---: | ---: |
| Evaluación v2 normal | Configuración v2 congelada; sin errores HTTP del proveedor; tres auditorías inválidas reintentadas | 1,299 s / 1,801 s | USD 0,118147 |
| Evaluación final v3 | Carga mixta y reanudación tras límites del proveedor; 424 llamadas, 144 intentos fallidos, 142 llamadas sin información de uso | 5,634 s / 11,934 s | USD 0,147073 (piso inferior, no completo) |

La latencia v3 se midió en condiciones degradadas del proveedor y no es comparable con la corrida normal v2. El costo v3 es un piso inferior porque excluye llamadas que no devolvieron información de uso. El consumo de tokens de generación y auditoría se registra por separado en los informes.

## Inicio rápido

Requisitos: Docker Desktop o Docker Engine con Compose v2.17+, acceso a red para la primera descarga de imagen/modelo y una clave de API de DeepSeek para respuestas generadas.

```sh
cp .env.example .env
# copiar .env.example a .env y configurar el proveedor (DEEPSEEK_API_KEY legado, OPENCODE_API_KEY para Go o SIN_PROVIDER=fake sin clave)
docker compose up --build -d
docker compose logs -f index
```

Abrir [http://localhost:8080](http://localhost:8080). El primer arranque reconstruye el índice verificado desde la instantánea versionada y descarga el modelo de embeddings; los arranques posteriores reutilizan el almacenamiento persistente de Qdrant y la caché del modelo. El endpoint de inventario funciona sin clave de proveedor.

Ejecutar la suite de regresión y los controles de calidad:

```sh
pip install -c deploy/constraints.txt '.[hybrid,test,quality]'
ruff check .
mypy
python -m pytest -q --cov=rag_sin --cov-fail-under=80
```

La suite tiene alrededor de 400 pruebas; el CI exige un piso de 80 % de cobertura, sintaxis de JavaScript, configuración de Compose y una prueba real de humo del stack local a través del gateway con el inventario de 61 documentos.

### Evaluación reproducible y página estática de resultados

El `Makefile` de la raíz reproduce la verificación offline y la página estática de resultados sin red ni claves (`make` en Linux/macOS/CI; en Windows se usan los comandos Python equivalentes):

```sh
make eval        # verifica bancos v1-v3, pre-registro v4 y reportes publicados; regenera site/ (offline, sin claves)
make page        # regenera site/index.html, site/style.css y site/datos.json desde docs/datos/
make eval-fake   # dry-run completo del holdout v4 con proveedor falso sobre banco sintético en carpeta temporal/ignorada
make trace       # levanta el perfil observability de Compose y envía la traza de ejemplo sanitizada
make test        # ruff + mypy + pytest con piso de cobertura del 80 %
```

Equivalentes en Windows/PowerShell:

```powershell
python -X utf8 scripts/eval_sin.py reproducir
python -X utf8 scripts/eval_sin.py page
python -X utf8 scripts/eval_sin.py fake
docker compose --profile observability up -d otel-collector jaeger
python -X utf8 scripts/traza_ejemplo_sin.py --otlp-endpoint http://127.0.0.1:4318
python -m ruff check .; python -m mypy; python -m pytest -q --cov=rag_sin --cov-fail-under=80
```

Las corridas reales usan `python -X utf8 scripts/eval_sin.py run --holdout-v4 <banco-privado> --preregistro docs/evaluacion-bancos/preregistro-v4.json --output .data/cierre-sin/holdout-v4.json` o `... run --perfil limpio --output .data/cierre-sin/evaluacion-limpia-v4.json` con `SIN_PROVIDER=opencode_go` y `OPENCODE_API_KEY` exportada. Sin la clave fallan con «pendiente de clave OpenCode Go». El orquestador nunca escribe dentro de `docs/datos` ni sobrescribe un holdout existente (salvo `--nueva-version` con un pre-registro de versión distinta). La página estática se genera solo desde los JSON publicados (las corridas faltantes se muestran como pendientes) y su publicación o activación requiere OK del owner; ver la [guía de la página de resultados](docs/pagina-resultados.md) y [operación](docs/operacion-sin.md).

### Modo demo de solo lectura y despliegue público (deploy-ready)

La API incluye un modo demo read-only apagado por defecto (`SIN_DEMO_MODE=readonly`) con tope de consultas por ventana fija en memoria (`SIN_DEMO_MAX_CONSULTAS`, `SIN_DEMO_PERIODO_SEGUNDOS`), tope de tokens de salida (`SIN_DEMO_MAX_TOKENS_SALIDA`, 900 por defecto; fuera de demo 2000) y timeout del cliente del proveedor (`SIN_MODEL_TIMEOUT_SEGUNDOS`, 120 por defecto). Al agotarse el tope responde HTTP 429 con mensaje explícito y `Retry-After` sin llamar al proveedor. El overlay `compose.public.yaml` y `deploy/nginx.public.conf` dejan el despliegue público deploy-ready: solo el gateway publica un puerto configurable (`SIN_PUBLIC_BIND`, `SIN_PUBLIC_PORT`), límites más estrictos por IP/global/concurrencia, cabeceras de seguridad y CSP, API no root con `read_only` y sin montar el repositorio, y `OPENCODE_API_KEY` solo desde el entorno del host. **No se desplegó ni contrató nada**: la activación requiere OK del owner; ver el [runbook de despliegue público](docs/despliegue-publico.md), los [límites y operación](docs/operacion-sin.md) y el [resumen en inglés](docs/en/operations.md).

### Servidor MCP para agentes

`rag-sin-mcp` expone el mismo servicio de consulta de solo lectura y el mismo contrato de citas mediante el Model Context Protocol (stdio por defecto; HTTP interno opcional con streamable HTTP), con tres herramientas: `buscar_normativa`, `obtener_pasaje` y `responder_con_citas`. La búsqueda y la obtención de pasajes funcionan sin clave de proveedor; `SIN_PROVIDER=fake` sirve para demo y tests de forma determinista.

```sh
pip install -c deploy/constraints.txt '.[mcp]'
rag-sin-mcp --help
uvx --from "rag-sin[mcp] @ git+https://github.com/JuanAresse/rag-sin" rag-sin-mcp
docker build -f deploy/mcp.Dockerfile -t rag-sin-mcp:local .
```

Ver la [guía del servidor MCP](docs/mcp.md) para herramientas, configuración JSON del cliente, variables de entorno, ejemplos y límites, y el [ADR 0009](docs/adr/0009-servidor-mcp-rag-sin.md). La publicación del paquete en PyPI/GHCR queda como handoff pendiente.

### Observabilidad (OTel GenAI)

El trazado es opt-in con el extra `[otel]` y es no-op sin endpoint OTLP ni `SIN_OTEL_ENABLED=1`. Cada consulta puede emitir una raíz `invoke_agent rag-sin`, `gen_ai.retrieval` con hijos léxico/denso/fusión/rerank, un span de inferencia `chat <modelo>`, `rag_sin.validation` y el span del juez. Por defecto las trazas no contienen pregunta, pasajes ni respuesta; la captura de contenido es opt-in explícita (`SIN_OTEL_CAPTURE_CONTENT=1`).

![Árbol de spans de la traza de ejemplo sanitizada](docs/traza-ejemplo-v4-sin.png)

```sh
python -X utf8 scripts/traza_ejemplo_sin.py
docker compose --profile observability up -d otel-collector jaeger
python -X utf8 scripts/traza_ejemplo_sin.py --otlp-endpoint http://127.0.0.1:4318
```

Ver la [guía de observabilidad](docs/observabilidad.md), la [traza de ejemplo sanitizada](docs/datos/traza-ejemplo-v4-sin.json) y el [ADR 0010](docs/adr/0010-juez-independiente-y-otel-genai.md).

### Reproducir la evaluación final

Con un checkout limpio, Docker y un `.env` local con `DEEPSEEK_API_KEY`:

```sh
python -X utf8 scripts/evaluar_final_compose_sin.py
```

Esto ejecuta la evaluación v3 congelada mediante el perfil `eval` de Compose y escribe `.data/cierre-sin/evaluacion-final-v3.json`. El perfil `eval` ahora es configurable por modo (`final-v3` legado por defecto, `holdout-v4`, `limpio`) mediante `scripts/evaluar_final_compose_sin.py --mode ...` o las variables `SIN_EVAL_MODE`/`SIN_EVAL_ARGS`; ver [operación](docs/operacion-sin.md) y [operations](docs/en/operations.md). Las corridas reales hacen llamadas reales al proveedor, por lo que consumen cupo. El evaluador verifica primero offline las huellas de los bancos abiertos y registra el commit limpio, el modelo, la revisión y las versiones de dependencias.

## Limitaciones y notas honestas

- **No hay un holdout ciego final de preguntas respondibles.** El primer banco ciego de respondibles (v1) obtuvo 31/40 con anclas literales y 33/40 con dos equivalencias documentadas, por debajo de la meta de 34/40. El banco v2 alcanzó 34/40 después de ajustar y luego se expuso; v3 agrega 20 casos nuevos e independientes de insuficiencia pero reutiliza los respondibles expuestos de v2. Los bancos v1, v2 y v3 pasan a llamarse dev/regresión. Está documentado en el [resumen inglés de evaluación](docs/en/evaluation.md) y en el [informe v3](docs/evaluacion-final-v3-sin.md).
- **Auditoría semántica con el mismo modelo.** DeepSeek Flash genera y audita la completitud y el respaldo. La procedencia de las citas y la igualdad cita-Qdrant se comprueban de forma determinista e independiente del modelo; no hay adjudicación humana independiente en la corrida final v3.
- **Corrida final degradada.** Fallos e interrupciones del proveedor produjeron 144 intentos fallidos y 142 llamadas sin información de uso. El costo v3 registrado es un piso inferior y su latencia no es la latencia normal de operación.
- **Banco abierto.** Los bancos v1, v2 y v3 se publican en [docs/evaluacion-bancos](docs/evaluacion-bancos/README.md) como **benchmark abierto de dev/regresión** para reproducibilidad y regresión. No son datos ocultos de evaluación; futuras mejoras necesitan casos nuevos no vistos.
- **Reglas específicas del dominio.** Los patrones de consulta y el vocabulario legal/presupuestario de `rag_sin/domain_rules.py` son reglas explícitas y revisables para este corpus acotado, no parámetros aprendidos. Los identificadores de artículo inferidos son una ayuda de localización; las respuestas se apoyan en el texto del pasaje, el título y la página física. Generalizar fuera de este corpus requiere nueva medición.
- **Entrega local primero.** El primer arranque prepara el índice localmente y requiere Docker, acceso a red y una clave de proveedor para respuestas generadas.

## Documentación

- [Índice de documentación](docs/README.md)
- [Resumen en inglés: operación](docs/en/operations.md) y [evaluación](docs/en/evaluation.md)
- [Guía de operación (español)](docs/operacion-sin.md)
- [Diseño del RAG del SIN](docs/diseno-rag-sin.md)
- [Registros de decisiones](docs/adr/): indexación modular, FastAPI/Qdrant, DeepSeek Flash, embeddings locales FastEmbed/MiniLM, pipeline explícito de consultas, estado por solicitud sin PostgreSQL, historial de revisiones de fichas, recuperación híbrida con anclas físicas y el servidor MCP sobre el servicio de consulta compartido.
- [Guía del servidor MCP](docs/mcp.md) (español, con resumen en inglés)
- [Página estática de resultados](site/index.html) y [guía de la página y publicación](docs/pagina-resultados.md)
- [Bancos de evaluación abiertos](docs/evaluacion-bancos/README.md) (benchmark de dev/regresión) e [informe histórico v3](docs/evaluacion-final-v3-sin.md)
- [Contrato de la API](rag_sin/api.py) e [interfaz web](rag_sin/web/)

## Licencia

Licencia MIT. Ver [LICENSE](LICENSE).
