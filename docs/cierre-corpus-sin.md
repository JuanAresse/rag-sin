# Cierre del corpus de normativa de Santa Fe

El corpus de entrega del [ticket #3](https://github.com/JuanAresse/rag-sin/issues/3) comprende 61 PDF y todas sus 1.502 páginas físicas. El inventario conserva los enlaces a las fichas y adjuntos oficiales, la huella de cada PDF y la observación de la ficha cuando fue capturada en la reconciliación documental del 14 de diciembre. El texto ordenado de 95 páginas del Poder Judicial constituye una fuente externa al SIN y conserva su enlace oficial y su ficha SIN relacionada.

## Cotejo y reservas

La [instantánea de publicación](datos/corpus-cierre-sin.json.gz) identifica por documento y página la extracción de DeepSeek Flash utilizada, su resolución, huella, la copia publicable y el registro de revisión. Los originales permanecen identificados por SHA-256. El [registro previo](datos/cotejo-previo-cierre-sin.jsonl) conserva los resultados visuales consolidados de la cuarta tanda y los controles adicionales, con estados de verificación, corrección, descarte o pendiente. El [registro del último lote](datos/cotejo-cierre-adjuntos-sin.json) conserva el cotejo de las 444 páginas añadidas.

Se reexaminaron visualmente las páginas 1, 2 y 5 de la Ley 12.396, las páginas 1, 2 y 11 de la Ley 14.385 y la página 3 del Decreto 13.616/1956. En esta última, las cifras de superficies y porcentajes aparecen en filas separadas por puntos. Se incorporaron once valores cotejados por sus rótulos impresos. Se contrastaron las tablas detectadas por DeepSeek con las tablas geométricas de `pdfplumber.find_tables()` en las páginas aún clasificadas como no tabulares y se registraron [cinco páginas adicionales](datos/paginas-tabulares-pdf-cierre.json) con celdas numéricas. El control geométrico complementa la revisión visual de las tablas escaneadas.

Las copias publicables enmascaran las cifras de las tablas y las filas numéricas de sus transcripciones. Los importes admitidos se representan en una tabla explícita con su fila, columna y valor cotejado. Las coincidencias ambiguas entre registros se reservan hasta resolver su asociación. En páginas mixtas se conserva la prosa normativa identificada, incluidos artículos, referencias jurídicas y los importes formulados en artículos; la métrica de cotejo cuantifica las celdas de tablas. Las reservas de transcripción son ocurrencias numéricas, no un conteo de celdas físicas distintas. Una cifra de una tabla original puede quedar reservada aunque un valor separado y cotejado de esa misma página ya figure en la evidencia disponible.

Las cifras de tablas pendientes pueden seguir consultándose directamente en el PDF oficial. La instantánea conserva la cola pendiente exclusivamente como datos de auditoría y el publicador carga únicamente las extracciones publicables. Los registros con conflicto, rótulo o columna faltante y los descartes no se incorporan como importes.

El registro incorpora 93 verificaciones directas nuevas de los lotes anteriores. Tras resolver duplicados y separar asociaciones en conflicto, la instantánea admite 4.003 hechos con fila, columna e importe cotejados. Registra asimismo 10.776 ocurrencias de celdas extraídas reservadas, 2.939 ocurrencias numéricas de transcripciones enmascaradas y 57 registros con valores divergentes para una misma combinación de rótulos. Los recuentos de reserva incluyen posiciones que no se atribuyeron unívocamente a una celda verificada; se preserva aparte el detalle de correcciones y descartes históricos.

## Reproducción de la revisión

Desde un checkout del proyecto con Python y acceso al modelo local de embeddings:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e '.[hybrid,test]'
.\.venv\Scripts\python.exe -X utf8 scripts/cerrar_corpus_sin.py publicar
```

La instantánea versionada permite reconstruir la revisión sin repetir la extracción de DeepSeek. El publicador valida las huellas de los registros, comprueba todos los pasajes materializados, la igualdad de identificadores del índice léxico y denso y la idempotencia. Promueve el alias final después de completar esos controles. La opción `--reutilizar-denso <ruta>` permite reutilizar vectores con idéntico identificador de pasaje y la misma configuración de embeddings.

Para consultar esta revisión en FastAPI:

```powershell
$env:SIN_QDRANT_PATH = '.data/cierre-sin/qdrant-final'
$env:SIN_INDEX_ALIAS = 'sin_portafolio_cierre_final'
$env:SIN_HYBRID_SEARCH = '1'
.\.venv\Scripts\python.exe -m uvicorn rag_sin.api:app
```

Las consultas generadas requieren `DEEPSEEK_API_KEY` en el entorno del servidor. La preparación de una instantánea nueva desde los PDF y cachés históricas es un recorrido separado, sin cambiar los datos de la revisión publicada:

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/cerrar_corpus_sin.py preparar --limite 7
.\.venv\Scripts\python.exe -X utf8 scripts/cerrar_corpus_sin.py preparar
```

En la corrida de cierre, la primera ejecución guardó siete páginas y se detuvo. La segunda reutilizó esos siete puntos de control y preparó las 1.495 restantes. Esta prueba complementa la prueba automatizada `test_retry_and_cited_query`, que fuerza una falla del proveedor en la segunda página y comprueba que el reintento solo la vuelve a extraer.

El [inventario de publicación](datos/inventario-cierre-sin.json) es el informe generado al finalizar la verificación. Incluye las excepciones de páginas sin pasaje, la revisión, el alias, los datos del índice denso y la muestra auditada desde los PDF hasta los pasajes.

## Resultado de la publicación

La revisión `ac805991428a8465c33be95f` está publicada en `sin_portafolio_cierre_final`. El control comparó 4.959 pasajes únicos y 4.959 identificadores densos, y confirmó la materialización íntegra de los 4.003 hechos cotejados. La republicación recuperó la misma revisión con `reutilizada=true`. El índice abarca 1.501 páginas con pasajes; la página física 265 de la Ley 14.385 contiene marcas de perforación y se comprobó visualmente que carece de contenido normativo. Los 60 PDF del SIN corresponden a 49 fichas y el restante procede del Poder Judicial.

Se comprobaron los seis valores de control con su fila, columna, enlace y pasaje materializado, incluida la corrección del IVA a 2.418.917.714.000 pesos. Las 79 pruebas automatizadas pasaron, incluidas dos pruebas de integridad de la instantánea y del tratamiento de cifras y prosa normativa. Las mediciones de recuperación y de respuestas de la nueva revisión corresponden a los siguientes tickets de evaluación.
