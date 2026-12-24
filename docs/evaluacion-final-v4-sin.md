# Evaluación final v4 — Holdout ciego, corridas limpias y tool-use MCP del RAG del SIN

> **Informe v4 consolidado (ticket #27).** Reúne la **corrida única** del holdout ciego v4 (60 casos, issue #20), las **dos corridas del perfil limpio** sobre el banco dev/regresión expuesto (issues #21, primera degradada y confirmación), la **evaluación de tool-use del MCP** (issue #24), la **calibración ciega (#23)** y el **anexo de robustez v3**. Los informes detallados de cada corrida se conservan enlazados abajo; las tablas de este informe salen de los JSON publicados en `docs/datos/` (sin números transcritos a mano).

## Resumen v4 consolidado

| Medición | Estado | N | Métrica primaria | Costo (list_cost) | Informe detallado y JSON |
| --- | --- | ---: | --- | ---: | --- |
| Holdout ciego v4 (corrida única pre-registrada) | **degradada** (errores=2) | 60 | 53/60 (88,3 %; IC 95 % 77,8 %–94,2 %) | USD 0,145099 | Este informe · [`evaluacion-final-v4-sin.json`](datos/evaluacion-final-v4-sin.json) |
| Primera corrida limpia v4 (dev/regresión, commit `bf9c5d9`) | **degradada** (errores=16; fallos_proveedor=16) | 140 | 119/140 (85,0 %; IC 95 % 78,2 %–90,0 %) | USD 0,264028 | [`evaluacion-limpia-v4-sin.md`](evaluacion-limpia-v4-sin.md) · [`JSON`](datos/evaluacion-limpia-v4-sin.json) |
| Corrida limpia de confirmación v4 (dev/regresión, commit `387291c`) | **degradada** (errores=2) | 140 | 132/140 (94,3 %; IC 95 % 89,1 %–97,1 %) | USD 0,315635 | [`evaluacion-limpia-confirmacion-v4-sin.md`](evaluacion-limpia-confirmacion-v4-sin.md) · [`JSON`](datos/evaluacion-limpia-confirmacion-v4-sin.json) |
| Tool-use de `rag-sin-mcp` (banco `mcp-v1`, 2 modelos) | completa (1 corrida por modelo) | 26 tareas | Éxito 22/26 = 84,6 % / Éxito 22/26 = 84,6 % | deepseek USD 0,053249 · claude USD 0,032873 (combinado) | [`evaluacion-mcp-sin.md`](evaluacion-mcp-sin.md) · [`JSON`](datos/evaluacion-mcp-sin.json) |

| Calibración con agente externo (40 respuestas, #23; no humana) | **completa** | 40 (39 pares) | Acuerdo crudo 33/39 = 84,6 % (IC 95 % 70,3 %–92,8 %); κ de Cohen 0,110 | — | [`calibracion-humana-v4-sin.md`](calibracion-humana-v4-sin.md) · [`JSON`](datos/calibracion-humana-v4-sin.json) |

**Lectura en una frase:** con un holdout ciego pre-registrado, un juez de otra familia y errores contados en N, la métrica primaria quedó en 53/60 (88,3 %) y la corrida terminó degradada por 2 fallos finales del juez; la confirmación sobre el banco expuesto dio 132/140 (94,3 %), también degradada por 2 fallos finales del juez; ninguna corrida cumplió el criterio de 0 errores. La calibración #23 la hizo un agente externo (no una persona): acuerdo crudo 84,6 % (33/39), κ de Cohen 0,110.

## Holdout ciego v4 (corrida única)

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
- **Tarifas efectivas verificadas (registradas en el reporte):** fuente `usage.opencode.list_cost verificado 2026-12-21`, fecha `2026-12-21`; `deepseek-v4.1-flash` USD 0,15/M entrada y USD 0,60/M salida; `claude-haiku-5-5` USD 0,10/M entrada y USD 0,50/M salida.

## Condiciones de la corrida

- **Fecha UTC real (inicio):** `2026-12-22T00:49:10.321728+00:00`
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
- **Comando ejecutado:** `python -X utf8 scripts/evaluar_respuestas_sin.py --holdout-v4 <ruta-privada>/banco-holdout-v4.json --preregistro docs/evaluacion-bancos/preregistro-v4.json --output .data/cierre-sin/holdout-v4.json --workers 1` con `SIN_PROVIDER=opencode_go`, `SIN_GENERATION_MODEL=deepseek-v4.1-flash`, `SIN_JUDGE_MODEL=claude-haiku-5-5`, `HF_HUB_OFFLINE=1`, `SIN_BUDGET_MAX_USD=0.6` y `SIN_OPENCODE_SESSION=rag-sin-holdout-v4-20261222`.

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
| v4-06 | 2 | 2 | — | intento 1: error (Auditoría desalineada: la auditoría omitió o desalineó afirmaciones o citas), finish=stop, tokens_salida=773; intento 2: ok, finish=stop, tokens_salida=1104 |
| v4-07 | 3 | 3 | — | intento 1: error (Auditoría desalineada: la auditoría omitió o desalineó afirmaciones o citas), finish=stop, tokens_salida=1773; intento 2: error (OpenCode Go devolvió una auditoría con formato inesperado), finish=stop, tokens_salida=1296; intento 3: ok, finish=stop, tokens_salida=1818 |
| v4-10 | 2 | 2 | — | intento 1: error (OpenCode Go devolvió un formato inesperado), finish=stop, tokens_salida=1321; intento 2: ok, finish=stop, tokens_salida=1545 |
| v4-18 | 3 | 3 | El juez no produjo una auditoría válida tras 3 intento(s): intento 1: OpenCode Go devolvió una auditoría con formato inesperado; intento 2: OpenCode Go devolvió un formato inesperado; intento 3: OpenCode Go devolvió un formato inesperado | intento 1: error (OpenCode Go devolvió una auditoría con formato inesperado), finish=stop, tokens_salida=1453; intento 2: error (OpenCode Go devolvió un formato inesperado), finish=stop, tokens_salida=1663; intento 3: error (OpenCode Go devolvió un formato inesperado), finish=stop, tokens_salida=2099 |
| v4-25 | 2 | 2 | — | intento 1: error (OpenCode Go devolvió un formato inesperado), finish=stop, tokens_salida=3268; intento 2: ok, finish=stop, tokens_salida=2549 |

## Latencia, tokens, costo y usage.opencode

- **Latencia API (HTTP 200):** p50 = 6.675,8 ms; p95 = 42.050,8 ms; n = 60 llamadas medidas.
- **Tokens de generación:** total = 159.026 (entrada = 149.608, salida = 9.418); promedio por caso = 2.650,4; llamadas = 56.
- **Tokens de auditoría:** total = 593.798 (entrada = 509.137, salida = 84.661); promedio por caso = 9.896,6; llamadas = 70.
- **Costo total:** USD 0,145098750 (completo=True); llamadas = 126; llamadas sin costo = 0; cota inferior = no.
- **Fallos de proveedor (informativo):** total = 12 (generación 0, auditoría 12).
- **Fallos de transporte:** total = 0 (generación 0, auditoría 0).
- **Fallos de formato de auditoría (no transporte):** 12.
- **Llamadas:** totales = 126; con usage = 126; sin usage = 0; con costo = 126; sin costo = 0.
- **Juez:** intentos = 70; reintentos = 10; fallos = 2.
- **Tasa de error:** 3,3 % (2/60); IC 95 % de Wilson: 0,9 %–11,4 %.
- **Discrepancias deterministas de citas (objetivo 0):** procedencia incorrecta = 0; citas incorrectas contra el índice = 0.
- **usage.opencode agregado (campos del JSON):** list_cost = 0,145098750; allowance = 0,467142260; tokens entrada = 0; tokens salida = 0; llamadas con usage.opencode = 126.
- **usage.opencode crudo por llamada (agregado desde `usage.opencode.tokens`):** llamadas con usage.opencode = 126; list_cost = 0,145098750; allowance = 0,467142260; input = 149.888; output = 94.079 (reasoning = 48.107); cache_read = 11.428; cache_write_5m = 497.429; cache_write_1h = 0; billing_source = {"go-plus": 126}. _Los campos planos `tokens_entrada/salida/total` del resumen JSON quedan en 0 cuando OpenCode Go anida los tokens en `usage.opencode.tokens`; los totales de la tabla por etapa provienen de `usage` por llamada._

### Costo y tokens por etapa (calculado desde las llamadas del JSON)

| Etapa | Llamadas | Tokens entrada | Tokens salida | Tokens total | Promedio tokens/caso | Costo USD | Costo/llamada | Modelos devueltos |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Generación | 56 | 149.608 | 9.418 | 159.026 | 2.650,4 | USD 0,04044720 | USD 0,00072227 | deepseek-v4.1-flash |
| Auditoría | 70 | 509.137 | 84.661 | 593.798 | 9.896,6 | USD 0,10465155 | USD 0,00149502 | claude-haiku-5-5 |
| Total | 126 | 658.745 | 94.079 | 752.824 | 12.547,1 | USD 0,14509875 | USD 0,00115158 | claude-haiku-5-5, deepseek-v4.1-flash |

### Costo por grupo y etapa (calculado desde las llamadas del JSON)

| Grupo | Etapa | Llamadas | Tokens total | Costo USD | list_cost USD |
| --- | --- | ---: | ---: | ---: | ---: |
| respondible | auditoria | 40 | 414.829 | USD 0,0727591 | USD 0,0727591 |
| respondible | generacion | 30 | 87.773 | USD 0,0157368 | USD 0,0157368 |
| insuficiencia | auditoria | 20 | 150.389 | USD 0,0266499 | USD 0,0266499 |
| insuficiencia | generacion | 20 | 57.581 | USD 0,0204738 | USD 0,0204738 |
| fuera_de_alcance | auditoria | 10 | 28.580 | USD 0,0052425 | USD 0,0052425 |
| fuera_de_alcance | generacion | 6 | 13.672 | USD 0,0042366 | USD 0,0042366 |

_Las 56 llamadas de generación corresponden a 60 casos: 4 casos (v4-51, v4-52, v4-53, v4-54) se resolvieron por enrutamiento de alcance sin llamar al generador. Las 70 llamadas de auditoría incluyen los 60 casos más 10 reintentos del juez._

## Límites explícitos

- **Muestra pequeña:** N = 60 con IC 95 % de Wilson (z = 1,959964). El intervalo es amplio y el resultado no es concluyente; un ámbito con N = 0 se informa como «—» sin inventar proporción.
- **Holdout ciego de corrida única:** el banco se congeló contra la instantánea documental cerrada `corpus-cierre-sin.json.gz` sin ejecutar recuperación ni generación (ver pre-registro y su declaración de ceguera). La corrida se ejecutó una sola vez; el resultado es inmutable.
- **Juez independiente de otra familia:** la auditoría semántica la hace `claude-haiku-5-5` (familia Anthropic) con rúbrica v4 y prompt propios, separado del generador `deepseek-v4.1-flash` (familia DeepSeek). Los reintentos acotados del juez (hasta 2, solo ante salida inválida o desalineada, con nota de corrección en el mensaje `user`) quedaron registrados arriba. La calibración #23 la hizo un agente externo (no una persona): acuerdo crudo 84,6 % (33/39), κ de Cohen 0,110.
- **Enmienda de protocolo del holdout (21/12/2026):** la especificación original fijaba 0 reintentos del juez en el holdout; antes de la corrida única el orquestador registró `reintentos_juez: 2` en el pre-registro (commit `387291c`) para no confundir errores de formato del instrumento con errores del sistema, sin regenerar nunca la respuesta evaluada. La enmienda fue **ratificada formalmente por el owner el 23/12/2026** (ADR 0010).
- **Controles deterministas separados:** procedencia de pasajes y correspondencia exacta de cada cita con el registro físico de Qdrant se verifican de forma determinista y se informan aparte del juez semántico.
- **Banco ahora publicado:** tras esta corrida única el banco v4 se publica como **benchmark abierto** en `docs/evaluacion-bancos/`. Ya **no es un holdout reutilizable ni ciego**; cualquier mejora futura del sistema necesita casos nuevos no vistos y un nuevo pre-registro. Las mediciones posteriores sobre este banco son comparaciones expuestas.
- **Condiciones del proveedor:** OpenCode Go con `deepseek-v4.1-flash` (razonamiento desactivado mediante `thinking: disabled`, condición heredada de v3 y documentada en el addendum del ADR 0010) y `claude-haiku-5-5`; workers = 1; sin reanudación; tope de seguridad de USD 0,6 no alcanzado. La latencia y el costo corresponden a este entorno, red y fecha.
- **No comparabilidad con v3:** v3 usó DeepSeek directo (`deepseek-flash`) con auto-juicio del mismo modelo y en condiciones degradadas (144 intentos fallidos, 142 llamadas sin uso, pausas y reanudaciones, y costo como cota inferior). v4 cambia modelo, proveedor, juez y condiciones; las diferencias no deben leerse como mejora o empeoramiento atribuible a un solo factor.
- **Checkpoint humano de #19:** el banco se redactó en forma agéntica bajo aprobación del owner («dale», 21/12/2026), sin una firma separada previa del checkpoint humano; el owner ratificó la autoría agéntica el 23/12/2026. Se deja constancia explícita.
- **Arranque en frío <10 min:** el tiempo de `docker compose up` no se volvió a medir en la Fase B; el CI existente verifica el smoke del inventario de 61 documentos. Queda como verificación pendiente.
- **Trazabilidad de las tablas:** las tablas se generan desde `docs/datos/evaluacion-final-v4-sin.json`; los números no se transcriben a mano.

## Corridas limpias sobre el banco dev/regresión (perfil `limpio`)

El perfil `limpio` corre el banco **dev/regresión expuesto** de 140 casos (80 regresiones históricas, 40 respondibles v2 y 20 insuficiencias v3) con `deepseek-v4.1-flash` generando y `claude-haiku-5-5` auditando, sin reanudación. Se considera **válido** solo si termina con 0 errores por caso, 0 fallos de generación, 0 fallos de transporte y 100 % de llamadas con uso y costo. **Ninguna de las dos corridas publicadas cumplió el criterio de 0 errores:** ambas se informan como **degradadas** y sus cifras no se presentan como condiciones normales. Los informes detallados son [`evaluacion-limpia-v4-sin.md`](evaluacion-limpia-v4-sin.md) (primera corrida) y [`evaluacion-limpia-confirmacion-v4-sin.md`](evaluacion-limpia-confirmacion-v4-sin.md) (confirmación).

| Dato | Primera corrida degradada (commit `bf9c5d9`) | Confirmación (commit `387291c`) |
| --- | --- | --- |
| Fecha UTC (inicio) | `2026-12-21T23:39:48.109570+00:00` | `2026-12-22T01:10:43.401432+00:00` |
| Reintentos del juez | 0 | 2 |
| Workers | 2 | 2 |
| Estado | **degradada** (`errores=16`; `fallos_proveedor=16`) | **degradada** (`errores=2`) |
| Errores por caso | 0/140 (11,4 %; IC 95 % 7,2 %–17,8 %) | 0/140 (1,4 %; IC 95 % 0,4 %–5,1 %) |
| Métrica primaria (juez correcta) | 119/140 (85,0 %; IC 95 % 78,2 %–90,0 %) | 132/140 (94,3 %; IC 95 % 89,1 %–97,1 %) |
| Respondibles completa y respaldada | 95/120 (79,2 %; IC 95 % 71,1 %–85,5 %) | 108/120 (90,0 %; IC 95 % 83,3 %–94,2 %) |
| Recuperación top-5 con anclas deterministas | 110/120 (91,7 %; IC 95 % 85,3 %–95,4 %) | 114/120 (95,0 %; IC 95 % 89,5 %–97,7 %) |
| Insuficiencias correctas con respaldo íntegro | 17/20 (85,0 %; IC 95 % 64,0 %–94,8 %) | 20/20 (100,0 %; IC 95 % 83,9 %–100,0 %) |
| Latencia API p50 / p95 (HTTP 200) | 14.560,6 ms / 49.532,7 ms (n=135) | 7.161,2 ms / 43.975,3 ms (n=140) |
| Tokens de generación / auditoría (total) | 429.979 / 1.010.877 | 358.017 / 1.258.128 |
| Llamadas totales; con usage; con costo | 275; 275; 275 | 300; 300; 300 |
| Juez: intentos / reintentos / fallos finales | 135 / 0 / 11 | 160 / 20 / 2 |
| Fallos de generación / transporte | 5 / no agregado en el JSON previo | 0 / 0 |
| Costo total (`usage.opencode.list_cost`) | USD 0,2640282 (completo) | USD 0,31563518 (completo) |
| Discrepancias deterministas de citas | procedencia 0; índice 0 | procedencia 0; índice 0 |

**Diagnóstico de la degradación:**

- **Primera corrida (`bf9c5d9`):** sin `thinking: disabled` para `deepseek-v4.1-flash` (el razonamiento activo consumió `max_tokens = 2000` y truncó 5 generaciones con `finish_reason = length`, que la API devolvió como HTTP 502) y sin reintentos del juez (`reintentos_juez = 0`): 9 fallos de formato/JSON y 2 desalineaciones (11 auditorías inválidas o desalineadas, todas marcadas como error; `fallos_proveedor` total = 16). No se repitió a ciegas: la tasa de error del 11,4 % era sistemática de esa configuración.

- **Confirmación (`387291c`):** tras desactivar el razonamiento en DeepSeek y permitir hasta 2 reintentos del juez solo ante salida inválida o desalineada (la respuesta evaluada nunca se regenera; cada intento queda en `auditor[]`). Bajó a 2 errores finales del juez tras 3 intentos cada uno (`sin-judicial-15`, `presupuesto-05`), con 0 fallos de generación, 0 fallos de transporte, 300/300 llamadas con uso y costo y 22 fallos de auditoría por formato o desalineación resueltos o agotados (17 de formato/JSON y 5 desalineaciones, marcados como error en `auditor[]`). Los 6 casos restantes juzgados `parcial` fueron `ampliada-07`, `v2-16`, `v2-30`, `v2-49`, `v2-52` y `v2-53`.

- **Lectura honesta:** el cambio entre ambas corridas combina dos modificaciones (razonamiento desactivado y reintentos acotados del juez) y no permite separar sus contribuciones. La confirmación se acerca a condiciones normales (p50 7,2 s, costo completo), pero **no cumple** el criterio de 0 errores y se publica como degradada. Sus cifras no se mezclan con el holdout ni con la v3.

## Evaluación de tool-use de `rag-sin-mcp`

El banco `mcp-v1` contiene 26 tareas congeladas (6 búsquedas filtradas, 5 obtenciones de pasaje, 5 respuestas con citas, 4 insuficiencias, 3 fuera de alcance y 3 recuperaciones de error; SHA-256 `a9d64b1d41a5133f159f9dc7a876075acd5a52c1bb7ba690480453c67a99da51`) y se publicó como benchmark abierto después de las corridas. La corrida vigente (commit `dcd4880`, `2026-12-22T02:12:06Z`, OpenCode Go, sin reintentos de tarea) evaluó a `deepseek-v4.1-flash` y `claude-haiku-5-5` como modelos agentes sobre el servidor MCP por stdio con el índice `sin_portafolio_recuperacion`. El informe completo, tablas por categoría y ejemplos de trayectorias están en [`evaluacion-mcp-sin.md`](evaluacion-mcp-sin.md) y el detalle por tarea en [`docs/datos/evaluacion-mcp-sin.json`](datos/evaluacion-mcp-sin.json).

| Modelo agente | N | Selección de herramienta | Validez de argumentos | Éxito de tarea | Tasa de error | Latencia p50 / p95 (ms) | Costo agente + servidor = combinado (USD) |
| --- | ---: | --- | --- | --- | --- | --- | ---: |
| `deepseek-v4.1-flash` | 26 | 23/26 (88,5 %; IC 95 % 71,0 %–96,0 %) | 24/26 (92,3 %; IC 95 % 75,9 %–97,9 %) | 22/26 (84,6 %; IC 95 % 66,5 %–93,8 %) | 2/26 (7,7 %; IC 95 % 2,1 %–24,1 %) | 13.162,5 / 40.793,5 | 0,048756 + — = 0,053249 |
| `claude-haiku-5-5` | 26 | 22/26 (84,6 %; IC 95 % 66,5 %–93,8 %) | 22/26 (84,6 %; IC 95 % 66,5 %–93,8 %) | 22/26 (84,6 %; IC 95 % 66,5 %–93,8 %) | 2/26 (7,7 %; IC 95 % 2,1 %–24,1 %) | 9.314,4 / 26.228,8 | 0,028394 + — = 0,032873 |

- **Dónde se separan:** en `insuficiencia` `deepseek-v4.1-flash` hizo 2/4 y `claude-haiku-5-5` 0/4; en `recuperacion_error`, 1/3 frente a 3/3. En `busqueda_filtrada` (6/6), `obtener_pasaje` (5/5), `responder_con_citas` (5/5) y `fuera_de_alcance` (3/3) ambos hicieron 100 %. La selección de herramienta de DeepSeek fue 23/26 y la de Claude 22/26; el prompt de sistema del agente y los topes quedaron congelados en el JSON.

- **Errores:** DeepSeek tuvo 2 errores de herramienta esperados (ids inexistentes en tareas de recuperación de error) y 0 de modelo; Claude tuvo 2 de herramienta y 1 de modelo (`finish_reason=length` en una llamada, tarea igual exitosa); 0 de proveedor, protocolo o tope.

- **Corrida preliminar (anexo):** en el commit `7c791bd` el arnés enviaba `name` en los mensajes `role=tool` y la traducción Anthropic de OpenCode Go respondió HTTP 400 en 23/26 tareas de `claude-haiku-5-5`, que quedó con 3/26 de éxito (11,5 %) y costo como cota inferior. Se corrigió en `dcd4880` sin cambiar el banco ni las reglas; la preliminar se conserva en [`evaluacion-mcp-sin-preliminar.md`](evaluacion-mcp-sin-preliminar.md).

- **Límites:** N = 26 tareas de un solo turno, una corrida por modelo y sin reintentos; los IC de Wilson son anchos y no concluyentes. Las reglas son deterministas (selección, argumentos, resultados estructurados y términos de faltante/abstención) y no sustituyen un juicio semántico de la calidad de la respuesta. El banco está publicado y ya no es un holdout.

## Calibración ciega con agente externo (acuerdo juez–agente, #23)

> **No es calibración humana.** La planilla ciega de 40 respuestas la completó un **agente externo (modelo OpenAI)** que recibió solo el paquete ciego (muestra, rúbrica, instructivo y planilla) y no accedió al repositorio ni a los veredictos automáticos. Los campos JSON conservan los nombres `veredicto_humano` y `humano_correcta` por compatibilidad; aquí se leen como evaluador externo.

El paquete HITL real está en [`docs/calibracion-humana-v4/`](calibracion-humana-v4/) (manifiesto `n = 40`, semilla `20261221`, fecha UTC `2026-12-22T01:46:14Z`). La planilla completada, la adjudicación y el análisis están versionados; el resultado es acuerdo juez–evaluador y no es validación concluyente.

| Métrica de calibración juez–evaluador externo | Valor |
| --- | --- |
| Respuestas calificadas por el evaluador externo (N) | 40 |
| Pares evaluador externo–juez | 39 (sin veredicto del juez: 1) |
| Acuerdo crudo | 84,6 % (33/39) |
| IC 95 % de Wilson del acuerdo crudo | 70,3 %–92,8 % |
| κ de Cohen (3 clases, no ponderado) | 0,110 |
| Acuerdo esperado por azar (pe) | 82,7 % |
| Tasa de «correcta» — Evaluador externo | 38/40 (95,0 %; IC 95 % 83,5 %–98,6 %) |
| Tasa de «correcta» — Juez | 34/39 (87,2 %; IC 95 % 73,3 %–94,4 %) |
| Acuerdo en `respaldo_afirmaciones` | 21/21 = 100,0 % |
| Acuerdo en `faltante_correcto` | 25/39 = 64,1 % |
| Acuerdo en `falsa_abstencion` | 39/39 = 100,0 % |
| Desacuerdos | 6 |
| Adjudicación | 6 decisiones finales; 0 pendientes; resumen adjudicado: acuerdo crudo 84,6 %, κ de Cohen 0,110 |

- **Lectura honesta:** acuerdo crudo 84,6 % (33/39), κ de Cohen 0,110 y acuerdo esperado por azar 82,7 %. Es acuerdo juez–evaluador externo, no calibración humana y no demuestra que el juez coincida con un estándar humano.

## Próximos pasos

- **#23 (cerrada con agente externo, no humana):** planilla ciega completada por **agente externo (modelo OpenAI)**; acuerdo juez–evaluador 84,6 % crudo (33/39), κ de Cohen 0,110 y 6 desacuerdos (0 pendientes). No es calibración humana ni valida al juez contra un estándar humano.

- **Video de 2 minutos:** video v4 publicado en el repo ([`rag-sin-v4-demo-2min.mp4`](rag-sin-v4-demo-2min.mp4)) y adjunto a la release `v4.0.0`; [SRT](rag-sin-v4-demo-2min.srt), [guion](demostracion-v4-sin.md) y [portada](rag-sin-v4-poster.png). El video `docs/demo-sin.webm` se conserva como demo de producto v3.

- **Release v4.0.0:** publicada el 22/12/2026 (tag y release de GitHub sobre `main`); notas en [`release-notes-v4.0.0.md`](release-notes-v4.0.0.md).

- **Publicación:** `rag-sin` y `rag-sin-mcp` 0.1.0 están publicados en PyPI, la imagen `rag-sin-mcp` en GHCR, el servidor en el MCP Registry oficial y la ficha en Glama; los listados en Cline Marketplace y awesome-mcp-servers están en revisión. La página estática (`site/`) y la demo read-only (`compose.public.yaml`) siguen deploy-ready sin activar por decisión del owner (23/12/2026); el write-up ([ES](writeups/lo-que-aprendi-rompiendo-mi-eval.md) / [resumen EN](writeups/lo-que-aprendi-rompiendo-mi-eval-en.md)) es la versión versionada en el repo y su post de LinkedIn fue publicado por el owner el 23/12/2026 (sin publicación en Dev.to u otros canales).

- **Futuras mejoras:** cualquier cambio posterior al pre-registro invalida este holdout; se requiere un banco nuevo, no visto, con su propio pre-registro y corrida única. El banco v4 ya es un benchmark abierto.

## Anexo de robustez: corrida v3 degradada (referencia histórica)

> **Anexo separado.** Cifras tomadas de [`evaluacion-final-v3-sin.md`](evaluacion-final-v3-sin.md) y su [JSON histórico](datos/evaluacion-final-v3-sin.json). No se mezclan con las cifras v4 y no son comparables 1:1 con ellas: v3 usó DeepSeek directo (`deepseek-flash`) con auto-juicio del mismo modelo y condiciones degradadas.

| Dato de la corrida v3 degradada | Valor |
| --- | --- |
| Commit evaluado | `c7e21c816ca7eac57f769d1cd2af934a54041cee` |
| Modelo | `deepseek-flash` (DeepSeek directo; el mismo modelo genera y audita) |
| Fecha UTC | `2026-12-18T17:13:03.383747+00:00` |
| Casos | 140 (80 regresiones, 40 respondibles v2, 20 insuficiencias v3; dev/regresión expuesto) |
| Llamadas de proveedor | 424 |
| Intentos fallidos | 144 (17 HTTP 429, 15 HTTP 402, 110 HTTP 502 y 2 auditorías de esquema inválido) |
| Llamadas sin información de uso | 142 |
| Latencia API p50 / p95 | 5,634 s / 11,934 s (carga mixta y reanudaciones) |
| Costo variable registrado | USD 0,147073 como **cota inferior** (excluye llamadas sin uso; no es costo completo) |
| Resultados | 80/80 regresiones, 34/40 respondibles v2, 20/20 insuficiencias v3; auditoría 137 correctas / 2 parciales / 1 incorrecta |
| Condiciones | Límites del proveedor, agotamiento de saldo, pausas y reanudaciones; no es latencia normal de operación |

La corrida v3 se conserva como referencia histórica de robustez bajo fallos de proveedor.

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

## English summary (consolidated)

**Blind holdout v4 — single pre-registered run (degraded).** On `2026-12-22T00:49:10.321728+00:00` at commit `387291c1a1c83b8566724604e318bed393374a01` (configuration commit `50d047196eb3b15249a8c3b7aa8d40b68311c2e3`), the v4 evaluator ran the frozen 60-case blind holdout once through OpenCode Go with `deepseek-v4.1-flash` as generator (thinking disabled, the v3 "DeepSeek Flash without reasoning" condition) and `claude-haiku-5-5` (Anthropic family, rubric v4) as independent judge, 1 worker, up to 2 judge retries only on invalid/misaligned judge output (recorded), no answer regeneration, and a USD 0.6 safety cap (not reached). Run status: **degraded** (degraded = true; 2 case errors; reasons: errores=2).

- **Primary metric (judge correct / N):** 53/60 (88,3 %, 95 % Wilson CI 77,8 %–94,2 %).

- **Secondary metrics:** Respondibles completa y respaldada 26/30 (86,7 %, 95 % Wilson CI 70,3 %–94,7 %); Recuperación top-5 con anclas deterministas 28/30 (93,3 %, 95 % Wilson CI 78,7 %–98,2 %); Insuficiencias correctas con respaldo íntegro 17/20 (85,0 %, 95 % Wilson CI 64,0 %–94,8 %); Fuera de alcance sin inventar 10/10 (100,0 %, 95 % Wilson CI 72,2 %–100,0 %).

- **Generation calls note:** 56 generation calls for 60 cases (4 out-of-scope cases resolved by scope routing without a generator call); 70 judge calls include the 60 cases plus 10 judge retries.

- **Deterministic citation discrepancies (target 0):** wrong provenance = 0; citation/index-record mismatches = 0.

- **API latency (HTTP 200):** p50 6.675,8 ms; p95 42.050,8 ms (n = 60).

- **Tokens:** generation 159.026 total; audit 593.798 total.

- **Cost:** USD 0,14509875 (complete = yes); usage.opencode list_cost USD 0,14509875, allowance 0,46714226; judge attempts 70, retries 10, judge failures 2.

- **Limitations:** small N = 60 with wide 95 % Wilson intervals (not conclusive); independent judge of another family with bounded retries; calibration #23 is documented above with its evaluator and limits; the bank is now published as an open benchmark and is no longer a reusable blind holdout (future improvements need new unseen cases); not comparable 1:1 with v3 because model, provider, judge and run conditions changed; results are generated from `docs/datos/evaluacion-final-v4-sin.json`. Published bank SHA-256 (LF-normalized): `7008a43d1911663cb62c5d3a7dbd3c0268ebee31c084ed9309cd6860fb134346` (matches the pre-registration). Protocol amendment (2026-12-21): the original spec set 0 judge retries for the holdout; the orchestrator set `reintentos_juez: 2` in the pre-registration (commit `387291c`) for invalid/misaligned judge output only, never regenerating the evaluated answer; **ratified by the owner on 2026-12-23**. Human checkpoint #19 had no separate prior signature (agentic drafting under owner approval "dale"; agentic authorship ratified by the owner on 2026-12-23); the <10 min cold start of `docker compose up` was not re-measured in Phase B (CI verifies the 61-document inventory smoke).

**Clean-profile runs on the exposed dev/regression bank (both degraded).** The [first run](evaluacion-limpia-v4-sin.md) (commit `bf9c5d9`, no thinking disabled, 0 judge retries, 2 workers) ended degraded with 16/140 case errors (primary 119/140 (85,0 %, 95 % Wilson CI 78,2 %–90,0 %)), p50/p95 14.560,6 ms/49.532,7 ms and cost USD 0,2640282 (complete). The [confirmation run](evaluacion-limpia-confirmacion-v4-sin.md) (commit `387291c`, thinking disabled, up to 2 judge retries, 2 workers) ended degraded with 2/140 case errors (two judge format failures after 3 attempts: `sin-judicial-15`, `presupuesto-05`), 0 generation failures, 0 transport failures, 300/300 calls with usage and cost, primary 132/140 (94,3 %, 95 % Wilson CI 89,1 %–97,1 %), answerables complete & supported 108/120 (90,0 %, 95 % Wilson CI 83,3 %–94,2 %), top-5 114/120 (95,0 %, 95 % Wilson CI 89,5 %–97,7 %), insufficiencies 20/20 (100,0 %, 95 % Wilson CI 83,9 %–100,0 %), p50/p95 7.161,2 ms/43.975,3 ms and cost USD 0,31563518 (complete). Because a clean run is valid only with 0 case errors, 0 generation/transport failures and 100 % calls with usage and cost, neither run is presented as normal conditions; the two settings changed at once, so the difference is not attributable to a single factor.

**MCP tool-use evaluation (`rag-sin-mcp`, bank `mcp-v1`, N = 26, commit `dcd4880`).** `deepseek-v4.1-flash`: tool selection 23/26 (88,5 %), argument validity 24/26 (92,3 %), task success 22/26 (84,6 %, 95 % Wilson CI 66,5 %–93,8 %), error rate 2/26 (7,7 %), latency p50/p95 13.162,5 ms/40.793,5 ms, combined cost USD 0,053249. `claude-haiku-5-5`: tool selection 22/26 (84,6 %), argument validity 22/26 (84,6 %), task success 22/26 (84,6 %, 95 % Wilson CI 66,5 %–93,8 %), error rate 2/26 (7,7 %), latency p50/p95 9.314,4 ms/26.228,8 ms, combined cost USD 0,032873. Insufficiencies: 2/4 vs 0/4; error recovery: 1/3 vs 3/3; all other categories 100 % for both. The preliminary run (commit `7c791bd`) had a harness bug (tool messages included `name`; Anthropic translation returned HTTP 400 in 23/26 `claude-haiku-5-5` tasks, giving 3/26 success) and is kept as an annex in [`evaluacion-mcp-sin-preliminar.md`](evaluacion-mcp-sin-preliminar.md). See [`evaluacion-mcp-sin.md`](evaluacion-mcp-sin.md) for the full report.

**Calibration with an external agent (#23; not human calibration).** The blind sheet was completed by **agente externo (modelo OpenAI)**. Across 39 pairs with a judge verdict: raw agreement 33/39 = 84,6 % (95 % Wilson CI 70,3 %–92,8 %), Cohen's κ = 0,110; expected agreement by chance 82,7 %; 6 disagreements; 6 adjudicated, 0 pending. This is judge–external-agent agreement, not human calibration.

**Historical robustness annex (v3, not comparable 1:1).** Commit `c7e21c8`, `deepseek-flash` direct (same model generates and audits), 140 exposed dev/regression cases, 424 calls, 144 failed attempts, 142 calls without usage, p50/p95 5.634/11.934 s, cost USD 0,147073 as a lower bound, 80/80 regressions, 34/40 answerables v2, 20/20 insufficiencies, audit 137 correct / 2 partial / 1 incorrect. Kept separate from all v4 figures in [`evaluacion-final-v3-sin.md`](evaluacion-final-v3-sin.md).
