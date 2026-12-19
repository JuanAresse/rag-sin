# Evaluación final del RAG del SIN

## Configuración congelada

- Commit evaluado: `8721fc9b461e1ea7f02a0a8b801d07e85ce8dd66`.
- Colección física: `sin_judicial_fc6504b8a67a5cc9311bce2c`, 61 documentos y 4.961 pasajes.
- MiniLM multilingüe, recuperación híbrida y multietapa, fusión y reranking ligeros, 5 pasajes como límite. DeepSeek Flash sin razonamiento para generación y auditoría.
- Qdrant servidor 1.16.3 y cliente 1.20.0, FastEmbed 0.10.0.
- Banco final congelado con 40 respondibles y 20 insuficiencias; 80 regresiones históricas. SHA-256 del banco: `2ab6372719362bfda51287439793c003c7776a24bdb6b6d794131be39b0872fb`.
- Los bancos y sus anclas se validaron antes de ejecutar consultas, sin utilizarlos para ajustar la recuperación o el prompt.

## Resultados

| Objetivo | Literal automático | Tras cotejo de equivalencias | Meta |
| --- | ---: | ---: | ---: |
| Regresiones con evidencia completa top 5 | 80/80 | 80/80 | 80/80 |
| Respondibles finales con evidencia completa top 5 | 31/40 | 33/40 | 34/40 |
| Insuficiencias correctamente identificadas y con contexto íntegramente respaldado | 18/20 | 19/20 | 19/20 |

El objetivo de recuperación final no se alcanzó. Se aceptaron dos equivalencias documentales sobre los mismos pasajes recuperados y se resolvió manualmente, mediante cotejo de la salida y sus fuentes, una auditoría automática que falló por esquema inválido. El [registro de revisión](datos/revision-evaluacion-final-sin.json) deja constancia de esas decisiones y la huella de la respuesta. La evaluación conservó los datos brutos.

| Banco | Correctas por auditor automático | Parciales | Incorrectas | Sin auditoría automática |
| --- | ---: | ---: | ---: | ---: |
| Regresiones | 77 | 2 | 1 | 0 |
| Respondibles finales | 33 | 4 | 3 | 0 |
| Insuficiencias | 19 | 0 | 0 | 1 |

La métrica estricta de respuestas respondibles finales completas y respaldadas es 32/40; el auditor calificó una abstención justificada en un caso respondible como correcta, y se mantiene como falla de respuesta. En insuficiencias, un caso identificó bien el faltante pero presentó una afirmación parcialmente respaldada; por eso el recuento estricto tras la revisión es 19/20.

Se registraron 171 afirmaciones exactas, 7 parciales; 197 citas exactas, 19 parciales y 3 irrelevantes según el auditor. No se detectaron errores de procedencia, de correspondencia exacta entre citas y el índice, temporales o de cifra. La latencia de la API fue p50 1,27 s y p95 1,85 s, excluyendo auditoría. El costo variable registrado de generación y auditoría fue USD 0,10814, con 316.852 y 587.515 tokens respectivamente, usando las tarifas fijadas en el evaluador. Hubo una interrupción de escritura por bloqueo del archivo en Windows tras el caso 126; se reanudó desde el punto de control y se conservaron los casos guardados. Las llamadas que finalizaron sin guardarse durante esa interrupción pueden haber generado consumo adicional no contabilizado.

## Diagnóstico

| Caso | Evidencia o respuesta pendiente |
| --- | --- |
| final-02 | No recuperó las dos páginas de la integración jurisdiccional anterior y modificada. |
| final-06 | Faltó localizar las celdas cotejadas conjuntamente por año, entidad, fila y columna; se abstuvo. |
| final-14 | No llegó al considerando relevante del decreto ni a la facultad legal solicitada. |
| final-15 | Faltó la página de promulgación con fecha y número de decreto. |
| final-24 | Recuperó una de las dos resoluciones con la facultad común; la otra quedó sin respaldo completo. |
| final-25 | Evidencia equivalente en el considerando y el artículo 2; la respuesta omitió identificar los empleados. |
| final-26 | Faltaron pasajes de la segunda disposición y la denominación completa de la primera entidad. |
| final-29 | El artículo 3 en la página correcta permitió identificar el adjudicatario mediante la aprobación contractual. |
| final-40 | Recuperó un dictamen y omitió el pasaje correspondiente del segundo. |
| final-43 | Faltante correcto con una afirmación parcialmente respaldada. |
| final-60 | Abstención correcta confirmada manualmente; el auditor automático omitió respetar el esquema de afirmaciones. |
| presupuesto-04 | Regresión con ancla recuperada y cifra correcta; la respuesta pidió confirmar un anexo innecesariamente. |
| ampliada-07 | Regresión con ancla recuperada y falsa abstención por lectura de un inciso. |
| ampliada-09 | Regresión con plazo correcto y omisión del destinatario del trámite. |

El auditor automático presenta discrepancias en algunos juicios de falsa abstención, especialmente cuando confunde la presencia del dato en la anotación esperada con su presencia en los pasajes realmente recuperados. Los resultados de recuperación provienen de la comparación reproducible de anclas y de las dos equivalencias registradas. No se cambió la configuración a partir de los resultados del banco v1.

## Reproducción y conservación

La salida completa [por caso, categoría y habilidad](datos/evaluacion-final-sin.json) registra preguntas, respuesta, citas y posiciones, configuración, modelos, latencia, consumo y errores. El protocolo se describe en [bancos de evaluación abiertos](evaluacion-bancos/README.md) y los comandos en [operación](operacion-sin.md). El banco v1 y sus resultados se publican como benchmark abierto para regresión y comparación expuesta.

Al concluir esta primera evaluación, el ticket #10 quedó activo por el umbral de recuperación no alcanzado y el alcance de despliegue vigente en ese momento. La [evaluación final v3](evaluacion-final-v3-sin.md) y la posterior decisión de entrega local actualizan el estado de cierre.
