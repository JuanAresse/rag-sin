# Prueba de GPT-6 Luna sobre nueve páginas del SIN

Se procesaron las mismas nueve páginas de tres PDFs que en la prueba de Muse Ember. Se verificaron las huellas de los PDFs y se renderizaron en PNG en escala de grises a 200 ppp. Las imágenes se enviaron de a una a la API directa de OpenAI, con detalle alto, el mismo prompt y el mismo esquema de transcripción y tablas HTML. [Prueba de Muse Ember](prueba-muse-ember-sin.md) · [API de GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna)

| Métrica | GPT-6 Luna | Muse Ember 1.1 |
| --- | ---: | ---: |
| Pasajes escaneados exactos | 14/14 | 14/14 |
| Referencias verificadas en la transcripción | 5/5 | 5/5 |
| Celdas con valor, fila y columna correctos | 9/9 | 9/9 |
| Suma de latencias de las 7 solicitudes de OCR utilizadas | 127,8 s | 219,8 s |
| Mediana por solicitud utilizada | 16,7 s | 32,4 s |
| Tiempo de pared de las corridas, con reintentos | 70,8 s | 158,5 s |
| Solicitudes totales | 9 | 12 |

Las nueve páginas se completaron en la primera pasada con un máximo de 7.000 tokens de salida por página. Ambas pruebas enviaron la primera página individualmente y las restantes con hasta tres solicitudes simultáneas. La latencia incluye la conexión, el envío y la inferencia. El tiempo de pared solo suma los intervalos de ejecución del lote y los reintentos.

El costo de GPT-6 Luna se estima en **USD 0,01109** a partir de los tokens de entrada, caché y salida devueltos por la API y la tarifa estándar de OpenAI. El costo de Ember informado por OpenRouter fue USD 0,00. [Tarifa de GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna)

[Métricas por página y por celda](datos/prueba-gpt-6-luna-sin-2026-12-10.json)
