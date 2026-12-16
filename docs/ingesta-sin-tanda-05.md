# Fuentes de la quinta tanda del SIN

La tanda reúne seis PDF oficiales y 28 páginas físicas sobre ética pública, solicitudes de acceso y transparencia judicial. El manifiesto fija la ficha del SIN, la URL directa del adjunto, el rango de páginas y la huella SHA-256. Los seis identificadores y las seis huellas son nuevos respecto de la revisión de la cuarta tanda. [Manifiesto](datos/lote-sin-tanda-05.json)

| Fuente | Páginas físicas | Evidencia que aporta |
| --- | ---: | --- |
| Ley 13.230 | 7 | Alcance de la función pública y plazo de las incompatibilidades. [Arts. 1 y 6, pp. 1 y 3](https://www.santafe.gov.ar/normativa/getFile.php?id=224730&item=109699&cod=28359457cb98818565323563bbaea289#page=1) |
| Decreto 0356/2020 | 2 | Designación de la autoridad de aplicación del mecanismo de acceso a la información en 2020. [Art. 1, p. 2](https://www.santafe.gov.ar/normativa/getFile.php?id=1389213&item=218484&cod=594cf3a30bddcb1e331e73d8b40c9b13#page=2) |
| Decreto 1507/2011 | 6 | Disponibilidad del acervo del Archivo Provincial de la Memoria y competencia para resolver un rechazo. [Arts. 1 a 3, p. 6](https://www.santafe.gov.ar/normativa/getFile.php?id=64845&item=28928&cod=48468495d64e8daadcb53c004b2679f7#page=6) |
| Disposición 0069/2009 | 3 | Reconducción de un pedido de informe y plazo otorgado para subsanar esa presentación. [Arts. 1 y 2, p. 3](https://www.santafe.gov.ar/normativa/getFile.php?id=233698&item=113981&cod=021624087ba4f867102636182abf089a#page=3) |
| Dictamen 003/2013 | 4 | Criterio sobre el plazo para responder una solicitud de copia y la posibilidad de prorrogarlo. [Consideraciones y opinión legal, p. 3](https://www.santafe.gov.ar/normativa/getFile.php?id=239213&item=118150&cod=69157fdc4bf744468ac82896aa4e27b5#page=3) |
| Ley 14.292 | 6 | Participación ciudadana antes del dictamen sobre los pliegos y difusión de decisiones judiciales según la Ley 14.256. [Art. 3, p. 2](https://www.santafe.gov.ar/normativa/getFile.php?id=1513019&item=283421&cod=f7a74835cf4e6bdcf246056f13b51c81#page=2), [art. 9, p. 3](https://www.santafe.gov.ar/normativa/getFile.php?id=1513019&item=283421&cod=f7a74835cf4e6bdcf246056f13b51c81#page=3) |

El banco fija ocho preguntas con términos cotejados en el render de las páginas físicas citadas. Las preguntas sobre el Decreto 0356/2020, la Disposición 0069/2009 y el Dictamen 003/2013 se acotan a la decisión o criterio documentado en cada fuente. La revisión visual de las 28 páginas encontró cero tablas. La página física 4 del dictamen se conserva como parte del archivo original y solo contiene marcas marginales. [Banco de evaluación](datos/evaluacion-sin-tanda-05.json)

## Extracción y publicación

DeepSeek Flash procesó las 28 páginas a 200 ppp y reportó 48.456 tokens. Python preparó 80 pasajes nuevos y publicó la revisión `fa6a10fe970d85a60b7f6d49` en el alias local `sin_tanda_05_deepseek_validacion`. La colección reúne 60 PDF, 1.058 páginas y 3.274 pasajes. La cuarta tanda conserva su propio alias y su revisión evaluada.

Desde la raíz del proyecto, con `DEEPSEEK_API_KEY` configurada para completar la caché, la tanda se reproduce así.

```powershell
.\.venv\Scripts\python.exe -X utf8 -m rag_sin extraer --manifiesto docs/datos/lote-sin-tanda-05.json --informe .data/sin-tanda-05/ingesta.json
.\.venv\Scripts\python.exe -X utf8 scripts/publicar_tanda_05_sin.py
.\.venv\Scripts\python.exe -X utf8 scripts/evaluar_tanda_05_sin.py
```

## Evaluación de recuperación

La revisión conservó los **72 aciertos anteriores** con los mismos identificadores y recuperó la evidencia de las **ocho consultas nuevas** entre los primeros cinco pasajes. El control léxico y de trigramas con fusión de rangos recuperó siete de las ocho nuevas. Se verificaron la huella, el enlace y la página física de cada pasaje recuperado. Pasaron las 67 pruebas automatizadas. El resultado por caso está en `.data/sin-tanda-05/evaluacion-completa.json`.
