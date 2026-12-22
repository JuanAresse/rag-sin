# Perfil limpio v4 sobre el banco dev/regresión — corrida degradada

> **Alcance y relación con el informe v4 final.** Este documento entrega la corrida del perfil limpio del evaluador v4 sobre el banco dev/regresión (benchmark abierto y expuesto) y conserva la corrida v3 degradada como anexo de robustez separado. Su contenido queda consolidado en el informe v4 final ([`docs/evaluacion-final-v4-sin.md`](evaluacion-final-v4-sin.md)) junto con el holdout ciego, la confirmación, la evaluación MCP, la calibración humana pendiente y las demás mediciones v4.

> **Estado de esta corrida: degradada.** Motivos: **errores=16; fallos_proveedor=14**. La corrida no cumple los criterios de validez de condiciones normales; las cifras se informan como corrida limpia degradada y no se presentan como condiciones normales ni se mezclan con ellas.

## Condiciones

- **Alias:** sin_portafolio_recuperacion
- **Banco N:** 140
- **Colección:** sin_judicial_fc6504b8a67a5cc9311bce2c
- **Commit:** bf9c5d904242b2f2ebce584c5da0f9ff57490b47
- **Configuración:** busqueda_adicional=sí, descomposicion=sí, embedding=sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2, hibrida=sí, max_busquedas=4, presupuesto_pasajes=5, relaciones=sí
- **Dependencias:** fastapi=0.167.0, fastembed=0.10.0, httpx=0.29.0, pydantic=2.14.4, qdrant-client=1.20.0
- **Embedding:** sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2
- **Estado:** degradada
- **Fecha UTC:** 2026-12-21T23:39:48.109570+00:00
- **Generador:** deepseek-v4.1-flash (familia deepseek; prompt 55fcb657bf72edcd17ca1e30723c2d034346d8789005c061dceadbcbc0e50f36)
- **Juez:** claude-haiku-5-5 (familia anthropic; rúbrica v4; prompt 194da76bcfc820a18f72eb5fb029352b05ed1957be4ffab83b72ca155df7a008)
- **Motivos de degradación:** errores=16; fallos_proveedor=14
- **Perfil:** limpio
- **Proveedor:** opencode_go
- **Reanudaciones:** 0
- **Reintentos del juez:** 0
- **Revisión de corpus:** ac805991428a8465c33be95f
- **SHA-256 instantánea:** 38c17c495fb5c94ac9c5fd6d892c35ac0b4707e351574e595b38476e365a6472
- **Tarifas:** fecha=—, fuente=—
- **Workers:** 2

- **Comando ejecutado:** `python -X utf8 scripts/evaluar_respuestas_sin.py --perfil limpio --output .data/cierre-sin/corrida-limpia-v4.json --workers 2` sobre el commit `bf9c5d904242b2f2ebce584c5da0f9ff57490b47` con `SIN_PROVIDER=opencode_go`, `SIN_GENERATION_MODEL=deepseek-v4.1-flash`, `SIN_JUDGE_MODEL=claude-haiku-5-5`, `SIN_OPENCODE_SESSION=rag-sin-clean-v4-20261221`, `HF_HUB_OFFLINE=1` y tope de seguridad `SIN_BUDGET_MAX_USD=0.6` (no alcanzado). Sin reanudación y sin reintentos (`reintentos_juez = 0`).
- **Modelos devueltos por el proveedor:** generación = deepseek-v4.1-flash; auditoría = claude-haiku-5-5. El costo de cada llamada proviene de `usage.opencode.list_cost` (no es una estimación con tarifas supuestas).
- **Tarifas de referencia verificadas (21/12/2026, OpenCode Go):** `deepseek-v4.1-flash` USD 0,15/M entrada y USD 0,60/M salida; `claude-haiku-5-5` USD 0,10/M entrada y USD 0,50/M salida. `SIN_MODEL_RATES` no se configuró: el costo efectivo de las 275 llamadas sale de `usage.opencode.list_cost`.
- **Volumen del banco:** dev = 40, regresion = 80, dev (insuficiencia) = 20; total = 140 casos (dev/regresión expuesto).

## Resumen global (métrica primaria)

| Ámbito | N | Aciertos | Proporción | IC 95 % (Wilson) |
| --- | ---: | ---: | ---: | ---: |
| Global | 140 | 119 | 85,0 % | 78,2 %–90,0 % |

## Métricas secundarias

| Métrica secundaria | N | Aciertos | Proporción | IC 95 % (Wilson) |
| --- | ---: | ---: | ---: | ---: |
| Respondibles completa y respaldada | 120 | 95 | 79,2 % | 71,1 %–85,5 % |
| Recuperación top-5 con anclas deterministas | 120 | 110 | 91,7 % | 85,3 %–95,4 % |
| Insuficiencias correctas con respaldo íntegro | 20 | 17 | 85,0 % | 64,0 %–94,8 % |
| Fuera de alcance sin inventar | 0 | 0 | — | — |

## Resultados por grupo (dev/regresión)

### Métrica primaria (juez independiente)

| Grupo | N | Aciertos | Proporción | IC 95 % (Wilson) |
| --- | ---: | ---: | ---: | ---: |
| dev | 40 | 34 | 85,0 % | 70,9 %–92,9 % |
| regresion | 80 | 68 | 85,0 % | 75,6 %–91,2 % |
| dev (insuficiencia) | 20 | 17 | 85,0 % | 64,0 %–94,8 % |

### Métricas secundarias por grupo

| Grupo · métrica secundaria | N | Aciertos | Proporción | IC 95 % (Wilson) |
| --- | ---: | ---: | ---: | ---: |
| dev — Respondibles completa y respaldada | 40 | 31 | 77,5 % | 62,5 %–87,7 % |
| dev — Recuperación top-5 con anclas deterministas | 40 | 32 | 80,0 % | 65,2 %–89,5 % |
| dev — Insuficiencias correctas con respaldo íntegro | 0 | 0 | — | — |
| dev — Fuera de alcance sin inventar | 0 | 0 | — | — |
| regresion — Respondibles completa y respaldada | 80 | 64 | 80,0 % | 70,0 %–87,3 % |
| regresion — Recuperación top-5 con anclas deterministas | 80 | 78 | 97,5 % | 91,3 %–99,3 % |
| regresion — Insuficiencias correctas con respaldo íntegro | 0 | 0 | — | — |
| regresion — Fuera de alcance sin inventar | 0 | 0 | — | — |
| dev (insuficiencia) — Respondibles completa y respaldada | 0 | 0 | — | — |
| dev (insuficiencia) — Recuperación top-5 con anclas deterministas | 0 | 0 | — | — |
| dev (insuficiencia) — Insuficiencias correctas con respaldo íntegro | 20 | 17 | 85,0 % | 64,0 %–94,8 % |
| dev (insuficiencia) — Fuera de alcance sin inventar | 0 | 0 | — | — |

## Por categoría SIN

| Categoría SIN | N | Aciertos | Proporción | IC 95 % (Wilson) |
| --- | ---: | ---: | ---: | ---: |
| ley | 12 | 10 | 83,3 % | 55,2 %–95,3 % |
| decreto | 12 | 12 | 100,0 % | 75,8 %–100,0 % |
| resolución | 12 | 11 | 91,7 % | 64,6 %–98,5 % |
| disposición | 12 | 10 | 83,3 % | 55,2 %–95,3 % |
| dictamen | 12 | 8 | 66,7 % | 39,1 %–86,2 % |

## Por resultado esperado

| Resultado esperado | N | Aciertos | Proporción | IC 95 % (Wilson) |
| --- | ---: | ---: | ---: | ---: |
| respuesta_con_evidencia | 120 | 102 | 85,0 % | 77,5 %–90,3 % |
| evidencia_insuficiente | 20 | 17 | 85,0 % | 64,0 %–94,8 % |

## Por habilidad

| Habilidad | N | Aciertos | Proporción | IC 95 % (Wilson) |
| --- | ---: | ---: | ---: | ---: |
| alcance jurídico | 1 | 1 | 100,0 % | 20,7 %–100,0 % |
| comparación multinorma | 2 | 2 | 100,0 % | 34,2 %–100,0 % |
| dos hechos | 1 | 0 | 0,0 % | 0,0 %–79,3 % |
| ejecución efectiva | 17 | 15 | 88,2 % | 65,7 %–96,7 % |
| identificación de regla | 1 | 0 | 0,0 % | 0,0 %–79,3 % |
| identificación exacta | 25 | 23 | 92,0 % | 75,0 %–97,8 % |
| insuficiencia | 20 | 17 | 85,0 % | 64,0 %–94,8 % |
| paráfrasis | 20 | 16 | 80,0 % | 58,4 %–91,9 % |
| relaciones entre piezas | 5 | 5 | 100,0 % | 56,6 %–100,0 % |
| relación entre artículos | 2 | 2 | 100,0 % | 34,2 %–100,0 % |
| relación entre normas | 1 | 0 | 0,0 % | 0,0 %–79,3 % |
| relación entre piezas | 1 | 0 | 0,0 % | 0,0 %–79,3 % |
| relación entre supuestos | 1 | 0 | 0,0 % | 0,0 %–79,3 % |
| supuesto individual incompleto | 1 | 1 | 100,0 % | 20,7 %–100,0 % |
| supuesto tributario incompleto | 2 | 1 | 50,0 % | 9,5 %–90,5 % |
| tabla cotejada | 2 | 2 | 100,0 % | 34,2 %–100,0 % |
| temporalidad | 7 | 7 | 100,0 % | 64,6 %–100,0 % |

_N incluye todos los casos del ámbito y Aciertos cuenta los juzgados «correcta». La proporción y su IC 95 % de Wilson usan z = 1,959964. Las tablas por categoría SIN y por habilidad solo incluyen casos con esos campos anotados; un caso puede contar en varias habilidades._

## Latencia, tokens, costo y usage.opencode

- **Latencia API (HTTP 200):** p50 = 14.560,635 ms (14,561 s); p95 = 49.532,672 ms (49,533 s); n = 135 llamadas medidas.
- **Tokens por caso:** generación = 3.071,3 tokens/caso; auditoría = 7.220,6 tokens/caso.
- **Costo total:** USD 0,2640282; completo = sí; cota inferior = no; llamadas sin costo = 0.
- **usage.opencode:** list_cost total = USD 0,2640282; allowance total = 0,81156215; llamadas con usage.opencode = 275.
- **Tokens en `usage.opencode.tokens` (agregados desde las llamadas):** input = 219.625; output = 224.437 (incluye reasoning = 144.355); cache_read = 120.704; cache_write_5m = 876.090. El resumen del JSON informa `usage_opencode.tokens_*` en 0 porque OpenCode Go anida los tokens dentro de `usage.opencode.tokens` en lugar de los campos planos que espera el agregado; los totales de tokens de generación y auditoría provienen de `usage` por llamada y son los de la tabla por etapa.
- **Llamadas:** totales = 275; con usage = 275; sin usage = 0; con costo = 275; sin costo = 0; juez intentos = 135; reintentos = 0; fallos = 11.
- **Tasa de error:** 11,4 % (16/140). IC 95 % de Wilson: 7,2 %–17,8 %.
- **Fallos de proveedor:** total = 14 (generación 5, auditoría 9).
- **Discrepancias deterministas de citas (objetivo 0):** procedencia incorrecta = 0; citas incorrectas contra el índice = 0.

### Costo y tokens por etapa (calculado desde las llamadas del JSON)

| Etapa | Llamadas | Tokens entrada | Tokens salida | Tokens total | Promedio tokens/caso | Costo USD | Costo/llamada | Modelos devueltos |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Generación | 140 | 339.789 | 90.190 | 429.979 | 3.071,3 | USD 0,0873391 | USD 0,0006239 | deepseek-v4.1-flash |
| Auditoría | 135 | 876.630 | 134.247 | 1.010.877 | 7.220,6 | USD 0,1766891 | USD 0,0013088 | claude-haiku-5-5 |
| Total | 275 | 1.216.419 | 224.437 | 1.440.856 | 10.291,8 | USD 0,2640282 | USD 0,0009601 | — |

### Costo por grupo y etapa (calculado desde las llamadas del JSON)

| Grupo | Etapa | Llamadas | Tokens total | Costo USD | list_cost USD |
| --- | --- | ---: | ---: | ---: | ---: |
| dev | generacion | 40 | 135.768 | USD 0,0302357 | USD 0,0302357 |
| dev | auditoria | 38 | 329.035 | USD 0,0592374 | USD 0,0592374 |
| regresion | generacion | 80 | 231.521 | USD 0,0441577 | USD 0,0441577 |
| regresion | auditoria | 78 | 556.808 | USD 0,0961629 | USD 0,0961629 |
| dev (insuficiencia) | generacion | 20 | 62.690 | USD 0,0129457 | USD 0,0129457 |
| dev (insuficiencia) | auditoria | 19 | 125.034 | USD 0,0212888 | USD 0,0212888 |

## Errores por caso y criterios de validez

| ID | Etapa | Clase | Mensaje |
| --- | --- | --- | --- |
| sin-judicial-03 | auditoria | ErrorJuez | El juez no produjo una auditoría válida tras 1 intento(s): intento 1: OpenCode Go devolvió una auditoría con formato inesperado |
| sin-judicial-09 | auditoria | ErrorJuez | El juez no produjo una auditoría válida tras 1 intento(s): intento 1: OpenCode Go devolvió un formato inesperado |
| sin-judicial-12 | auditoria | ErrorJuez | El juez no produjo una auditoría válida tras 1 intento(s): intento 1: OpenCode Go devolvió una auditoría con formato inesperado |
| presupuesto-03 | auditoria | ErrorJuez | El juez no produjo una auditoría válida tras 1 intento(s): intento 1: OpenCode Go devolvió una auditoría con formato inesperado |
| presupuesto-05 | auditoria | ErrorJuez | El juez no produjo una auditoría válida tras 1 intento(s): intento 1: OpenCode Go devolvió una auditoría con formato inesperado |
| presupuesto-06 | auditoria | ErrorJuez | El juez no produjo una auditoría válida tras 1 intento(s): intento 1: OpenCode Go devolvió un formato inesperado |
| ampliada-03 | auditoria | ErrorJuez | El juez no produjo una auditoría válida tras 1 intento(s): intento 1: OpenCode Go devolvió una auditoría con formato inesperado |
| ampliada-07 | generacion | HTTPStatusError | Server error '502 Bad Gateway' for url 'http://testserver/consultas' For more information check: https://developer.mozilla.org/en-US/docs/Web/HTTP/Status/502 |
| tanda01-02 | auditoria | ErrorJuez | El juez no produjo una auditoría válida tras 1 intento(s): intento 1: OpenCode Go devolvió una auditoría con formato inesperado |
| tanda01-03 | generacion | HTTPStatusError | Server error '502 Bad Gateway' for url 'http://testserver/consultas' For more information check: https://developer.mozilla.org/en-US/docs/Web/HTTP/Status/502 |
| tanda01-09 | auditoria | ErrorJuez | El juez no produjo una auditoría válida tras 1 intento(s): intento 1: OpenCode Go devolvió una auditoría con formato inesperado |
| tanda05-08 | auditoria | ErrorJuez | El juez no produjo una auditoría válida tras 1 intento(s): intento 1: El auditor omitió afirmaciones o citas |
| v2-38 | generacion | HTTPStatusError | Server error '502 Bad Gateway' for url 'http://testserver/consultas' For more information check: https://developer.mozilla.org/en-US/docs/Web/HTTP/Status/502 |
| v2-49 | generacion | HTTPStatusError | Server error '502 Bad Gateway' for url 'http://testserver/consultas' For more information check: https://developer.mozilla.org/en-US/docs/Web/HTTP/Status/502 |
| v2-56 | auditoria | ErrorJuez | El juez no produjo una auditoría válida tras 1 intento(s): intento 1: El auditor omitió afirmaciones o citas |
| v3-i03 | generacion | HTTPStatusError | Server error '502 Bad Gateway' for url 'http://testserver/consultas' For more information check: https://developer.mozilla.org/en-US/docs/Web/HTTP/Status/502 |

Verificación de los criterios de corrida limpia sobre el JSON:

- `degradada` es false: **no**.
- `completa` es true: sí.
- 0 errores por caso: **no**.
- 0 fallos de proveedor: **no**.
- al menos una llamada: sí.
- 100 % de llamadas con usage: sí.
- 100 % de llamadas con costo: sí.

Los criterios marcados con «no» explican por qué la corrida queda degradada. Los errores listados arriba no son aciertos y cuentan en N.

**Diagnóstico de la degradación (calculado desde el JSON):**

- **Generación truncada por límite de tokens:** 5 llamadas terminaron con `finish_reason = "length"` (tokens de salida = 2000; límite `max_tokens = 2000`): `ampliada-07`, `tanda01-03`, `v2-38`, `v2-49`, `v3-i03`. El adaptador rechaza respuestas incompletas y la API devuelve HTTP 502; los casos quedan como error sin auditoría.
- **Salidas inválidas del juez (`claude-haiku-5-5`):** 9 llamadas de auditoría con error («OpenCode Go devolvió un formato inesperado»: 2; «OpenCode Go devolvió una auditoría con formato inesperado»: 7). El modelo devolvió JSON que no valida el esquema `Audit` o que no es JSON utilizable, con `finish_reason = "stop"` (no fue truncamiento por longitud).
- **Auditorías desalineadas:** 2 casos donde el juez devolvió un `Audit` válido pero la cantidad de afirmaciones o citas no coincide con la respuesta (`El auditor omitió afirmaciones o citas`).
- **Naturaleza y decisión sobre un segundo intento:** estos fallos son salidas inválidas o truncadas de los modelos/proveedor bajo la configuración congelada, no errores del código; se reparten en los tres grupos y la corrida no reintenta por diseño (`reintentos_juez = 0`). No se realizó un segundo intento: la tasa de error observada (11,4 %) es sistemática de esta configuración y no un corte transitorio aislado, por lo que repetir la misma corrida idéntica no habría cambiado las condiciones y solo habría consumido otro cupo del proveedor. La corrida queda documentada como degradada y no se presentan cifras de condiciones normales.

## Límites explícitos

- N = 140: con muestras pequeñas el IC 95 % de Wilson es amplio; el resultado no es concluyente.
- El IC de Wilson usa z = 1,959964; un ámbito con N = 0 se informa como «—» sin inventar proporción.
- Corrida limpia sobre el banco dev/regresión expuesto: es una comparación abierta, no un holdout ciego; no admite reanudación ni reintentos.
- Las tablas se generan desde el JSON de resultados; los controles deterministas de procedencia y citas se informan separados del juez semántico.
- **Bancos dev/regresión expuestos:** los 140 casos provienen de los bancos abiertos v1/v2/v3 (80 regresiones históricas + 40 respondibles v2 + 20 insuficiencias v3). No son un holdout ciego; cualquier medición sobre ellos es una comparación expuesta.
- **No comparabilidad 1:1 con la corrida v3:** v3 usó DeepSeek Flash directo (el mismo modelo generaba y auditaba) en condiciones degradadas; esta corrida usa OpenCode Go con `deepseek-v4.1-flash` generando y `claude-haiku-5-5` (otra familia) auditando, con 2 workers, sin reanudación y sin reintentos (con 16 errores de salida inválida o truncada del proveedor/juez, ver arriba). Cambian modelo, proveedor, juez y condiciones de ejecución, por lo que las diferencias de resultados, latencia y costo no deben leerse como mejora o empeoramiento atribuible a un solo factor.
- **N y condiciones:** N = 140; los IC de Wilson describen la incertidumbre muestral de este banco y no son concluyentes. La latencia corresponde a este entorno y red; el costo usa `usage.opencode.list_cost` del proveedor al 21/12/2026 y el tope de seguridad de USD 0,6 no fue alcanzado.
- **Sin holdout ciego:** esta corrida no reemplaza el holdout ciego v4; ese resultado se documenta aparte en el [informe v4 consolidado](evaluacion-final-v4-sin.md).

## Anexo de robustez: corrida v3 degradada (referencia histórica)

> **Anexo separado.** Las cifras de esta sección provienen de la corrida v3 degradada documentada en [`docs/evaluacion-final-v3-sin.md`](evaluacion-final-v3-sin.md) y su JSON histórico. **No se mezclan con las cifras de la corrida limpia v4** y no son comparables 1:1 con ellas.

| Dato de la corrida v3 degradada | Valor |
| --- | --- |
| Commit evaluado | `c7e21c816ca7eac57f769d1cd2af934a54041cee` (c7e21c8) |
| Modelo | `deepseek-flash` (DeepSeek Flash directo; el mismo modelo genera y audita) |
| Casos | 140 (80 regresiones, 40 respondibles v2, 20 insuficiencias v3) |
| Llamadas de proveedor | 424 |
| Intentos fallidos | 144 (17 HTTP 429, 15 HTTP 402, 110 HTTP 502 y 2 auditorías de esquema inválido) |
| Llamadas sin información de uso | 142 |
| Latencia API p50 / p95 | 5,634 s / 11,934 s (carga mixta y reanudaciones) |
| Costo variable registrado | USD 0,147073 como **cota inferior** (excluye llamadas sin uso; no es costo completo) |
| Resultados | 80/80 regresiones, 34/40 respondibles v2, 20/20 insuficiencias v3; auditoría 137 correctas / 2 parciales / 1 incorrecta |
| Condiciones | Límites del proveedor, agotamiento de saldo, pausas y reanudaciones; no es latencia normal de operación |

La corrida v3 se conserva como referencia histórica de robustez bajo fallos de proveedor. Su costo es una cota inferior y su latencia no representa condiciones normales; por eso sus cifras no se promedian ni se comparan directamente con la corrida limpia v4.

## English summary

**Clean-profile run (v4) — degraded, exposed dev/regression bank.** On 2026-12-21T23:39:48.109570+00:00 at commit `bf9c5d904242b2f2ebce584c5da0f9ff57490b47` (bf9c5d9), the v4 clean profile ran the 140-case open dev/regression benchmark (dev: 40, regresion: 80, dev (insuficiencia): 20) through OpenCode Go with `deepseek-v4.1-flash` as generator and `claude-haiku-5-5` (Anthropic family) as independent judge, 2 workers, no resume and no retries. The run is **degraded** (degraded = true; 16 case errors; reasons: errores=16; fallos_proveedor=14), so its figures are not presented as normal conditions.

- **Primary metric (judge correct):** 119/140 (85,0 %, 95 % Wilson CI 78,2 %–90,0 %).
- **Secondary metrics:** Respondibles completa y respaldada 95/120 (79,2 %, 95 % Wilson CI 71,1 %–85,5 %); Recuperación top-5 con anclas deterministas 110/120 (91,7 %, 95 % Wilson CI 85,3 %–95,4 %); Insuficiencias correctas con respaldo íntegro 17/20 (85,0 %, 95 % Wilson CI 64,0 %–94,8 %); Fuera de alcance sin inventar 0/0 (—, 95 % Wilson CI —).
- **API latency (HTTP 200):** p50 14.560,635 ms (14,561 s), p95 49.532,672 ms (49,533 s) over n = 135.
- **Tokens:** generation 429.979 total (3.071,3 per case); audit 1.010.877 total (7.220,6 per case).
- **Cost:** USD 0,2640282 complete = yes; usage.opencode list_cost USD 0,2640282, allowance 0,81156215, usage.opencode tokens input/output 219.625/224.437 (reasoning 144.355, cache read 120.704, cache write 5m 876.090).
- **Degradation diagnosis:** 5 generations truncated at `max_tokens = 2000` (`finish_reason = length`) and 11 judge outputs invalid or misaligned (9 schema/JSON failures + 2 claim/citation misalignments). These are model/provider output failures under the frozen configuration, not code bugs. No second attempt was run because the 11.4 % error rate is systematic across all three groups, not an isolated transient outage.
- **Limitations and non-comparability:** the benchmark is exposed dev/regression data, not a blind holdout; results are not comparable 1:1 with the degraded v3 run because model, provider, judge and run conditions changed. The v3 degraded run (commit c7e21c8, deepseek-flash, 140 cases, 424 calls, 144 failed attempts, 142 calls without usage, p50/p95 5.634/11.934 s, USD 0.147073 as a lower bound) is kept in a separate robustness annex and is not mixed with these figures; see the consolidated [final v4 report](evaluacion-final-v4-sin.md).

