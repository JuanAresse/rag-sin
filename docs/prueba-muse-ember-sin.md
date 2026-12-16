# Prueba de Muse Ember 1.1 sobre nueve páginas del SIN

Prueba del 10 de diciembre de 2026 con `meta/muse-ember-1.1:free` en OpenRouter. Se verificó la huella SHA-256 de los tres PDFs contra el manifiesto del benchmark local. Las nueve páginas se renderizaron en escala de grises a 200 ppp. Cada solicitud recibió una imagen PNG y el mismo prompt. El esquema JSON pedía una transcripción y tablas HTML con encabezados y celdas. El identificador de adjunto y la página física se asignaron desde el lote de entrada. [Benchmark local](benchmark-extraccion-sin.md) · [Variante de OpenRouter](https://openrouter.ai/meta/muse-ember-1.1:free)

## Resultados

| Control | Resultado |
| --- | ---: |
| Páginas con salida completa en la primera pasada | 6/9 |
| Páginas con salida completa tras reintentos | 9/9 |
| Pasajes exactos en las siete páginas escaneadas | 14/14 |
| Referencias verificadas dentro de la transcripción | 5/5 |
| Celdas con valor, fila y columna correctos | 9/9 |
| Importes o cantidades de las celdas presentes en la salida | 9/9 |

Las referencias de la transcripción cubren número de circuito, identificadores de artículos e incisos, referencia de ley, fecha y número de dictamen. Para puntuar los pasajes se reutilizó la normalización del benchmark local. En cada celda se verificó que el valor se encontrara bajo el encabezado correcto y junto al nombre de su fila.

## Tiempo y costo

- Tiempo de pared de la primera pasada, con la primera llamada individual y hasta tres simultáneas a continuación, **117,6 s**. Tiempo de pared de los reintentos, **41,0 s**.
- Suma de las duraciones de las nueve respuestas utilizadas para puntuar, **282,7 s**. Mediana por solicitud, **32,4 s**.
- Suma de las siete llamadas de OCR, **219,8 s**. Suma de las dos llamadas de tabla, **62,9 s**.
- Costo informado por OpenRouter, **USD 0,00**. Proveedores reportados, **Google, Meta**.

La primera pasada usó un máximo de 7.000 tokens de salida por página. Tres escaneos del mismo adjunto agotaron el límite y devolvieron JSON incompleto. Se repitieron solo esas páginas a 16.000 tokens. El límite afecta tanto la salida visible como el razonamiento reportado. Se hicieron 12 solicitudes en total, con 158,5 s de tiempo de pared acumulado entre ambas corridas.

La latencia incluye envío, espera e inferencia remota. OpenRouter eligió proveedor para cada llamada. La medición local del OCR se hizo en el equipo y de a un motor por vez.

## Comparación con las referencias

RapidOCR tiny y small obtuvieron 12/14 y 13/14 pasajes exactos, respectivamente, en las mismas siete páginas. Tesseract.js obtuvo 9/14. Docling obtuvo 13/14 pasajes y 9/9 celdas usando los PDFs originales. El ensayo mide dos tablas y 14 pasajes anotados. La cobertura y el rendimiento de Ember en las 134 páginas quedan para el ensayo completo. [Resultados locales](benchmark-extraccion-sin.md)

[Métricas por página y por celda](datos/prueba-muse-ember-sin-2026-12-10.json)
