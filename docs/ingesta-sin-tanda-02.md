# Segunda tanda del SIN

Se incorporaron las páginas físicas 1 a 196 del [anexo de la Resolución 0036/2026](https://www.santafe.gov.ar/normativa/getFile.php?id=1639840&item=334579&cod=282d7746945a14b348be33169fc63829). La [primera tanda](ingesta-sin-tanda-01.md) ya cubría las páginas 197 a 229. Quedan pendientes las páginas 230 a 277. La ampliación conserva la ficha 334579 y el adjunto 1639840 con su huella SHA-256 original.

## Extracción y alcance

El [manifiesto](datos/lote-sin-tanda-02.json) delimita las páginas nuevas. La extracción del texto nativo con pypdf 6.21.4 produjo 636 pasajes en esas 196 páginas. La segunda ejecución reutilizó las 196 entradas sin modificar sus archivos. La caché separa las versiones de pypdf y las extracciones de DeepSeek por directorio. El texto nativo puede perder la disposición de columnas y tablas. Esta corrida no certifica la reconstrucción de celdas ni el contenido de imágenes.

El [banco de consultas](datos/evaluacion-sin-tanda-02.json) fija ocho preguntas respondibles y una pregunta sin evidencia individual. Se cotejaron los términos con las páginas físicas originales. Un acierto requiere recuperar todos los términos en el documento y página previstos entre los cinco primeros pasajes. La pregunta sobre el historial personal queda reservada para una evaluación posterior de la abstención. No se generaron respuestas ni se consumieron tokens de API.

## Reproducción

Desde la raíz y con las extracciones anteriores disponibles en `.data/sin-extracciones`, ejecutar en PowerShell

~~~powershell
.\.venv\Scripts\python.exe -X utf8 scripts/evaluar_lote_ampliado_sin.py --lote docs/datos/lote-sin-tanda-01.json --digital docs/datos/lote-sin-tanda-02.json --banco docs/datos/evaluacion-sin-tanda-02.json --salida .data/sin-tanda-02 --alias sin_tanda_02_validacion
~~~

El evaluador une rangos contiguos del mismo adjunto, comprueba la procedencia de cada pasaje recuperado y guarda el informe en `.data/sin-tanda-02/recuperacion.json`. La colección de la primera tanda se conserva por separado.

## Resultados de búsqueda

La colección de validación contiene 45 PDF y 746 páginas. La fusión simple y el ranking actual lograron 8 de 8 aciertos cada uno. En la consulta cruzada, el ranking recuperó las páginas 10 y 12 en las posiciones 2 y 3. La latencia p95 del ranking fue de 801 ms en las nueve consultas locales. El tamaño del banco limita la interpretación de esta cifra.

La regresión conservó 53 de 53 aciertos según los criterios de la primera tanda, con 16 casos judiciales, 10 presupuestarios, 17 de la validación ampliada y 10 de la primera tanda. El detalle está en `.data/sin-tanda-02/regresion.json`. Pasaron 65 pruebas automatizadas.
