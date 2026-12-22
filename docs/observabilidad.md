# Observabilidad con OpenTelemetry GenAI

`rag-sin` instrumenta el pipeline de consulta, la generación, la validación de citas y la auditoría del juez con **OpenTelemetry GenAI semantic conventions v0.1.0** (release 21/11/2026, commit `d0e74ba`, dependiente de `semantic-conventions` v1.45.0). El schema URL fijado en el tracer es `https://opentelemetry.io/schemas/semconv-genai-dev/0.1.0-dev`. La decisión y los huecos del estándar están en el [ADR 0010](adr/0010-juez-independiente-y-otel-genai.md).

La instrumentación es **opt-in y no-op por defecto**: sin endpoint OTLP no se importa el SDK, no se crean exportadores y la API, el servicio, el evaluador y los tests funcionan igual que sin el extra instalado; si `SIN_OTEL_ENABLED=1` está activo pero no hay endpoint configurado, se registra un aviso y también queda en no-op (no se crea un exportador con endpoint por defecto del SDK). Cuando está activa, el exportador OTLP real usa un procesador por lotes: si el colector no responde, la consulta no se bloquea y el fallo de exportación queda registrado por el SDK.

## Instalación

```sh
pip install -c deploy/constraints.txt '.[otel]'
```

Versiones fijadas en `deploy/constraints.txt` (compatibles con `opentelemetry-api` 1.46.1): `opentelemetry-sdk==1.46.1`, `opentelemetry-exporter-otlp==1.46.1`, `opentelemetry-api==1.46.1`, `opentelemetry-semantic-conventions==0.67b1` y `opentelemetry-proto==1.46.1`. CI instala el extra `[otel]` y los tests nuevos usan el exportador en memoria, sin red.

## Variables de entorno

| Variable | Valor / comportamiento |
| --- | --- |
| `SIN_OTEL_ENABLED` | `1` pide activar la instrumentación, pero si no hay endpoint OTLP configurado registra un aviso y queda en no-op real (no crea exportador); `0` la desactiva explícitamente aunque haya endpoint. Vacía: activa solo si hay endpoint OTLP. |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | Endpoint OTLP base. Con `http/protobuf` se envía a `<endpoint>/v1/traces`; con `grpc`, al host/puerto indicado. |
| `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT` | Endpoint específico de trazas; tiene prioridad sobre `OTEL_EXPORTER_OTLP_ENDPOINT` y se usa tal cual (URL completa en HTTP). |
| `OTEL_EXPORTER_OTLP_PROTOCOL` | `http/protobuf` (por defecto) o `grpc` (`OTEL_EXPORTER_OTLP_TRACES_PROTOCOL` tiene prioridad). |
| `OTEL_EXPORTER_OTLP_HEADERS` | Cabeceras OTLP `clave=valor` separadas por coma, con valores URL-encoded (`OTEL_EXPORTER_OTLP_TRACES_HEADERS` tiene prioridad). No commitear secretos. |
| `OTEL_SERVICE_NAME` | `service.name` del recurso; por defecto `rag-sin`. |
| `SIN_SERVICE_VERSION` | `service.version` del recurso; si falta se usa `SIN_EVAL_COMMIT` y, si tampoco está, la versión del paquete (`0.1.0`). En corridas reales conviene pasar el commit (Compose lo toma de `SIN_EVAL_COMMIT` si está definido); el script de la traza de ejemplo usa por defecto `SIN_SERVICE_VERSION` o el commit actual de Git (`git rev-parse HEAD`). |
| `SIN_OTEL_CAPTURE_CONTENT` | `1` habilita la captura explícita de contenido (apagada por defecto; ver [Privacidad](#privacidad)). |

El protocolo desconocido produce `ValueError` al configurar explícitamente; en la configuración automática por entorno se registra una advertencia y la instrumentación queda deshabilitada. El adaptador OTLP elegido es el estándar de OpenTelemetry: HTTP/protobuf por defecto y gRPC si se selecciona.

## Árbol de spans

Cada `responder_con_citas` y cada `buscar_normativa` del [servicio de consulta](../rag_sin/servicio.py) abre una traza:

| Span | Padre | Tipo | Atributos principales |
| --- | --- | --- | --- |
| `invoke_agent rag-sin` | — | INTERNAL | `gen_ai.operation.name="invoke_agent"`, `gen_ai.agent.name="rag-sin"`, `rag_sin.operation.name` (`responder_con_citas` o `buscar_normativa`), `rag_sin.result.estado`, `rag_sin.result.afirmaciones`, `rag_sin.result.pasajes_recuperados` o `rag_sin.result.pasajes`. |
| `gen_ai.retrieval` | raíz | INTERNAL | `gen_ai.operation.name="retrieval"`, `gen_ai.retrieval.top_k` (`5` en el pipeline de respuestas, `top_k` solicitado en `buscar_normativa`), `rag_sin.retrieval.resultados`, `rag_sin.retrieval.filtros` y `rag_sin.retrieval.candidatos` cuando aplica. |
| `rag_sin.retrieval.lexical` | `gen_ai.retrieval` | INTERNAL | `rag_sin.retrieval.limite`, `rag_sin.retrieval.candidatos`, `rag_sin.retrieval.filtros`; en búsquedas adicionales multietapa, `rag_sin.retrieval.etapa` y `rag_sin.retrieval.busqueda_adicional=true`. |
| `rag_sin.retrieval.dense` | `gen_ai.retrieval` | INTERNAL | `rag_sin.retrieval.limite`, `rag_sin.retrieval.resultados`, `rag_sin.retrieval.filtros`. |
| `rag_sin.retrieval.fusion` | `gen_ai.retrieval` | INTERNAL | `rag_sin.retrieval.estrategia="rrf"`, `rag_sin.retrieval.rrf_k=60`, `rag_sin.retrieval.candidatos_lexicos`, `rag_sin.retrieval.candidatos_densos`, `rag_sin.retrieval.resultados`, `rag_sin.retrieval.filtros`. |
| `rag_sin.retrieval.rerank` | `gen_ai.retrieval` | INTERNAL | `rag_sin.retrieval.candidatos`, `rag_sin.retrieval.resultados`, `rag_sin.retrieval.tematico`; en búsquedas adicionales, `rag_sin.retrieval.etapa` y `rag_sin.retrieval.busqueda_adicional=true`. |
| `chat <modelo>` (generación) | raíz | CLIENT | `gen_ai.operation.name="chat"`, `gen_ai.provider.name`, `gen_ai.request.model`, `gen_ai.response.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.response.finish_reasons`, `gen_ai.output.type="json"`, `error.type` en fallos, `rag_sin.call.etapa="generacion"`, `rag_sin.provider.adapter`. |
| `rag_sin.validation` | raíz | INTERNAL | `rag_sin.validation.afirmaciones_recibidas`, `afirmaciones_aceptadas`, `citas_validadas`, `citas_reemplazadas`, `citas_rechazadas`, `salida_invalida_abstencion`, `estado`, `error.type="invalid_output"` si la salida inválida derivó en abstención. |
| `chat <modelo juez>` (auditoría) | según contexto | CLIENT | Mismo span de inferencia con el modelo del juez (`claude-haiku-5-5` por defecto), `rag_sin.call.etapa="auditoria"`, tokens, `finish_reasons`, `error.type` y duración como latencia. En el evaluador corre después de la respuesta y forma su propia traza raíz. |

Detalles de implementación:

- El span de inferencia sigue la convención de nombre `{gen_ai.operation.name} {gen_ai.request.model}` (`chat deepseek-v4.1-flash`, `chat claude-haiku-5-5`). Se emite en `ModelProvider._execute`, por lo que cubre generación, auditoría y extracción con el mismo contrato; los reintentos del juez producen un span por intento.
- `gen_ai.provider.name` refleja la familia del modelo servido: `deepseek` para `deepseek*`, `anthropic` para `claude*`, `openai` para `gpt*`, `zhipu` para `glm*`. Aunque el gateway real es OpenCode Go, el estándar pide el proveedor del modelo; el adaptador/gateway queda en `rag_sin.provider.adapter` (`opencode_go`, `deepseek` o `fake`). El proveedor falso usa el valor custom documentado `fake`, incluso cuando simula un modelo DeepSeek o Claude.
- Los spans `rag_sin.retrieval.*` usan el namespace local porque el estándar v0.1.0 no define convenciones para esas etapas. **Solo se emiten las ramas ejecutadas**: en modo léxico (sin índice denso) o en consultas estructuradas que no calculan embedding no aparecen `rag_sin.retrieval.dense` ni `rag_sin.retrieval.fusion`; si el índice denso no está preparado y se usa el fallback léxico, tampoco se emiten.
- Los filtros aplicados se registran como JSON estructurado (`rag_sin.retrieval.filtros`). Las condiciones sobre texto libre o claves no estructuradas (por ejemplo `text`, `entidades` o valores largos) se reemplazan por un hash SHA-256 truncado; nunca se incluye el texto de la consulta.
- El span `rag_sin.validation` cuenta las citas recibidas contra los pasajes recuperados: `citas_validadas` son IDs de evidencia presentes en el conjunto recuperado, `citas_rechazadas` los ausentes o malformados y `citas_reemplazadas` las citas de las afirmaciones aceptadas que se sustituyen por el registro físico del índice. Una salida inválida marca `salida_invalida_abstencion=true` y `error.type="invalid_output"`.
- Los errores usan `error.type` con el nombre de la clase de excepción (`ProviderError`, `BudgetExceeded`, etc.) o `invalid_output` cuando la validación descarta una salida inválida. No se registran mensajes de excepción ni stacktraces como eventos del span.

## Privacidad

Por defecto **ningún atributo contiene pregunta, pasajes, respuesta, `evidencia_faltante`, mensajes del modelo ni claves**. Los spans solo llevan IDs, conteos, filtros estructurados saneados, hashes, duraciones, tokens, nombres de modelo, estados y tipos de error. Los tests verifican que la pregunta, el texto de un pasaje y el texto de la respuesta no aparecen en los atributos por defecto.

La captura de contenido es opt-in explícita con `SIN_OTEL_CAPTURE_CONTENT=1` y agrega:

- `rag_sin.content.pregunta` y `rag_sin.content.respuesta` (JSON del `Resultado` con citas y pasajes) en el span raíz;
- `rag_sin.content.consulta` en el span raíz de `buscar_normativa`;
- `gen_ai.retrieval.query.text` (atributo Opt-In del estándar) en el span `gen_ai.retrieval`.

Usar la captura de contenido solo en entornos controlados: las trazas pasan a contener datos de la consulta y de los pasajes.

## Traza de ejemplo sanitizada

El script `scripts/traza_ejemplo_sin.py` genera de forma reproducible una traza con proveedor falso, embeddings falsos deterministas e índice sintético en memoria (sin red, sin fastembed real, sin claves):

```sh
python -X utf8 scripts/traza_ejemplo_sin.py
```

Produce:

- [JSON sanitizado](datos/traza-ejemplo-v4-sin.json): recurso, versión del estándar y lista de spans con `id`, `padre`, `traza`, `nombre`, `clase`, `duracion_ms`, `estado` y `atributos`.
- [Captura PNG del árbol de spans](traza-ejemplo-v4-sin.png): raíz, recuperación con hijos léxico/denso/fusión/rerank, generación, validación y auditoría del juez.

![Traza OTel GenAI de ejemplo sanitizada](traza-ejemplo-v4-sin.png)

La traza de ejemplo contiene dos trazas correlacionadas: `consulta` (`responder_con_citas`) y `auditoria` (juez). El script fuerza `SIN_OTEL_CAPTURE_CONTENT=0`, verifica antes de escribir que no aparezcan la pregunta, los pasajes ni la respuesta, y usa tokens simulados por el proveedor falso. Su `service.version` es el commit actual de Git al generarla (o `SIN_SERVICE_VERSION` si está definido; el JSON y el PNG versionados se regeneraron con el commit de la rama); el PNG incluye ese valor en la cabecera.

## Ver la traza en un colector local y Jaeger

El perfil opcional `observability` de Compose levanta un colector OpenTelemetry y Jaeger, ambos escuchando solo en loopback:

```sh
docker compose --profile observability up -d otel-collector jaeger
python -X utf8 scripts/traza_ejemplo_sin.py --otlp-endpoint http://127.0.0.1:4318
# abrir http://127.0.0.1:16686 y buscar el servicio rag-sin
docker compose --profile observability down
```

El colector recibe OTLP gRPC en `127.0.0.1:4317` y OTLP HTTP en `127.0.0.1:4318` con la configuración [deploy/otel-collector.yaml](../deploy/otel-collector.yaml), y reenvía las trazas a Jaeger por OTLP gRPC. El comando `make trace` (o, en Windows sin `make`, los dos comandos anteriores) reutiliza este script y el perfil.

Para exportar también las trazas de la API en Compose, definir en el `.env` local `OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4318` (y opcionalmente `SIN_SERVICE_VERSION=<commit>` o `SIN_EVAL_COMMIT=<commit>`, que Compose pasa a la API), levantar el perfil y consultar la API; sin endpoint configurado la API sigue siendo no-op (aunque `SIN_OTEL_ENABLED=1`, que solo produce un aviso). La exportación usa `BatchSpanProcessor`: un colector caído no bloquea las consultas.

## Huecos del estándar (candidatos a contribución de P5)

OpenTelemetry GenAI semantic conventions v0.1.0 cubre `gen_ai.retrieval` y la inferencia del cliente (`gen_ai.client.inference`, con `gen_ai.operation.name="chat"`), pero no define convenciones para:

- fusión de rankings (RRF) ni reranking;
- validación de citas y reemplazo por el registro físico;
- abstención, respuesta parcial y `evidencia_faltante`;
- soporte por afirmación (`claim-level`) y correspondencia afirmación-cita;
- filtros de recuperación estructurados (norma, tipo, año, artículo, cláusula);
- rúbrica y metadatos del juez (versión de rúbrica, hash del prompt, intentos, independencia de familia);
- operaciones de inventario, fuera de alcance y redirección.

`rag-sin` los expone como extensión local bajo `rag_sin.*` (`rag_sin.retrieval.*`, `rag_sin.validation.*`, `rag_sin.result.*`, `rag_sin.operation.name`, `rag_sin.call.etapa`, `rag_sin.provider.adapter`) y deja el detalle en el ADR 0010.

## Pruebas

`tests/test_observabilidad.py` cubre con `InMemorySpanExporter` y proveedor falso, sin red:

- activación por entorno estándar y no-op sin endpoint/flag (incluido `SIN_OTEL_ENABLED=1` sin endpoint, que avisa y no crea exportador);
- árbol completo con jerarquía padre-hijo, `gen_ai.*`, `top_k=5`, tokens, validación y spans de recuperación;
- mapeo de `gen_ai.provider.name` (`deepseek`, `anthropic`, `fake`), incluyendo el juez;
- `error.type` en fallo de proveedor, salida de juez inválida y citas inválidas;
- ausencia de contenido por defecto y captura opt-in;
- ramas no ejecutadas (léxico sin denso/fusión);
- generación reproducible de la traza de ejemplo JSON + PNG.
