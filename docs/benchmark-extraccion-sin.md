# Benchmark de extracción del SIN

Ensayo local del 10 de diciembre de 2026 sobre la [muestra documental del SIN](muestra-documental-sin.md). La muestra comprende 15 PDFs de 13 fichas, con 134 páginas. Incluye 121 páginas digitales, siete escaneos con contenido, cinco constancias de firma y un escaneo en blanco. Los 15 archivos se verificaron mediante SHA-256.

## Método

- OCR. Los tres candidatos reciben los mismos PNG en escala de grises, renderizados a 200 ppp mediante Poppler. Se cronometra cada llamada con el motor inicializado, incluida la lectura de la imagen.
- Extracción estructurada. Cada candidato recibe el PDF original completo. El tiempo por PDF incluye la lectura, la inferencia y la conversión a una salida estructurada en memoria. Se excluyen la instalación, el calentamiento y la escritura de resultados. El tiempo de la primera ley presupuestaria procesada por MinerU incluye la descarga bajo demanda de algunos pesos para tablas.
- Referencia escaneada. Se eligieron dos pasajes por página y se transcribieron por inspección visual, para un total de 14. La coincidencia exacta compara palabras en orden, normaliza mayúsculas y el marcador de número, ignora signos de puntuación y conserva las tildes. Se inspeccionan además los controles de firma y de página en blanco.
- Texto digital. Se compara la recuperación de palabras, incluidas sus repeticiones, contra la capa de texto extraída independientemente con pdfplumber. La coincidencia mide conservación respecto de esa capa. La selección de encabezados, pies y zonas repetidas también influye en el resultado.
- Tablas. Se anotaron nueve valores en dos páginas y se exige coincidencia del valor exacto, la etiqueta de la fila y el encabezado de la columna dentro de la misma tabla. La mera presencia de una cifra tiene su propio control y no cuenta como estructura correcta. [Ley 12.396, página 1](https://www.santafe.gov.ar/normativa/getFile.php?cod=028ddd5be0839c8cd841e3498f726ca7&id=223907&item=108865#page=1) · [Página 5](https://www.santafe.gov.ar/normativa/getFile.php?cod=028ddd5be0839c8cd841e3498f726ca7&id=223907&item=108865#page=5)

Equipo local con Windows, AMD Ryzen 7 5700U, ocho núcleos y dieciséis hilos. La prueba mide configuraciones concretas. El tamaño y la selección dirigida de la muestra limitan la extrapolación al corpus.

Los seis candidatos completaron los 15 PDFs. La suma de tiempos por llamada mide el lote tal como se ejecutó. Las corridas compartieron CPU durante parte de la prueba y la carga cambió con el avance de cada proceso. Los totales sirven como tiempos observados de este ensayo. Las corridas aisladas, cuando se incluyen, usan una submuestra común.

## OCR

| Motor | Páginas | Total activo | Pasajes exactos | Acuerdo con la capa de texto | 7 escaneos, corrida aislada |
| --- | ---: | ---: | ---: | ---: | ---: |
| RapidOCR con PP-OCRv6-tiny | 134/134 | 347,9 s | 12/14 | 94,6 % | 10,8 s |
| RapidOCR con PP-OCRv6-small | 134/134 | 933,1 s | 13/14 | 95,0 % | 31,3 s |
| Tesseract.js | 134/134 | 589,0 s | 9/14 | 93,5 % | 23,7 s |

## Extracción estructurada

| Motor | Páginas | Total activo | Pasajes exactos | Celdas correctas | Acuerdo con la capa de texto |
| --- | ---: | ---: | ---: | ---: | ---: |
| Docling | 134/134 | 999,1 s | 13/14 | 9/9 | 95,3 % |
| PP-StructureV3 | 134/134 | 2.315,7 s | 12/14 | 5/9 | 92,1 % |
| MinerU Basic | 134/134 | 1.103,3 s | 11/14 | 4/9 | 95,3 % |

## Qué explica las diferencias

- Docling reconstruyó las nueve asociaciones de cifra, fila y columna. Usó TableFormer Accurate y RapidOCR en español. En algunos documentos emitió advertencias de celdas descartadas, por lo que la puntuación de esta ley presupuestaria queda circunscrita a las dos páginas anotadas. [Docling](https://docling-project.github.io/docling/reference/pipeline_options/)
- PP-StructureV3 usó PaddleOCR 3.8.0 y PaddlePaddle 3.3.1, con detector y reconocedor PP-OCRv5 Mobile en ONNX Runtime, una página por lote y un límite de detección de 1280 píxeles en el OCR general. El análisis de tablas siguió habilitado. En la página 5 recuperó las cifras y dejó vacíos los encabezados «PERMANENTE» y «TEMPORARIO». Se descartó una corrida de diagnóstico por incompatibilidad del alfabeto y se repitió el lote con el diccionario incluido en el modelo ONNX. [PP-StructureV3](https://www.paddleocr.ai/main/en/version3.x/pipeline_usage/PP-StructureV3.html) · [Pesos y diccionarios de RapidOCR](https://github.com/RapidAI/RapidOCR/blob/main/python/rapidocr/default_models.yaml)
- MinerU 4.4.2 ejecutó Basic en CPU con ONNX y selección automática de OCR. En la página 5 partió «PERMANENTE» entre columnas y «TOTAL ADMINISTRACIÓN PROVINCIAL» entre filas. [Niveles de MinerU](https://opendatalab.github.io/MinerU/usage/tiers/)
- Los tres OCR dejaron la página en blanco sin palabras. Las páginas de firma tenían texto detectable en varios motores. La clasificación documental debe identificar esas páginas antes de indexar.

## Decisión para el SIN

**Usaría Docling para la estructura y RapidOCR tiny como primera pasada de OCR.** Reservaría RapidOCR small para reintentos cuando falte un ancla crítica, como una referencia normativa o un importe. Tiny recuperó doce pasajes exactos y small añadió uno. Para tablas con asociaciones ambiguas, conservaría el vínculo a la página y validaría las celdas contra la fuente antes de indexarlas.

La ruta nativa con pdfplumber tardó 35,4 segundos en extraer texto de los 15 PDFs. Esa medición respalda aprovechar la capa de texto en páginas digitales y reservar el análisis de estructura para las que lo requieren. Los extractores estructurados se evaluaron con el PDF completo para esta comparación.

Los detalles por PDF, el manifiesto con URLs y SHA-256, las métricas de texto y las respuestas por celda están en el [archivo de métricas](datos/benchmark-extraccion-sin-2026-12-10.json).
