# Validación conjunta del SIN

El índice de prueba reúne los seis PDF del piloto judicial y los tres PDF de la muestra presupuestaria y tributaria. Cubre 166 páginas y 682 pasajes. Se construyó a partir de las extracciones guardadas. Qdrant publica este conjunto en el alias `sin_conjunto_validacion` de su almacenamiento local de validación.

## Recuperación

| Banco | Índices separados | Conjunto antes del ajuste | Conjunto después del ajuste |
| --- | ---: | ---: | ---: |
| Organización judicial | 16/16 | 16/16 | 16/16 |
| Presupuesto y política tributaria | 10/10 | 9/10 | 10/10 |
| Total | 26/26 | 25/26 | 26/26 |

Cada acierto exige recuperar en los primeros cinco resultados todos los pasajes indicados por el banco. También se verifican seis consultas con evidencia insuficiente por separado.

La comparación del artículo 1 de las leyes 12.396 y 14.385 perdió un pasaje al unir los lotes. El buscador ahora reconoce los números agrupados bajo un tipo de norma en plural. Para un artículo compartido, recupera evidencia de cada referencia y conserva un pasaje por norma dentro del límite disponible. En esa consulta, las dos fuentes quedaron en los puestos uno y dos.

## Respuestas y citas

La evaluación devolvió 26 respuestas completas, tres parciales y tres abstenciones. Reutilizó 17 respuestas con evidencia idéntica y verificó las otras 15 con DeepSeek Flash. Esas llamadas registraron 27.388 tokens. La ingesta agregó cero llamadas de extracción.

La comparación de los dos presupuestos citó las dos leyes y sus páginas correctas. En la pregunta sobre gasto ejecutado, la respuesta pidió el informe de cierre correcto, pero incluyó además una cita de la Ley 10.160 sobre registros notariales junto al pasaje presupuestario pertinente. La consulta sobre una alícuota pidió normativa vigente, pero omitió precisar la actividad o el régimen aplicable. El cotejo de recuperación verifica anclas de documento, página y texto. La ubicación de celdas y el respaldo de cada cita requieren comprobaciones adicionales.

## Correcciones de citas y aclaraciones

A partir de las dos fallas observadas, la respuesta prioriza citas que respalden la afirmación concreta. La API también puede retirar una cita superflua de otra norma al detectar un importe atribuido a una sola norma, con el mismo importe y sus datos numéricos en un pasaje de esa fuente. Conserva las citas que aportan otro acto, otra cifra o una condición identificada. Esta comprobación complementa el vínculo de procedencia y tiene un alcance limitado a ese patrón.

Ante consultas genéricas de alícuotas de Ingresos Brutos, una abstención o respuesta parcial indica la actividad o régimen que falta y la necesidad de consultar la Ley Impositiva Anual u otra norma aplicable al período. Las consultas específicas por la alícuota básica legal conservan su alcance.

## Reproducir

Desde la raíz del repositorio, la evaluación usa los manifiestos y las extracciones guardadas, junto con los informes de los bancos individuales. El comando calcula la recuperación local y guarda la comparación en `.data/validacion-conjunta/recuperacion.json`. Con `--generar` registra las respuestas en `.data/validacion-conjunta/respuestas.json` y consulta a DeepSeek para las preguntas cuya evidencia cambió. Este modo requiere `DEEPSEEK_API_KEY` en el proceso.

~~~powershell
.\.venv\Scripts\python.exe scripts/evaluar_conjunto_sin.py
~~~
