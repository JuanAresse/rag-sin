# Calibración ciega — informe de acuerdo juez–evaluador

## Metadatos

- **adjudicacion:** docs\calibracion-humana-v4\planilla-adjudicacion.csv
- **evaluador:** agente externo (modelo OpenAI)
- **evaluador_tipo:** agente_externo
- **fecha_utc:** 2026-12-22T01:46:14Z
- **n:** 40
- **paquete:** docs\calibracion-humana-v4
- **planilla:** docs\calibracion-humana-v4\planilla.csv
- **reporte:** docs\datos\evaluacion-final-v4-sin.json
- **semilla:** 20261221

## Resumen

| Métrica | Valor |
| --- | --- |
| N (filas de la planilla) | 40 |
| Pares evaluador–juez | 39 |
| Casos sin veredicto del juez | 1 |
| Acuerdo crudo | 84.6 % (33/39) |
| IC 95 % de Wilson del acuerdo crudo | 70.3 %–92.8 % |
| κ de Cohen (3 clases, no ponderado) | 0.110 |
| Acuerdo esperado por azar (pe) | 82.7 % |
| Tasa de «correcta» del evaluador | 95.0 % (38/40; IC 95 % 83.5 %–98.6 %) |
| Tasa de «correcta» del juez | 87.2 % (34/39; IC 95 % 73.3 %–94.4 %) |

## Matriz de confusión (filas: evaluador; columnas: juez)

| Evaluador \ Juez | correcta | parcial | incorrecta | Total |
| --- | ---: | ---: | ---: | ---: |
| correcta | 33 | 4 | 0 | 37 |
| parcial | 0 | 0 | 0 | 0 |
| incorrecta | 1 | 1 | 0 | 2 |
| Total | 34 | 5 | 0 | 39 |

## Acuerdo por dimensión

| Dimensión | Pares aplicables | Coincidencias | Acuerdo | Excluidos (no_aplica) |
| --- | ---: | ---: | ---: | ---: |
| respaldo_afirmaciones | 21 | 21 | 100.0 % | 18 |
| faltante_correcto | 39 | 25 | 64.1 % | 0 |
| falsa_abstencion | 39 | 39 | 100.0 % | 0 |

`respaldo_afirmaciones`: se compara el valor del evaluador contra el peor respaldo de las afirmaciones del juez (todas exactas → exacto; alguna parcial → parcial; alguna sin_respaldo → sin_respaldo; sin afirmaciones → no_aplica). `faltante_correcto` y `falsa_abstencion` se comparan directo. Los pares en que ambos lados son `no_aplica` se excluyen del denominador; un par con un solo lado `no_aplica` cuenta como desacuerdo.

## Desacuerdos

| id_ciego | Veredicto del evaluador | Veredicto del juez | Estado del caso | Resultado esperado | Notas |
| --- | --- | --- | --- | --- | --- |
| H-29 | incorrecta | correcta | completa | respuesta_con_evidencia | — |
| H-30 | correcta | parcial | abstencion | evidencia_insuficiente | — |
| H-32 | correcta | parcial | abstencion | evidencia_insuficiente | — |
| H-35 | correcta | parcial | completa | respuesta_con_evidencia | — |
| H-38 | incorrecta | parcial | completa | respuesta_con_evidencia | — |
| H-39 | correcta | parcial | abstencion | evidencia_insuficiente | — |

### Casos sin veredicto del juez

| id_ciego | Veredicto del evaluador | Estado del juez | Estado del caso | Resultado esperado | Notas |
| --- | --- | --- | --- | --- | --- |
| H-05 | correcta | error | parcial | respuesta_con_evidencia | — |

## Adjudicación

- Filas de adjudicación: 6; decisiones finales: 6; pendientes: 0.

| id_ciego | Veredicto del evaluador | Veredicto del juez | Veredicto final | Nota |
| --- | --- | --- | --- | --- |
| H-29 | incorrecta | correcta | incorrecta | Responde sobre la renuncia al Régimen Simplificado, no sobre cantidad de contribuyentes ni deuda regularizada. |
| H-30 | correcta | parcial | correcta | Abstención correcta: la evidencia solo regula transferencias y no acredita autorizaciones efectivas ni cedente y cesionario. |
| H-32 | correcta | parcial | correcta | Abstención correcta: el precio del catéter está pendiente de cotejo y no puede reconstruirse. |
| H-35 | correcta | parcial | correcta | Enumera correctamente el orden de prelación y la adjudicación ante discrepancias contractuales. |
| H-38 | incorrecta | parcial | incorrecta | Identifica erróneamente a los compradores como obligados; la norma atribuye esa obligación a productores y comerciantes de lubricantes. |
| H-39 | correcta | parcial | correcta | Abstención correcta: faltan registros de ejecución presupuestaria efectiva, devengada y pagada, por jurisdicción. |

### Resumen previo a la adjudicación y resumen adjudicado

| Resumen | Acuerdo crudo | IC 95 % de Wilson | κ de Cohen |
| --- | ---: | --- | ---: |
| Previo | 84.6 % (33/39) | 70.3 %–92.8 % | 0.110 |
| Adjudicado | 84.6 % (33/39) | 70.3 %–92.8 % | 0.110 |

### Resumen adjudicado

Tasa de «correcta» del evaluador adjudicado: 95.0 %.

| Evaluador \ Juez | correcta | parcial | incorrecta | Total |
| --- | ---: | ---: | ---: | ---: |
| correcta | 33 | 4 | 0 | 37 |
| parcial | 0 | 0 | 0 | 0 |
| incorrecta | 1 | 1 | 0 | 2 |
| Total | 34 | 5 | 0 | 39 |

## Límites

- La muestra es estratificada por resultado esperado × categoría y se eligió con semilla fija; no es una muestra aleatoria simple, por lo que los porcentajes describen estos 40 casos y no estiman directamente a la población del holdout.
- N = 40 casos; los intervalos de Wilson son amplios y el acuerdo con un solo calibrador es una señal de calibración, no una validación concluyente.
- La adjudicación se registra aparte y reemplaza el veredicto del evaluador solo en el resumen adjudicado; el veredicto del juez no se modifica a posteriori.
- Las notas del evaluador son cualitativas y no se codifican ni se usan en los cálculos.
