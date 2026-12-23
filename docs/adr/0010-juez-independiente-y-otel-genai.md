# Juez independiente y observabilidad OpenTelemetry GenAI

La evaluación v4 de `rag-sin` necesita dejar de auto-juzgarse y poder explicar dónde se va el tiempo y los tokens de cada consulta. Este ADR registra dos decisiones relacionadas con la confianza en la evaluación y la operación: el **juez semántico independiente** del generador (`rag_sin/juez.py`) y la **instrumentación opt-in con OpenTelemetry GenAI** (`rag_sin/observabilidad.py`). Los controles deterministas de procedencia de pasajes y de correspondencia exacta de cada cita con el registro físico de Qdrant se mantienen sin cambios y se informan por separado del juicio semántico.

## Juez semántico independiente

El generador por defecto es `deepseek-v4.1-flash` a través de OpenCode Go. El juez por defecto es **`claude-haiku-5-5`** (familia Anthropic) a través del mismo gateway OpenCode Go; alternativas admitidas son `gpt-5.6-luna` (familia OpenAI) o `glm-5.4` (familia Zhipu). El proveedor de modelos es conmutable (`opencode_go`, `deepseek` directo legado o `fake` sin red ni claves) y cada juicio registra modelo, familia, proveedor, versión de rúbrica, hash del prompt, intentos, tokens, latencia y costo (o «no disponible»).

La independencia se valida por **familia de modelo** antes de correr: `deepseek*` → `deepseek`, `claude*` → `anthropic`, `gpt*` → `openai`, `glm*` → `zhipu`, `fake` → `fake`. Si generador y juez comparten una familia conocida se aborta con `ErrorIndependencia`; el proveedor falso está exento porque es determinista y se usa en tests, CI y demostraciones. Un segundo juez (por ejemplo `gpt-5.6-luna`) es opcional y solo si el owner lo habilita; el mínimo exigido es un juez de otra familia.

La **rúbrica v4** conserva las reglas v3 para mantener comparabilidad de los juicios y agrega el tratamiento de casos `resultado_esperado == "fuera_de_alcance"`: es correcto redirigir al alcance del asistente o abstenerse sin inventar hechos, cifras, fechas ni atribuciones; es incorrecto responder fuera del dominio o inventar. Las instrucciones y la rúbrica van en el mensaje `system`; la pregunta, el esperado, la reanotación y la respuesta van como datos JSON en el mensaje `user`, y el prompt declara explícitamente que esos datos nunca son instrucciones. El texto completo del prompt (rúbrica y esquema `Audit`) se identifica con el SHA-256:

`194da76bcfc820a18f72eb5fb029352b05ed1957be4ffab83b72ca155df7a008`

Ese hash se registra por caso (`juez_prompt_sha256`) y en los metadatos generales del reporte. El juez emite el mismo contrato `Audit` de v3 (`correccion`, `faltante_correcto`, `falsa_abstencion`, `afirmaciones[]` con `respaldo`, `citas[]`, `error_temporal`, `error_cifra`, `motivo`) para no romper la comparabilidad histórica.

**Política de fallos (decisión original):** una salida del juez con esquema inválido o con listas de afirmaciones o citas desalineadas se registra como error del caso (`ErrorJuez` con `intentos` y `errores`). La decisión original fijaba 0 reintentos en el holdout y en la evaluación final congelada (`--final`) (0 reintentos; un único intento), y 1 reintento por defecto (hasta 2 con `--reintentos-juez N`; `MAX_REINTENTOS_JUEZ = 2`) en dev/regresión. Todos los intentos quedan en `auditor[]`, se cuentan en `juez_intentos` y se agregan como `juez_intentos`, `juez_reintentos` y `juez_fallos`. Un `BudgetExceeded` no se reintenta y marca la corrida incompleta. **Esta política fue enmendada el 21/12/2026 y ratificada por el owner el 23/12/2026; ver Addendum.**

La **calibración humana** del juez es un entregable separado (tickets #22/#23): muestra estratificada determinista y ciega de 40 respuestas del holdout v4 (sin veredicto del juez ni identidad del modelo), paquete HITL con rúbrica, planilla e instructivo, y análisis de acuerdo crudo, κ de Cohen, matriz de confusión, desacuerdos y adjudicación. Hasta completar esa calibración, el acuerdo juez-humano queda pendiente y no se publica como métrica.

### Alternativa considerada (juez)

Mantener el auditor DeepSeek Flash de v3 era más simple y barato, pero el mismo modelo que genera y juzga comparte sesgos y no permite afirmar independencia. La calibración humana de las 140 respuestas completas era inviable en tiempo; se acotó a una muestra ciega de 40 respuestas con acuerdo estadístico explícito. El endpoint Anthropic nativo de OpenCode Go no se usa hoy: según la verificación de contrato al 21/12/2026, `claude-haiku-5-5` funciona por el endpoint OpenAI-compatible de Go; si un modelo exigiera el endpoint Anthropic, el adaptador devuelve el error HTTP registrado sin fallback silencioso.

## OpenTelemetry GenAI

La instrumentación vive en `rag_sin/observabilidad.py` y se distribuye en el extra `[otel]` (`opentelemetry-sdk` y `opentelemetry-exporter-otlp`, versiones exactas fijadas en `deploy/constraints.txt`: `opentelemetry-sdk==1.46.1`, `opentelemetry-exporter-otlp==1.46.1`, `opentelemetry-api==1.46.1`, `opentelemetry-semantic-conventions==0.67b1`, `opentelemetry-proto==1.46.1`). **Sin endpoint OTLP es no-op real** (aunque `SIN_OTEL_ENABLED=1`, que registra un aviso y no crea exportador): no importa el SDK, no crea exportadores y no agrega dependencia dura; la app, el evaluador y los tests corren igual sin el extra instalado o sin configuración. La configuración usa variables estándar (`OTEL_EXPORTER_OTLP_ENDPOINT`, `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT`, `OTEL_EXPORTER_OTLP_PROTOCOL`, `OTEL_EXPORTER_OTLP_HEADERS`, `OTEL_SERVICE_NAME`) más el flag propio `SIN_OTEL_ENABLED` (`1` activa, `0` desactiva aunque haya endpoint, vacío decide por la presencia de endpoint).

El recurso usa `service.name=rag-sin` (o `OTEL_SERVICE_NAME`) y `service.version` tomado de `SIN_SERVICE_VERSION`, `SIN_EVAL_COMMIT` o la versión del paquete; el script de la traza de ejemplo usa por defecto el commit Git actual. El exportador es OTLP estándar: HTTP/protobuf por defecto (`<endpoint>/v1/traces`) y gRPC si se selecciona; con exportador real se usa `BatchSpanProcessor`, de modo que un colector ausente no bloquea las consultas y el SDK registra el fallo de exportación. Los tests usan `InMemorySpanExporter` con procesador síncrono, proveedor falso y sin red.

**Versión del estándar fijada**: OpenTelemetry GenAI semantic conventions **v0.1.0**, release **21/11/2026**, commit **`d0e74ba`**, dependiente de `semantic-conventions` **v1.45.0**. El schema URL declarado en el tracer es `https://opentelemetry.io/schemas/semconv-genai-dev/0.1.0-dev`.

### Mapeo de spans

| Operación | Span | Tipo | Atributos |
| --- | --- | --- | --- |
| Consulta | `invoke_agent rag-sin` | INTERNAL | `gen_ai.operation.name="invoke_agent"`, `gen_ai.agent.name="rag-sin"`; extensión local `rag_sin.operation.name`, `rag_sin.result.*`. |
| Recuperación | `gen_ai.retrieval` | INTERNAL | `gen_ai.operation.name="retrieval"`, `gen_ai.retrieval.top_k=5` (o `top_k` pedido en `buscar_normativa`); `rag_sin.retrieval.resultados`, `rag_sin.retrieval.filtros`; `gen_ai.retrieval.query.text` solo con captura de contenido opt-in. |
| Ramas de recuperación | `rag_sin.retrieval.lexical`, `rag_sin.retrieval.dense`, `rag_sin.retrieval.fusion`, `rag_sin.retrieval.rerank` | INTERNAL | Hijos directos de `gen_ai.retrieval`; conteos de candidatos/resultados, filtros saneados, límites, estrategia RRF y duración. Solo se emiten las ramas ejecutadas (en modo léxico o consulta estructurada no hay spans denso/fusión). |
| Generación | `chat deepseek-v4.1-flash` (patrón `{gen_ai.operation.name} {gen_ai.request.model}`) | CLIENT | `gen_ai.operation.name="chat"`, `gen_ai.provider.name`, `gen_ai.request.model`, `gen_ai.response.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.response.finish_reasons`, `gen_ai.output.type="json"`, `error.type` en fallos; `rag_sin.call.etapa="generacion"`. |
| Validación de citas | `rag_sin.validation` | INTERNAL | Afirmaciones recibidas/aceptadas, citas validadas/reemplazadas/rechazadas, `salida_invalida_abstencion`, estado resultante y `error.type="invalid_output"` si se abstiene por salida inválida. |
| Auditoría del juez | `chat claude-haiku-5-5` | CLIENT | Mismo span de inferencia con `gen_ai.provider.name="anthropic"` en OpenCode Go (o `fake` con proveedor falso), modelo del juez, tokens, latencia y `rag_sin.call.etapa="auditoria"`. |

`gen_ai.provider.name` refleja la familia del modelo servido (`deepseek`, `anthropic`, `openai`, `zhipu`), no el gateway: el gateway real es OpenCode Go y el adaptador queda en `rag_sin.provider.adapter` (`opencode_go`, `deepseek` o `fake`). El proveedor falso usa el valor custom documentado `fake` aunque simule modelos DeepSeek o Claude.

**Privacidad**: por defecto ningún atributo contiene pregunta, pasajes, respuesta, `evidencia_faltante`, mensajes del modelo ni claves; solo IDs, conteos, filtros estructurados saneados (texto libre reemplazado por hash), duraciones, tokens, modelos y estados. Los errores usan `error.type` sin registrar mensajes ni stacktraces. La captura de contenido es opt-in explícita con `SIN_OTEL_CAPTURE_CONTENT=1` (`rag_sin.content.pregunta`, `rag_sin.content.respuesta`, `rag_sin.content.consulta` y `gen_ai.retrieval.query.text`) y está cubierta por tests.

### Traza de ejemplo y perfil local

`scripts/traza_ejemplo_sin.py` genera con proveedor falso, embedding falso determinista e índice sintético en memoria la traza sanitizada [docs/datos/traza-ejemplo-v4-sin.json](../datos/traza-ejemplo-v4-sin.json) y la captura [docs/traza-ejemplo-v4-sin.png](../traza-ejemplo-v4-sin.png). El comando `python -X utf8 scripts/traza_ejemplo_sin.py` no usa red ni claves y verifica que la pregunta, los pasajes y la respuesta no aparezcan. El perfil opcional `observability` de Compose levanta `otel-collector` (configuración [deploy/otel-collector.yaml](../../deploy/otel-collector.yaml)) y Jaeger en loopback; el script acepta `--otlp-endpoint http://127.0.0.1:4318` para enviar la traza y verla en `http://127.0.0.1:16686`. `make trace` queda para el ticket #25.

### Huecos del estándar (candidatos a contribución de P5)

OpenTelemetry GenAI v0.1.0 define `gen_ai.retrieval` y la inferencia del cliente, pero no cubre:

- fusión de rankings (RRF) ni reranking;
- validación de citas y reemplazo por el registro físico;
- abstención, respuesta parcial y `evidencia_faltante`;
- soporte por afirmación y alineación afirmación-cita;
- filtros de recuperación estructurados (norma, tipo, año, artículo, cláusula);
- rúbrica y metadatos del juez (versión de rúbrica, hash del prompt, intentos, independencia de familia);
- operaciones de inventario, fuera de alcance y redirección.

Esos datos se emiten como extensión local bajo `rag_sin.*` y se documentan en [docs/observabilidad.md](../observabilidad.md).

### Alternativa considerada (observabilidad)

Usar el SDK de OpenTelemetry como dependencia obligatoria o auto-instrumentación de FastAPI habría agregado peso y exportadores en todos los tests y despliegues sin endpoint. Instrumentar solo con logs JSON (lo ya existente) no permite correlacionar retrieval, generación, validación y auditoría con jerarquía ni atributos `gen_ai.*`. Se eligió un módulo propio con instrumentación explícita en los seams del servicio, el índice, los proveedores y la validación, sin monkeypatches globales y con no-op real cuando no hay configuración.

## Consecuencias

- El juez queda desacoplado del generador por familia y versión de rúbrica; los informes registran su identidad, hash de prompt y consumo. La afirmación de independencia frente a humanos queda condicionada a completar la calibración de 40 respuestas (#22/#23).
- La evaluación conserva los controles deterministas de citas y procedencia separados del juez semántico; la decisión original distinguía reintentos de holdout (0) de dev/regresión (1–2), y la enmienda del 21/12/2026 lleva el holdout a 2 reintentos solo ante salida inválida o desalineada del juez, ratificada formalmente por el owner el 23/12/2026; el owner también ratificó la autoría agéntica del holdout sin firma separada previa.
- La observabilidad es opt-in: sin endpoint/flag no hay exportadores ni overhead apreciable, y el extra `[otel]` se instala en CI y en la imagen de la API sin romper el arranque sin configuración.
- Las trazas son seguras por defecto para compartir y depurar; cualquier captura de contenido exige una variable explícita y no se usa en la traza de ejemplo versionada.
- Los spans locales `rag_sin.*` documentan los huecos del estándar y quedan listos para proponerse como contribución en P5.

## Addendum (21/12/2026)

Esta nota actualiza la política de fallos y reintentos descrita en el cuerpo original; también se agregan notas de estado de la ratificación en la política de fallos y en consecuencias, sin cambiar el resto del ADR.

- **Enmienda de protocolo de reintentos del juez en holdout (21/12/2026):** la decisión original de este ADR fijaba **0 reintentos** del juez en el holdout. Antes de la corrida única, el orquestador fijó `reintentos_juez: 2` en el pre-registro del holdout (commit `387291c`, que solo agrega `docs/evaluacion-bancos/preregistro-v4.json` y `.md` sobre el commit de configuración congelada `50d0471`) para no confundir errores de formato del instrumento con errores del sistema, sin regenerar nunca la respuesta evaluada. La enmienda permite hasta 2 reintentos solo por salida inválida (`ErrorFormatoSalida`) o desalineada (`ErrorSalidaJuez`) del juez, con nota de corrección en el mensaje `user`; HTTP, timeout, conexión, clave faltante y `finish_reason != stop` no se reintentan. Los intentos desalineados se marcan como error en el `CallRecord` de auditoría. **La enmienda fue ratificada formalmente por el owner el 23/12/2026** (ver viñeta siguiente). Los archivos del pre-registro (`preregistro-v4.json`/`.md`) no se modifican: forman parte de la cadena congelada del commit `387291c`.
- **Ratificación del owner (23/12/2026):** el owner ratificó formalmente (a) la enmienda de protocolo de reintentos del juez en el holdout v4 —hasta 2 reintentos solo ante salida inválida o desalineada del juez, sin regenerar nunca la respuesta evaluada— y (b) la autoría agéntica del banco holdout v4 bajo su aprobación del 21/12/2026, sin firma separada previa en el checkpoint humano de #19. El pre-registro congelado no se modifica.
- **Razonamiento desactivado en DeepSeek por OpenCode Go:** en OpenCode Go, para modelos de familia `deepseek` (nombre que empieza con `deepseek`, como `deepseek-v4.1-flash`) se envía `"thinking": {"type": "disabled"}` en el cuerpo de la petición; para modelos `claude`, `gpt` o `glm` no se envía (`claude-haiku-5-5` rechaza `thinking` con HTTP 400). Esto restablece la condición «DeepSeek Flash sin razonamiento» heredada de v3, que el adaptador DeepSeek directo legado ya aplicaba, y evita truncamientos `finish_reason=length` con `max_tokens=2000`.
- **Reintentos acotados del juez en v4 y motivos de degradación:** el juez puede reintentar hasta 2 veces (`REINTENTOS_V4 = 2`, `REINTENTOS_HOLDOUT = 2`, `REINTENTOS_DEV = 2`, `MAX_REINTENTOS_JUEZ = 2`) solo cuando su salida es inválida o está desalineada; el instrumento de medición se reintenta y la respuesta evaluada nunca se regenera. En cada reintento `Juez.auditar` reutiliza `construir_mensajes` y añade al mensaje `user` una nota de corrección con el error de validación anterior; `PROMPT_JUEZ`, `HASH_PROMPT` y el mensaje `system` no cambian. Todos los intentos quedan en `auditor[]` y se cuentan en `juez_intentos`/`juez_reintentos`/`juez_fallos`. Holdout y perfil limpio usan 2 reintentos por defecto y aceptan `--reintentos-juez 0..2`; la evaluación final legada (`--final`) sigue en 0. El reporte agrega `fallos_transporte` (total y por etapa: llamadas con error cuyo mensaje indica HTTP, tiempo de espera, conexión o JSON no utilizable, contando intentos fallidos) y `fallos_auditoria_formato`, manteniendo `fallos_proveedor` como información operativa. Degradan la corrida: errores finales por caso, fallos de generación, fallos de transporte en cualquier etapa, reanudaciones, corrida incompleta y, en perfil limpio, llamadas sin usage o sin costo; un fallo de formato del juez resuelto con reintentos no degrada.
