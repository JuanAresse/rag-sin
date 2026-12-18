# Muestra documental del SIN de Santa Fe

## Resultados del 9 de diciembre de 2026

Se inspeccionaron **15 PDFs de 13 fichas**, con **134 páginas** de las cinco categorías del SIN. Se eligieron casos antiguos y recientes del [censo](censo-sin.md) y dos fuentes dirigidas para observar una norma extensa y una tabla normativa. La muestra identifica formatos y casos de prueba. El recorte por extremos y la selección dirigida impiden usar sus proporciones como estimación del corpus completo.

| Resultado | Páginas |
| --- | ---: |
| Capa de texto con contenido extraíble | 121 |
| Imagen con contenido documental que requiere OCR | 7 |
| Firmas o constancias que los extractores de texto no devolvieron | 5 |
| Imagen de una página sin contenido documental visible | 1 |
| **Total** | **134** |

El PDF de la ficha 380121 contiene cuatro páginas escaneadas y cuatro con texto extraíble. El adjunto 1764150 de la ficha 383587 contiene seis páginas con texto, tres escaneadas y una de firmas. Un dictamen contiene una imagen que ocupa toda la página, pero la revisión visual confirmó que está en blanco. Estos casos justifican clasificar **por página**. [Fichas y adjuntos de la muestra del censo](datos/censo-sin-2026-12-09.json)

En el adjunto de la Ley 12.396, pdfplumber devolvió tablas de cuatro columnas en el artículo 1 y una tabla con encabezados de dos niveles en el artículo 6. Se contrastó la estructura con la página renderizada. Conservar la jerarquía de encabezados es necesario para vincular los valores del artículo 6 con sus conceptos y columnas. El método geométrico detectó cuatro tablas en ese PDF. [Ley 12.396, artículo 1](https://www.santafe.gov.ar/normativa/getFile.php?cod=028ddd5be0839c8cd841e3498f726ca7&id=223907&item=108865#page=1) · [Artículo 6](https://www.santafe.gov.ar/normativa/getFile.php?cod=028ddd5be0839c8cd841e3498f726ca7&id=223907&item=108865#page=5)

## Implicaciones para el procesamiento

1. **Almacenar el PDF original por huella de contenido.** Vincularlo a la ficha y a la revisión observada. Conservar también la página física de cada evidencia.
2. **Clasificar las páginas antes de extraer.** Considerar texto extraíble, bloques visuales, páginas mixtas, páginas en blanco y constancias de firma. La clasificación debe mirar la región del cuerpo cuando un encabezado o una firma tengan texto y el resto de la página sea una imagen.
3. **Separar OCR y análisis de estructura.** Usar extracción directa en páginas con texto útil y OCR en páginas o regiones escaneadas con contenido. Conservar la salida como derivado. Reconstruir artículos, incisos, tablas, encabezados, anexos y continuaciones, con referencias de página y coordenadas. Probar OCRmyPDF como candidato para recuperar texto y comparar el análisis de estructura con Docling y el control geométrico de pdfplumber. [OCRmyPDF](https://ocrmypdf.readthedocs.io/en/stable/advanced.html) · [Docling](https://github.com/docling-project/docling) · [pdfplumber](https://pypi.org/project/pdfplumber/)
4. **Validar la evidencia antes de indexar.** Anotar manualmente casos con artículos modificatorios, incisos, identificadores, fechas y celdas de tabla. Medir texto omitido, exactitud de referencias y cifras, asociación fila–columna y capacidad de volver al original. Registrar las páginas con extracción insuficiente para reintento o revisión.
5. **Separar el archivo fuente de su exposición en la interfaz.** Se observaron actos individuales con identificadores personales. Definir qué metadatos y pasajes se mostrarán en la instancia local de consulta antes de publicar el índice.

La [prueba local posterior](prueba-local-extraccion-sin.md) comparó tres configuraciones de OCR y verificó celdas de dos tablas nativas. El [benchmark de la muestra completa](benchmark-extraccion-sin.md) amplía esa prueba a los 15 PDFs y compara Docling, PP-StructureV3 y MinerU Basic.

## Fichas y archivos inspeccionados

| Tipo | ID de ficha | ID de adjunto | Páginas | Páginas con texto extraíble |
| --- | ---: | ---: | ---: | ---: |
| Ley | 380121 | 1760535 | 8 | 4 |
| Ley | 380122 | 1760187 | 5 | 5 |
| Decreto | 104959 | 163577 | 1 | 1 |
| Decreto | 104779 | 163321 | 6 | 6 |
| Decreto | 383587 | 1764149 | 3 | 2 |
| Decreto | 383587 | 1764150 | 10 | 6 |
| Disposición | 894 | 1187 | 3 | 3 |
| Disposición | 360919 | 1707705 | 3 | 2 |
| Disposición | 360919 | 1707725 | 4 | 3 |
| Resolución | 115808 | 236610 | 2 | 2 |
| Resolución | 383518 | 1764042 | 4 | 3 |
| Dictamen | 119047 | 240062 | 3 | 3 |
| Dictamen | 204621 | 1374105 | 4 | 3 |
| Decreto | 141285 | 1259509 | 62 | 62 |
| Ley | 108865 | 223907 | 16 | 16 |

Se usaron pdfplumber 0.11.10 y pypdf 6.14.2 para identificar las páginas sin capa de texto útil en los 14 archivos iniciales. Se clasificó como página con texto extraíble la que tenía al menos 40 caracteres alfabéticos con pdfplumber. En los archivos examinados, las otras 13 páginas mostraron cero caracteres alfabéticos con ambos métodos. Se renderizaron y revisaron visualmente las 13, más páginas de control con artículos y tablas. Para la ley presupuestaria se usaron pdfplumber y la comprobación visual de las páginas 1 y 5.

Fuentes dirigidas incorporadas al censo de formatos. [Ficha del Decreto 1104/2016](https://www.santafe.gov.ar/normativa/item.php?cod=384b8195d1b934d5fd0aeb1681213ad0&id=141285) · [PDF de la Ley 12.396](https://www.santafe.gov.ar/normativa/getFile.php?cod=028ddd5be0839c8cd841e3498f726ca7&id=223907&item=108865)
