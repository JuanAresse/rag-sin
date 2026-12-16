# Validación del RAG con presupuestos del SIN

La segunda muestra abarca 28 páginas físicas seleccionadas de tres PDF. Incluye los presupuestos provinciales de 2005 y 2025 y el comienzo de la política tributaria de 2025. El índice de prueba contiene 100 pasajes y usa un almacenamiento separado del piloto judicial.

- [Manifiesto de fuentes, huellas y páginas](datos/lote-validacion-presupuesto-sin.json)
- [Banco de doce preguntas y referencias](datos/evaluacion-validacion-presupuesto-sin.json)

## Resultado observado

| Medida | Resultado |
| --- | --- |
| Evidencia completa entre los primeros cinco, búsqueda simple | 9 de 10 |
| Evidencia completa entre los primeros cinco, con reranking y vínculos entre páginas | 10 de 10 |
| Respuestas completas de DeepSeek Flash en casos respondibles | 10 de 10 |
| Celdas correctas por fila y columna, citadas en la respuesta | 4 de 4 |
| Casos con evidencia insuficiente | 1 parcial y 1 abstención |
| Tokens de extracción / consultas de la corrida principal | 56.126 / 23.222 |

El caso que mejoró compara el gasto presupuestado de dos ejercicios en pesos nominales. La búsqueda simple recuperó una sola ley entre los primeros cinco. El ranking actual recuperó ambas. Para una consulta de tabla, el pasaje esperado pasó del segundo al quinto puesto y siguió respaldando la respuesta.

La consulta sobre gasto ejecutado identificó la necesidad de un informe oficial de cierre. La consulta tributaria produjo inicialmente una abstención genérica. El diagnóstico registró una respuesta parcial del modelo sin afirmaciones y con una fuente faltante específica. La API convierte ahora esa salida en abstención y conserva el faltante. Se verificó la corrección al reproducir la salida guardada.

La muestra mide la recuperación y las citas en tres PDF y comprende tramos de esos documentos. La comprobación tabular cubre cuatro celdas, incluidas dos tablas con encabezados combinados. El caso de cargos de Aguas Santafesinas valida la cifra total. El mismo valor aparece en la columna de personal permanente.

## Repetir la prueba

Desde la raíz del repositorio, la extracción usa DeepSeek Flash cuando falta una página en la caché. La comparación local calcula las dos listas de recuperación con el mismo índice. El argumento `--generar` agrega las llamadas de respuesta a DeepSeek; requiere `DEEPSEEK_API_KEY` en el proceso.

~~~powershell
.\.venv\Scripts\python.exe -m rag_sin extraer --manifiesto docs/datos/lote-validacion-presupuesto-sin.json
.\.venv\Scripts\python.exe scripts/evaluar_validacion_presupuesto.py
~~~

Los resultados se guardan en `.data/validacion-presupuesto`.
