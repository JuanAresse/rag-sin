# Recuperación complementaria v2

Se seleccionó la nueva configuración del ticket #10 exclusivamente con las 80 regresiones y 41 consultas temáticas de desarrollo; se conservó el corpus físico, MiniLM, DeepSeek Flash, el límite final de cinco pasajes y el presupuesto de cuatro búsquedas lógicas. El banco v2 se congeló antes de las pruebas.

| Variante | Regresiones | Temáticas |
| --- | ---: | ---: |
| Multietapa original | 80/80 | 34/41 |
| 32 candidatos por rama | 79/80 | 32/41 |
| 48 candidatos por rama | 78/80 | 30/41 |
| 64 candidatos por rama | 77/80 | 30/41 |
| Búsqueda dirigida de conclusión | 80/80 | 35/41 |
| Conclusión, vocabulario y ramas temáticas complementarias | 80/80 | 37/41 |

Se mantienen veinte candidatos por rama. Cuando las primeras recuperaciones identifican repetidamente un dictamen y la consulta pide su decisión, se busca su conclusión con filtro de documento y revisión. El vocabulario jurídico se amplía para recepción y rechazo de pedidos, duración, colaboración interadministrativa y publicación judicial. Las consultas descompuestas pueden explorar cláusulas en el mismo acto inferido por varias coincidencias, conservando año y referencia. En comparaciones de normas con una sola referencia presente pero evidencia temática débil, la búsqueda específica puede aportar un pasaje con mayor cobertura de términos.

La nueva configuración recuperó las anclas de h02, c03 y a08 anteriormente omitidas. Las consultas h12, c02, c08 y a02 todavía requieren evidencia adicional. La latencia p95 por familia se mantuvo por debajo de 360 ms en la medición de desarrollo. No se amplió el corpus ni se reindexaron cifras. El resultado por caso se conserva en [evaluación de desarrollo v2](datos/evaluacion-recuperacion-v2-dev.json).
