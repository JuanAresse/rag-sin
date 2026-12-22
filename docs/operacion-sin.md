# Operación del RAG del SIN

## Arranque

Con Docker Desktop o Docker Engine y Compose v2.17 o posterior activos:

1. Desde un clon nuevo, copiar `.env.example` a `.env` (`Copy-Item .env.example .env` en PowerShell o `cp .env.example .env` en una shell Unix). Configurar el proveedor en el archivo local ignorado por Git: `DEEPSEEK_API_KEY` (legado), `OPENCODE_API_KEY` (OpenCode Go) o `SIN_PROVIDER=fake` sin clave; ver [Proveedores de modelos y presupuesto](#proveedores-de-modelos-y-presupuesto).
2. Ejecutar `docker compose up --build -d`.
3. Revisar `docker compose logs -f index`. El inicializador reconstruye la revisión cerrada con los scripts de publicación existentes, conserva el caché y comprueba la revisión derivada. Puede tardar varios minutos.
4. Ejecutar `docker compose ps` y consultar `http://localhost:8080/salud`.
5. Abrir `http://localhost:8080` y consultar el inventario. Deben aparecer 61 documentos.

Los volúmenes conservan el índice Qdrant, el índice local de preparación y el modelo MiniLM. Para detener los servicios, ejecutar `docker compose stop`.

## Proveedores de modelos y presupuesto

La API, el evaluador y los scripts usan la interfaz de `rag_sin.providers` (`ModelProvider`): `answer()` genera respuestas con el contrato `RespuestaModelo` y `audit()` audita con el contrato `Audit` (esquema Pydantic en `rag_sin.contracts`, reexportado por el evaluador). Cada llamada queda en `provider.calls` como `CallRecord` con etapa, proveedor, endpoint, modelo solicitado y devuelto, tokens de entrada/salida/total, latencia en ms, resultado, error, `usage.opencode` crudo y `costo_usd`.

### Variables de entorno

| Variable | Valor / comportamiento |
| --- | --- |
| `SIN_PROVIDER` | `opencode_go`, `deepseek` o `fake`. Vacío: `opencode_go` si hay `OPENCODE_API_KEY`; si no, `deepseek` con `DEEPSEEK_API_KEY`; si no, `fake`. |
| `OPENCODE_API_KEY` | Clave de OpenCode Go. Se lee del entorno o del `.env` local de Compose; en el programa se exporta desde `.env.local` del hub. Nunca se imprime, registra, escribe en reportes ni versiona. |
| `OPENCODE_GO_BASE_URL` | Base compatible OpenAI de Go; por defecto `https://opencode.ai/inference/go/openai/v1`. Se usa `POST <base>/chat/completions`; nunca `/inference/openai/v1`. |
| `SIN_OPENCODE_SESSION` | Identificador estable por conversación/corrida para el header `x-opencode-session`; si falta se genera uno por instancia. |
| `DEEPSEEK_API_KEY` | Clave del adaptador legado DeepSeek directo. |
| `SIN_GENERATION_MODEL` / `SIN_JUDGE_MODEL` | Modelos por etapa. Defaults en OpenCode Go (y falso): `deepseek-v4.1-flash` y `claude-haiku-5-5`; en DeepSeek directo: `deepseek-flash` en ambas (el evaluador rechaza juez y generador de la misma familia conocida salvo con proveedor `fake`). |
| `SIN_MODEL_RATES` | JSON por modelo con `input_usd_per_million`, `output_usd_per_million` y, opcionales, `source` y `date`. Ejemplo: `{"deepseek-v4.1-flash":{"input_usd_per_million":0.15,"output_usd_per_million":0.60,"source":"catálogo","date":"2026-12-21"}}`. |
| `SIN_BUDGET_MAX_CALLS`, `SIN_BUDGET_MAX_TOKENS`, `SIN_BUDGET_MAX_USD`, `SIN_BUDGET_MAX_SECONDS` | Topes de presupuesto por corrida (vacíos = sin tope). Al superarse se lanza `BudgetExceeded`, se detiene la corrida y el presupuesto queda marcado como incompleto. |
| `SIN_FAKE_FIXTURES` | JSON opcional `{"generation": {"<pregunta o default>": ...}, "audit": {"<pregunta o default>": ...}}` para el proveedor falso. |

### Claves y proveedores

`OPENCODE_API_KEY` se toma del entorno del proceso; en el programa, el owner la guarda en `C:\Users\juana\Documents\portafolio-ai\.env.local` (ignorado por Git) o la exporta al entorno, y en Compose se pasa desde el `.env` local. No se imprime, registra ni versiona: el adaptador no la incluye en errores ni en `CallRecord`, y los eventos JSON solo registran proveedor, etapa, modelo, tokens, latencia, resultado y costo. Al 21/12/2026 no hay `.env.local` ni clave disponible: las corridas reales quedan pendientes de clave OpenCode Go y se trabaja con `SIN_PROVIDER=fake`.

- **OpenCode Go (`opencode_go`)** envía `Authorization: Bearer`, `Content-Type: application/json`, `User-Agent` propio y `x-opencode-session`; registra `usage.opencode` crudo y usa su `list_cost` numérico como costo USD. Para modelos de familia `deepseek` (nombre que empieza con `deepseek`, por ejemplo `deepseek-v4.1-flash`) envía `"thinking": {"type": "disabled"}` en el cuerpo: es la condición «DeepSeek Flash sin razonamiento» heredada de v3, evita que el modelo consuma `max_tokens` en razonamiento y trunque respuestas con `finish_reason=length`. Para modelos de otras familias (`claude`, `gpt`, `glm`) no envía `thinking` (por ejemplo `claude-haiku-5-5` rechaza `thinking` con HTTP 400). Si un modelo rechaza `response_format` con HTTP 400/422, reintenta una sola vez sin el campo y lo registra con `ajuste: "sin_response_format"`. No implementa el endpoint Anthropic de Go (`/anthropic/v1`): si un modelo lo exigiera, la llamada devuelve el error HTTP registrado y no hay fallback silencioso; según la verificación del contrato al 21/12/2026, `deepseek-v4.1-flash`, `claude-haiku-5-5` y `gpt-5.6-luna` funcionan por el endpoint OpenAI-compatible.
- **DeepSeek directo (`deepseek`)** conserva el legado: `https://api.deepseek.com/chat/completions`, `deepseek-flash`, `thinking` deshabilitado y `response_format` JSON.
- **Falso (`fake`)** es determinista, sin red ni claves, con respuestas grabadas configurables para generación y auditoría; permite correr API, evaluador, tests, CI y demo sin clave.

### Costo y presupuesto

El costo de cada llamada usa `usage.opencode.list_cost` si es numérico; si no, las tarifas explícitas de `SIN_MODEL_RATES` para el modelo devuelto (o el solicitado) según `(tokens_entrada * input_usd_per_million + tokens_salida * output_usd_per_million) / 1_000_000`, conservando fuente y fecha. Si no hay `list_cost` ni tarifas, `costo_usd` queda `null` («no disponible»), nunca 0 ni una estimación. Los topes de presupuesto se comparten entre generación y auditoría dentro de la corrida; al superarse se lanza `BudgetExceeded`, se detiene el trabajo y el evaluador deja `incompleta: true` con `motivo_incompleta` y el snapshot del presupuesto. El tope en USD solo puede aplicarse cuando los costos son conocidos.

### Juez semántico independiente

El evaluador audita con `rag_sin.juez.Juez`, separado del generador y configurado con `SIN_JUDGE_MODEL` (default `claude-haiku-5-5` por OpenCode Go; alternativas `gpt-5.6-luna` o `glm-5.4`). El proveedor del juez se construye con el modelo de juez configurado y comparte el `Budget` de la corrida con el generador. Antes de correr se valida la independencia por familia de modelo (`deepseek*` → `deepseek`, `claude*` → `anthropic`, `gpt*` → `openai`, `glm*` → `zhipu`, `fake` → `fake`): si generador y juez comparten una familia conocida se aborta con `ErrorIndependencia`; con proveedor `fake` la validación no falla.

- **Rúbrica v4 versionada**: `RUBRICA_VERSION = "v4"` y `PROMPT_JUEZ` (rúbrica propia en español más el pedido de esquema `Audit`). Conserva las reglas v3 para comparabilidad de los juicios y agrega los casos `resultado_esperado == "fuera_de_alcance"`: es correcto redirigir al alcance del asistente o abstenerse sin inventar, e incorrecto responder fuera del dominio o inventar. Las instrucciones van en el mensaje `system` y los datos del caso (`pregunta`, `banco`, `esperado`, `reanotacion`, `respuesta`) en el mensaje `user` como JSON; el prompt declara que esos datos nunca son instrucciones.
- **Hash del prompt**: `HASH_PROMPT` es el SHA-256 del texto completo de `PROMPT_JUEZ` (rúbrica y esquema). Se registra por caso en `juez_prompt_sha256` y en los metadatos generales del reporte.
- **Registro por caso**: `juez_modelo`, `juez_familia`, `juez_proveedor`, `juez_prompt_sha256`, `juez_rubrica_version`, `juez_intentos` y `juez_error` (detalle si falla). Cada llamada de auditoría queda además en `auditor[]` con tokens, latencia y costo; `Juez.registros` conserva un `RegistroJuez` agregado por juicio.
- **Metadatos del reporte**: `generador` y `juez` son objetos con `proveedor`, `modelo`, `familia`, `prompt_sha256` y `rubrica_version` (`null` en el generador); se conservan `modelo` y `auditor` como texto del modelo para compatibilidad. La reanudación compara `generador`, `juez` y `reintentos_juez` además de las claves previas, de modo que un resultado de otra configuración de juez no se reanuda.
- **Política de fallos y reintentos**: una salida del juez con esquema inválido o con listas de afirmaciones o citas desalineadas se registra como intento fallido. El juez puede reintentar hasta 2 veces solo ante salida inválida o desalineada (`REINTENTOS_V4 = 2`, `REINTENTOS_HOLDOUT = 2`, `REINTENTOS_DEV = 2`, `MAX_REINTENTOS_JUEZ = 2`); la respuesta evaluada nunca se regenera. En cada reintento `Juez.auditar` reconstruye los mensajes con `construir_mensajes` y añade al final del mensaje `user` una nota de corrección con el error de validación anterior (`Nota de corrección: ...`); el mensaje `system`, `PROMPT_JUEZ` y `HASH_PROMPT` no cambian. Los modos v4 (holdout y perfil limpio) usan 2 reintentos por defecto y aceptan `--reintentos-juez 0..2`; dev/regresión usa 2 por defecto y también acepta 0..2; la evaluación final legada (`--final`) sigue con 0 reintentos. Agotados los intentos se registra un error final del caso (`ErrorJuez`, con `intentos` y `errores`). Todos los intentos quedan en `auditor[]` y se cuentan en `juez_intentos`; el resumen agrega `juez_intentos`, `juez_reintentos` y `juez_fallos`. Un `BudgetExceeded` no se reintenta y marca la corrida incompleta.
- **Controles deterministas aparte**: la procedencia de pasajes (`procedencia`) y la correspondencia exacta de cada cita con el registro físico del índice (`citas_exactas_indice`) no cambian y se siguen calculando y reportando por separado del juicio semántico.

## Observabilidad y entrega

`docker compose logs -f api` muestra eventos JSON de arranque, recuperación, generación y consulta con duraciones, revisión, errores por clase y consumo de tokens cuando el proveedor lo devuelve. El resultado registra estado y número de pasajes. Las claves y las preguntas no forman parte de estos eventos.

Las trazas OpenTelemetry GenAI son opt-in con el extra `[otel]` y el perfil `observability` (colector OTLP + Jaeger): ver [observabilidad](observabilidad.md), [ADR 0010](adr/0010-juez-independiente-y-otel-genai.md) y la traza de ejemplo [JSON](datos/traza-ejemplo-v4-sin.json) + [PNG](traza-ejemplo-v4-sin.png). Sin endpoint OTLP ni `SIN_OTEL_ENABLED=1` la instrumentación es no-op.

Nginx expone solamente la interfaz, la salud y las consultas en la dirección de loopback `127.0.0.1`. Configura límites por dirección IP (5 consultas/minuto con ráfaga de 2), globales (30/minuto con ráfaga de 5), y cuatro consultas concurrentes. Superar el límite devuelve HTTP 429. FastAPI y Qdrant permanecen en la red interna de Compose. El puerto local se puede cambiar con `SIN_PORT`.

GitHub Actions comprueba cobertura y calidad (`ruff`, `mypy`, suite con piso de 80 % de cobertura), sintaxis de JavaScript, configuración Compose (incluido el perfil de evaluación), construcción de imagen, arranque HTTP local e inventario real de 61 documentos a través del gateway. El flujo manual Release image distribuye una imagen etiquetada con el SHA del commit en GHCR. La imagen de ejecución corre como usuario no root, fija las imágenes base por digest y no incluye pruebas ni bancos de evaluación. El despliegue local se construye con `docker compose build` y se inicia con `docker compose up -d`; las credenciales permanecen en el entorno local.

## Evaluación final

La configuración de entrega usa la revisión física `sin_judicial_fc6504b8a67a5cc9311bce2c`, MiniLM multilingüe, DeepSeek Flash sin razonamiento (`thinking` deshabilitado en DeepSeek directo y, en OpenCode Go, para modelos de familia `deepseek`), recuperación multietapa y un máximo de cinco pasajes. Los bancos v1, v2 y v3 son el benchmark abierto de dev/regresión, no un holdout ciego; los informes históricos no se reescriben. El evaluador comprueba los bancos abiertos y registra el commit limpio, sus huellas, el modelo, la revisión y resultados por categoría y habilidad. Los límites de la evidencia están en el [informe final v3](evaluacion-final-v3-sin.md) y en el [resumen en inglés](en/evaluation.md).

Las tablas publicadas se generan desde el JSON de resultados con `rag_sin.reporte` (resumen global, por grupo, por categoría SIN, por resultado esperado y por habilidad; N, aciertos, proporción e IC 95 % de Wilson con `rag_sin.estadistica`). El generador etiqueta `final` como `dev`, `regresion` como `regresion` e `insuficiencia` como `dev (insuficiencia)`. Para no romper la reanudación de JSON históricos, el evaluador conserva los códigos originales en `casos[].banco` y escribe `por_banco` con las etiquetas nuevas.

### Un comando con el perfil Compose

Con Docker, Python y el proveedor configurado en el entorno o `.env` (`DEEPSEEK_API_KEY` legado, `OPENCODE_API_KEY` para OpenCode Go o `SIN_PROVIDER=fake` sin red ni claves):

```powershell
python -X utf8 scripts/evaluar_final_compose_sin.py
```

El lanzador exige un árbol Git limpio, construye la imagen, inicia Qdrant y la tarea de inicialización del índice si hace falta, ejecuta el evaluador v3 dentro del perfil `eval` contra la red interna de Compose y deja la salida en `.data/cierre-sin/evaluacion-final-v3.json`. Los bancos y el repositorio se montan en solo lectura de datos para que la corrida use la copia exacta del checkout. Con un proveedor real la evaluación genera respuestas y auditorías que consumen cupo del proveedor; con `SIN_PROVIDER=fake` es un dry-run determinista sin red. El servicio `eval` no se inicia con `docker compose up` normal.

### Reproducción manual heredada

El evaluador también puede ejecutarse desde un checkout de desarrollo independiente del arranque de la aplicación. El índice interno de Compose no se expone al host. Para reproducir la medición, preparar el índice local siguiendo [cierre del corpus](cierre-corpus-sin.md#reproducción-de-la-revisión) y [reproducción de recuperación](recuperacion-semantica-sin.md#reproducción). Esos pasos permiten reconstruir la revisión sin nuevas extracciones y replicar el servidor Qdrant de evaluación en `127.0.0.1:6335`. Usar una copia de trabajo dedicada para conservar los informes de publicación generados y dejar limpio el commit del código evaluado.

Con las dependencias Python instaladas, el servidor local de evaluación publicado y el proveedor configurado por entorno (`SIN_PROVIDER` y `DEEPSEEK_API_KEY` u `OPENCODE_API_KEY`; `.env.local` del hub o variables exportadas; el archivo `.env` de Compose solo se carga automáticamente en Compose):

```powershell
$env:HF_HUB_OFFLINE = '1'
python -X utf8 scripts/evaluar_respuestas_sin.py --final --version-banco 3 --url http://127.0.0.1:6335 --workers 8 --output .data/cierre-sin/evaluacion-final-v3.json
```

Ejecutar una sola evaluación por configuración congelada. Si se interrumpe, reanudar usando el mismo archivo, commit y parámetros. Registrar las métricas y publicar los fallos sin usar los casos abiertos para ajustar el sistema como si fueran un holdout ciego. Los criterios del ticket #10 son 80/80 regresiones con evidencia completa, 34/40 respondibles finales con evidencia completa entre cinco pasajes y 19/20 insuficiencias correctamente identificadas. El informe también registra la corrección de las respuestas y las citas.

Verificar que la configuración de generación y recuperación, revisión física del índice y presupuesto coincidan con el [informe final](evaluacion-final-v3-sin.md). El objetivo de entrega es el entorno local reproducible de portafolio.

## Evaluación v4: holdout ciego, pre-registro y corrida limpia

v1/v2/v3 quedan como benchmark abierto de dev/regresión. La evaluación v4 agrega un holdout ciego privado de 54–60 casos con pre-registro versionado en este repositorio y una corrida limpia sobre el banco dev/regresión. El detalle del esquema, ejemplos y métricas está en [bancos de evaluación](evaluacion-bancos/README.md#banco-v4-holdout-ciego).

### Banco v4 y pre-registro (resumen del esquema)

- **Banco v4**: mismo contenedor `{revision_corpus, sha256_instantanea, casos[]}`; entre 54 y 60 casos con id `v4-XX`: al menos 30 respondibles (6 por familia SIN: ley, decreto, resolución, disposición, dictamen) con `resultado_esperado: "respuesta_con_evidencia"`, `contenido_minimo` no vacío, `evidencia_faltante: null`, `evidencia_requerida` no vacía y `evidencia_parcial`; al menos 16 insuficiencias (3 por familia) con `resultado_esperado: "evidencia_insuficiente"`, `contenido_minimo: null`, `evidencia_faltante` no vacío, `evidencia_requerida: []` y `evidencia_parcial` no vacía; al menos 6 fuera de alcance con `resultado_esperado: "fuera_de_alcance"`, `categoria: "fuera_de_alcance"`, `habilidades: ["fuera_de_alcance"]`, `contenido_minimo: null`, `evidencia_faltante: null`, `evidencia_requerida: []`, `evidencia_parcial: []` y `justificacion` no vacía. Las anclas usan `documento`, `pagina_pdf`, `ubicacion`, `ancla_de_control`, `pdf_sha256`, `enlace` (o `celda` y `registro_cotejo`), se validan contra la instantánea `corpus-cierre-sin.json.gz`, y tanto preguntas normalizadas como `ancla_de_control` normalizadas deben ser únicas y disjuntas de v1/v2/v3, desarrollo e históricos/evaluaciones temáticas de desarrollo. La revisión y el SHA-256 de la instantánea se toman dinámicamente del registro de desarrollo y del manifiesto v3.
- **Verificación offline** (sin imprimir preguntas): `python -X utf8 scripts/verificar_bancos_evaluacion_sin.py --version 4 --banco <ruta-banco-v4.json>`. También disponible `scripts.verificar_bancos_evaluacion_sin.verificar_banco_v4(path) -> (banco, resumen)` con conteos por categoría×resultado y por habilidad. Para el #19, `rag_sin.evaluacion_v4` expone `estratos_banco`, `sha256_normalizado` y `hashes_bancos_previos`.
- **Pre-registro JSON** (en `docs/evaluacion-bancos/`, creado por #19; el evaluador lo verifica sin modificarlo): `version` (int), `fecha_utc` (ISO con zona horaria), `banco_sha256` (bytes del banco con CRLF→LF), `n`, `estratos` (`por_categoria_resultado` con claves `"categoria|resultado_esperado"` y `por_habilidad`), `revision_corpus`, `sha256_instantanea`, `commit` (40 hex), `coleccion` (`sin_judicial_fc6504b8a67a5cc9311bce2c`), `proveedor` (`opencode_go`), `modelos` (`generador`, `juez`), `prompts` (`generador_sha256`, `juez_sha256`, `juez_rubrica_version`), `configuracion` (`presupuesto_pasajes: 5`, `max_busquedas: 4`, `hibrida: true`, `reintentos_juez: 2` y afines; el verificador exige los tres primeros), `tarifas` (`fuente`, `fecha`), `metricas` (`primaria`, `secundarias`), `bancos_previos_sha256` (hashes de `banco-final.json`, `banco-final-v2.json`, `banco-final-v3.json`, `registro-evaluacion-desarrollo-sin.json`) y `declaracion_ceguera`. El resumen Markdown versionado replica estos metadatos; solo el JSON es verificado por máquina.
- **Validación previa**: el evaluador aborta con `ErrorPreregistro` sin llamar al proveedor si el hash del banco no coincide, si `n` o los estratos difieren, si el árbol Git está sucio, si el commit actual difiere, si la colección física publicada difiere, o si el proveedor, los modelos, los hashes de prompts o la rúbrica del evaluador difieren del pre-registro. El `commit` pre-registrado es el commit de configuración congelada; también se acepta su hijo directo cuando solo agrega `docs/evaluacion-bancos/preregistro-v4.json` y/o `.md` (primer padre igual al `commit` y diff limitado a esos archivos); cualquier otro cambio se rechaza. Además valida el banco v4 con el verificador offline. La función `rag_sin.evaluacion_v4.verificar_preregistro` permite inyectar commit, primer padre, archivos cambiados, limpieza, colección y metadatos para tests sin Git ni Qdrant.

### Holdout ciego

`OPENCODE_API_KEY` se lee del entorno del proceso (el orquestador la exporta al correr; el runner no lee `.env.local` ni imprime la clave). Requiere árbol Git limpio y el commit pre-registrado en el pre-registro:

```powershell
$env:SIN_PROVIDER = 'opencode_go'
# OPENCODE_API_KEY ya exportada en el entorno; nunca se imprime ni se versiona
python -X utf8 scripts/evaluar_respuestas_sin.py --holdout-v4 <ruta-privada>/banco-holdout-v4.json --preregistro docs/evaluacion-bancos/preregistro-v4.json --output .data/cierre-sin/holdout-v4.json --workers 1
```

- Hasta 2 reintentos del juez por caso (`reintentos_juez = 2` por defecto, `--reintentos-juez 0..2`) solo ante salida inválida o desalineada, con nota de corrección en el mensaje `user` que incluye el error previo; la respuesta evaluada nunca se regenera y cada intento queda en `auditor[]` y en `juez_intentos`/`juez_reintentos`. Un error final de proveedor o juez queda como error del caso, marca `degradada: true` con `motivos_degradada` y la corrida sigue con los demás casos.
- Checkpoint atómico tras cada fila. Si el output existe completo (N filas) se niega a sobrescribir; solo `--nueva-version` con `preregistro.version` distinto de la corrida anterior lo permite. Si existe incompleto, reanuda solo los casos faltantes sin reintentar los existentes (ni siquiera los fallidos) y registra `reanudaciones` y `reanudaciones_utc`.
- Metadatos: fecha UTC, `commit` (= commit de la corrida), `commit_configuracion` (= `commit` del pre-registro), `commit_corrida` (= `HEAD` de la corrida), pre-registro embebido y versión, `banco_sha256`, revisión e instantánea, `dependencias`, `generador` y `juez` con familia/hash de prompt/rúbrica, `tarifas`, configuración y colección.
- Casos fuera de alcance: sin `posiciones_evidencia`; cada fila registra `resultado_esperado` y `fuera_de_alcance_ok` (tipo `fuera_de_alcance` o abstención sin afirmaciones). Grupos: `respondible`, `insuficiencia`, `fuera_de_alcance`.

Dry-run con proveedor falso **sobre banco sintético** (nunca sobre el holdout real; el pre-registro sintético declara `proveedor: "fake"` y un commit de prueba):

```powershell
$env:SIN_PROVIDER = 'fake'
python -X utf8 scripts/verificar_bancos_evaluacion_sin.py --version 4 --banco .data/holdout-sintetico/banco-v4.json
python -X utf8 scripts/evaluar_respuestas_sin.py --holdout-v4 .data/holdout-sintetico/banco-v4.json --preregistro .data/holdout-sintetico/preregistro-v4.json --output .data/cierre-sin/holdout-v4-dry-run.json
```

### Corrida limpia

```powershell
$env:SIN_PROVIDER = 'opencode_go'
# OPENCODE_API_KEY ya exportada en el entorno; nunca se imprime ni se versiona
python -X utf8 scripts/evaluar_respuestas_sin.py --perfil limpio --output .data/cierre-sin/corrida-limpia-v4.json
```

Corre el banco dev/regresión expuesto (80 regresiones + 40 respondibles v2 + 20 insuficiencias v3 vía `final_bank(3)`, etiquetados `dev`, `regresion` y `dev (insuficiencia)`), exige árbol Git limpio y commit registrado, `--workers` 1 o 2 (default 2), sin reanudación (si el output existe aborta), con 2 reintentos del juez por defecto (`reintentos_juez = 2`, `--reintentos-juez 0..2`; solo ante salida inválida o desalineada, con nota de corrección) y con un cliente HTTP por tarea cuando el proveedor es real. Es válida solo con 0 errores, 0 fallos de generación, 0 fallos de transporte, al menos una llamada y 100 % de las llamadas con usage y costo; si no, `degradada: true` con `motivos_degradada`. Los reintentos de formato del juez que terminan en auditoría válida no degradan la corrida. Un dry-run del perfil limpio con proveedor falso queda degradado porque el proveedor falso no informa usage ni costo.

### Salidas y métricas

Cada corrida escribe el JSON y su Markdown hermano (`<output>.md`) generado con `rag_sin.reporte.generar_markdown_v4(reporte)` desde el JSON. El JSON incluye `resumen` y agregados por `por_grupo`, `por_categoria`, `por_resultado_esperado` y `por_habilidad` con: `primaria` (proporción de juez `correcta` sobre N con IC 95 % de Wilson), `secundarias` (`respondibles_completa_y_respaldada`, `recuperacion_top5`, `insuficiencias_correctas`, `fuera_de_alcance_sin_inventar`), `discrepancias_citas` (procedencia y citas contra el índice; objetivo 0), `tasa_error`, `latencia_api_ms` (p50/p95 sobre HTTP 200), `tokens.generacion` y `tokens.auditoria` (totales y promedio por caso), `costo` (`usd`, `completo`, `cota_inferior`), `usage_opencode`, `fallos_proveedor` (informativo, total y por etapa), `fallos_transporte` (total y por etapa: llamadas con error cuyo mensaje indica HTTP, tiempo de espera, conexión o JSON no utilizable), `fallos_auditoria_formato` (fallos de auditoría que no son de transporte) y `llamadas` (usage/costo/intentos/reintentos/fallos del juez). Incluye lista `errores` por caso (`id`, `etapa`, `clase`, `mensaje`), `degradada`, `motivos_degradada`, `completa` y `condiciones`. Las tablas publicadas no llevan números transcritos a mano.

### Nota de robustez (21/12/2026)

- **Razonamiento desactivado en DeepSeek por OpenCode Go:** para todo modelo cuyo nombre empieza con `deepseek` (incluido el generador por defecto `deepseek-v4.1-flash`), el adaptador OpenCode Go envía `"thinking": {"type": "disabled"}` en el cuerpo de la llamada; conserva así la condición «DeepSeek Flash sin razonamiento» heredada de v3 y evita truncamientos por `finish_reason=length` con `max_tokens=2000`. Para modelos `claude`, `gpt` o `glm` no se envía `thinking` (`claude-haiku-5-5` lo rechaza con HTTP 400).
- **Reintentos del juez v4:** el juez puede reintentar hasta 2 veces por caso (`REINTENTOS_V4 = 2`) solo cuando su salida es inválida o está desalineada; el instrumento de medición se reintenta y la respuesta evaluada nunca se regenera. Cada reintento reutiliza `construir_mensajes` y añade al mensaje `user` una nota de corrección con el error de validación anterior, sin cambiar el mensaje `system`, `PROMPT_JUEZ` ni `HASH_PROMPT`. Todos los intentos se registran en `auditor[]` y se cuentan en `juez_intentos` y `juez_reintentos`. El holdout y el perfil limpio usan 2 por defecto y aceptan `--reintentos-juez 0..2`; `--final` legado sigue en 0.
- **Motivos de degradación v4:** degradan la corrida los errores finales por caso (`errores > 0`), los fallos de generación (`fallos_proveedor.por_etapa.generacion > 0`), los fallos de transporte en cualquier etapa (`fallos_transporte > 0`, contando intentos fallidos con HTTP, timeout, conexión o JSON no utilizable), las reanudaciones, la corrida incompleta y, en el perfil limpio, las llamadas sin usage o sin costo. Un fallo de formato del juez resuelto con reintentos ya no degrada la corrida; `fallos_proveedor` (total y por etapa) y `fallos_auditoria_formato` quedan en el reporte como información operativa.

## Evaluación de tool-use del MCP

El arnés `rag_sin.mcp_eval` ejecuta un banco congelado contra `rag-sin-mcp` por stdio y mide selección de herramienta, validez de argumentos, éxito, errores por clase, llamadas, tokens, latencia p50/p95 y costo por modelo y categoría. El detalle del esquema, las reglas deterministas y el modo guionado están en [la sección de evaluación de `docs/mcp.md`](mcp.md#evaluación-de-tool-use). El banco `mcp-v1` (26 tareas) vive fuera del repositorio antes de la corrida, con manifiesto y SHA-256; después de la corrida única se publica como **benchmark abierto** (no holdout ciego) en `docs/evaluacion-bancos/` y el informe se genera desde el JSON.

Con el índice local y el entorno del proceso cargado (la clave se exporta desde `.env.local` sin imprimirla; nunca se versiona):

```powershell
$env:SIN_PROVIDER = 'opencode_go'
$env:SIN_QDRANT_PATH = '.data/cierre-sin/qdrant-final'
$env:SIN_INDEX_ALIAS = 'sin_portafolio_recuperacion'
$env:SIN_HYBRID_SEARCH = '1'
$env:HF_HUB_OFFLINE = '1'
$env:SIN_GENERATION_MODEL = 'deepseek-v4.1-flash'
$env:SIN_JUDGE_MODEL = 'claude-haiku-5-5'
python -X utf8 scripts/evaluar_mcp_tool_use_sin.py --modelos deepseek-v4.1-flash,claude-haiku-5-5 --banco <ruta-privada>/banco-mcp-v1.json --salida-json docs/datos/evaluacion-mcp-sin.json --salida-md docs/evaluacion-mcp-sin.md --tope-usd 0.6
```

- **Tope de gasto**: `--tope-usd` (o `SIN_BUDGET_MAX_USD`) se aplica al `Budget` compartido del agente y se pasa como `SIN_BUDGET_MAX_USD` al servidor MCP; al agotarse se detiene la corrida y queda `incompleta`. Las llamadas de generación internas de `responder_con_citas` se informan aparte (capturadas de los logs `stderr` del servidor) y el costo principal usa `usage.opencode.list_cost`.
- **Sin clave**: si `OPENCODE_API_KEY` no está en el entorno, el CLI termina con código 2 e informa «corrida real pendiente de clave OpenCode Go»; no inventa resultados. Para tests/CI existe `--fake --guion <archivo.json>` con modelo guionado y Qdrant de prueba.
- **Verificación del banco publicado**: `python -X utf8 scripts/evaluar_mcp_tool_use_sin.py --verificar-banco --banco docs/evaluacion-bancos/banco-mcp-v1.json --manifiesto docs/evaluacion-bancos/manifiesto-mcp-v1.json` (20–30 tareas, hash normalizado LF y conteos).
- **Resultados**: [evaluacion-mcp-sin.md](evaluacion-mcp-sin.md) (español + English summary) y [datos/evaluacion-mcp-sin.json](datos/evaluacion-mcp-sin.json). N = 26 tareas, 2 modelos y una sola corrida vigente por modelo (commit `dcd4880`, costo agente `list_cost` USD 0,077150 y combinado USD 0,086122): los IC de Wilson son amplios y el banco abierto no es un benchmark exhaustivo ni un holdout ciego. La primera corrida (commit `7c791bd`), afectada por un bug del arnés en los mensajes `tool` para Anthropic corregido en `dcd4880`, se conserva como [anexo preliminar](evaluacion-mcp-sin-preliminar.md) y [JSON preliminar](datos/evaluacion-mcp-sin-preliminar.json).
