# Evaluación de respuestas, citas y abstenciones del SIN

El [ticket #7](https://github.com/JuanAresse/rag-sin/issues/7) evalúa el flujo completo desde `POST /consultas` sobre la colección física `sin_judicial_fc6504b8a67a5cc9311bce2c`, con la recuperación multietapa del [ticket #6](recuperacion-multietapa-sin.md). Se usaron las 80 regresiones, 41 consultas temáticas de desarrollo y 13 históricos de evidencia insuficiente. Los bancos finales se publican como benchmark abierto en [evaluacion-bancos](evaluacion-bancos/README.md).

## Método

- El evaluador comprueba las huellas de los bancos históricos, usa las anotaciones y reanotaciones ya publicadas y fija la colección física antes de ejecutar los casos. Llama al endpoint FastAPI con `TestClient`, usando Qdrant Server 1.16.3, Qdrant Client 1.20.0, MiniLM multilingüe local y generación real con `deepseek-flash` (sin razonamiento). La advertencia de compatibilidad entre versiones de Qdrant no produjo errores de consulta.
- Contrasta cada pasaje devuelto con su registro físico de Qdrant y el catálogo de documentos, incluyendo ID, texto, revisión, artículo, página, URL y límite de cinco pasajes. Cada cita de una afirmación debe coincidir exactamente con un pasaje recuperado. La recuperación de las anclas se mide con el mismo criterio documental y las verificaciones de filas, columnas y valores utilizados en el ticket #6.
- Una segunda llamada independiente a DeepSeek Flash recibe la pregunta, la anotación de referencia, la respuesta HTTP y sus citas. Evalúa la corrección respecto de la pregunta, el respaldo conjunto de cada afirmación, la pertinencia de cada cita individual, las cifras, las fechas jurídicas y la identificación de la evidencia faltante. La corrección global y el respaldo de cada afirmación son mediciones distintas. Se exige que el resultado del auditor contenga tantas evaluaciones como afirmaciones y citas de la respuesta.
- Se revisaron los casos fallidos, las abstenciones en preguntas respondibles y los respaldos parciales. Las [11 revisiones documentales](datos/revision-respuestas-sin.json) están ligadas a la huella de la respuesta concreta. El informe conserva el juicio original del modelo para los casos rectificados. Este auditor comparte modelo con el generador, por lo que los juicios automáticos son estimaciones y pueden cometer errores correlacionados. El cotejo documental de cifras del índice procede del cierre de corpus y no del juicio del modelo.
- Se distingue la abstención de una pregunta respondible en el corpus de la falsa abstención de generación (el pasaje recuperado ya permite responder). En preguntas de insuficiencia, una respuesta parcial respaldada que identifica lo faltante puede ser correcta. Las cifras y fechas se evalúan dentro de las afirmaciones estructuradas; el texto del faltante también se revisa para decidir si identifica la información necesaria.

## Resultados del 17 de diciembre de 2026

| Banco | Evidencia anotada completa | Respuestas correctas | Parciales materialmente | Incorrectas |
| --- | ---: | ---: | ---: | ---: |
| Regresiones (80) | 80 | 79 | 0 | 1 |
| Desarrollo temático (41) | 34 | 35 | 2 | 4 |
| Insuficiencia histórica (13) | — | 13 | 0 | 0 |
| Total (134) | 114/121 | 127 | 2 | 5 |

En los 13 casos de insuficiencia hubo 12 abstenciones correctas y una respuesta parcial correcta (`presupuesto-12`). En las 121 preguntas respondibles hubo cuatro abstenciones, una atribuible a generación (`ampliada-07`) y tres a falta de recuperación (`c03`, `a02`, `a08`). Un caso recuperó evidencia alternativa suficiente para contestar aun sin todas las anclas anotadas (`h02`).

- Estados devueltos por la API: 113 completas, 5 parciales, 16 abstenciones. La auditoría confirmó 127 respuestas correctas (94,8 %). El estado devuelto y la corrección material pueden diferir, como ocurre en `h12` y `c07`.
- Respaldo por afirmación: 181 exactos y 1 parcial (182 afirmaciones). Citas individuales: 201 exactas, 12 parciales y 1 irrelevante (214 citas). Las 214 remiten al pasaje recuperado y al registro físico correcto. No se detectaron errores temporales ni de cifras en las afirmaciones auditadas.
- Latencia de la consulta HTTP con ocho trabajadores, modelo de embeddings calentado y auditoría ejecutada después de cada consulta: p50 **1.372 ms**, p95 **2.420 ms**. Estos son tiempos de la API en la carga de esta corrida y excluyen la llamada al auditor. Se registran los tiempos de cada proveedor por separado.
- Las 134 llamadas de generación consumieron 308.983 tokens y aproximadamente USD 0,044939. Las 136 llamadas de auditoría (incluyendo dos reintentos) consumieron 550.301 tokens y aproximadamente USD 0,084043. Costo variable acumulado estimado **USD 0,128982**, calculado con los tokens de caché, entrada sin caché y salida de la [tarifa oficial DeepSeek](https://api-docs.deepseek.com/quick_start/pricing/) fuera de horario pico (USD 0,003 / 0,15 / 0,60 por millón respectivamente). El costo de cómputo local no forma parte de esta cifra. No hubo errores HTTP ni llamadas sin datos de uso. Tres intentos de auditoría devolvieron un esquema inválido; un caso se resolvió por cotejo documental tras dos intentos fallidos.

El [resultado por caso y familia](datos/evaluacion-respuestas-sin.json) conserva la respuesta HTTP, las afirmaciones y citas completas, IDs de evidencia, revisión de cada documento, resultado de procedencia, posiciones de anclas, tiempos, modelos, uso, costos, errores y juicio de auditoría. Por ejemplo, `presupuesto-02` recuperó el monto cotejado de 378.055.109 pesos en la fila Administración Central, columna Gastos de capital, página física 1 de la Ley 12.396; `presupuesto-06` respondió con los dos montos previstos de 2005 y 2025 y sus respectivas citas; `c11` vinculó el Circuito 38 del texto ordenado con la transformación de la Ley 14.500; `sin-judicial-17` identificó la ausencia de un acto de puesta en funcionamiento; `presupuesto-11` pidió la ejecución de cierre en vez de usar los montos autorizados.

### Casos pendientes

| Caso | Resultado | Diagnóstico |
| --- | --- | --- |
| `ampliada-07` | Incorrecta | La página 3 de la Resolución 15/1997 sí contiene el inciso sobre pagos de fletes; la generación se abstuvo por una lectura errónea de la etiqueta del inciso. |
| `h12` | Parcial | El proyecto acredita el destino de la oficina; no se recuperó la página con el plazo. La API devuelve estado completa aunque identifica evidencia faltante. |
| `c02` | Incorrecta | Recuperó un acto sobre Bioquímicos y respondió sobre ese colegio; faltó el pasaje sobre los empleados administrativos de los Colegios de Médicos. |
| `c03` | Incorrecta | Faltó recuperar la página con el destinatario formal del Dictamen 004/2019. |
| `c08` | Parcial | Recuperó la exclusión del concejo municipal; faltaron los pasajes que acreditan la vía de colaboración interadministrativa. |
| `a02` | Incorrecta | Faltó recuperar la página cotejada del Dictamen 003/2013 con el plazo y su prórroga. |
| `a08` | Incorrecta | Faltó el pasaje sobre la publicación de decisiones judiciales y las excepciones. |

Los resultados se conservan como línea de base de desarrollo para la evaluación final. El ticket mide y documenta los errores de la generación y de la recuperación, incluyendo la regresión de respuesta pendiente.

## Reproducción

Con la revisión publicada según [ticket #5](recuperacion-semantica-sin.md), la clave `DEEPSEEK_API_KEY` disponible como variable de entorno y el modelo local en caché:

```powershell
$env:HF_HUB_OFFLINE = '1'
.\.venv\Scripts\python.exe -X utf8 scripts/evaluar_respuestas_sin.py --url http://127.0.0.1:6335 --workers 8 --output .data/cierre-sin/evaluacion-respuestas-nueva.json
.\.venv\Scripts\python.exe -m pytest -q
```

La salida se guarda atómicamente después de cada caso; ejecutar sobre el mismo archivo reanuda los casos pendientes y reintenta auditorías fallidas conservando las respuestas y los costos previos. Las tarifas pueden fijarse con `--rates HIT MISS OUTPUT` en USD por millón de tokens. Para reanalizar las revisiones de la corrida publicada, se puede ejecutar con `--revisiones docs/datos/revision-respuestas-sin.json` sobre una copia local del resultado publicado. Las revisiones se aceptan únicamente si coincide la huella de la respuesta auditada; nuevas generaciones pueden producir redacciones diferentes y requieren un nuevo cotejo.

La suite completa finalizó con 90 pruebas aprobadas, incluida una consulta de comparación presupuestaria con dos citas y evidencia de ejecución faltante, y controles del banco, procedencia y costo del evaluador.
