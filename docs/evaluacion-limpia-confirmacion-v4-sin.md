# Corrida limpia de confirmación v4 sobre el banco dev/regresión

> **Alcance.** Este documento entrega la corrida limpia de confirmación del perfil `limpio` del evaluador v4 (issue #21) sobre el banco dev/regresión expuesto, ejecutada en el commit D `387291c1a1c83b8566724604e318bed393374a01` tras el fix de robustez (razonamiento desactivado en DeepSeek y hasta 2 reintentos acotados del juez). El holdout ciego v4 se documenta en [`evaluacion-final-v4-sin.md`](evaluacion-final-v4-sin.md), que consolida todas las mediciones v4.

> **Estado de esta corrida: degradada.** Motivos: errores=2. No cumple los criterios de corrida limpia de condiciones normales; sus cifras se informan como corrida degradada y no se presentan como condiciones normales. No se repitió a ciegas.

## Condiciones de la corrida

- **Fecha UTC real (inicio):** `2026-12-22T01:10:43.401432+00:00`
- **Fin UTC y duración:** `2026-12-22T01:33:57.664776+00:00`; 1.413,0 s
- **Commit:** `387291c1a1c83b8566724604e318bed393374a01` (commit congelado D; árbol Git limpio)
- **Perfil:** `limpio`
- **Workers:** 2
- **Sesión OpenCode Go (`SIN_OPENCODE_SESSION`):** `rag-sin-clean-conf-v4-20261222`
- **Reintentos del juez:** 2 por caso (solo ante salida inválida o desalineada, con nota de corrección en el mensaje `user`; la respuesta evaluada nunca se regenera)
- **Reanudaciones:** 0 (el perfil limpio no admite reanudación)
- **Proveedor:** OpenCode Go (`opencode_go`); generador `deepseek-v4.1-flash`; juez `claude-haiku-5-5` (familia distinta)
- **Modelos devueltos por el proveedor:** generación = deepseek-v4.1-flash; auditoría = claude-haiku-5-5
- **Razonamiento:** `thinking: disabled` para `deepseek-v4.1-flash` en OpenCode Go (condición heredada de v3; addendum del ADR 0010); `claude-haiku-5-5` sin campo `thinking`.
- **Dependencias:** fastapi=0.167.0, fastembed=0.10.0, httpx=0.29.0, pydantic=2.14.4, qdrant-client=1.20.0
- **Embedding:** `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`
- **Colección / revisión / instantánea:** `sin_judicial_fc6504b8a67a5cc9311bce2c` / `ac805991428a8465c33be95f` / `38c17c495fb5c94ac9c5fd6d892c35ac0b4707e351574e595b38476e365a6472`
- **Configuración:** `{"presupuesto_pasajes": 5, "max_busquedas": 4, "hibrida": true, "descomposicion": true, "relaciones": true, "busqueda_adicional": true, "embedding": "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"}`
- **Banco:** dev/regresión expuesto de 140 casos (80 regresiones históricas, 40 respondibles v2, 20 insuficiencias v3); `banco_final_sha256` `ec429d1143e0a1b1fff9d3f8a478aa985e53ab520db11ab2ab1fcd1a65351774`; `banco_respondibles_sha256` `234944d625c242967c2994eccf93a5a0740c05b7ef2f3544f1b0462894ac0a74`.
- **Tarifas:** `usage.opencode.list_cost` de OpenCode Go (no se configuró `SIN_MODEL_RATES`); tarifas de referencia verificadas el 21/12/2026: `deepseek-v4.1-flash` USD 0,15/M entrada y USD 0,60/M salida; `claude-haiku-5-5` USD 0,10/M entrada y USD 0,50/M salida.
- **Tope de presupuesto por corrida (`SIN_BUDGET_MAX_USD`):** 0,6 USD (no alcanzado).
- **Comando ejecutado:** `C:\Users\juana\rag\.venv\Scripts\python.exe -X utf8 scripts/evaluar_respuestas_sin.py --perfil limpio --output .data/cierre-sin/corrida-limpia-confirmacion-v4.json --workers 2` con `SIN_PROVIDER=opencode_go`, `SIN_GENERATION_MODEL=deepseek-v4.1-flash`, `SIN_JUDGE_MODEL=claude-haiku-5-5`, `HF_HUB_OFFLINE=1`, `SIN_BUDGET_MAX_USD=0.6` y `SIN_OPENCODE_SESSION=rag-sin-clean-conf-v4-20261222`.

### Criterios de validez de la corrida limpia

| Criterio | Valor | Cumple |
| --- | --- | --- |
| `degradada` es false | true | no |
| `completa` es true | true | sí |
| 0 errores por caso | 2 | no |
| 0 fallos de generación | 0 | sí |
| 0 fallos de transporte | 0 | sí |
| Al menos una llamada | 300 | sí |
| 100 % llamadas con usage | 300/300 | sí |
| 100 % llamadas con costo | 300/300 | sí |

**Naturaleza de la degradación:** 2 error(es) por caso, etapa {"auditoria": 2}; fallos de generación = 0; fallos de transporte = 0; llamadas de auditoría con fallo de formato/incompleta = 17. Casos con al menos un reintento del juez: 16 (sin-judicial-06, sin-judicial-15, sin-judicial-16, presupuesto-04, presupuesto-05, ampliada-02, ampliada-03, ampliada-15, tanda02-02, tanda02-06, tanda04-01, tanda04-02, v2-20, v2-30, v2-31, v2-49); casos que agotaron los intentos y quedaron con fallo final del juez: 2 (sin-judicial-15, presupuesto-05). Los errores cuentan en N y no como aciertos.

## Resultados

### Métrica primaria global (juez independiente: casos «correcta» sobre N)

| Ámbito | N | Aciertos | Proporción | IC 95 % (Wilson) |
| --- | ---: | ---: | ---: | ---: |
| Global | 140 | 132 | 94,3 % | 89,1 %–97,1 % |

### Métricas secundarias globales

| Métrica secundaria | N | Aciertos | Proporción | IC 95 % (Wilson) |
| --- | ---: | ---: | ---: | ---: |
| Respondibles completa y respaldada | 120 | 108 | 90,0 % | 83,3 %–94,2 % |
| Recuperación top-5 con anclas deterministas | 120 | 114 | 95,0 % | 89,5 %–97,7 % |
| Insuficiencias correctas con respaldo íntegro | 20 | 20 | 100,0 % | 83,9 %–100,0 % |
| Fuera de alcance sin inventar | 0 | 0 | — | — |

### Por grupo (métrica primaria)

| Grupo | N | Aciertos | Proporción | IC 95 % (Wilson) |
| --- | ---: | ---: | ---: | ---: |
| dev | 40 | 35 | 87,5 % | 73,9 %–94,5 % |
| regresion | 80 | 77 | 96,2 % | 89,5 %–98,7 % |
| dev (insuficiencia) | 20 | 20 | 100,0 % | 83,9 %–100,0 % |

### Métricas secundarias por grupo

| Grupo · métrica secundaria | N | Aciertos | Proporción | IC 95 % (Wilson) |
| --- | ---: | ---: | ---: | ---: |
| dev — Respondibles completa y respaldada | 40 | 32 | 80,0 % | 65,2 %–89,5 % |
| dev — Recuperación top-5 con anclas deterministas | 40 | 34 | 85,0 % | 70,9 %–92,9 % |
| dev — Insuficiencias correctas con respaldo íntegro | 0 | 0 | — | — |
| dev — Fuera de alcance sin inventar | 0 | 0 | — | — |
| regresion — Respondibles completa y respaldada | 80 | 76 | 95,0 % | 87,8 %–98,0 % |
| regresion — Recuperación top-5 con anclas deterministas | 80 | 80 | 100,0 % | 95,4 %–100,0 % |
| regresion — Insuficiencias correctas con respaldo íntegro | 0 | 0 | — | — |
| regresion — Fuera de alcance sin inventar | 0 | 0 | — | — |
| dev (insuficiencia) — Respondibles completa y respaldada | 0 | 0 | — | — |
| dev (insuficiencia) — Recuperación top-5 con anclas deterministas | 0 | 0 | — | — |
| dev (insuficiencia) — Insuficiencias correctas con respaldo íntegro | 20 | 20 | 100,0 % | 83,9 %–100,0 % |
| dev (insuficiencia) — Fuera de alcance sin inventar | 0 | 0 | — | — |

### Por categoría SIN (métrica primaria)

| Categoría SIN | N | Aciertos | Proporción | IC 95 % (Wilson) |
| --- | ---: | ---: | ---: | ---: |
| ley | 12 | 12 | 100,0 % | 75,8 %–100,0 % |
| decreto | 12 | 11 | 91,7 % | 64,6 %–98,5 % |
| resolución | 12 | 11 | 91,7 % | 64,6 %–98,5 % |
| disposición | 12 | 12 | 100,0 % | 75,8 %–100,0 % |
| dictamen | 12 | 9 | 75,0 % | 46,8 %–91,1 % |

### Por resultado esperado (métrica primaria)

| Resultado esperado | N | Aciertos | Proporción | IC 95 % (Wilson) |
| --- | ---: | ---: | ---: | ---: |
| respuesta_con_evidencia | 120 | 112 | 93,3 % | 87,4 %–96,6 % |
| evidencia_insuficiente | 20 | 20 | 100,0 % | 83,9 %–100,0 % |

### Por habilidad (métrica primaria)

| Habilidad | N | Aciertos | Proporción | IC 95 % (Wilson) |
| --- | ---: | ---: | ---: | ---: |
| alcance jurídico | 1 | 1 | 100,0 % | 20,7 %–100,0 % |
| comparación multinorma | 2 | 2 | 100,0 % | 34,2 %–100,0 % |
| dos hechos | 1 | 1 | 100,0 % | 20,7 %–100,0 % |
| ejecución efectiva | 17 | 17 | 100,0 % | 81,6 %–100,0 % |
| identificación de regla | 1 | 0 | 0,0 % | 0,0 %–79,3 % |
| identificación exacta | 25 | 23 | 92,0 % | 75,0 %–97,8 % |
| insuficiencia | 20 | 20 | 100,0 % | 83,9 %–100,0 % |
| paráfrasis | 20 | 16 | 80,0 % | 58,4 %–91,9 % |
| relaciones entre piezas | 5 | 4 | 80,0 % | 37,6 %–96,4 % |
| relación entre artículos | 2 | 2 | 100,0 % | 34,2 %–100,0 % |
| relación entre normas | 1 | 0 | 0,0 % | 0,0 %–79,3 % |
| relación entre piezas | 1 | 0 | 0,0 % | 0,0 %–79,3 % |
| relación entre supuestos | 1 | 1 | 100,0 % | 20,7 %–100,0 % |
| supuesto individual incompleto | 1 | 1 | 100,0 % | 20,7 %–100,0 % |
| supuesto tributario incompleto | 2 | 2 | 100,0 % | 34,2 %–100,0 % |
| tabla cotejada | 2 | 2 | 100,0 % | 34,2 %–100,0 % |
| temporalidad | 7 | 7 | 100,0 % | 64,6 %–100,0 % |

_N incluye todos los casos del ámbito y Aciertos cuenta los juzgados «correcta». La proporción y su IC 95 % de Wilson usan z = 1,959964. Las tablas por categoría SIN y por habilidad solo incluyen casos con esos campos anotados; un caso puede contar en varias habilidades._

## Controles deterministas, errores y reintentos del juez

- **Discrepancias deterministas de citas (objetivo 0):** procedencia incorrecta = 0; citas incorrectas contra el índice = 0.
- **Distribución de corrección del juez:** `{"correcta": 132, "parcial": 6}`.
- **Distribución de estado de respuesta:** `{"abstencion": 21, "completa": 113, "parcial": 6}`.
- **Tasa de error:** 1,4 % (2/140); IC 95 % de Wilson: 0,4 %–5,1 %.
- **Auditados:** 138 de 140; **errores:** 2; **motivos de degradación:** errores=2.

### Errores por caso

| ID | Etapa | Clase | Mensaje |
| --- | --- | --- | --- |
| sin-judicial-15 | auditoria | ErrorJuez | El juez no produjo una auditoría válida tras 3 intento(s): intento 1: El auditor omitió afirmaciones o citas; intento 2: El auditor omitió afirmaciones o citas; intento 3: OpenCode Go devolvió un formato inesperado |
| presupuesto-05 | auditoria | ErrorJuez | El juez no produjo una auditoría válida tras 3 intento(s): intento 1: OpenCode Go devolvió una auditoría con formato inesperado; intento 2: OpenCode Go devolvió una auditoría con formato inesperado; intento 3: OpenCode Go devolvió una auditoría con formato inesperado |

### Reintentos del juez

- Reintentos permitidos por caso: **2** (solo ante salida inválida o desalineada del juez; la respuesta evaluada nunca se regenera).
- Llamadas de auditoría (intentos): **160**; reintentos efectivos: **20**; fallos finales del juez: **2**.
- Casos con al menos un reintento: **16** (sin-judicial-06, sin-judicial-15, sin-judicial-16, presupuesto-04, presupuesto-05, ampliada-02, ampliada-03, ampliada-15, tanda02-02, tanda02-06, tanda04-01, tanda04-02, v2-20, v2-30, v2-31, v2-49); casos que agotaron los intentos y quedaron con fallo final del juez: **2** (sin-judicial-15, presupuesto-05).

| ID | Intentos registrados | Llamadas de auditoría | Fallo final | Detalle de intentos |
| --- | ---: | ---: | --- | --- |
| sin-judicial-06 | 3 | 3 | — | intento 1: ok, finish=stop, tokens_salida=1307; intento 2: error (OpenCode Go devolvió una auditoría con formato inesperado), finish=stop, tokens_salida=959; intento 3: ok, finish=stop, tokens_salida=1252 |
| sin-judicial-15 | 3 | 3 | El juez no produjo una auditoría válida tras 3 intento(s): intento 1: El auditor omitió afirmaciones o citas; intento 2: El auditor omitió afirmaciones o citas; intento 3: OpenCode Go devolvió un formato inesperado | intento 1: ok, finish=stop, tokens_salida=1365; intento 2: ok, finish=stop, tokens_salida=1584; intento 3: error (OpenCode Go devolvió un formato inesperado), finish=stop, tokens_salida=1794 |
| sin-judicial-16 | 2 | 2 | — | intento 1: error (OpenCode Go devolvió una auditoría con formato inesperado), finish=stop, tokens_salida=753; intento 2: ok, finish=stop, tokens_salida=1115 |
| presupuesto-04 | 2 | 2 | — | intento 1: error (OpenCode Go devolvió una auditoría con formato inesperado), finish=stop, tokens_salida=1085; intento 2: ok, finish=stop, tokens_salida=1170 |
| presupuesto-05 | 3 | 3 | El juez no produjo una auditoría válida tras 3 intento(s): intento 1: OpenCode Go devolvió una auditoría con formato inesperado; intento 2: OpenCode Go devolvió una auditoría con formato inesperado; intento 3: OpenCode Go devolvió una auditoría con formato inesperado | intento 1: error (OpenCode Go devolvió una auditoría con formato inesperado), finish=stop, tokens_salida=801; intento 2: error (OpenCode Go devolvió una auditoría con formato inesperado), finish=stop, tokens_salida=831; intento 3: error (OpenCode Go devolvió una auditoría con formato inesperado), finish=stop, tokens_salida=653 |
| ampliada-02 | 2 | 2 | — | intento 1: error (OpenCode Go devolvió una auditoría con formato inesperado), finish=stop, tokens_salida=566; intento 2: ok, finish=stop, tokens_salida=694 |
| ampliada-03 | 2 | 2 | — | intento 1: error (OpenCode Go devolvió una auditoría con formato inesperado), finish=stop, tokens_salida=610; intento 2: ok, finish=stop, tokens_salida=968 |
| ampliada-15 | 3 | 3 | — | intento 1: ok, finish=stop, tokens_salida=1452; intento 2: error (OpenCode Go devolvió una auditoría con formato inesperado), finish=stop, tokens_salida=1306; intento 3: ok, finish=stop, tokens_salida=1613 |
| tanda02-02 | 2 | 2 | — | intento 1: error (OpenCode Go devolvió una auditoría con formato inesperado), finish=stop, tokens_salida=847; intento 2: ok, finish=stop, tokens_salida=816 |
| tanda02-06 | 2 | 2 | — | intento 1: error (OpenCode Go devolvió una auditoría con formato inesperado), finish=stop, tokens_salida=459; intento 2: ok, finish=stop, tokens_salida=824 |
| tanda04-01 | 2 | 2 | — | intento 1: error (OpenCode Go devolvió una auditoría con formato inesperado), finish=stop, tokens_salida=536; intento 2: ok, finish=stop, tokens_salida=977 |
| tanda04-02 | 2 | 2 | — | intento 1: error (OpenCode Go devolvió una auditoría con formato inesperado), finish=stop, tokens_salida=749; intento 2: ok, finish=stop, tokens_salida=1007 |
| v2-20 | 2 | 2 | — | intento 1: error (OpenCode Go devolvió una auditoría con formato inesperado), finish=stop, tokens_salida=755; intento 2: ok, finish=stop, tokens_salida=803 |
| v2-30 | 2 | 2 | — | intento 1: ok, finish=stop, tokens_salida=2115; intento 2: ok, finish=stop, tokens_salida=1585 |
| v2-31 | 2 | 2 | — | intento 1: error (OpenCode Go devolvió una auditoría con formato inesperado), finish=stop, tokens_salida=639; intento 2: ok, finish=stop, tokens_salida=872 |
| v2-49 | 2 | 2 | — | intento 1: error (OpenCode Go devolvió una respuesta incompleta), finish=length, tokens_salida=3500; intento 2: ok, finish=stop, tokens_salida=2583 |

## Latencia, tokens, costo y usage.opencode

- **Latencia API (HTTP 200):** p50 = 7.161,224 ms (7,161 s); p95 = 43.975,282 ms (43,975 s); n = 140 llamadas medidas.
- **Tokens de generación:** total = 358.017 (entrada = 336.289, salida = 21.728); promedio por caso = 2.557,3; llamadas = 140.
- **Tokens de auditoría:** total = 1.258.128 (entrada = 1.086.384, salida = 171.744); promedio por caso = 8.986,6; llamadas = 160.
- **Costo total:** USD 0,31563518 (completo); llamadas = 300; llamadas sin costo = 0; cota inferior = no.
- **usage.opencode agregado (campos del JSON):** list_cost = 0,315635180; allowance = 0,993662970; tokens entrada = 0; tokens salida = 0; llamadas con usage.opencode = 300.
- **usage.opencode crudo por llamada (agregado desde `usage.opencode.tokens`):** llamadas con usage.opencode = 300; list_cost = 0,315635180; allowance = 0,993662970; input = 231.713; output = 193.472 (reasoning = 95.847); cache_read = 123.010; cache_write_5m = 1.067.950; cache_write_1h = 0; billing_source = {"go-plus": 300}. _Los campos planos `tokens_entrada/salida/total` del resumen JSON quedan en 0 cuando OpenCode Go anida los tokens en `usage.opencode.tokens`; los totales de la tabla por etapa provienen de `usage` por llamada._
- **Fallos de proveedor (informativo):** total = 17 (generación 0, auditoría 17).
- **Fallos de transporte:** total = 0 (generación 0, auditoría 0).
- **Fallos de formato de auditoría (no transporte):** 17.
- **Llamadas:** totales = 300; con usage = 300; sin usage = 0; con costo = 300; sin costo = 0.
- **Juez:** intentos = 160; reintentos = 20; fallos = 2.
- **Tasa de error:** 1,4 % (2/140); IC 95 % de Wilson: 0,4 %–5,1 %.
- **Discrepancias deterministas de citas (objetivo 0):** procedencia incorrecta = 0; citas incorrectas contra el índice = 0.

### Costo y tokens por etapa (calculado desde las llamadas del JSON)

| Etapa | Llamadas | Tokens entrada | Tokens salida | Tokens total | Promedio tokens/caso | Costo USD | Costo/llamada | Modelos devueltos |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Generación | 140 | 336.289 | 21.728 | 358.017 | 2.557,3 | USD 0,09602707 | USD 0,00068591 | deepseek-v4.1-flash |
| Auditoría | 160 | 1.086.384 | 171.744 | 1.258.128 | 8.986,6 | USD 0,21960811 | USD 0,00137255 | claude-haiku-5-5 |
| Total | 300 | 1.422.673 | 193.472 | 1.616.145 | 11.543,9 | USD 0,31563518 | USD 0,00105212 | — |

### Costo por grupo y etapa (calculado desde las llamadas del JSON)

| Grupo | Etapa | Llamadas | Tokens total | Costo USD | list_cost USD |
| --- | --- | ---: | ---: | ---: | ---: |
| regresion | generacion | 80 | 195.784 | USD 0,05065537 | USD 0,05065537 |
| regresion | auditoria | 96 | 719.020 | USD 0,12276172 | USD 0,12276172 |
| dev | generacion | 40 | 109.384 | USD 0,0312158 | USD 0,0312158 |
| dev | auditoria | 44 | 405.632 | USD 0,07374008 | USD 0,07374008 |
| dev (insuficiencia) | generacion | 20 | 52.849 | USD 0,0141559 | USD 0,0141559 |
| dev (insuficiencia) | auditoria | 20 | 133.476 | USD 0,02310631 | USD 0,02310631 |

## Comparación honesta con la primera corrida limpia degradada (bf9c5d9)

La primera corrida del perfil limpio se ejecutó el 21/12/2026 en el commit `bf9c5d904242b2f2ebce584c5da0f9ff57490b47` (`bf9c5d9`), antes del fix de robustez: sin `thinking: disabled` para `deepseek-v4.1-flash` y con 0 reintentos del juez. Terminó degradada (16 errores: 5 generaciones truncadas en `max_tokens = 2000` con `finish_reason = length` y 11 auditorías inválidas o desalineadas) y se documentó en `docs/evaluacion-limpia-v4-sin.md` (rama `p1/t21-limpia`). La tabla siguiente se calcula desde ambos JSON; la diferencia de condiciones (razonamiento desactivado y reintentos acotados del juez) se declara explícitamente y no se atribuye a un solo factor.

| Dato | Primera corrida degradada (bf9c5d9) | Confirmación (commit D) |
| --- | --- | --- |
| Fecha UTC | `2026-12-21T23:39:48.109570+00:00` | `2026-12-22T01:10:43.401432+00:00` |
| Commit | `bf9c5d904242b2f2ebce584c5da0f9ff57490b47` | `387291c1a1c83b8566724604e318bed393374a01` |
| Reintentos del juez | 0 | 2 |
| Workers | 2 | 2 |
| Estado | degradada (errores=16; fallos_proveedor=14) | degradada (errores=2) |
| Errores por caso | 16/140 | 2/140 |
| Primaria (juez correcta) | 119/140 (85,0 %, IC 78,2 %–90,0 %) | 132/140 (94,3 %, IC 89,1 %–97,1 %) |
| Secundaria: respondibles completa y respaldada | 95/120 (79,2 %, IC 71,1 %–85,5 %) | 108/120 (90,0 %, IC 83,3 %–94,2 %) |
| Secundaria: recuperación top-5 | 110/120 (91,7 %, IC 85,3 %–95,4 %) | 114/120 (95,0 %, IC 89,5 %–97,7 %) |
| Secundaria: insuficiencias correctas | 17/20 (85,0 %, IC 64,0 %–94,8 %) | 20/20 (100,0 %, IC 83,9 %–100,0 %) |
| Latencia API p50 / p95 (HTTP 200) | 14.560,635 ms / 49.532,672 ms (n=135) | 7.161,224 ms / 43.975,282 ms (n=140) |
| Tokens generación / auditoría (total) | 429.979 / 1.010.877 | 358.017 / 1.258.128 |
| Llamadas (totales; con usage; sin uso; con costo) | 275; 275; 0; 275 | 300; 300; 0; 300 |
| Juez: intentos / reintentos / fallos | 135 / 0 / 11 | 160 / 20 / 2 |
| Fallos de proveedor (informativo) | 14 | 17 |
| Fallos de transporte | — (campo no agregado en el JSON previo) | 0 |
| Costo total (`list_cost`) | USD 0,26402820 (completo=sí) | USD 0,31563518 (completo=sí) |
| usage.opencode list_cost / allowance | 0,264028200 / 0,811562150 | 0,315635180 / 0,993662970 |
| usage.opencode tokens crudos input / output / reasoning | 219.625 / 224.437 / 144.355 | 231.713 / 193.472 / 95.847 |

_La primera corrida no registraba `fallos_transporte` como campo agregado (su JSON es anterior al fix de robustez); su `fallos_proveedor` total (14) se desglosa en 5 de generación y 9 de auditoría._

**Lectura honesta:** la corrida de confirmación reduce los errores por caso de 16 a 2 y la tasa de error de 11,4 % a 1,4 %, con 0 fallos de generación y 0 fallos de transporte, pero no cumple el criterio de 0 errores por caso y por eso queda degradada; se documenta tal como ocurrió, sin repetirla ni presentarla como condiciones normales. El cambio respecto de la primera corrida degradada combina dos modificaciones de configuración (razonamiento desactivado en DeepSeek y reintentos acotados del juez) y no permite separar sus contribuciones individuales. Las cifras de la primera corrida degradada no se presentan como condiciones normales y esta corrida degradada tampoco.

## Límites explícitos

- **Banco expuesto, no holdout:** los 140 casos son el benchmark abierto dev/regresión (80 regresiones históricas, 40 respondibles v2 ya expuestos, 20 insuficiencias v3). Cualquier medición aquí es una comparación expuesta; el holdout ciego v4 se reporta aparte.
- **Muestra e intervalos:** N = 140; los IC 95 % de Wilson (z = 1,959964) describen la incertidumbre muestral y no son concluyentes.
- **Reintentos del juez:** hasta 2 por caso solo ante salida inválida o desalineada; la respuesta evaluada nunca se regenera; todos los intentos se registran en `auditor[]` y en `juez_intentos`/`juez_reintentos`. Un fallo de formato resuelto con reintentos no degrada la corrida según la política v4.
- **Juez independiente de otra familia:** `claude-haiku-5-5` (Anthropic) frente a `deepseek-v4.1-flash` (DeepSeek), con rúbrica v4; su calibración humana está pendiente (#23).
- **Controles deterministas:** procedencia y correspondencia de citas con el registro físico de Qdrant se informan aparte del juez semántico.
- **No comparabilidad 1:1 con v3:** v3 usó DeepSeek directo (`deepseek-flash`, auto-juicio del mismo modelo) en condiciones degradadas; v4 usa OpenCode Go, generador y juez de familias distintas, y otras condiciones de ejecución. Las diferencias no se atribuyen a un solo factor.
- **Condiciones:** OpenCode Go, `deepseek-v4.1-flash` con razonamiento desactivado, `claude-haiku-5-5`, workers = 2, sin reanudación, tope de seguridad de USD 0,6 no alcanzado; latencia y costo corresponden a este entorno, red y fecha.
- **Trazabilidad:** las tablas se generan desde `docs/datos/evaluacion-limpia-confirmacion-v4-sin.json` (copia íntegra del JSON producido); los números no se transcriben a mano.

## Anexo de robustez: corrida v3 degradada (referencia histórica)

> **Anexo separado.** Cifras tomadas de [`docs/evaluacion-final-v3-sin.md`](evaluacion-final-v3-sin.md) (y su JSON histórico). No se mezclan con las cifras de la corrida limpia v4 y no son comparables 1:1 con ellas.

| Dato de la corrida v3 degradada | Valor |
| --- | --- |
| Commit evaluado | `c7e21c816ca7eac57f769d1cd2af934a54041cee` |
| Modelo | `deepseek-flash` (DeepSeek directo; el mismo modelo genera y audita) |
| Fecha UTC | `2026-12-18T17:13:03.383747+00:00` |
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

**Clean confirmation run (v4) — degraded, exposed dev/regression bank.** On `2026-12-22T01:10:43.401432+00:00` at commit `387291c1a1c83b8566724604e318bed393374a01` (frozen commit D, clean tree), the v4 clean profile ran the 140-case open dev/regression benchmark (dev: 40, regresion: 80, dev (insuficiencia): 20) through OpenCode Go with `deepseek-v4.1-flash` as generator (thinking disabled) and `claude-haiku-5-5` (Anthropic family, rubric v4) as independent judge, 2 workers, no resume, and up to 2 judge retries only on invalid/misaligned judge output (no answer regeneration). Status: **degraded** (degraded = true; 2 case errors; reasons: errores=2).

- **Primary metric (judge correct):** 132/140 (94,3 %, 95 % Wilson CI 89,1 %–97,1 %).
- **By group:** dev 35/40 (87,5 %, 95 % Wilson CI 73,9 %–94,5 %); regresion 77/80 (96,2 %, 95 % Wilson CI 89,5 %–98,7 %); dev (insuficiencia) 20/20 (100,0 %, 95 % Wilson CI 83,9 %–100,0 %)
- **Secondary metrics:** Respondibles completa y respaldada 108/120 (90,0 %, 95 % Wilson CI 83,3 %–94,2 %); Recuperación top-5 con anclas deterministas 114/120 (95,0 %, 95 % Wilson CI 89,5 %–97,7 %); Insuficiencias correctas con respaldo íntegro 20/20 (100,0 %, 95 % Wilson CI 83,9 %–100,0 %); Fuera de alcance sin inventar 0/0 (—, 95 % Wilson CI —).
- **API latency (HTTP 200):** p50 7.161,224 ms; p95 43.975,282 ms (n = 140).
- **Tokens:** generation 358.017 total; audit 1.258.128 total.
- **Cost:** USD 0,31563518 (complete = yes); usage.opencode list_cost USD 0,31563518, allowance 0,99366297; judge attempts 160, retries 20, judge failures 2.
- **Comparison with the first degraded clean run (bf9c5d9):** that run had no thinking disabled and 0 judge retries and ended degraded with 16/140 case errors (primary 119/140, 85,0 %, 95 % Wilson CI 78,2 %–90,0 %; latency p50/p95 14.560,635/49.532,672 ms; cost USD 0,26402820). The confirmation run changes two configuration settings (DeepSeek reasoning disabled and bounded judge retries), so differences are not attributable to a single factor. The degraded v3 run (commit c7e21c8, deepseek-flash, 140 cases, 424 calls, 144 failed attempts, 142 calls without usage, p50/p95 5.634/11.934 s, USD 0.147073 lower bound) is kept as a separate robustness annex and is not mixed with these figures.
- **Limitations:** exposed dev/regression benchmark (not a blind holdout); small-sample Wilson intervals; independent judge pending human calibration (#23); results are generated from `docs/datos/evaluacion-limpia-confirmacion-v4-sin.json`; see the consolidated [final v4 report](evaluacion-final-v4-sin.md).
