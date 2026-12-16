# Prueba local de OCR y tablas del SIN

Prueba exploratoria del 10 de diciembre de 2026. Complementa las investigaciones de [motores de OCR](investigacion-ocr-sin.md) y [extracción estructurada](investigacion-extraccion-estructurada-sin.md) con dos páginas oficiales procesadas en Windows, en un AMD Ryzen 7 5700U de 8 núcleos y 16 hilos.

## OCR con el mismo material

Se renderizaron ambas páginas a 250 ppp con Poppler. Una es un escaneo que contiene artículos. La otra es una página digital con una tabla, pasada a imagen para comparar el OCR con el mismo insumo. También se evaluó un recorte del artículo 1 de la página escaneada. Los motores se corrieron de a uno. Para cada imagen se hizo una llamada de calentamiento y tres mediciones. Los tiempos son medianas, incluyen la lectura de la imagen y la inferencia, y excluyen el renderizado y el arranque del motor. [Ley 14.500, página 1](https://www.santafe.gov.ar/normativa/getFile.php?id=1760535&item=380121&cod=c4ddfd687aa36ec15591e6c557a4aecf#page=1) · [Ley 12.396, página 5](https://www.santafe.gov.ar/normativa/getFile.php?cod=028ddd5be0839c8cd841e3498f726ca7&id=223907&item=108865#page=5)

| Motor y configuración | Página escaneada | Página con tabla | Recorte del artículo | Ediciones en 229 caracteres | Cifras encontradas |
| --- | ---: | ---: | ---: | ---: | ---: |
| Tesseract.js 7.0.0, `spa` y `tessdata_fast` | 3.902 ms | 2.403 ms | 386 ms | 1 | 9/9 |
| PP-OCRv6-small, RapidOCR 3.10.1 y ONNX Runtime 1.32.0 | 3.759 ms | 2.516 ms | 970 ms | 4 | 9/9 |
| PP-OCRv6-tiny, RapidOCR 3.10.1 y ONNX Runtime 1.32.0 | 1.373 ms | 1.019 ms | 536 ms | 3 | 9/9 |

Los dos modelos Paddle usaron detección y reconocimiento del mismo tamaño, idioma `es` y clasificación de orientación desactivada. Tesseract.js usó Node 22.12.0, motor LSTM, segmentación automática para las páginas completas y bloque único para el recorte. Se utilizó `spa.traineddata` de `tessdata_fast` con SHA-256 `6f2e04d02774a18f01bed44b1111f2cd7f3ba7ac9dc4373cd3f898a40ea6b464`. Se midieron estas configuraciones concretas, cada una con sus valores internos de hilos y preprocesamiento. [Tesseract.js](https://github.com/naptha/tesseract.js) · [Modelos lingüísticos de Tesseract](https://tesseract-ocr.github.io/tessdoc/Data-Files.html) · [Modelos de RapidOCR](https://rapidai.github.io/RapidOCRDocs/main/en/model_list/)

La referencia de 229 caracteres se transcribió visualmente del recorte del artículo 1, con límites relativos a la imagen de 0,167 a 0,926 en X y de 0,393 a 0,450 en Y. Para calcular distancia de edición se unificaron espacios y las grafías `Nº` y `N°`. Se conservaron mayúsculas y tildes. Tesseract.js y v6-tiny sustituyeron el marcador de número de la referencia al Circuito 38. v6-small conservó la referencia en esta prueba y alteró mayúsculas del encabezado. Las nueve cifras son valores cuya presencia se comprobó en el texto OCR de la página 5. La comprobación de fila y columna se hizo por separado con extracción de tablas.

En este equipo y para estas páginas, **v6-tiny fue el candidato más rápido para páginas completas**. El recorte favoreció a Tesseract.js. Para uso en el SIN, medir Tesseract nativo y evaluar qué campos críticos deben concordar entre motores o pasar a revisión. Dos páginas y un recorte alcanzan para detectar diferencias y orientar el ensayo, con cobertura insuficiente para estimar tasas de error del corpus.

## Tablas extraídas desde el PDF nativo

Se procesaron las páginas 1 y 5 de la Ley 12.396 con pdfplumber 0.11.10 y pypdf 6.14.2. pdfplumber detectó una tabla de seis filas y cuatro columnas en cada página. Se verificaron nueve valores en sus respectivas filas y columnas frente a la página original. En la página 5 quedaron visibles dos filas de encabezados, con posiciones vacías asociadas a celdas combinadas. La reconstrucción del encabezado semántico completo sigue abierta. [Página 1](https://www.santafe.gov.ar/normativa/getFile.php?cod=028ddd5be0839c8cd841e3498f726ca7&id=223907&item=108865#page=1) · [Página 5](https://www.santafe.gov.ar/normativa/getFile.php?cod=028ddd5be0839c8cd841e3498f726ca7&id=223907&item=108865#page=5)

En cinco corridas tras calentamiento, la mediana para las dos páginas fue **594 ms** para extraer las tablas con pdfplumber y **1.135 ms** para extraer texto con disposición espacial con pypdf. Los tiempos incluyen abrir el PDF. Son operaciones con salidas distintas y los valores describen únicamente este archivo y esas páginas.

**Propuesta de ensayo de integración.** Usar Docling estándar como extractor principal de estructura y pdfplumber como control de tablas nativas y sus valores. Comparar PP-StructureV3 y MinerU Basic en escaneos, tablas sin bordes y tablas complejas. Medir exactitud de las relaciones artículo–inciso y fila–columna, procedencia de citas y evidencia correcta recuperada por minuto. En esta prueba local se ejecutaron los extractores nativos y los tres motores OCR de la tabla. La comparación de Docling, PP-StructureV3 y MinerU Basic sobre los mismos 15 PDFs se registró en el [benchmark de la muestra completa](benchmark-extraccion-sin.md).
