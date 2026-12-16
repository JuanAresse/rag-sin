# Tercera tanda del SIN

La tanda incorpora 78 páginas físicas y dos fichas nuevas al índice de validación. El anexo de la Resolución 0036/2026 queda cubierto de la página 1 a la 277 bajo un solo identificador de adjunto. La tanda agrega el texto original de la Ley 12.705 y el PDF del Decreto 2457/2019. Las demás planillas presupuestarias que la ficha de la Ley 12.705 publica por separado quedan pendientes de ingesta.

| Documento | Páginas nuevas | Alcance |
| --- | ---: | --- |
| Resolución 0036/2026, anexo de Normativa Unificada | 48 | Páginas físicas 230 a 277 |
| Ley 12.705 | 21 | Texto original, presupuesto provincial 2007 |
| Decreto 2457/2019 | 9 | Adjunto sobre política salarial de la administración provincial |

Se cotejaron los PDF de las dos normas nuevas con sus adjuntos oficiales mediante SHA-256. El [manifiesto](datos/lote-sin-tanda-03.json) conserva las fichas, enlaces de descarga, huellas y rangos. Las 78 páginas generaron 189 pasajes al procesar la tanda por separado. La reanudación reutilizó las 78 entradas de caché sin reescribirlas.

La página 277 del anexo contiene los campos de dos firmas digitales. El extractor recuperó su fecha y motivo desde el PDF. La evaluación usó texto local y la capa de texto existente en los escaneos. Las tablas complejas y la generación de respuestas quedaron fuera de la validación. La ejecución no consumió tokens de API.

## Reproducción

Ejecutar desde la raíz con la caché de las tandas anteriores disponible en `.data/sin-extracciones`.

~~~powershell
.\.venv\Scripts\python.exe -X utf8 scripts/evaluar_lote_ampliado_sin.py --lote docs/datos/lote-sin-tanda-01.json --digital docs/datos/lote-sin-tanda-02.json --digital docs/datos/lote-sin-tanda-03.json --banco docs/datos/evaluacion-sin-tanda-03.json --salida .data/sin-tanda-03 --alias sin_tanda_03_validacion
~~~

El [banco de consultas](datos/evaluacion-sin-tanda-03.json) incluye búsquedas por artículo y código, una referencia a otra norma y una consulta que requiere dos páginas. El evaluador comprueba que cada resultado cite el PDF y la página correspondientes a la revisión indexada.

## Resultados de búsqueda

La colección `sin_tanda_03_validacion` reúne 47 PDF y 824 páginas. El inventario registra 277 páginas del anexo bajo una sola entrada. Tanto la fusión simple como el ranking actual recuperaron todas las anclas en 6 de 8 consultas. La latencia p95 del ranking fue de 864 ms en esta muestra local.

- En la búsqueda del código de actividad 452700, el ranking devolvió pasajes sobre códigos de actividad de la misma resolución. La entrada del nomenclador en la página 258 quedó fuera de los cinco resultados.
- En la consulta cruzada de la Ley 12.705, el ranking encontró el superávit de la página 2 en cuarta posición. El monto de gastos de la página 1 quedó fuera de los cinco resultados.

Pasaron 66 pruebas automatizadas. El detalle de la búsqueda está en `.data/sin-tanda-03/recuperacion.json`.

La regresión conservó 60 de 61 aciertos anteriores. El caso `presupuesto-04` perdió su pasaje esperado entre los primeros cinco resultados al ampliar el corpus. Los bancos judicial, ampliado y de las tandas uno y dos conservaron todos sus aciertos. El detalle está en `.data/sin-tanda-03/regresion.json`. La colección queda como revisión de validación.

## Reevaluación tras corregir la búsqueda

La búsqueda incorpora una consulta léxica por código literal, reserva evidencia por artículo cuando se citan varios de la misma norma y consulta el índice de tablas cuando se pide una planilla, tabla o cuadro. La reevaluación usó la misma revisión de 47 PDF y 824 páginas, las mismas anclas y un máximo de cinco resultados por consulta.

El ranking recuperó toda la evidencia en 8 de 8 consultas nuevas y conservó los 61 de 61 aciertos anteriores. La fusión simple mantuvo 6 de 8 en la tercera tanda. Se verificaron enlaces, páginas y huellas de los pasajes recuperados. Pasaron las 66 pruebas automatizadas.

La latencia p95 fue de 1.336 ms en las ocho consultas nuevas. Esta muestra es pequeña. La medición inicial de 864 ms se conserva como referencia de la corrida anterior. El informe completo está en `.data/sin-tanda-03/evaluacion-completa-corregida.json`.
