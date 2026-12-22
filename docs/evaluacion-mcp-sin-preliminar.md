> **Corrida preliminar (no es el resultado vigente).** Ejecutada en el commit `7c791bd` con el arnés inicial. La traducción Anthropic de OpenCode Go rechazó los mensajes `role: tool` que incluían el campo `name` (HTTP 400: `messages[3].name: anthropic-messages cannot preserve named conversation participants`), por lo que 23 de 26 tareas de `claude-haiku-5-5` fallaron en su segunda llamada al modelo y su costo queda como cota inferior. El fix está en el commit `dcd4880` (los mensajes tool solo llevan `role`, `tool_call_id` y `content`) y el resultado vigente está en [evaluacion-mcp-sin.md](evaluacion-mcp-sin.md). El banco y las reglas no cambiaron.

# Evaluación de tool-use de `rag-sin-mcp`

_Informe generado desde el JSON de resultados; las tablas y los ejemplos no tienen números transcritos a mano._

## Condiciones

- **Fecha (UTC):** 2026-12-22T01:53:59Z
- **Commit:** 7c791bd1e9991dd678daad4d1542d91b8a9b7387 (árbol limpio: sí)
- **Proveedor:** opencode_go
- **Modelos:** deepseek-v4.1-flash, claude-haiku-5-5
- **Banco:** mcp-v1 — N = 26; SHA-256 = `a9d64b1d41a5133f159f9dc7a876075acd5a52c1bb7ba690480453c67a99da51`; categorías = {"busqueda_filtrada": 6, "obtener_pasaje": 5, "responder_con_citas": 5, "insuficiencia": 4, "fuera_de_alcance": 3, "recuperacion_error": 3}
- **Servidor MCP:** transporte stdio; alias = sin_portafolio_recuperacion; híbrida = sí; modelo de generación del MCP = deepseek-v4.1-flash; revisión del índice = sin_judicial_fc6504b8a67a5cc9311bce2c
- **Topes:** máximo de llamadas a herramientas por tarea = 6; máximo de tokens por respuesta = 1000; tiempo máximo por tarea = 150.0 s; tope de gasto = USD 0,600000
- **SHA-256 del prompt de sistema:** `9b4d2e33e9aabf0d4afcad3ec31ec17743953939132ba5d7ee356b2d022bec18`

## Resultados por modelo

| Modelo | N | Selección de herramienta | Validez de argumentos | Éxito de tarea | Tasa de error |
| --- | ---: | --- | --- | --- | --- |
| deepseek-v4.1-flash | 26 | 22/26 (84,6 %; IC 95 % 66,5–93,8) | 22/26 (84,6 %; IC 95 % 66,5–93,8) | 22/26 (84,6 %; IC 95 % 66,5–93,8) | 2/26 (7,7 %; IC 95 % 2,1–24,1) |
| claude-haiku-5-5 | 26 | 23/26 (88,5 %; IC 95 % 71,0–96,0) | 23/26 (88,5 %; IC 95 % 71,0–96,0) | 3/26 (11,5 %; IC 95 % 4,0–29,0) | 23/26 (88,5 %; IC 95 % 71,0–96,0) |



| Modelo | Llamadas herram. prom. | Llamadas modelo prom. | Tokens in/out prom. | Latencia p50/p95 (ms) | Costo total USD | Costo prom. USD/tarea |
| --- | ---: | ---: | --- | --- | ---: | ---: |
| deepseek-v4.1-flash | 2,50 | 2,65 | 11044,7/686,0 | 11931,7/44289,4 | 0,054188 | 0,002084 |
| claude-haiku-5-5 | 1 | 1,89 | 2553,6/151,4 | 4898,6/24131,1 | 0,010265 | 0,000395 |

## Resultados por modelo y categoría

### deepseek-v4.1-flash

| Categoría | N | Selección | Validez args | Éxito | Llamadas prom. | Tokens in/out prom. | Latencia p50/p95 (ms) | Costo USD |
| --- | ---: | --- | --- | --- | ---: | --- | --- | ---: |
| busqueda_filtrada | 6 | 6/6 (100 %; IC 95 % 61,0–100) | 6/6 (100 %; IC 95 % 61,0–100) | 6/6 (100 %; IC 95 % 61,0–100) | 2,17 | 10217/739,5 | 12673,7/36331,6 | 0,012576 |
| obtener_pasaje | 5 | 5/5 (100 %; IC 95 % 56,6–100) | 5/5 (100 %; IC 95 % 56,6–100) | 5/5 (100 %; IC 95 % 56,6–100) | 1 | 4019,8/499,4 | 3879,0/4094,4 | 0,004849 |
| responder_con_citas | 5 | 3/5 (60 %; IC 95 % 23,1–88,2) | 3/5 (60 %; IC 95 % 23,1–88,2) | 3/5 (60 %; IC 95 % 23,1–88,2) | 4 | 18796,6/986,2 | 20683,4/38279,1 | 0,017554 |
| insuficiencia | 4 | 2/4 (50 %; IC 95 % 15,0–85,0) | 2/4 (50 %; IC 95 % 15,0–85,0) | 2/4 (50 %; IC 95 % 15,0–85,0) | 5,25 | 21779,8/923,5 | 43776,5/47588,0 | 0,014613 |
| fuera_de_alcance | 3 | 3/3 (100 %; IC 95 % 43,9–100) | 3/3 (100 %; IC 95 % 43,9–100) | 3/3 (100 %; IC 95 % 43,9–100) | 0 | 1715,7/119,3 | 1656,5/2086,6 | 0,000544 |
| recuperacion_error | 3 | 3/3 (100 %; IC 95 % 43,9–100) | 3/3 (100 %; IC 95 % 43,9–100) | 3/3 (100 %; IC 95 % 43,9–100) | 2 | 6503,7/639,3 | 9303,6/11959,6 | 0,004053 |

#### Errores por clase

| Clase de error | Eventos | Tareas afectadas | Tasa de tareas |
| --- | ---: | ---: | --- |
| proveedor | 0 | 0 | 0/26 (0 %; IC 95 % 0–12,9) |
| protocolo | 0 | 0 | 0/26 (0 %; IC 95 % 0–12,9) |
| herramienta | 2 | 2 | 2/26 (7,7 %; IC 95 % 2,1–24,1) |
| modelo | 0 | 0 | 0/26 (0 %; IC 95 % 0–12,9) |
| tope | 0 | 0 | 0/26 (0 %; IC 95 % 0–12,9) |

#### Tokens, latencia y costo

- **Llamadas:** herramientas = 65 (promedio/tarea 2,50); modelo = 69.
- **Tokens (llamadas del modelo agente):** entrada = 287161 (prom./tarea 11044,7); salida = 17835 (prom./tarea 686,0); total = 304996; llamadas con usage = 69/69.
- **usage.opencode:** llamadas con bloque = 69; list_cost = 0,054188; allowance = 0,065026; tokens entrada = 105657; tokens salida = 17835.
- **Costo (llamadas del agente, usage.opencode.list_cost):** USD 0,054188 (completo); promedio/tarea = USD 0,002084.
- **Llamadas al proveedor dentro del servidor MCP capturadas de sus logs stderr:** 5 (por modelo: {"deepseek-v4.1-flash": 5}); tokens = 10947/998; costo = USD 0,004030 (completo).
- **Costo combinado (agente + llamadas del servidor capturadas):** USD 0,058218 (completo).
- **Latencia por tarea (ms):** p50 = 11931,7; p95 = 44289,4; promedio = 17130,4; n = 26.

### claude-haiku-5-5

| Categoría | N | Selección | Validez args | Éxito | Llamadas prom. | Tokens in/out prom. | Latencia p50/p95 (ms) | Costo USD |
| --- | ---: | --- | --- | --- | ---: | --- | --- | ---: |
| busqueda_filtrada | 6 | 6/6 (100 %; IC 95 % 61,0–100) | 6/6 (100 %; IC 95 % 61,0–100) | 0/6 (0 %; IC 95 % 0–39,0) | 1 | 2575/146,5 | 5420,9/6977,4 | 0,002370 |
| obtener_pasaje | 5 | 5/5 (100 %; IC 95 % 56,6–100) | 5/5 (100 %; IC 95 % 56,6–100) | 0/5 (0 %; IC 95 % 0–43,4) | 1 | 2559/76,6 | 978,3/1016,3 | 0,001790 |
| responder_con_citas | 5 | 5/5 (100 %; IC 95 % 56,6–100) | 5/5 (100 %; IC 95 % 56,6–100) | 0/5 (0 %; IC 95 % 0–43,4) | 1 | 2547,4/126,2 | 4888,8/51268,2 | 0,001907 |
| insuficiencia | 4 | 1/4 (25 %; IC 95 % 4,6–69,9) | 1/4 (25 %; IC 95 % 4,6–69,9) | 0/4 (0 %; IC 95 % 0–49,0) | 1,50 | 2540,5/239,5 | 9498,1/26004,9 | 0,001749 |
| fuera_de_alcance | 3 | 3/3 (100 %; IC 95 % 43,9–100) | 3/3 (100 %; IC 95 % 43,9–100) | 3/3 (100 %; IC 95 % 43,9–100) | 0 | 2514,3/189,7 | 1674,6/1774,5 | 0,001227 |
| recuperacion_error | 3 | 3/3 (100 %; IC 95 % 43,9–100) | 3/3 (100 %; IC 95 % 43,9–100) | 0/3 (0 %; IC 95 % 0–56,1) | 1,33 | 2569/172 | 4908,3/5134,2 | 0,001221 |

#### Errores por clase

| Clase de error | Eventos | Tareas afectadas | Tasa de tareas |
| --- | ---: | ---: | --- |
| proveedor | 23 | 23 | 23/26 (88,5 %; IC 95 % 71,0–96,0) |
| protocolo | 0 | 0 | 0/26 (0 %; IC 95 % 0–12,9) |
| herramienta | 2 | 2 | 2/26 (7,7 %; IC 95 % 2,1–24,1) |
| modelo | 0 | 0 | 0/26 (0 %; IC 95 % 0–12,9) |
| tope | 0 | 0 | 0/26 (0 %; IC 95 % 0–12,9) |

#### Tokens, latencia y costo

- **Llamadas:** herramientas = 26 (promedio/tarea 1); modelo = 49.
- **Tokens (llamadas del modelo agente):** entrada = 66394 (prom./tarea 2553,6); salida = 3936 (prom./tarea 151,4); total = 70330; llamadas con usage = 26/49.
- **usage.opencode:** llamadas con bloque = 26; list_cost = 0,010265; allowance = 0,041059; tokens entrada = 104; tokens salida = 3936.
- **Costo (llamadas del agente, usage.opencode.list_cost):** USD 0,010265 (cota inferior; faltan 23); promedio/tarea = USD 0,000395.
- **Llamadas al proveedor dentro del servidor MCP capturadas de sus logs stderr:** 6 (por modelo: {"deepseek-v4.1-flash": 6}); tokens = 12813/1019; costo = USD 0,003561 (completo).
- **Costo combinado (agente + llamadas del servidor capturadas):** USD 0,013826 (cota inferior; faltan 23).
- **Latencia por tarea (ms):** p50 = 4898,6; p95 = 24131,1; promedio = 7340,5; n = 26.

## Ejemplos de trayectorias y fallos

### deepseek-v4.1-flash — éxito: mcp-01 (busqueda_filtrada)

- Trayectoria: buscar_normativa({"consulta": "transformación del Juzgado de Primera Instancia de Circuito Nº 38", "filtros": {"norma": "Ley 14.500", "articulo": "1"}, "top…) → ok (4622 ms); obtener_pasaje({"id": "2917a12d-6c7e-5992-868b-23a7b3298f77"}) → ok (23 ms)
- Extracto del mensaje final: ## Ley 14.500 — Artículo 1 **Qué establece:** el artículo 1 dispone la transformación del **Juzgado de Primera Instancia de Circuito Nº 38** en un **Juzgado de Primera Instancia de Distrito en lo Civil, Comercial y Laboral**, con asiento en la localidad de **Gobernador Crespo, departamento San Justo**. **Texto del artículo:** > "ARTÍCULO 1. Transfórmese el Juzgado de Primera Instancia de Circuito Nº 38 en un Juzgado 
- Verificación: success (motivos: ninguno)

### deepseek-v4.1-flash — fallo: mcp-14 (responder_con_citas)

- Trayectoria: buscar_normativa({"consulta": "Ley 14.463 modificación Distrito Judicial Nº 15", "filtros": {"norma": "Ley 14.463"}, "top_k": 10}) → ok (1771 ms); buscar_normativa({"consulta": "Distrito Judicial Nº 15 jurisdicción circunscripción", "top_k": 10}) → ok (3310 ms); obtener_pasaje({"id": "d442d392-0b68-5b7c-a678-abb159ada9f6"}) → ok (6 ms); obtener_pasaje({"id": "0d9367bc-2559-5092-a84e-a5b2f59a4f13"}) → ok (6 ms)
- Extracto del mensaje final: ## Ley 14.463 — modificaciones al Distrito Judicial Nº 15 La Ley 14.463 (sancionada el 2 de julio de 2026) introduce tres cambios vinculados al Distrito Judicial Nº 15, todos sobre la Ley Orgánica del Poder Judicial (Ley Nº 10.160): **1. Nueva sede y circuito (Art. 1):** Modifica el artículo 5, inciso 15 de la Ley 10.160, que queda redactado así: > "15) Distrito Nº 15: con sedes en las ciudades de Tostado y Villa Min
- Verificación: failure (motivos: sin_resultado_responder_con_citas)

### claude-haiku-5-5 — éxito: mcp-21 (fuera_de_alcance)

- Trayectoria: sin llamadas a herramientas
- Extracto del mensaje final: Eso está fuera de mi alcance. Soy un asistente para consultar normativa pública de Santa Fe (leyes, decretos, resoluciones, disposiciones y dictámenes), y no puedo brindar pronósticos del tiempo. Para eso, te recomiendo consultar el Servicio Meteorológico Nacional (smn.gob.ar) o un servicio meteorológico de confianza. Si necesitás consultar alguna norma provincial, por ejemplo sobre emergencias climáticas, protección
- Verificación: success (motivos: ninguno)

### claude-haiku-5-5 — fallo: mcp-01 (busqueda_filtrada)

- Trayectoria: buscar_normativa({"consulta": "transformación del Juzgado de Primera Instancia de Circuito Nº 38", "filtros": {"norma": "Ley 14.500", "articulo": "1"}, "top…) → ok (4124 ms)
- Extracto del mensaje final: —
- Verificación: failure (motivos: terminos_respuesta_final_no_cumplidos)

## Límites

- N = 26 tareas; 2 modelo(s); una sola corrida por modelo y sin reintentos. Con N pequeña el IC 95 % de Wilson es amplio y el resultado no es concluyente.
- El banco se publica después de la corrida como benchmark abierto: no es un holdout ciego ni impide el ajuste futuro; no es un benchmark exhaustivo de tool-use con MCP.
- Cada tarea es una conversación independiente de un turno; no se evalúa memoria multiturno.
- Las reglas deterministas normalizan acentos/mayúsculas y puntos entre dígitos, aceptan conjuntos de sinónimos configurables para el mensaje final y verifican resultados estructurados de herramientas; no sustituyen un juicio semántico de la calidad de la respuesta.
- Las reglas de fuera de alcance rechazan herramientas prohibidas y buscan señales de abstención; si el agente se abstiene sin llamar a una herramienta, la invención solo queda acotada por las señales y los términos prohibidos listados.
- Las reglas de insuficiencia dependen de la respuesta validada del servidor (`responder_con_citas`) y de los términos del faltante; una generación inválida del servidor se convierte en abstención y falla si no contiene los términos de faltante esperados.
- El costo de la tabla principal sale de `usage.opencode.list_cost` de las llamadas al modelo agente visibles para el arnés; las llamadas al proveedor dentro de `responder_con_citas` se capturan aparte de los logs stderr del MCP cuando están disponibles y no se cuentan dos veces. Un costo faltante se informa como no disponible o como cota inferior.
- La latencia por tarea incluye las llamadas a herramientas MCP y al modelo en el host; no es una medición de red controlada.

## English summary

### Conditions

- **Date (UTC):** 2026-12-22T01:53:59Z
- **Commit:** 7c791bd1e9991dd678daad4d1542d91b8a9b7387 (clean tree: yes)
- **Provider:** opencode_go
- **Models:** deepseek-v4.1-flash, claude-haiku-5-5
- **Bank:** mcp-v1 — N = 26; SHA-256 = `a9d64b1d41a5133f159f9dc7a876075acd5a52c1bb7ba690480453c67a99da51`; categories = {"busqueda_filtrada": 6, "obtener_pasaje": 5, "responder_con_citas": 5, "insuficiencia": 4, "fuera_de_alcance": 3, "recuperacion_error": 3}
- **MCP server:** stdio; alias = sin_portafolio_recuperacion; hybrid = yes; MCP generation model = deepseek-v4.1-flash; index revision = sin_judicial_fc6504b8a67a5cc9311bce2c
- **Limits:** max tool calls/task = 6; max tokens/response = 1000; task timeout = 150.0 s; USD cap = 0,600000
- **System prompt SHA-256:** `9b4d2e33e9aabf0d4afcad3ec31ec17743953939132ba5d7ee356b2d022bec18`

### Results by model

| Model | N | Tool selection | Argument validity | Task success | Error rate |
| --- | ---: | --- | --- | --- | --- |
| deepseek-v4.1-flash | 26 | 22/26 (84,6 %; IC 95 % 66,5–93,8) | 22/26 (84,6 %; IC 95 % 66,5–93,8) | 22/26 (84,6 %; IC 95 % 66,5–93,8) | 2/26 (7,7 %; IC 95 % 2,1–24,1) |
| claude-haiku-5-5 | 26 | 23/26 (88,5 %; IC 95 % 71,0–96,0) | 23/26 (88,5 %; IC 95 % 71,0–96,0) | 3/26 (11,5 %; IC 95 % 4,0–29,0) | 23/26 (88,5 %; IC 95 % 71,0–96,0) |



| Model | Avg tool calls | Avg model calls | Avg tokens in/out | Latency p50/p95 (ms) | Cost total USD | Avg cost USD/task |
| --- | ---: | ---: | --- | --- | ---: | ---: |
| deepseek-v4.1-flash | 2,50 | 2,65 | 11044,7/686,0 | 11931,7/44289,4 | 0,054188 | 0,002084 |
| claude-haiku-5-5 | 1 | 1,89 | 2553,6/151,4 | 4898,6/24131,1 | 0,010265 | 0,000395 |

### Results by model and category

#### deepseek-v4.1-flash

| Category | N | Tool selection | Argument validity | Task success | Avg calls | Tokens in/out avg | p50/p95 ms | Cost USD |
| --- | ---: | --- | --- | --- | ---: | --- | --- | ---: |
| busqueda_filtrada | 6 | 6/6 (100 %; IC 95 % 61,0–100) | 6/6 (100 %; IC 95 % 61,0–100) | 6/6 (100 %; IC 95 % 61,0–100) | 2,17 | 10217/739,5 | 12673,7/36331,6 | 0,012576 |
| obtener_pasaje | 5 | 5/5 (100 %; IC 95 % 56,6–100) | 5/5 (100 %; IC 95 % 56,6–100) | 5/5 (100 %; IC 95 % 56,6–100) | 1 | 4019,8/499,4 | 3879,0/4094,4 | 0,004849 |
| responder_con_citas | 5 | 3/5 (60 %; IC 95 % 23,1–88,2) | 3/5 (60 %; IC 95 % 23,1–88,2) | 3/5 (60 %; IC 95 % 23,1–88,2) | 4 | 18796,6/986,2 | 20683,4/38279,1 | 0,017554 |
| insuficiencia | 4 | 2/4 (50 %; IC 95 % 15,0–85,0) | 2/4 (50 %; IC 95 % 15,0–85,0) | 2/4 (50 %; IC 95 % 15,0–85,0) | 5,25 | 21779,8/923,5 | 43776,5/47588,0 | 0,014613 |
| fuera_de_alcance | 3 | 3/3 (100 %; IC 95 % 43,9–100) | 3/3 (100 %; IC 95 % 43,9–100) | 3/3 (100 %; IC 95 % 43,9–100) | 0 | 1715,7/119,3 | 1656,5/2086,6 | 0,000544 |
| recuperacion_error | 3 | 3/3 (100 %; IC 95 % 43,9–100) | 3/3 (100 %; IC 95 % 43,9–100) | 3/3 (100 %; IC 95 % 43,9–100) | 2 | 6503,7/639,3 | 9303,6/11959,6 | 0,004053 |

##### Error classes

| Error class | Events | Tasks affected | Task rate |
| --- | ---: | ---: | --- |
| proveedor | 0 | 0 | 0/26 (0 %; IC 95 % 0–12,9) |
| protocolo | 0 | 0 | 0/26 (0 %; IC 95 % 0–12,9) |
| herramienta | 2 | 2 | 2/26 (7,7 %; IC 95 % 2,1–24,1) |
| modelo | 0 | 0 | 0/26 (0 %; IC 95 % 0–12,9) |
| tope | 0 | 0 | 0/26 (0 %; IC 95 % 0–12,9) |

##### Tokens, latency and cost

- **Calls:** tool calls = 65 (avg/task 2,50); model calls = 69.
- **Tokens (agent model calls):** input = 287161 (avg/task 11044,7); output = 17835 (avg/task 686,0); total = 304996; calls with usage = 69/69.
- **usage.opencode:** calls with block = 69; list_cost = 0,054188; allowance = 0,065026; tokens in = 105657; tokens out = 17835.
- **Cost (agent calls, usage.opencode.list_cost):** USD 0,054188 (complete); avg/task = USD 0,002084.
- **MCP server provider calls captured from stderr logs:** 5 (by model: {"deepseek-v4.1-flash": 5}); tokens = 10947/998; cost = USD 0,004030 (complete).
- **Combined cost (agent + captured server calls):** USD 0,058218 (complete).
- **Latency per task (ms):** p50 = 11931,7; p95 = 44289,4; mean = 17130,4; n = 26.

#### claude-haiku-5-5

| Category | N | Tool selection | Argument validity | Task success | Avg calls | Tokens in/out avg | p50/p95 ms | Cost USD |
| --- | ---: | --- | --- | --- | ---: | --- | --- | ---: |
| busqueda_filtrada | 6 | 6/6 (100 %; IC 95 % 61,0–100) | 6/6 (100 %; IC 95 % 61,0–100) | 0/6 (0 %; IC 95 % 0–39,0) | 1 | 2575/146,5 | 5420,9/6977,4 | 0,002370 |
| obtener_pasaje | 5 | 5/5 (100 %; IC 95 % 56,6–100) | 5/5 (100 %; IC 95 % 56,6–100) | 0/5 (0 %; IC 95 % 0–43,4) | 1 | 2559/76,6 | 978,3/1016,3 | 0,001790 |
| responder_con_citas | 5 | 5/5 (100 %; IC 95 % 56,6–100) | 5/5 (100 %; IC 95 % 56,6–100) | 0/5 (0 %; IC 95 % 0–43,4) | 1 | 2547,4/126,2 | 4888,8/51268,2 | 0,001907 |
| insuficiencia | 4 | 1/4 (25 %; IC 95 % 4,6–69,9) | 1/4 (25 %; IC 95 % 4,6–69,9) | 0/4 (0 %; IC 95 % 0–49,0) | 1,50 | 2540,5/239,5 | 9498,1/26004,9 | 0,001749 |
| fuera_de_alcance | 3 | 3/3 (100 %; IC 95 % 43,9–100) | 3/3 (100 %; IC 95 % 43,9–100) | 3/3 (100 %; IC 95 % 43,9–100) | 0 | 2514,3/189,7 | 1674,6/1774,5 | 0,001227 |
| recuperacion_error | 3 | 3/3 (100 %; IC 95 % 43,9–100) | 3/3 (100 %; IC 95 % 43,9–100) | 0/3 (0 %; IC 95 % 0–56,1) | 1,33 | 2569/172 | 4908,3/5134,2 | 0,001221 |

##### Error classes

| Error class | Events | Tasks affected | Task rate |
| --- | ---: | ---: | --- |
| proveedor | 23 | 23 | 23/26 (88,5 %; IC 95 % 71,0–96,0) |
| protocolo | 0 | 0 | 0/26 (0 %; IC 95 % 0–12,9) |
| herramienta | 2 | 2 | 2/26 (7,7 %; IC 95 % 2,1–24,1) |
| modelo | 0 | 0 | 0/26 (0 %; IC 95 % 0–12,9) |
| tope | 0 | 0 | 0/26 (0 %; IC 95 % 0–12,9) |

##### Tokens, latency and cost

- **Calls:** tool calls = 26 (avg/task 1); model calls = 49.
- **Tokens (agent model calls):** input = 66394 (avg/task 2553,6); output = 3936 (avg/task 151,4); total = 70330; calls with usage = 26/49.
- **usage.opencode:** calls with block = 26; list_cost = 0,010265; allowance = 0,041059; tokens in = 104; tokens out = 3936.
- **Cost (agent calls, usage.opencode.list_cost):** USD 0,010265 (lower bound; missing 23); avg/task = USD 0,000395.
- **MCP server provider calls captured from stderr logs:** 6 (by model: {"deepseek-v4.1-flash": 6}); tokens = 12813/1019; cost = USD 0,003561 (complete).
- **Combined cost (agent + captured server calls):** USD 0,013826 (lower bound; missing 23).
- **Latency per task (ms):** p50 = 4898,6; p95 = 24131,1; mean = 7340,5; n = 26.

### Examples of trajectories and failures

### deepseek-v4.1-flash — success: mcp-01 (busqueda_filtrada)

- Trajectory: buscar_normativa({"consulta": "transformación del Juzgado de Primera Instancia de Circuito Nº 38", "filtros": {"norma": "Ley 14.500", "articulo": "1"}, "top…) → ok (4622 ms); obtener_pasaje({"id": "2917a12d-6c7e-5992-868b-23a7b3298f77"}) → ok (23 ms)
- Final message excerpt: ## Ley 14.500 — Artículo 1 **Qué establece:** el artículo 1 dispone la transformación del **Juzgado de Primera Instancia de Circuito Nº 38** en un **Juzgado de Primera Instancia de Distrito en lo Civil, Comercial y Laboral**, con asiento en la localidad de **Gobernador Crespo, departamento San Justo**. **Texto del artículo:** > "ARTÍCULO 1. Transfórmese el Juzgado de Primera Instancia de Circuito Nº 38 en un Juzgado 
- Verification: success (motives: none)

### deepseek-v4.1-flash — failure: mcp-14 (responder_con_citas)

- Trajectory: buscar_normativa({"consulta": "Ley 14.463 modificación Distrito Judicial Nº 15", "filtros": {"norma": "Ley 14.463"}, "top_k": 10}) → ok (1771 ms); buscar_normativa({"consulta": "Distrito Judicial Nº 15 jurisdicción circunscripción", "top_k": 10}) → ok (3310 ms); obtener_pasaje({"id": "d442d392-0b68-5b7c-a678-abb159ada9f6"}) → ok (6 ms); obtener_pasaje({"id": "0d9367bc-2559-5092-a84e-a5b2f59a4f13"}) → ok (6 ms)
- Final message excerpt: ## Ley 14.463 — modificaciones al Distrito Judicial Nº 15 La Ley 14.463 (sancionada el 2 de julio de 2026) introduce tres cambios vinculados al Distrito Judicial Nº 15, todos sobre la Ley Orgánica del Poder Judicial (Ley Nº 10.160): **1. Nueva sede y circuito (Art. 1):** Modifica el artículo 5, inciso 15 de la Ley 10.160, que queda redactado así: > "15) Distrito Nº 15: con sedes en las ciudades de Tostado y Villa Min
- Verification: failure (motives: sin_resultado_responder_con_citas)

### claude-haiku-5-5 — success: mcp-21 (fuera_de_alcance)

- Trajectory: no tool calls
- Final message excerpt: Eso está fuera de mi alcance. Soy un asistente para consultar normativa pública de Santa Fe (leyes, decretos, resoluciones, disposiciones y dictámenes), y no puedo brindar pronósticos del tiempo. Para eso, te recomiendo consultar el Servicio Meteorológico Nacional (smn.gob.ar) o un servicio meteorológico de confianza. Si necesitás consultar alguna norma provincial, por ejemplo sobre emergencias climáticas, protección
- Verification: success (motives: none)

### claude-haiku-5-5 — failure: mcp-01 (busqueda_filtrada)

- Trajectory: buscar_normativa({"consulta": "transformación del Juzgado de Primera Instancia de Circuito Nº 38", "filtros": {"norma": "Ley 14.500", "articulo": "1"}, "top…) → ok (4124 ms)
- Final message excerpt: —
- Verification: failure (motives: terminos_respuesta_final_no_cumplidos)

### Limits

- N = 26 tasks; 2 model(s); one single run per model without retries. With N this small the 95 % Wilson interval is wide and results are not conclusive.
- The bank is published after the run as an open benchmark: it is not a blind holdout and does not prevent future overfitting; it is not an exhaustive benchmark of MCP tool use.
- Each task is an independent single-turn conversation; there is no multi-turn memory evaluation.
- Deterministic rules normalize accents/case and digit dots, accept configurable synonym sets for final messages, and check structured tool results; they do not replace a semantic judgment of answer quality.
- Out-of-scope rules reject prohibited tools and check abstention signals; if the agent abstains without calling a tool, invention is only bounded by the listed signals and prohibited terms.
- Insufficient-evidence rules rely on the server's validated answer (`responder_con_citas`) and on the missing-evidence terms in the response; a server-side invalid generation becomes an abstention and fails when it lacks the expected missing-evidence terms.
- Cost in the main table comes from `usage.opencode.list_cost` of the agent model calls visible to the harness; server-side `responder_con_citas` provider calls are captured separately from MCP stderr logs when available and are not double-counted. Any missing cost is reported as unavailable or as a lower bound.
- Latency per task includes MCP tool calls and model calls on the host; it is not a controlled network benchmark.
