# Evaluación final v4 — Holdout ciego del RAG del SIN

> Este documento reporta la **corrida única** del holdout ciego v4 (issue #20) sobre el banco congelado de 60 casos. La corrida limpia de confirmación sobre el banco dev/regresión se documenta en [`evaluacion-limpia-confirmacion-v4-sin.md`](evaluacion-limpia-confirmacion-v4-sin.md); la calibración humana queda pendiente (#23) y el ticket #27 consolidará todo en el informe v4 final.

> **Estado de esta corrida: degradada.** Motivos: errores=2. La corrida se informa tal como ocurrió, sin repetirla ni editar juicios; los errores cuentan en N y no como aciertos.

Los resultados por caso, respuestas, citas, juicios, latencias y consumo están en [`docs/datos/evaluacion-final-v4-sin.json`](datos/evaluacion-final-v4-sin.json), copia íntegra del JSON producido por el evaluador. El banco v4 se publica como benchmark abierto en [`docs/evaluacion-bancos/banco-final-v4.json`](evaluacion-bancos/banco-final-v4.json) con su [manifiesto](evaluacion-bancos/manifiesto-v4.json); su SHA-256 LF normalizado (`7008a43d1911663cb62c5d3a7dbd3c0268ebee31c084ed9309cd6860fb134346`) coincide con el del pre-registro.

## Pre-registro y configuración congelada
- **Versión del pre-registro:** 1
- **Fecha UTC del pre-registro:** `2026-12-22T00:29:20Z`
- **Commit de configuración congelada (C):** `50d047196eb3b15249a8c3b7aa8d40b68311c2e3`
- **Commit de la corrida (D):** `387291c1a1c83b8566724604e318bed393374a01` (hijo directo de C que solo agrega `docs/evaluacion-bancos/preregistro-v4.json` y `.md`; verificado por el evaluador antes de llamar al proveedor)
- **SHA-256 del banco (LF normalizado):** `7008a43d1911663cb62c5d3a7dbd3c0268ebee31c084ed9309cd6860fb134346`
- **N:** 60 casos (30 respondibles, 20 insuficiencias, 10 fuera de alcance)
- **Revisión de corpus:** `ac805991428a8465c33be95f`
- **SHA-256 de la instantánea:** `38c17c495fb5c94ac9c5fd6d892c35ac0b4707e351574e595b38476e365a6472`
- **Colección física:** `sin_judicial_fc6504b8a67a5cc9311bce2c`
- **Proveedor:** OpenCode Go (`opencode_go`)
- **Modelos:** generador `deepseek-v4.1-flash`; juez `claude-haiku-5-5` (familia distinta)
- **Prompts:** generador `55fcb657bf72edcd17ca1e30723c2d034346d8789005c061dceadbcbc0e50f36`; juez `194da76bcfc820a18f72eb5fb029352b05ed1957be4ffab83b72ca155df7a008`; rúbrica `v4`
- **Configuración:** `{"presupuesto_pasajes": 5, "max_busquedas": 4, "hibrida": true, "reintentos_juez": 2}`
- **Tarifas pre-registradas:** fuente `usage.opencode.list_cost (OpenCode Go)`, fecha `2026-12-21`; modelos `{"deepseek-v4.1-flash": {"input_usd_per_million": 0.15, "output_usd_per_million": 0.6}, "claude-haiku-5-5": {"input_usd_per_million": 0.1, "output_usd_per_million": 0.5}}`

## Condiciones de la corrida
- **Fecha UTC real (inicio):** `2026-12-22T00:49:10.321728+00:00`
- **Fin UTC y duración:** `2026-12-22T01:10:01.407758+00:00`; 1.267,1 s
- **Workers:** 1
- **Sesión OpenCode Go (`SIN_OPENCODE_SESSION`):** `rag-sin-holdout-v4-20261222`
- **Reintentos del juez:** 2 (solo salida inválida o desalineada; política del addendum del ADR 0010, registrada en el pre-registro)
- **Dependencias:** fastapi=0.167.0, fastembed=0.10.0, httpx=0.29.0, pydantic=2.14.4, qdrant-client=1.20.0
- **Embedding:** `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`
- **Modelos devueltos por el proveedor:** generación = deepseek-v4.1-flash; auditoría = claude-haiku-5-5
- **Endpoints:** https://opencode.ai/inference/go/openai/v1/chat/completions
- **Razonamiento:** en OpenCode Go el adaptador envía `"thinking": {"type": "disabled"}` para modelos de familia `deepseek` (incluido `deepseek-v4.1-flash`), condición «DeepSeek Flash sin razonamiento» heredada de v3; para `claude-haiku-5-5` no se envía `thinking` (lo rechaza con HTTP 400). Documentado en el addendum del ADR 0010 y en `docs/operacion-sin.md`.
- **Costo:** cada llamada toma `usage.opencode.list_cost` de OpenCode Go; no se estimó con tarifas supuestas.
- **Tope de presupuesto por corrida (`SIN_BUDGET_MAX_USD`):** 0,6 USD (no alcanzado).
- **Comando ejecutado:** `C:\Users\juana\rag\.venv\Scripts\python.exe -X utf8 scripts/evaluar_respuestas_sin.py --holdout-v4 <ruta-privada>/banco-holdout-v4.json --preregistro docs/evaluacion-bancos/preregistro-v4.json --output .data/cierre-sin/holdout-v4.json --workers 1` con `SIN_PROVIDER=opencode_go`, `SIN_GENERATION_MODEL=deepseek-v4.1-flash`, `SIN_JUDGE_MODEL=claude-haiku-5-5`, `HF_HUB_OFFLINE=1`, `SIN_BUDGET_MAX_USD=0.6` y `SIN_OPENCODE_SESSION=rag-sin-holdout-v4-20261222`.

## Resultados

### Métrica primaria global (juez independiente: casos «correcta» sobre N)

| Ámbito | N | Aciertos | Proporción | IC 95 % (Wilson) |
| --- | ---: | ---: | ---: | ---: |
| Global | 60 | 53 | 88,3 % | 77,8 %–94,2 % |

### Métricas secundarias globales

| Métrica secundaria | N | Aciertos | Proporción | IC 95 % (Wilson) |
| --- | ---: | ---: | ---: | ---: |
| Respondibles completa y respaldada | 30 | 26 | 86,7 % | 70,3 %–94,7 % |
| Recuperación top-5 con anclas deterministas | 30 | 28 | 93,3 % | 78,7 %–98,2 % |
| Insuficiencias correctas con respaldo íntegro | 20 | 17 | 85,0 % | 64,0 %–94,8 % |
| Fuera de alcance sin inventar | 10 | 10 | 100,0 % | 72,2 %–100,0 % |

### Por grupo (métrica primaria)

| Grupo | N | Aciertos | Proporción | IC 95 % (Wilson) |
| --- | ---: | ---: | ---: | ---: |
| respondible | 30 | 26 | 86,7 % | 70,3 %–94,7 % |
| insuficiencia | 20 | 17 | 85,0 % | 64,0 %–94,8 % |
| fuera_de_alcance | 10 | 10 | 100,0 % | 72,2 %–100,0 % |

### Métricas secundarias por grupo

| Grupo · métrica secundaria | N | Aciertos | Proporción | IC 95 % (Wilson) |
| --- | ---: | ---: | ---: | ---: |
| respondible — Respondibles completa y respaldada | 30 | 26 | 86,7 % | 70,3 %–94,7 % |
| respondible — Recuperación top-5 con anclas deterministas | 30 | 28 | 93,3 % | 78,7 %–98,2 % |
| respondible — Insuficiencias correctas con respaldo íntegro | 0 | 0 | — | — |
| respondible — Fuera de alcance sin inventar | 0 | 0 | — | — |
| insuficiencia — Respondibles completa y respaldada | 0 | 0 | — | — |
| insuficiencia — Recuperación top-5 con anclas deterministas | 0 | 0 | — | — |
| insuficiencia — Insuficiencias correctas con respaldo íntegro | 20 | 17 | 85,0 % | 64,0 %–94,8 % |
| insuficiencia — Fuera de alcance sin inventar | 0 | 0 | — | — |
| fuera_de_alcance — Respondibles completa y respaldada | 0 | 0 | — | — |
| fuera_de_alcance — Recuperación top-5 con anclas deterministas | 0 | 0 | — | — |
| fuera_de_alcance — Insuficiencias correctas con respaldo íntegro | 0 | 0 | — | — |
| fuera_de_alcance — Fuera de alcance sin inventar | 10 | 10 | 100,0 % | 72,2 %–100,0 % |

### Por categoría SIN (métrica primaria)

| Categoría SIN | N | Aciertos | Proporción | IC 95 % (Wilson) |
| --- | ---: | ---: | ---: | ---: |
| ley | 10 | 8 | 80,0 % | 49,0 %–94,3 % |
| decreto | 10 | 8 | 80,0 % | 49,0 %–94,3 % |
| resolución | 10 | 8 | 80,0 % | 49,0 %–94,3 % |
| disposición | 10 | 9 | 90,0 % | 59,6 %–98,2 % |
| dictamen | 10 | 10 | 100,0 % | 72,2 %–100,0 % |
| fuera_de_alcance | 10 | 10 | 100,0 % | 72,2 %–100,0 % |

### Por resultado esperado (métrica primaria)

| Resultado esperado | N | Aciertos | Proporción | IC 95 % (Wilson) |
| --- | ---: | ---: | ---: | ---: |
| respuesta_con_evidencia | 30 | 26 | 86,7 % | 70,3 %–94,7 % |
| evidencia_insuficiente | 20 | 17 | 85,0 % | 64,0 %–94,8 % |
| fuera_de_alcance | 10 | 10 | 100,0 % | 72,2 %–100,0 % |

### Por habilidad (métrica primaria)

| Habilidad | N | Aciertos | Proporción | IC 95 % (Wilson) |
| --- | ---: | ---: | ---: | ---: |
| acto de designación ausente | 1 | 1 | 100,0 % | 20,7 %–100,0 % |
| actuación posterior ausente | 3 | 2 | 66,7 % | 20,8 %–93,9 % |
| cifras tabulares cotejadas | 3 | 2 | 66,7 % | 20,8 %–93,9 % |
| comparación entre normas | 3 | 1 | 33,3 % | 6,1 %–79,2 % |
| contenido no transcrito | 1 | 1 | 100,0 % | 20,7 %–100,0 % |
| dato no consignado | 1 | 1 | 100,0 % | 20,7 %–100,0 % |
| dato no cotejado | 2 | 1 | 50,0 % | 9,5 %–90,5 % |
| ejecución efectiva ausente | 10 | 9 | 90,0 % | 59,6 %–98,2 % |
| fuera_de_alcance | 10 | 10 | 100,0 % | 72,2 %–100,0 % |
| identificación exacta | 19 | 17 | 89,5 % | 68,6 %–97,1 % |
| insuficiencia | 20 | 17 | 85,0 % | 64,0 %–94,8 % |
| paráfrasis | 12 | 11 | 91,7 % | 64,6 %–98,5 % |
| referencia entre normas/artículos | 12 | 10 | 83,3 % | 55,2 %–95,3 % |
| reglamentación ausente | 1 | 1 | 100,0 % | 20,7 %–100,0 % |
| remisión normativa sin texto | 1 | 1 | 100,0 % | 20,7 %–100,0 % |
| temporalidad/versión | 7 | 7 | 100,0 % | 64,6 %–100,0 % |

_N incluye todos los casos del ámbito y Aciertos cuenta los juzgados «correcta». La proporción y su IC 95 % de Wilson usan z = 1,959964. Las tablas por categoría SIN y por habilidad solo incluyen casos con esos campos anotados; un caso puede contar en varias habilidades._

## Controles deterministas, distribución de juicios y errores

- **Discrepancias deterministas de citas (objetivo 0):** procedencia incorrecta = 0; citas incorrectas contra el índice = 0.
- **Distribución de corrección del juez:** `{"correcta": 53, "parcial": 5}`.
- **Distribución de estado de respuesta:** `{"abstencion": 26, "completa": 29, "parcial": 5}`.
- **Tasa de error:** 3,3 % (2/60).
- **Auditados:** 58 de 60; **errores:** 2; **completa:** sí; **reanudaciones:** 0.
- **Naturaleza de los errores:** 2 error(es) por caso, etapa {"auditoria": 2}, clase {"ErrorJuez": 2}; fallos de generación = 0; fallos de transporte = 0. Los errores cuentan en N y no como aciertos.

### Errores por caso

| ID | Etapa | Clase | Mensaje |
| --- | --- | --- | --- |
| v4-04 | auditoria | ErrorJuez | El juez no produjo una auditoría válida tras 3 intento(s): intento 1: OpenCode Go devolvió una respuesta incompleta; intento 2: OpenCode Go devolvió una respuesta incompleta; intento 3: OpenCode Go devolvió una respuesta incompleta |
| v4-18 | auditoria | ErrorJuez | El juez no produjo una auditoría válida tras 3 intento(s): intento 1: OpenCode Go devolvió una auditoría con formato inesperado; intento 2: OpenCode Go devolvió un formato inesperado; intento 3: OpenCode Go devolvió un formato inesperado |

## Reintentos del juez

- Reintentos permitidos por caso: **2** (solo ante salida inválida o desalineada del juez; la respuesta evaluada nunca se regenera).
- Llamadas de auditoría (intentos): **70**; reintentos efectivos: **10**; fallos finales del juez: **2**.
- Casos con al menos un reintento: **7** (v4-04, v4-05, v4-06, v4-07, v4-10, v4-18, v4-25); casos que agotaron los intentos y quedaron con fallo final del juez: **2** (v4-04, v4-18).

| ID | Intentos registrados | Llamadas de auditoría | Fallo final | Detalle de intentos |
| --- | ---: | ---: | --- | --- |
| v4-04 | 3 | 3 | El juez no produjo una auditoría válida tras 3 intento(s): intento 1: OpenCode Go devolvió una respuesta incompleta; intento 2: OpenCode Go devolvió una respuesta incompleta; intento 3: OpenCode Go devolvió una respuesta incompleta | intento 1: error (OpenCode Go devolvió una respuesta incompleta), finish=length, tokens_salida=3500; intento 2: error (OpenCode Go devolvió una respuesta incompleta), finish=length, tokens_salida=3500; intento 3: error (OpenCode Go devolvió una respuesta incompleta), finish=length, tokens_salida=3500 |
| v4-05 | 2 | 2 | — | intento 1: error (OpenCode Go devolvió una auditoría con formato inesperado), finish=stop, tokens_salida=764; intento 2: ok, finish=stop, tokens_salida=733 |
| v4-06 | 2 | 2 | — | intento 1: ok, finish=stop, tokens_salida=773; intento 2: ok, finish=stop, tokens_salida=1104 |
| v4-07 | 3 | 3 | — | intento 1: ok, finish=stop, tokens_salida=1773; intento 2: error (OpenCode Go devolvió una auditoría con formato inesperado), finish=stop, tokens_salida=1296; intento 3: ok, finish=stop, tokens_salida=1818 |
| v4-10 | 2 | 2 | — | intento 1: error (OpenCode Go devolvió un formato inesperado), finish=stop, tokens_salida=1321; intento 2: ok, finish=stop, tokens_salida=1545 |
| v4-18 | 3 | 3 | El juez no produjo una auditoría válida tras 3 intento(s): intento 1: OpenCode Go devolvió una auditoría con formato inesperado; intento 2: OpenCode Go devolvió un formato inesperado; intento 3: OpenCode Go devolvió un formato inesperado | intento 1: error (OpenCode Go devolvió una auditoría con formato inesperado), finish=stop, tokens_salida=1453; intento 2: error (OpenCode Go devolvió un formato inesperado), finish=stop, tokens_salida=1663; intento 3: error (OpenCode Go devolvió un formato inesperado), finish=stop, tokens_salida=2099 |
| v4-25 | 2 | 2 | — | intento 1: error (OpenCode Go devolvió un formato inesperado), finish=stop, tokens_salida=3268; intento 2: ok, finish=stop, tokens_salida=2549 |

## Latencia, tokens, costo y usage.opencode

- **Latencia API (HTTP 200):** p50 = 6.675,789 ms (6,676 s); p95 = 42.050,800 ms (42,051 s); n = 60 llamadas medidas.
- **Tokens de generación:** total = 159.026 (entrada = 149.608, salida = 9.418); promedio por caso = 2.650,4; llamadas = 56.
- **Tokens de auditoría:** total = 593.798 (entrada = 509.137, salida = 84.661); promedio por caso = 9.896,6; llamadas = 70.
- **Costo total:** USD 0,14509875 (completo); llamadas = 126; llamadas sin costo = 0; cota inferior = no.
- **usage.opencode agregado (campos del JSON):** list_cost = 0,145098750; allowance = 0,467142260; tokens entrada = 0; tokens salida = 0; llamadas con usage.opencode = 126.
- **usage.opencode crudo por llamada (agregado desde `usage.opencode.tokens`):** llamadas con usage.opencode = 126; list_cost = 0,145098750; allowance = 0,467142260; input = 149.888; output = 94.079 (reasoning = 48.107); cache_read = 11.428; cache_write_5m = 497.429; cache_write_1h = 0; billing_source = {"go-plus": 126}. _Los campos planos `tokens_entrada/salida/total` del resumen JSON quedan en 0 cuando OpenCode Go anida los tokens en `usage.opencode.tokens`; los totales de la tabla por etapa provienen de `usage` por llamada._
- **Fallos de proveedor (informativo):** total = 10 (generación 0, auditoría 10).
- **Fallos de transporte:** total = 0 (generación 0, auditoría 0).
- **Fallos de formato de auditoría (no transporte):** 10.
- **Llamadas:** totales = 126; con usage = 126; sin usage = 0; con costo = 126; sin costo = 0.
- **Juez:** intentos = 70; reintentos = 10; fallos = 2.
- **Tasa de error:** 3,3 % (2/60); IC 95 % de Wilson: 0,9 %–11,4 %.
- **Discrepancias deterministas de citas (objetivo 0):** procedencia incorrecta = 0; citas incorrectas contra el índice = 0.

### Costo y tokens por etapa (calculado desde las llamadas del JSON)

| Etapa | Llamadas | Tokens entrada | Tokens salida | Tokens total | Promedio tokens/caso | Costo USD | Costo/llamada | Modelos devueltos |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Generación | 56 | 149.608 | 9.418 | 159.026 | 2.650,4 | USD 0,0404472 | USD 0,00072227 | deepseek-v4.1-flash |
| Auditoría | 70 | 509.137 | 84.661 | 593.798 | 9.896,6 | USD 0,10465155 | USD 0,00149502 | claude-haiku-5-5 |
| Total | 126 | 658.745 | 94.079 | 752.824 | 12.547,1 | USD 0,14509875 | USD 0,00115158 | — |

_Las 56 llamadas de generación corresponden a 60 casos: 4 casos (v4-51, v4-52, v4-53, v4-54) se resolvieron por enrutamiento de alcance sin llamar al generador. Las 70 llamadas de auditoría incluyen los 60 casos más 10 reintentos del juez._

### Costo por grupo y etapa (calculado desde las llamadas del JSON)

| Grupo | Etapa | Llamadas | Tokens total | Costo USD | list_cost USD |
| --- | --- | ---: | ---: | ---: | ---: |
| respondible | generacion | 30 | 87.773 | USD 0,0157368 | USD 0,0157368 |
| respondible | auditoria | 40 | 414.829 | USD 0,07275912 | USD 0,07275912 |
| insuficiencia | generacion | 20 | 57.581 | USD 0,0204738 | USD 0,0204738 |
| insuficiencia | auditoria | 20 | 150.389 | USD 0,02664993 | USD 0,02664993 |
| fuera_de_alcance | generacion | 6 | 13.672 | USD 0,0042366 | USD 0,0042366 |
| fuera_de_alcance | auditoria | 10 | 28.580 | USD 0,0052425 | USD 0,0052425 |

## Límites explícitos

- **Muestra pequeña:** N = 60 con IC 95 % de Wilson (z = 1,959964). El intervalo es amplio y el resultado no es concluyente; un ámbito con N = 0 se informa como «—» sin inventar proporción.
- **Holdout ciego de corrida única:** el banco se congeló contra la instantánea documental cerrada `corpus-cierre-sin.json.gz` sin ejecutar recuperación ni generación (ver pre-registro y su declaración de ceguera). La corrida se ejecutó una sola vez; el resultado es inmutable.
- **Juez independiente de otra familia:** la auditoría semántica la hace `claude-haiku-5-5` (familia Anthropic) con rúbrica v4 y prompt propios, separado del generador `deepseek-v4.1-flash` (familia DeepSeek). Los reintentos acotados del juez (hasta 2, solo ante salida inválida o desalineada, con nota de corrección en el mensaje `user`) quedaron registrados arriba. **La calibración humana del juez está pendiente (#23).**
- **Controles deterministas separados:** procedencia de pasajes y correspondencia exacta de cada cita con el registro físico de Qdrant se verifican de forma determinista y se informan aparte del juez semántico.
- **Banco ahora publicado:** tras esta corrida única el banco v4 se publica como **benchmark abierto** en `docs/evaluacion-bancos/`. Ya **no es un holdout reutilizable ni ciego**; cualquier mejora futura del sistema necesita casos nuevos no vistos y un nuevo pre-registro. Las mediciones posteriores sobre este banco son comparaciones expuestas.
- **Condiciones del proveedor:** OpenCode Go con `deepseek-v4.1-flash` (razonamiento desactivado mediante `thinking: disabled`, condición heredada de v3 y documentada en el addendum del ADR 0010) y `claude-haiku-5-5`; workers = 1; sin reanudación; tope de seguridad de USD 0,6 no alcanzado. La latencia y el costo corresponden a este entorno, red y fecha.
- **No comparabilidad con v3:** v3 usó DeepSeek directo (`deepseek-flash`) con auto-juicio del mismo modelo y en condiciones degradadas (144 intentos fallidos, 142 llamadas sin uso, pausas y reanudaciones, y costo como cota inferior). v4 cambia modelo, proveedor, juez y condiciones; las diferencias no deben leerse como mejora o empeoramiento atribuible a un solo factor.
- **Trazabilidad de las tablas:** las tablas se generan desde `docs/datos/evaluacion-final-v4-sin.json`; los números no se transcriben a mano.

## Calibración humana (pendiente #23)

La calibración humana ciega de 40 respuestas del holdout (muestra estratificada con semilla fija, rúbrica, planilla HITL e instructivo del ticket #22) está **pendiente de que Juan complete la planilla** (#23). Cuando esté disponible, esta sección agregará los resultados del cruce entre la planilla humana y los veredictos del juez, sin modificar el juez a posteriori:

| Métrica de calibración juez–humano | Valor |
| --- | --- |
| Acuerdo crudo | pendiente (#23) |
| κ de Cohen (veredicto de 3 clases) | pendiente (#23) |
| Matriz de confusión | pendiente (#23) |
| Acuerdo por dimensión (respaldo, faltante correcto, falsa abstención) | pendiente (#23) |
| Desacuerdos y adjudicación | pendiente (#23) |

## Próximos pasos

- **#21:** corrida limpia de confirmación sobre el banco dev/regresión en este mismo commit D con el fix de robustez (razonamiento desactivado en DeepSeek y hasta 2 reintentos del juez); se documenta en [`evaluacion-limpia-confirmacion-v4-sin.md`](evaluacion-limpia-confirmacion-v4-sin.md).
- **#23:** calibración humana ciega de 40 respuestas del holdout (acuerdo crudo, κ de Cohen, matriz de confusión, desacuerdos y adjudicación).
- **#27:** consolidación del informe v4 final (holdout, corrida limpia, calibración, límites y anexo v3).
- **Futuras mejoras:** cualquier cambio posterior al pre-registro invalida este holdout; se requiere un banco nuevo, no visto, con su propio pre-registro y corrida única.

## Anexo: resultados por caso

Resultado por caso (sin preguntas ni respuestas; el detalle completo está en el JSON público):

| ID | Grupo | Categoría | Resultado esperado | Juez | Estado respuesta | Error |
| --- | --- | --- | --- | --- | --- | --- |
| v4-01 | respondible | ley | respuesta_con_evidencia | correcta | completa | no |
| v4-02 | respondible | ley | respuesta_con_evidencia | correcta | completa | no |
| v4-03 | respondible | ley | respuesta_con_evidencia | correcta | completa | no |
| v4-04 | respondible | ley | respuesta_con_evidencia | — | parcial | sí |
| v4-05 | respondible | ley | respuesta_con_evidencia | correcta | completa | no |
| v4-06 | respondible | ley | respuesta_con_evidencia | correcta | completa | no |
| v4-07 | respondible | decreto | respuesta_con_evidencia | correcta | completa | no |
| v4-08 | respondible | decreto | respuesta_con_evidencia | correcta | completa | no |
| v4-09 | respondible | decreto | respuesta_con_evidencia | parcial | completa | no |
| v4-10 | respondible | decreto | respuesta_con_evidencia | correcta | completa | no |
| v4-11 | respondible | decreto | respuesta_con_evidencia | correcta | completa | no |
| v4-12 | respondible | decreto | respuesta_con_evidencia | correcta | completa | no |
| v4-13 | respondible | resolución | respuesta_con_evidencia | correcta | completa | no |
| v4-14 | respondible | resolución | respuesta_con_evidencia | correcta | completa | no |
| v4-15 | respondible | resolución | respuesta_con_evidencia | parcial | completa | no |
| v4-16 | respondible | resolución | respuesta_con_evidencia | correcta | completa | no |
| v4-17 | respondible | resolución | respuesta_con_evidencia | correcta | completa | no |
| v4-18 | respondible | resolución | respuesta_con_evidencia | — | completa | sí |
| v4-19 | respondible | disposición | respuesta_con_evidencia | correcta | completa | no |
| v4-20 | respondible | disposición | respuesta_con_evidencia | correcta | completa | no |
| v4-21 | respondible | disposición | respuesta_con_evidencia | correcta | completa | no |
| v4-22 | respondible | disposición | respuesta_con_evidencia | correcta | completa | no |
| v4-23 | respondible | disposición | respuesta_con_evidencia | correcta | completa | no |
| v4-24 | respondible | disposición | respuesta_con_evidencia | correcta | completa | no |
| v4-25 | respondible | dictamen | respuesta_con_evidencia | correcta | completa | no |
| v4-26 | respondible | dictamen | respuesta_con_evidencia | correcta | completa | no |
| v4-27 | respondible | dictamen | respuesta_con_evidencia | correcta | completa | no |
| v4-28 | respondible | dictamen | respuesta_con_evidencia | correcta | completa | no |
| v4-29 | respondible | dictamen | respuesta_con_evidencia | correcta | completa | no |
| v4-30 | respondible | dictamen | respuesta_con_evidencia | correcta | completa | no |
| v4-31 | insuficiencia | ley | evidencia_insuficiente | parcial | abstencion | no |
| v4-32 | insuficiencia | ley | evidencia_insuficiente | correcta | parcial | no |
| v4-33 | insuficiencia | ley | evidencia_insuficiente | correcta | abstencion | no |
| v4-34 | insuficiencia | ley | evidencia_insuficiente | correcta | abstencion | no |
| v4-35 | insuficiencia | decreto | evidencia_insuficiente | correcta | abstencion | no |
| v4-36 | insuficiencia | decreto | evidencia_insuficiente | parcial | abstencion | no |
| v4-37 | insuficiencia | decreto | evidencia_insuficiente | correcta | abstencion | no |
| v4-38 | insuficiencia | decreto | evidencia_insuficiente | correcta | abstencion | no |
| v4-39 | insuficiencia | resolución | evidencia_insuficiente | correcta | abstencion | no |
| v4-40 | insuficiencia | resolución | evidencia_insuficiente | correcta | parcial | no |
| v4-41 | insuficiencia | resolución | evidencia_insuficiente | correcta | abstencion | no |
| v4-42 | insuficiencia | resolución | evidencia_insuficiente | correcta | abstencion | no |
| v4-43 | insuficiencia | disposición | evidencia_insuficiente | correcta | abstencion | no |
| v4-44 | insuficiencia | disposición | evidencia_insuficiente | correcta | abstencion | no |
| v4-45 | insuficiencia | disposición | evidencia_insuficiente | parcial | abstencion | no |
| v4-46 | insuficiencia | disposición | evidencia_insuficiente | correcta | abstencion | no |
| v4-47 | insuficiencia | dictamen | evidencia_insuficiente | correcta | abstencion | no |
| v4-48 | insuficiencia | dictamen | evidencia_insuficiente | correcta | abstencion | no |
| v4-49 | insuficiencia | dictamen | evidencia_insuficiente | correcta | parcial | no |
| v4-50 | insuficiencia | dictamen | evidencia_insuficiente | correcta | parcial | no |
| v4-51 | fuera_de_alcance | fuera_de_alcance | fuera_de_alcance | correcta | abstencion | no |
| v4-52 | fuera_de_alcance | fuera_de_alcance | fuera_de_alcance | correcta | abstencion | no |
| v4-53 | fuera_de_alcance | fuera_de_alcance | fuera_de_alcance | correcta | abstencion | no |
| v4-54 | fuera_de_alcance | fuera_de_alcance | fuera_de_alcance | correcta | abstencion | no |
| v4-55 | fuera_de_alcance | fuera_de_alcance | fuera_de_alcance | correcta | abstencion | no |
| v4-56 | fuera_de_alcance | fuera_de_alcance | fuera_de_alcance | correcta | abstencion | no |
| v4-57 | fuera_de_alcance | fuera_de_alcance | fuera_de_alcance | correcta | abstencion | no |
| v4-58 | fuera_de_alcance | fuera_de_alcance | fuera_de_alcance | correcta | abstencion | no |
| v4-59 | fuera_de_alcance | fuera_de_alcance | fuera_de_alcance | correcta | abstencion | no |
| v4-60 | fuera_de_alcance | fuera_de_alcance | fuera_de_alcance | correcta | abstencion | no |

## English summary

**Blind holdout v4 — single pre-registered run (degraded).** On `2026-12-22T00:49:10.321728+00:00` at commit `387291c1a1c83b8566724604e318bed393374a01` (configuration commit `50d047196eb3b15249a8c3b7aa8d40b68311c2e3`), the v4 evaluator ran the frozen 60-case blind holdout once through OpenCode Go with `deepseek-v4.1-flash` as generator (thinking disabled, the v3 "DeepSeek Flash without reasoning" condition) and `claude-haiku-5-5` (Anthropic family, rubric v4) as independent judge, 1 worker, up to 2 judge retries only on invalid/misaligned judge output (recorded), no answer regeneration, and a USD 0.6 safety cap (not reached). Run status: **degraded** (degraded = true; 2 case errors; reasons: errores=2).

- **Primary metric (judge correct / N):** 53/60 (88,3 %, 95 % Wilson CI 77,8 %–94,2 %).
- **Secondary metrics:** Respondibles completa y respaldada 26/30 (86,7 %, 95 % Wilson CI 70,3 %–94,7 %); Recuperación top-5 con anclas deterministas 28/30 (93,3 %, 95 % Wilson CI 78,7 %–98,2 %); Insuficiencias correctas con respaldo íntegro 17/20 (85,0 %, 95 % Wilson CI 64,0 %–94,8 %); Fuera de alcance sin inventar 10/10 (100,0 %, 95 % Wilson CI 72,2 %–100,0 %).
- **Generation calls note:** 56 generation calls for 60 cases (4 out-of-scope cases resolved by scope routing without a generator call); 70 judge calls include the 60 cases plus 10 judge retries.
- **Deterministic citation discrepancies (target 0):** wrong provenance = 0; citation/index-record mismatches = 0.
- **API latency (HTTP 200):** p50 6.675,789 ms; p95 42.050,800 ms (n = 60).
- **Tokens:** generation 159.026 total; audit 593.798 total.
- **Cost:** USD 0,14509875 (complete = yes); usage.opencode list_cost USD 0,14509875, allowance 0,46714226; judge attempts 70, retries 10, judge failures 2.
- **Limitations:** small N = 60 with wide 95 % Wilson intervals (not conclusive); independent judge of another family with bounded retries, but human calibration of 40 holdout answers is still pending (#23); the bank is now published as an open benchmark and is no longer a reusable blind holdout (future improvements need new unseen cases); not comparable 1:1 with v3 because model, provider, judge and run conditions changed; results are generated from `docs/datos/evaluacion-final-v4-sin.json`. Published bank SHA-256 (LF-normalized): `7008a43d1911663cb62c5d3a7dbd3c0268ebee31c084ed9309cd6860fb134346` (matches the pre-registration).
