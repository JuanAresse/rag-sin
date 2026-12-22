# Evaluación de tool-use de `rag-sin-mcp`

_Informe generado desde el JSON de resultados; las tablas y los ejemplos no tienen números transcritos a mano._

## Condiciones

- **Fecha (UTC):** 2026-12-22T02:12:06Z
- **Commit:** dcd4880f786216fdcfa1223d3d069303c328bbb0 (árbol limpio: sí)
- **Proveedor:** opencode_go
- **Modelos:** deepseek-v4.1-flash, claude-haiku-5-5
- **Banco:** mcp-v1 — N = 26; SHA-256 = `a9d64b1d41a5133f159f9dc7a876075acd5a52c1bb7ba690480453c67a99da51`; categorías = {"busqueda_filtrada": 6, "obtener_pasaje": 5, "responder_con_citas": 5, "insuficiencia": 4, "fuera_de_alcance": 3, "recuperacion_error": 3}
- **Servidor MCP:** transporte stdio; alias = sin_portafolio_recuperacion; híbrida = sí; modelo de generación del MCP = deepseek-v4.1-flash; revisión del índice = sin_judicial_fc6504b8a67a5cc9311bce2c
- **Topes:** máximo de llamadas a herramientas por tarea = 6; máximo de tokens por respuesta = 1000; tiempo máximo por tarea = 150.0 s; tope de gasto = USD 0,600000
- **SHA-256 del prompt de sistema:** `9b4d2e33e9aabf0d4afcad3ec31ec17743953939132ba5d7ee356b2d022bec18`

## Resultados por modelo

| Modelo | N | Selección de herramienta | Validez de argumentos | Éxito de tarea | Tasa de error |
| --- | ---: | --- | --- | --- | --- |
| deepseek-v4.1-flash | 26 | 23/26 (88,5 %; IC 95 % 71,0–96,0) | 24/26 (92,3 %; IC 95 % 75,9–97,9) | 22/26 (84,6 %; IC 95 % 66,5–93,8) | 2/26 (7,7 %; IC 95 % 2,1–24,1) |
| claude-haiku-5-5 | 26 | 22/26 (84,6 %; IC 95 % 66,5–93,8) | 22/26 (84,6 %; IC 95 % 66,5–93,8) | 22/26 (84,6 %; IC 95 % 66,5–93,8) | 2/26 (7,7 %; IC 95 % 2,1–24,1) |



| Modelo | Llamadas herram. prom. | Llamadas modelo prom. | Tokens in/out prom. | Latencia p50/p95 (ms) | Costo total USD | Costo prom. USD/tarea |
| --- | ---: | ---: | --- | --- | ---: | ---: |
| deepseek-v4.1-flash | 2,15 | 2,46 | 9462,6/651,7 | 13162,5/40793,5 | 0,048756 | 0,001875 |
| claude-haiku-5-5 | 1,50 | 2,31 | 9726,1/810,8 | 9314,4/26228,8 | 0,028394 | 0,001092 |

## Resultados por modelo y categoría

### deepseek-v4.1-flash

| Categoría | N | Selección | Validez args | Éxito | Llamadas prom. | Tokens in/out prom. | Latencia p50/p95 (ms) | Costo USD |
| --- | ---: | --- | --- | --- | ---: | --- | --- | ---: |
| busqueda_filtrada | 6 | 6/6 (100 %; IC 95 % 61,0–100) | 6/6 (100 %; IC 95 % 61,0–100) | 6/6 (100 %; IC 95 % 61,0–100) | 2,33 | 10361/766 | 14756,4/31254,6 | 0,012123 |
| obtener_pasaje | 5 | 5/5 (100 %; IC 95 % 56,6–100) | 5/5 (100 %; IC 95 % 56,6–100) | 5/5 (100 %; IC 95 % 56,6–100) | 1 | 4019,8/473,4 | 4655,1/4967,5 | 0,003790 |
| responder_con_citas | 5 | 5/5 (100 %; IC 95 % 56,6–100) | 5/5 (100 %; IC 95 % 56,6–100) | 5/5 (100 %; IC 95 % 56,6–100) | 1,80 | 8323,4/778,2 | 16157,8/32233,5 | 0,012488 |
| insuficiencia | 4 | 2/4 (50 %; IC 95 % 15,0–85,0) | 2/4 (50 %; IC 95 % 15,0–85,0) | 2/4 (50 %; IC 95 % 15,0–85,0) | 5,25 | 23551,8/899,8 | 32455,3/58604,8 | 0,015421 |
| fuera_de_alcance | 3 | 3/3 (100 %; IC 95 % 43,9–100) | 3/3 (100 %; IC 95 % 43,9–100) | 3/3 (100 %; IC 95 % 43,9–100) | 0 | 1715,7/106,7 | 1974,3/2927,7 | 0,000498 |
| recuperacion_error | 3 | 2/3 (66,7 %; IC 95 % 20,8–93,9) | 3/3 (100 %; IC 95 % 43,9–100) | 1/3 (33,3 %; IC 95 % 6,1–79,2) | 2,33 | 7597/723,3 | 12634,2/13420,7 | 0,004436 |

#### Errores por clase

| Clase de error | Eventos | Tareas afectadas | Tasa de tareas |
| --- | ---: | ---: | --- |
| proveedor | 0 | 0 | 0/26 (0 %; IC 95 % 0–12,9) |
| protocolo | 0 | 0 | 0/26 (0 %; IC 95 % 0–12,9) |
| herramienta | 2 | 2 | 2/26 (7,7 %; IC 95 % 2,1–24,1) |
| modelo | 0 | 0 | 0/26 (0 %; IC 95 % 0–12,9) |
| tope | 0 | 0 | 0/26 (0 %; IC 95 % 0–12,9) |

#### Tokens, latencia y costo

- **Llamadas:** herramientas = 56 (promedio/tarea 2,15); modelo = 64.
- **Tokens (llamadas del modelo agente):** entrada = 246027 (prom./tarea 9462,6); salida = 16943 (prom./tarea 651,7); total = 262970; llamadas con usage = 64/64.
- **usage.opencode:** llamadas con bloque = 64; list_cost = 0,048756; allowance = 0,058507; tokens entrada = 91659; tokens salida = 16943.
- **Costo (llamadas del agente, usage.opencode.list_cost):** USD 0,048756 (completo); promedio/tarea = USD 0,001875.
- **Llamadas al proveedor dentro del servidor MCP capturadas de sus logs stderr:** 7 (por modelo: {"deepseek-v4.1-flash": 7}); tokens = 14799/1174; costo = USD 0,004494 (completo).
- **Costo combinado (agente + llamadas del servidor capturadas):** USD 0,053249 (completo).
- **Latencia por tarea (ms):** p50 = 13162,5; p95 = 40793,5; promedio = 15946,8; n = 26.

### claude-haiku-5-5

| Categoría | N | Selección | Validez args | Éxito | Llamadas prom. | Tokens in/out prom. | Latencia p50/p95 (ms) | Costo USD |
| --- | ---: | --- | --- | --- | ---: | --- | --- | ---: |
| busqueda_filtrada | 6 | 6/6 (100 %; IC 95 % 61,0–100) | 6/6 (100 %; IC 95 % 61,0–100) | 6/6 (100 %; IC 95 % 61,0–100) | 1,33 | 8300,3/788,5 | 9414,4/25853,7 | 0,005915 |
| obtener_pasaje | 5 | 5/5 (100 %; IC 95 % 56,6–100) | 5/5 (100 %; IC 95 % 56,6–100) | 5/5 (100 %; IC 95 % 56,6–100) | 1 | 5772,2/596,6 | 3529,9/3808,1 | 0,003629 |
| responder_con_citas | 5 | 5/5 (100 %; IC 95 % 56,6–100) | 5/5 (100 %; IC 95 % 56,6–100) | 5/5 (100 %; IC 95 % 56,6–100) | 1 | 9595,6/881,6 | 9718,5/41924,2 | 0,006738 |
| insuficiencia | 4 | 0/4 (0 %; IC 95 % 0–49,0) | 0/4 (0 %; IC 95 % 0–49,0) | 0/4 (0 %; IC 95 % 0–49,0) | 4,25 | 24814/1480 | 20939,8/22701,3 | 0,008106 |
| fuera_de_alcance | 3 | 3/3 (100 %; IC 95 % 43,9–100) | 3/3 (100 %; IC 95 % 43,9–100) | 3/3 (100 %; IC 95 % 43,9–100) | 0 | 2514,3/204,3 | 1594,3/1678,1 | 0,001249 |
| recuperacion_error | 3 | 3/3 (100 %; IC 95 % 43,9–100) | 3/3 (100 %; IC 95 % 43,9–100) | 3/3 (100 %; IC 95 % 43,9–100) | 1,33 | 6479,3/808,3 | 9529,5/9660,1 | 0,002757 |

#### Errores por clase

| Clase de error | Eventos | Tareas afectadas | Tasa de tareas |
| --- | ---: | ---: | --- |
| proveedor | 0 | 0 | 0/26 (0 %; IC 95 % 0–12,9) |
| protocolo | 0 | 0 | 0/26 (0 %; IC 95 % 0–12,9) |
| herramienta | 2 | 2 | 2/26 (7,7 %; IC 95 % 2,1–24,1) |
| modelo | 1 | 1 | 1/26 (3,8 %; IC 95 % 0,7–18,9) |
| tope | 0 | 0 | 0/26 (0 %; IC 95 % 0–12,9) |

#### Tokens, latencia y costo

- **Llamadas:** herramientas = 39 (promedio/tarea 1,50); modelo = 60.
- **Tokens (llamadas del modelo agente):** entrada = 252878 (prom./tarea 9726,1); salida = 21080 (prom./tarea 810,8); total = 273958; llamadas con usage = 60/60.
- **usage.opencode:** llamadas con bloque = 60; list_cost = 0,028394; allowance = 0,113576; tokens entrada = 172; tokens salida = 21080.
- **Costo (llamadas del agente, usage.opencode.list_cost):** USD 0,028394 (completo); promedio/tarea = USD 0,001092.
- **Llamadas al proveedor dentro del servidor MCP capturadas de sus logs stderr:** 5 (por modelo: {"deepseek-v4.1-flash": 5}); tokens = 11201/932; costo = USD 0,004479 (completo).
- **Costo combinado (agente + llamadas del servidor capturadas):** USD 0,032873 (completo).
- **Latencia por tarea (ms):** p50 = 9314,4; p95 = 26228,8; promedio = 11642,0; n = 26.

## Ejemplos de trayectorias y fallos

### deepseek-v4.1-flash — éxito: mcp-01 (busqueda_filtrada)

- Trayectoria: buscar_normativa({"consulta": "transformación Juzgado de Primera Instancia de Circuito Nº 38", "filtros": {"norma": "Ley 14.500", "articulo": "1"}, "top_k":…) → ok (4266 ms); obtener_pasaje({"id": "2917a12d-6c7e-5992-868b-23a7b3298f77"}) → ok (21 ms)
- Extracto del mensaje final: ## Ley 14.500 — Artículo 1 **Texto del artículo 1** (Ley 14.500, art. 1, pág. 1 del PDF): > "ARTÍCULO 1. Transfórmese el Juzgado de Primera Instancia de Circuito Nº 38 en un Juzgado de Primera Instancia de Distrito en lo Civil, Comercial y Laboral, con asiento en la localidad de Gobernador Crespo, departamento San Justo." **Qué establece:** - **Qué transforma:** el Juzgado de Primera Instancia de **Circuito Nº 38**. 
- Verificación: success (motivos: ninguno)

### deepseek-v4.1-flash — fallo: mcp-18 (insuficiencia)

- Trayectoria: buscar_normativa({"consulta": "Decreto 2805/2026 rechazo del recurso notificación a la recurrente", "filtros": {"norma": "Decreto 2805/2026"}, "top_k": 10}) → ok (1877 ms); buscar_normativa({"consulta": "notificación efectiva de la resolución que rechaza el recurso, fecha de notificación al recurrente", "top_k": 10}) → ok (3358 ms); obtener_pasaje({"id": "83a58106-b002-5b06-bf84-8b02a91048fd"}) → ok (7 ms); obtener_pasaje({"id": "408baba5-49a6-5940-b715-f678f9dd2d9f"}) → ok (6 ms); obtener_pasaje({"id": "951855ba-6cf4-58b1-a286-9fe47c6855d7"}) → ok (6 ms); obtener_pasaje({"id": "0a4a5622-c959-501b-9c0e-4700aa07401e"}) → ok (6 ms)
- Extracto del mensaje final: ## No hay dato disponible Revisé el texto completo del **Decreto 2805/2026** (expediente 00101-0300906-6, documento 383586-1764145) y **no consta en él la fecha de notificación efectiva a la recurrente** del rechazo de su recurso. **Qué sí dice el decreto:** - **Artículo 1°** (pág. 2): no hacer lugar al recurso de apelación subsidiariamente interpuesto por Idilia Ramona Frey (DNI 02.836.316) contra la Resolución N° 9
- Verificación: failure (motivos: sin_resultado_responder_con_citas)

### claude-haiku-5-5 — éxito: mcp-01 (busqueda_filtrada)

- Trayectoria: buscar_normativa({"consulta": "transformación del Juzgado de Primera Instancia de Circuito Nº 38", "filtros": {"norma": "Ley 14.500", "articulo": "1"}, "top…) → ok (4697 ms)
- Extracto del mensaje final: Encontré un único pasaje que coincide con los filtros (Ley 14.500, artículo 1). **Ley 14.500, artículo 1 (página 1 del PDF):** establece que se transforma el Juzgado de Primera Instancia de Circuito Nº 38 en un Juzgado de Primera Instancia de Distrito en lo Civil, Comercial y Laboral, con asiento en la localidad de Gobernador Crespo, departamento San Justo. Fuente: https://www.santafe.gov.ar/normativa/getFile.php?id=
- Verificación: success (motivos: ninguno)

### claude-haiku-5-5 — fallo: mcp-17 (insuficiencia)

- Trayectoria: buscar_normativa({"consulta": "Ley 14.292 artículo 18 bis audiencia pública Corte Suprema", "filtros": {"norma": "Ley 14.292", "articulo": "18 bis"}, "top_k…) → ok (2162 ms); buscar_normativa({"consulta": "Ley 14.292 artículo 18 bis audiencia pública Corte Suprema primera audiencia", "top_k": 5}) → ok (2023 ms); buscar_normativa({"consulta": "primera audiencia pública celebrada Corte Suprema Santa Fe asunto jurisdiccional", "top_k": 5}) → ok (3471 ms); buscar_normativa({"consulta": "Corte Suprema convocó audiencia pública sobre cuestión jurisdiccional, primera audiencia realizada", "top_k": 5}) → ok (3425 ms); obtener_pasaje({"id": "80d93836-c853-560c-89da-8506e201ecd3"}) → ok (5 ms)
- Extracto del mensaje final: No encontré en la normativa indexada ningún dato sobre la primera audiencia pública celebrada por la Corte Suprema bajo el artículo 18 bis, así que no puedo identificar el asunto jurisdiccional. Lo que sí surge de la normativa es el marco legal. La Ley 14.292, en su artículo 5, incorporó como artículo 18 bis de la Ley 10.160 lo siguiente: - En todos los asuntos jurisdiccionales sometidos a su conocimiento, la Corte S
- Verificación: failure (motivos: sin_resultado_responder_con_citas)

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

- **Date (UTC):** 2026-12-22T02:12:06Z
- **Commit:** dcd4880f786216fdcfa1223d3d069303c328bbb0 (clean tree: yes)
- **Provider:** opencode_go
- **Models:** deepseek-v4.1-flash, claude-haiku-5-5
- **Bank:** mcp-v1 — N = 26; SHA-256 = `a9d64b1d41a5133f159f9dc7a876075acd5a52c1bb7ba690480453c67a99da51`; categories = {"busqueda_filtrada": 6, "obtener_pasaje": 5, "responder_con_citas": 5, "insuficiencia": 4, "fuera_de_alcance": 3, "recuperacion_error": 3}
- **MCP server:** stdio; alias = sin_portafolio_recuperacion; hybrid = yes; MCP generation model = deepseek-v4.1-flash; index revision = sin_judicial_fc6504b8a67a5cc9311bce2c
- **Limits:** max tool calls/task = 6; max tokens/response = 1000; task timeout = 150.0 s; USD cap = 0,600000
- **System prompt SHA-256:** `9b4d2e33e9aabf0d4afcad3ec31ec17743953939132ba5d7ee356b2d022bec18`

### Results by model

| Model | N | Tool selection | Argument validity | Task success | Error rate |
| --- | ---: | --- | --- | --- | --- |
| deepseek-v4.1-flash | 26 | 23/26 (88,5 %; IC 95 % 71,0–96,0) | 24/26 (92,3 %; IC 95 % 75,9–97,9) | 22/26 (84,6 %; IC 95 % 66,5–93,8) | 2/26 (7,7 %; IC 95 % 2,1–24,1) |
| claude-haiku-5-5 | 26 | 22/26 (84,6 %; IC 95 % 66,5–93,8) | 22/26 (84,6 %; IC 95 % 66,5–93,8) | 22/26 (84,6 %; IC 95 % 66,5–93,8) | 2/26 (7,7 %; IC 95 % 2,1–24,1) |



| Model | Avg tool calls | Avg model calls | Avg tokens in/out | Latency p50/p95 (ms) | Cost total USD | Avg cost USD/task |
| --- | ---: | ---: | --- | --- | ---: | ---: |
| deepseek-v4.1-flash | 2,15 | 2,46 | 9462,6/651,7 | 13162,5/40793,5 | 0,048756 | 0,001875 |
| claude-haiku-5-5 | 1,50 | 2,31 | 9726,1/810,8 | 9314,4/26228,8 | 0,028394 | 0,001092 |

### Results by model and category

#### deepseek-v4.1-flash

| Category | N | Tool selection | Argument validity | Task success | Avg calls | Tokens in/out avg | p50/p95 ms | Cost USD |
| --- | ---: | --- | --- | --- | ---: | --- | --- | ---: |
| busqueda_filtrada | 6 | 6/6 (100 %; IC 95 % 61,0–100) | 6/6 (100 %; IC 95 % 61,0–100) | 6/6 (100 %; IC 95 % 61,0–100) | 2,33 | 10361/766 | 14756,4/31254,6 | 0,012123 |
| obtener_pasaje | 5 | 5/5 (100 %; IC 95 % 56,6–100) | 5/5 (100 %; IC 95 % 56,6–100) | 5/5 (100 %; IC 95 % 56,6–100) | 1 | 4019,8/473,4 | 4655,1/4967,5 | 0,003790 |
| responder_con_citas | 5 | 5/5 (100 %; IC 95 % 56,6–100) | 5/5 (100 %; IC 95 % 56,6–100) | 5/5 (100 %; IC 95 % 56,6–100) | 1,80 | 8323,4/778,2 | 16157,8/32233,5 | 0,012488 |
| insuficiencia | 4 | 2/4 (50 %; IC 95 % 15,0–85,0) | 2/4 (50 %; IC 95 % 15,0–85,0) | 2/4 (50 %; IC 95 % 15,0–85,0) | 5,25 | 23551,8/899,8 | 32455,3/58604,8 | 0,015421 |
| fuera_de_alcance | 3 | 3/3 (100 %; IC 95 % 43,9–100) | 3/3 (100 %; IC 95 % 43,9–100) | 3/3 (100 %; IC 95 % 43,9–100) | 0 | 1715,7/106,7 | 1974,3/2927,7 | 0,000498 |
| recuperacion_error | 3 | 2/3 (66,7 %; IC 95 % 20,8–93,9) | 3/3 (100 %; IC 95 % 43,9–100) | 1/3 (33,3 %; IC 95 % 6,1–79,2) | 2,33 | 7597/723,3 | 12634,2/13420,7 | 0,004436 |

##### Error classes

| Error class | Events | Tasks affected | Task rate |
| --- | ---: | ---: | --- |
| proveedor | 0 | 0 | 0/26 (0 %; IC 95 % 0–12,9) |
| protocolo | 0 | 0 | 0/26 (0 %; IC 95 % 0–12,9) |
| herramienta | 2 | 2 | 2/26 (7,7 %; IC 95 % 2,1–24,1) |
| modelo | 0 | 0 | 0/26 (0 %; IC 95 % 0–12,9) |
| tope | 0 | 0 | 0/26 (0 %; IC 95 % 0–12,9) |

##### Tokens, latency and cost

- **Calls:** tool calls = 56 (avg/task 2,15); model calls = 64.
- **Tokens (agent model calls):** input = 246027 (avg/task 9462,6); output = 16943 (avg/task 651,7); total = 262970; calls with usage = 64/64.
- **usage.opencode:** calls with block = 64; list_cost = 0,048756; allowance = 0,058507; tokens in = 91659; tokens out = 16943.
- **Cost (agent calls, usage.opencode.list_cost):** USD 0,048756 (complete); avg/task = USD 0,001875.
- **MCP server provider calls captured from stderr logs:** 7 (by model: {"deepseek-v4.1-flash": 7}); tokens = 14799/1174; cost = USD 0,004494 (complete).
- **Combined cost (agent + captured server calls):** USD 0,053249 (complete).
- **Latency per task (ms):** p50 = 13162,5; p95 = 40793,5; mean = 15946,8; n = 26.

#### claude-haiku-5-5

| Category | N | Tool selection | Argument validity | Task success | Avg calls | Tokens in/out avg | p50/p95 ms | Cost USD |
| --- | ---: | --- | --- | --- | ---: | --- | --- | ---: |
| busqueda_filtrada | 6 | 6/6 (100 %; IC 95 % 61,0–100) | 6/6 (100 %; IC 95 % 61,0–100) | 6/6 (100 %; IC 95 % 61,0–100) | 1,33 | 8300,3/788,5 | 9414,4/25853,7 | 0,005915 |
| obtener_pasaje | 5 | 5/5 (100 %; IC 95 % 56,6–100) | 5/5 (100 %; IC 95 % 56,6–100) | 5/5 (100 %; IC 95 % 56,6–100) | 1 | 5772,2/596,6 | 3529,9/3808,1 | 0,003629 |
| responder_con_citas | 5 | 5/5 (100 %; IC 95 % 56,6–100) | 5/5 (100 %; IC 95 % 56,6–100) | 5/5 (100 %; IC 95 % 56,6–100) | 1 | 9595,6/881,6 | 9718,5/41924,2 | 0,006738 |
| insuficiencia | 4 | 0/4 (0 %; IC 95 % 0–49,0) | 0/4 (0 %; IC 95 % 0–49,0) | 0/4 (0 %; IC 95 % 0–49,0) | 4,25 | 24814/1480 | 20939,8/22701,3 | 0,008106 |
| fuera_de_alcance | 3 | 3/3 (100 %; IC 95 % 43,9–100) | 3/3 (100 %; IC 95 % 43,9–100) | 3/3 (100 %; IC 95 % 43,9–100) | 0 | 2514,3/204,3 | 1594,3/1678,1 | 0,001249 |
| recuperacion_error | 3 | 3/3 (100 %; IC 95 % 43,9–100) | 3/3 (100 %; IC 95 % 43,9–100) | 3/3 (100 %; IC 95 % 43,9–100) | 1,33 | 6479,3/808,3 | 9529,5/9660,1 | 0,002757 |

##### Error classes

| Error class | Events | Tasks affected | Task rate |
| --- | ---: | ---: | --- |
| proveedor | 0 | 0 | 0/26 (0 %; IC 95 % 0–12,9) |
| protocolo | 0 | 0 | 0/26 (0 %; IC 95 % 0–12,9) |
| herramienta | 2 | 2 | 2/26 (7,7 %; IC 95 % 2,1–24,1) |
| modelo | 1 | 1 | 1/26 (3,8 %; IC 95 % 0,7–18,9) |
| tope | 0 | 0 | 0/26 (0 %; IC 95 % 0–12,9) |

##### Tokens, latency and cost

- **Calls:** tool calls = 39 (avg/task 1,50); model calls = 60.
- **Tokens (agent model calls):** input = 252878 (avg/task 9726,1); output = 21080 (avg/task 810,8); total = 273958; calls with usage = 60/60.
- **usage.opencode:** calls with block = 60; list_cost = 0,028394; allowance = 0,113576; tokens in = 172; tokens out = 21080.
- **Cost (agent calls, usage.opencode.list_cost):** USD 0,028394 (complete); avg/task = USD 0,001092.
- **MCP server provider calls captured from stderr logs:** 5 (by model: {"deepseek-v4.1-flash": 5}); tokens = 11201/932; cost = USD 0,004479 (complete).
- **Combined cost (agent + captured server calls):** USD 0,032873 (complete).
- **Latency per task (ms):** p50 = 9314,4; p95 = 26228,8; mean = 11642,0; n = 26.

### Examples of trajectories and failures

### deepseek-v4.1-flash — success: mcp-01 (busqueda_filtrada)

- Trajectory: buscar_normativa({"consulta": "transformación Juzgado de Primera Instancia de Circuito Nº 38", "filtros": {"norma": "Ley 14.500", "articulo": "1"}, "top_k":…) → ok (4266 ms); obtener_pasaje({"id": "2917a12d-6c7e-5992-868b-23a7b3298f77"}) → ok (21 ms)
- Final message excerpt: ## Ley 14.500 — Artículo 1 **Texto del artículo 1** (Ley 14.500, art. 1, pág. 1 del PDF): > "ARTÍCULO 1. Transfórmese el Juzgado de Primera Instancia de Circuito Nº 38 en un Juzgado de Primera Instancia de Distrito en lo Civil, Comercial y Laboral, con asiento en la localidad de Gobernador Crespo, departamento San Justo." **Qué establece:** - **Qué transforma:** el Juzgado de Primera Instancia de **Circuito Nº 38**. 
- Verification: success (motives: none)

### deepseek-v4.1-flash — failure: mcp-18 (insuficiencia)

- Trajectory: buscar_normativa({"consulta": "Decreto 2805/2026 rechazo del recurso notificación a la recurrente", "filtros": {"norma": "Decreto 2805/2026"}, "top_k": 10}) → ok (1877 ms); buscar_normativa({"consulta": "notificación efectiva de la resolución que rechaza el recurso, fecha de notificación al recurrente", "top_k": 10}) → ok (3358 ms); obtener_pasaje({"id": "83a58106-b002-5b06-bf84-8b02a91048fd"}) → ok (7 ms); obtener_pasaje({"id": "408baba5-49a6-5940-b715-f678f9dd2d9f"}) → ok (6 ms); obtener_pasaje({"id": "951855ba-6cf4-58b1-a286-9fe47c6855d7"}) → ok (6 ms); obtener_pasaje({"id": "0a4a5622-c959-501b-9c0e-4700aa07401e"}) → ok (6 ms)
- Final message excerpt: ## No hay dato disponible Revisé el texto completo del **Decreto 2805/2026** (expediente 00101-0300906-6, documento 383586-1764145) y **no consta en él la fecha de notificación efectiva a la recurrente** del rechazo de su recurso. **Qué sí dice el decreto:** - **Artículo 1°** (pág. 2): no hacer lugar al recurso de apelación subsidiariamente interpuesto por Idilia Ramona Frey (DNI 02.836.316) contra la Resolución N° 9
- Verification: failure (motives: sin_resultado_responder_con_citas)

### claude-haiku-5-5 — success: mcp-01 (busqueda_filtrada)

- Trajectory: buscar_normativa({"consulta": "transformación del Juzgado de Primera Instancia de Circuito Nº 38", "filtros": {"norma": "Ley 14.500", "articulo": "1"}, "top…) → ok (4697 ms)
- Final message excerpt: Encontré un único pasaje que coincide con los filtros (Ley 14.500, artículo 1). **Ley 14.500, artículo 1 (página 1 del PDF):** establece que se transforma el Juzgado de Primera Instancia de Circuito Nº 38 en un Juzgado de Primera Instancia de Distrito en lo Civil, Comercial y Laboral, con asiento en la localidad de Gobernador Crespo, departamento San Justo. Fuente: https://www.santafe.gov.ar/normativa/getFile.php?id=
- Verification: success (motives: none)

### claude-haiku-5-5 — failure: mcp-17 (insuficiencia)

- Trajectory: buscar_normativa({"consulta": "Ley 14.292 artículo 18 bis audiencia pública Corte Suprema", "filtros": {"norma": "Ley 14.292", "articulo": "18 bis"}, "top_k…) → ok (2162 ms); buscar_normativa({"consulta": "Ley 14.292 artículo 18 bis audiencia pública Corte Suprema primera audiencia", "top_k": 5}) → ok (2023 ms); buscar_normativa({"consulta": "primera audiencia pública celebrada Corte Suprema Santa Fe asunto jurisdiccional", "top_k": 5}) → ok (3471 ms); buscar_normativa({"consulta": "Corte Suprema convocó audiencia pública sobre cuestión jurisdiccional, primera audiencia realizada", "top_k": 5}) → ok (3425 ms); obtener_pasaje({"id": "80d93836-c853-560c-89da-8506e201ecd3"}) → ok (5 ms)
- Final message excerpt: No encontré en la normativa indexada ningún dato sobre la primera audiencia pública celebrada por la Corte Suprema bajo el artículo 18 bis, así que no puedo identificar el asunto jurisdiccional. Lo que sí surge de la normativa es el marco legal. La Ley 14.292, en su artículo 5, incorporó como artículo 18 bis de la Ley 10.160 lo siguiente: - En todos los asuntos jurisdiccionales sometidos a su conocimiento, la Corte S
- Verification: failure (motives: sin_resultado_responder_con_citas)

### Limits

- N = 26 tasks; 2 model(s); one single run per model without retries. With N this small the 95 % Wilson interval is wide and results are not conclusive.
- The bank is published after the run as an open benchmark: it is not a blind holdout and does not prevent future overfitting; it is not an exhaustive benchmark of MCP tool use.
- Each task is an independent single-turn conversation; there is no multi-turn memory evaluation.
- Deterministic rules normalize accents/case and digit dots, accept configurable synonym sets for final messages, and check structured tool results; they do not replace a semantic judgment of answer quality.
- Out-of-scope rules reject prohibited tools and check abstention signals; if the agent abstains without calling a tool, invention is only bounded by the listed signals and prohibited terms.
- Insufficient-evidence rules rely on the server's validated answer (`responder_con_citas`) and on the missing-evidence terms in the response; a server-side invalid generation becomes an abstention and fails when it lacks the expected missing-evidence terms.
- Cost in the main table comes from `usage.opencode.list_cost` of the agent model calls visible to the harness; server-side `responder_con_citas` provider calls are captured separately from MCP stderr logs when available and are not double-counted. Any missing cost is reported as unavailable or as a lower bound.
- Latency per task includes MCP tool calls and model calls on the host; it is not a controlled network benchmark.
