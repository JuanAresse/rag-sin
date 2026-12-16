# Cuarta tanda del SIN

La tanda incorpora los cinco anexos de planillas de la Ley 12.705 y el texto publicado de dos leyes relacionadas. Se conservan los identificadores de las fichas, los identificadores de los adjuntos, sus huellas SHA-256 y los rangos físicos en el [manifiesto](datos/lote-sin-tanda-04.json). La Ley 12.705 queda cubierta por su texto original de 21 páginas y los cinco anexos de 200 páginas. [Ficha oficial de la Ley 12.705](https://www.santafe.gov.ar/normativa/item.php?cod=dfa1650099ff639f76dd8fb943e9102a&id=110204)

| Adjunto incorporado | Páginas |
| --- | ---: |
| Planillas del capítulo I | 14 |
| Planillas del capítulo II | 98 |
| Planillas del capítulo III | 47 |
| Planillas del capítulo III bis | 19 |
| Planillas del capítulo IV | 22 |
| Ley 12.744 | 3 |
| Ley 13.040 | 3 |

La Ley 12.744 modifica el régimen del fondo para obras menores de municipios y comunas vinculado a la Ley 12.705. La Ley 13.040 se incorpora por su relación con la Ley 12.510. Su PDF publicado indica que se omitió la documentación anexa citada en el artículo 2. [Ley 12.744](https://www.santafe.gov.ar/normativa/item.php?cod=557dc3b084ee2da4fc054d3ff631d37f&id=109212) · [Ley 13.040](https://www.santafe.gov.ar/normativa/item.php?cod=638f0be0c9d9e2281a56f0a8abe914dc&id=109509)

## Extracción y citas

Las planillas carecen de capa de texto. Se rasterizaron con Poppler a 220 ppp y se procesaron con Tesseract.js 7.0.0 y el modelo español disponible en el benchmark local. La caché por huella y página incluye texto, coordenadas de palabras y estimaciones de confianza. Las citas enlazan el PDF oficial en la página física. En la revisión de muestras se observaron confusiones de dígitos y de orden de columnas. Las cifras exactas deben cotejarse con el escaneo. La extracción y la búsqueda se ejecutaron localmente.

El [banco de la cuarta tanda](datos/evaluacion-sin-tanda-04.json) contiene una consulta de planillas y una por cada nueva ley.

## Reproducción

Ejecutar en la raíz del repositorio con los adjuntos disponibles en las rutas del manifiesto y el entorno local del benchmark de OCR.

~~~powershell
node scripts/extraer_planillas_sin.cjs docs/datos/lote-sin-tanda-04.json
.\.venv\Scripts\python.exe -X utf8 scripts/evaluar_lote_ampliado_sin.py --lote docs/datos/lote-sin-tanda-01.json --digital docs/datos/lote-sin-tanda-02.json --digital docs/datos/lote-sin-tanda-03.json --digital docs/datos/lote-sin-tanda-04.json --banco docs/datos/evaluacion-sin-tanda-04.json --salida .data/sin-tanda-04 --alias sin_tanda_04_validacion
.\.venv\Scripts\python.exe -X utf8 .data/sin-tanda-04/evaluacion_completa.py
~~~
El puntaje de confianza que reportó Tesseract quedó por debajo de 60 en 59 de las 200 páginas. Este conteo identifica páginas prioritarias para revisión visual. El puntaje no mide la proporción de celdas correctas.

## Evaluación final

La colección `sin_tanda_04_validacion` quedó publicada localmente con 54 PDF, 1.030 páginas y 2.950 pasajes. El catálogo registra como escaneadas las 200 páginas de los cinco anexos. La segunda ejecución de OCR reutilizó las 200 extracciones.

La primera comparación conservó 68 de 69 consultas anteriores. En la consulta de cargos temporarios de 2005, pasajes del presupuesto 2007 desplazaron la tabla esperada. La búsqueda de planillas ahora puede seleccionar los documentos del ejercicio fiscal explícito a partir de sus títulos. La página 5 de la Ley 12.396 volvió a la primera posición en ese caso.

La reevaluación de la revisión `23c0dfaf52b64d02619a7b18` conservó los 69 aciertos anteriores y recuperó la evidencia de las tres consultas nuevas. Se verificaron la revisión, la URL y la página física de cada pasaje retornado. Pasaron las 67 pruebas automatizadas. El informe está en `.data/sin-tanda-04/evaluacion-completa.json`.

## Auditoría de cifras

Se cotejaron visualmente 28 celdas de las primeras páginas de los capítulos I y II y se registraron sus filas, columnas y ubicaciones en el [banco de celdas](datos/evaluacion-celdas-ley-12705.json). Al comparar solo los dígitos de cada importe entero dentro de su celda de referencia, el OCR coincidió en 24 de 28 casos. Las coordenadas de referencia permiten auditar los dígitos y no certifican que el extractor reconstruya autónomamente las tablas. La muestra dirigida no estima el porcentaje de acierto de los cinco anexos completos.

En el capítulo I, página 1, el total impreso de gastos corrientes es 6.867.434.753. El OCR registró 6.067.434.753. El resultado de recuperación de la cuarta tanda no certifica la exactitud de las cifras. La muestra queda disponible para comparar la extracción estructurada de DeepSeek con los escaneos. La comparación queda pendiente de una sesión con una clave de API configurada.

La auditoría local se reproduce con `.\.venv\Scripts\python.exe -X utf8 scripts/auditar_celdas_ley_12705.py`. El comando devuelve código 1 si alguna cifra difiere.

## Comparación con DeepSeek sobre las 28 celdas

Ambos motores procesaron las mismas dos páginas completas a 220 ppp. Se cotejaron los PDF con las huellas del manifiesto y se confirmó la igualdad de los píxeles de entrada. DeepSeek Flash recibió las imágenes y la instrucción de extracción estructurada. El banco con las cifras esperadas quedó fuera de la solicitud.

| Página física | Celdas | DeepSeek, cifra en la fila y columna correctas | Tesseract, dígitos en la región esperada |
| --- | ---: | ---: | ---: |
| Capítulo I, página 1 | 16 | 16 | 13 |
| Capítulo II, página 1 | 12 | 12 | 11 |
| Total | 28 | 28 | 24 |

DeepSeek reprodujo las 28 cifras tal como aparecen impresas, bajo el encabezado y el rótulo de fila correspondientes de su tabla HTML. El control de Tesseract usó las cajas anotadas del escaneo para ubicar las palabras de cada celda y comparó los dígitos. Esa medición no certifica reconstrucción autónoma de la estructura. La comparación usó dos páginas y una ejecución por página. El resultado no se extrapola al conjunto de 200 páginas.

| Capítulo | Fila | Columna | PDF y DeepSeek | Tesseract |
| --- | --- | --- | ---: | ---: |
| I | Gastos corrientes | Instituciones de Seguridad Social | 1.334.424.406 | 1.334.424.405 |
| I | Gastos corrientes | Total | 6.867.434.753 | 6.067.434.753 |
| I | Total | Administración Central | 5.899.867.524 | 5.099.867.524 |
| II | Ministerio de Salud | Total | 579.894.612 | 579.594.612 |

La API reportó 5.540 tokens en total. Las dos extracciones y el resultado por celda están en `.data/sin-tanda-04/comparacion-deepseek-tesseract`. El cálculo se reproduce con `.\.venv\Scripts\python.exe -X utf8 scripts/comparar_celdas_ley_12705.py` a partir de las respuestas guardadas y de la auditoría de Tesseract.

## Reprocesamiento de los cinco anexos con DeepSeek

DeepSeek Flash extrajo las 200 páginas con tablas. La corrida inicial a 200 ppp registró 438.860 tokens de API. El cotejo visual detectó un desplazamiento de filas en el capítulo I, página 1. La candidata usa en esa página la extracción a 220 ppp cotejada contra el mismo PDF, conservada con su resolución y su huella. Las otras 199 páginas usan las extracciones de 200 ppp.

La muestra visual ampliada confirmó 60 de 60 combinaciones de cifra, fila y columna en la primera página de cada uno de los cinco anexos. El [banco ampliado](datos/evaluacion-celdas-cinco-anexos-ley-12705.json) fija las celdas y los enlaces al original. La muestra no cubre las demás páginas.

El cotejo automático recorrió las 200 páginas y examinó 5.040 valores detectados en las tablas de DeepSeek. Contrastó las cifras con una lectura OCR independiente de los escaneos, usando la posición de los rótulos de fila y columna cuando pudo ubicarlos. Hubo 849 coincidencias en la región correspondiente, 132 discrepancias entre extractores y 4.059 valores cuya fila o columna no se pudo confirmar con ese método. El cotejo no mide omisiones de DeepSeek ni certifica la exactitud integral de los anexos. El informe identifica los casos para revisión por página.

La candidata usa el alias separado `sin_tanda_04_deepseek_validacion`. Los informes y la evaluación de búsqueda están en `.data/sin-tanda-04/deepseek`. El cotejo automático se reproduce con `.\.venv\Scripts\python.exe -X utf8 scripts/cotejar_planillas_sin.py`.

La reevaluación de la candidata corregida `bdbd930604408fc6473e489f` conservó los 72 aciertos. Se usaron los mismos casos, anclas y límite de cinco pasajes. Se comprobó la correspondencia de cada cita con su PDF, huella y página. Pasaron 67 pruebas automatizadas. La candidata queda disponible para validación de búsqueda y todavía requiere revisión de las cifras pendientes.

## Revisión visual de discrepancias y segunda lectura

Se revisaron las 132 discrepancias del cotejo con Tesseract contra las filas y los encabezados visibles en los PDF. En 126 celdas se confirmó DeepSeek. Se corrigieron tres cifras y un encabezado de la página 8 del capítulo I que atribuía tres importes a la columna equivocada.

De los 4.059 casos pendientes, se verificaron visualmente 224, incluyendo 14 cifras corregidas. Se volvió a extraer a 300 ppp cada una de las 197 páginas que tenían casos pendientes. En 1.576 celdas coincidieron el importe y la identificación unívoca de fila y columna entre las dos lecturas. En 355 divergió el importe y en 1.904 no se consiguió una asociación unívoca. Una segunda lectura del mismo motor no acredita fidelidad al PDF. En la página 3 del capítulo II, ambas lecturas registraron 63.621.697 para el total de la Cámara de Diputados, donde el escaneo dice 63.621.607.

Se aplicaron 17 correcciones de cifra, tres asociaciones de columna y 19 correcciones de rótulo o encabezado en la revisión candidata. La caché conserva la extracción y los parches visuales por separado. Siguen pendientes celdas con resolución insuficiente y páginas cuyas tablas presentan errores de estructura. El registro de revisión conserva el enlace al PDF, las coordenadas lógicas y las lecturas obtenidas.

- Cotejo de los 4.059 casos en `.data/sin-tanda-04/deepseek/revision-pendientes.json`.
- Cambios aplicados en `.data/sin-tanda-04/deepseek/correcciones-visuales.json`.
- Segunda lectura de 197 páginas y 427.417 tokens reportados en `.data/sin-tanda-04/deepseek/segunda-lectura-extraccion.json`.

En las páginas retocadas también se corrigieron los rótulos repetidos en la transcripción y se retiró una copia redundante de la tabla. La revisión candidata `39b478c607a2fee0f3db655c` reúne 54 PDF, 1.030 páginas y 3.205 pasajes. Conservó **72 de 72 aciertos** en los mismos casos. La evaluación tras las correcciones está en `.data/sin-tanda-04/deepseek/evaluacion-revision-visual-final.json`. Quedan 3.835 casos de los 4.059 originales sin verificación visual concluyente.

## Cotejo por tandas de los casos pendientes

Se cotejaron 1.647 de los 3.835 casos pendientes siguiendo la página física, la fila y la columna de los PDF. Se confirmaron 1.601 casos y se corrigieron 46 cifras. También se corrigieron cinco rótulos. Los archivos `revision-visual-tanda-*.json` registran las lecturas visuales y se incorporan al consolidado `revision-pendientes.json` y a los parches de `correcciones-visuales.json`.

| Capítulo | Casos pendientes |
| --- | ---: |
| I | 161 |
| II | 1.058 |
| III | 675 |
| III bis | 166 |
| IV | 128 |
| Total | 2.188 |

Entre los casos pendientes, 446 coinciden entre ambas lecturas de DeepSeek, 323 difieren en el importe y 1.419 requieren reconstruir la asociación de fila y columna. Los 161 del capítulo I corresponden a la página 4, donde la transcripción desplaza e introduce rótulos y el escaneo dificulta leer algunos dígitos.

La candidata `67d8148457b1f4386b27301b` de Qdrant incorpora las correcciones y conserva **72 de 72 aciertos** con los mismos identificadores de consulta. El informe está en `.data/sin-tanda-04/deepseek/evaluacion-tanda-c.json`. Pasaron las 67 pruebas automatizadas. La validación de las cifras de los cinco anexos sigue abierta.

## Cierre de la cola de cotejo

Se resolvieron los 2.188 casos restantes de los cinco anexos. Se confirmaron 854, se corrigieron 1.135 importes, se ajustaron cuatro asociaciones o formatos con el mismo valor numérico y se retiraron 195 valores atribuidos a celdas vacías, repetidas o inexistentes. En una revisión cruzada también se corrigieron tres confirmaciones anteriores del capítulo III bis.

Las copias de los cinco anexos del [Boletín Oficial](https://www.santafe.gob.ar/boletinoficial/ver.php?seccion=06-03-2007ley12705.htm) tienen las mismas huellas SHA-256 que los PDF del SIN. Para los escaneos de baja resolución, el [proyecto de presupuesto](https://www.santafe.gov.ar/index.php/web/content/view/full/119444) ayudó a ubicar rótulos y leer dígitos. Los importes se cotejaron con los anexos sancionados y, cuando fue necesario, con sus subtotales o planillas relacionadas. Las cifras del proyecto pueden diferir de las de la ley.

La página 4 del capítulo I conserva una reconstrucción parcial de la planilla y cubre todos los casos de esa página incluidos en la cola. La página 10 del capítulo III pasó de una tabla sin correspondencia en el PDF al Esquema Ahorro–Inversión–Financiamiento que efectivamente figura en el original. La validación cerró la cola de 4.059 casos identificados. La cobertura de valores que el extractor pudo haber omitido queda fuera de esta medición.

La revisión `429a76ed4bd2bb522b206c70` del alias local `sin_tanda_04_deepseek_validacion` contiene 3.200 pasajes y conservó los **72 de 72 aciertos** con los mismos identificadores de consulta. Pasaron las 67 pruebas automatizadas. El informe de búsqueda está en `.data/sin-tanda-04/deepseek/evaluacion-tanda-f.json`.

## Publicación con extracción exclusiva de DeepSeek

El [publicador](../scripts/publicar_tanda_04_sin.py) exige una extracción en caché de DeepSeek para cada página, incluidos los PDF digitales. Usa las resoluciones y las correcciones visuales registradas para las planillas. Python prepara los pasajes y los publica en Qdrant al completar el lote.

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/publicar_tanda_04_sin.py --verificar
.\.venv\Scripts\python.exe -X utf8 scripts/publicar_tanda_04_sin.py --extraer
.\.venv\Scripts\python.exe -X utf8 scripts/publicar_tanda_04_sin.py
```

`--extraer` usa `DEEPSEEK_API_KEY` para completar las páginas faltantes en la caché de extracción. La publicación se detiene antes de abrir Qdrant si falta una extracción o una página de la caché corregida. El preflight inicial identificó 280 de las 1.030 páginas pendientes de extracción con DeepSeek.

Se completaron las 280 páginas pendientes y se publicó la revisión `05de1142286f25057d192b78` en `sin_tanda_04_deepseek_validacion`. La revisión abarca 54 PDF, 1.030 páginas y 3.194 pasajes. Conservó los 72 aciertos del banco anterior con los mismos identificadores de consulta. Los registros están en `.data/sin-tanda-04/deepseek/ingesta-deepseek.json` y `.data/sin-tanda-04/deepseek/evaluacion-deepseek-exclusivo.json`.
