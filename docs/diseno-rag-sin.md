# Diseño del RAG de normativa de Santa Fe

El piloto permite consultar los seis PDF judiciales del manifiesto y comprobar qué fuente respalda cada afirmación. La ingesta y la consulta se ejecutan por separado para que el procesamiento de páginas se pueda reanudar sin abrir una conversación con Codex.

## Recorrido de los datos

~~~mermaid
flowchart LR
    M[Manifiesto y PDF oficial] --> V[Verificar SHA-256 y páginas]
    V --> D[DeepSeek Flash por página]
    D --> C[Extracción persistida por revisión y configuración]
    C --> S[Pasajes con artículo y página]
    S --> E[Vectores léxicos calculados localmente]
    E --> Q[Qdrant e índice activo]
    U[Consulta en FastAPI] --> L{Pipeline explícito decide la ruta}
    L --> Q
    L --> I[Inventario del índice]
    L --> F[Mensaje de fuera de alcance]
    Q --> R[Cinco pasajes recuperados]
    R --> G[Respuesta de DeepSeek Flash]
    G --> A[Comprobar identificadores de evidencia]
    A --> U
~~~

## Ingesta y procedencia

- **Extracción.** Usá DeepSeek Flash como único extractor de texto y tablas para todos los PDF del SIN, incluidos los PDF con texto digital. Reservá Tesseract exclusivamente para el cotejo. Usá pypdf para diagnóstico, cotejo o pruebas locales. El manifiesto fija los originales, la huella SHA-256 y la configuración de extracción. El flujo de referencia envía el render a 200 ppp de a una página con la consigna completa del benchmark. Un cambio de extractor para la ingesta requiere una decisión explícita del usuario.
- **Proveedor no disponible.** Si falta la credencial o falla DeepSeek, conservá el trabajo en caché, registrá las páginas pendientes e informá qué impide terminar la extracción. Podés avanzar con el inventario y la validación que ya tengan sus insumos disponibles.
- **Cifras de tablas.** Antes de indexar cada cifra, verificá su importe exacto, fila, columna y página física contra el PDF original. Registrá el resultado del cotejo por separado de la evaluación de búsqueda. Indexá solo las cifras verificadas, incluidas las que aparezcan en la transcripción de la tabla. Dejá las discrepancias y las celdas ilegibles como pendientes fuera del índice hasta resolverlas.
- La caché se identifica por SHA-256, página y configuración del extractor. La indexación exige que la caché identifique a DeepSeek Flash como modelo. La ingesta registra las páginas reutilizadas, extraídas o pendientes, además de la latencia y los tokens informados por la API.
- La segmentación conserva el artículo y su página de inicio cuando continúa en otra página. Cada pasaje conserva su propia página de cita. Los encabezados de promulgación y firma delimitan los adjuntos y evitan que hereden el número del último artículo de la ley. La segmentación por incisos y el vínculo de una tabla con su artículo aún se deben validar.
- La indexación construye una colección de Qdrant y cambia el alias activo al terminar. Cada pasaje lleva norma, huella, página física, enlace y artículo cuando está identificado. Las corridas sobre un subconjunto publican en un alias de demostración. El alias del lote completo se mantiene separado.

## Consulta y citas

- La API acepta una pregunta en POST /consultas. Las respuestas identifican su tipo como normativa, inventario o fuera de alcance.
- El inventario consulta los documentos publicados en el índice activo y muestra los PDF, sus enlaces y las páginas procesadas. Para reconocer escaneos, el indexador comprueba si las imágenes cubren en conjunto al menos el 80 % de la página original y el PDF carece de una capa de texto en esa página. Marca las páginas mixtas y otras dudosas como sin clasificar y considera solo las páginas procesadas. Reconstruir un índice anterior desde la caché agrega el inventario sin volver a llamar al extractor.
- Las preguntas de inventario y las que se reconocen directamente como ajenas al corpus pueden responderse sin llamar a DeepSeek. En los demás casos, DeepSeek también puede indicar que la pregunta quedó fuera de alcance en su misma llamada de respuesta.
- Para una consulta normativa, Qdrant combina palabras normalizadas con IDF y trigramas de caracteres mediante fusión por rango. El reranking local revisa hasta 20 candidatos iniciales. Tiene en cuenta la coincidencia de términos en el fragmento, la ley, el artículo, la versión consolidada y las referencias a circuitos o distritos. Cuando la consulta se formula según una sola norma y hay candidatos de esa fuente, limita la evidencia a esa norma. Puede incorporar la apertura o la continuación del mismo artículo desde el mismo PDF y revisión. La API entrega hasta cinco pasajes a DeepSeek Flash. Todas las operaciones de una consulta usan la misma colección física.
- Para preguntas presupuestarias por importes, el buscador abre una búsqueda en tablas acotada por la norma o el ejercicio fiscal cuando los puede identificar. Amplía expresiones habituales y siglas con vocabulario presupuestario, y prioriza términos que coinciden en una misma fila. Los pasajes de tablas con título de anexo conservan los encabezados de columna cuando se dividen. La respuesta vincula el importe con la fila, la columna y el alcance institucional de la fuente, y conserva la cita a la página física.
- La generación usa DeepSeek Flash. Cada afirmación remite a identificadores de pasajes recuperados. El servidor completa la cita desde la evidencia y devuelve una abstención si falta una referencia válida. La evaluación documental comprueba si la cita sustenta la afirmación. Esa comprobación semántica sigue siendo un requisito del banco del piloto.
- La consulta puede resultar completa, parcial o en abstención. La fecha de publicación, la vigencia y el funcionamiento efectivo se tratan como hechos distintos. Las afirmaciones sin evidencia explícita se marcan como faltantes.

## Búsqueda híbrida

FastEmbed ejecuta MiniLM multilingüe en forma local. Cada pasaje publicado aporta un vector a una colección asociada a su revisión. Para preguntas temáticas, el buscador recupera hasta 20 candidatos de palabras y trigramas de Qdrant y hasta 20 candidatos densos. RRF ordena la unión y elimina duplicados. El reranking recibe hasta 40 candidatos y selecciona evidencia para los cinco pasajes de la respuesta. Las consultas con una norma, artículo, versión, cláusula, código, tabla o presupuesto con año usan la recuperación exacta y las reglas específicas de esas fuentes. Todas las rutas recuperan las citas desde los pasajes originales. Los vectores de tablas se calculan a partir de su texto sin cifras.

La revisión `fc6504b8a67a5cc9311bce2c` agrega exclusivamente dos pasajes de cotejo documental a la revisión de cierre. La ruta temática combina el orden fusionado con el reranking por términos, amplía vocabulario administrativo y puede seleccionar un pasaje cercano del mismo PDF y revisión. Se mantienen el presupuesto final de cinco pasajes y las rutas estructuradas. El [informe de recuperación semántica](recuperacion-semantica-sin.md) conserva los resultados por familia, configuraciones, latencias y decisiones.

El flujo de consulta profundiza la recuperación con ramas por norma, relaciones documentadas y búsquedas dirigidas a faltantes temporales dentro del mismo presupuesto de evidencia. El [informe multietapa](recuperacion-multietapa-sin.md) registra los límites y la comparación de cada contribución.

```mermaid
flowchart TD
    A[Consulta] --> B{Referencias estructuradas}
    B -->|Sí| C[Filtros normativos y búsqueda en tablas]
    B -->|Pregunta temática| D[Palabras, trigramas y MiniLM]
    D --> E[Unión de candidatos y orden RRF]
    C --> F[Reranking y expansión de artículos]
    E --> F
    F --> G[Hasta cinco pasajes citables]
```

Para preparar y comparar la variante sobre la revisión del portafolio, ejecutar desde la raíz.

~~~powershell
.\.venv\Scripts\python.exe -m pip install -e '.[hybrid]'
$env:SIN_QDRANT_PATH = '.data/sin-tanda-04/deepseek/qdrant'
$env:SIN_INDEX_ALIAS = 'sin_portafolio_deepseek_validacion'
.\.venv\Scripts\python.exe -m rag_sin preparar-hibrida --alias $env:SIN_INDEX_ALIAS
.\.venv\Scripts\python.exe scripts/evaluar_busqueda_hibrida.py
~~~

La preparación reanuda los lotes pendientes y habilita la colección densa una vez que contiene todos los pasajes de la revisión publicada. El comparativo guarda los resultados por consulta en `.data/sin-completar-adjuntos/evaluacion-hibrida-candidatos.json`. Con `SIN_HYBRID_SEARCH` sin definir, FastAPI usa la variante híbrida si FastEmbed está instalado y la revisión activa tiene su colección densa preparada. Las demás revisiones usan la búsqueda léxica. `SIN_HYBRID_SEARCH=0` fuerza la ruta léxica y `SIN_HYBRID_SEARCH=1` exige la variante híbrida. La generación de respuestas usa `DEEPSEEK_API_KEY`.

En la revisión `f4c74b900fbd7a94e375403b`, ambos buscadores consultaron los mismos 4.517 pasajes. El acierto exige recuperar toda la evidencia anotada entre los primeros cinco. El p95 corresponde a la búsqueda local con el modelo cargado.

| Banco | Actual | Híbrida inicial | p95 actual | p95 híbrida inicial |
| --- | ---: | ---: | ---: | ---: |
| Regresión | 80/80 | 76/80 | 3,45 s | 3,53 s |
| Preguntas reservadas | 8/18 | 8/18 | 2,16 s | 2,24 s |

En las 12 paráfrasis reservadas, el primer híbrido pasó de 3 a 4 aciertos. La variante recuperó en tercer lugar el pasaje que identifica quién firma la negativa de acceso al Archivo Provincial de la Memoria. También perdió el cuadro de capital de 2005 y cuatro casos de regresión. [Comparativo inicial por consulta](../.data/sin-completar-adjuntos/evaluacion-hibrida.json)

El diagnóstico separó la selección de candidatos, el reranking y los cinco pasajes entregados. En la comparación de las leyes 14.229 y 14.418, el artículo 1 del Decreto 1104/2016 y la planilla del Poder Judicial de la Ley 12.705, el pasaje requerido dejó de estar entre los 20 candidatos. En los recursos de capital de 2025, pasó del tercer al quinto lugar tras el reranking y la expansión del artículo lo dejó fuera de la selección final. El nuevo ruteo conserva la recuperación especializada en esas consultas. [Implementación del buscador](../rag_sin/index.py)

El ajuste se comparó sobre la misma revisión y con un banco nuevo de 12 consultas, fijado antes del cambio. En las 98 consultas compartidas con el comparativo inicial, el control devolvió los mismos IDs en el mismo orden.

| Banco | Actual | Híbrida ajustada | p95 actual | p95 híbrida ajustada |
| --- | ---: | ---: | ---: | ---: |
| Regresión | 80/80 | 80/80 | 3,54 s | 3,44 s |
| Preguntas reservadas del primer comparativo | 8/18 | 9/18 | 2,13 s | 2,13 s |
| Nuevas preguntas de contraste | 6/12 | 5/12 | 4,74 s | 4,73 s |

El ajuste recuperó los cuatro casos de regresión y el cuadro de capital de 2005. Conservó el pasaje adicional de la paráfrasis sobre el Archivo de la Memoria. En el banco nuevo perdió el pasaje de la página 65 sobre garantías en acuerdos homologados. Ambos buscadores sumaron 94 aciertos en 110 preguntas. En esa etapa la variante quedó como opción. Las cifras miden recuperación de evidencia. [Comparativo del ruteo por consulta](../.data/sin-completar-adjuntos/evaluacion-hibrida-ajustada.json)

La traza de garantías ubicó el pasaje en el puesto 13 de la recuperación léxica. El pasaje quedaba cuarto después del reranking léxico. En la búsqueda temática híbrida, el corte a 20 aplicado a la salida de RRF lo eliminaba antes del reranking. La unión conserva el presupuesto de cada rama y deja que el reranking decida qué evidencia entra en los cinco resultados finales.

| Banco | Léxica | Híbrida con unión | p95 léxica | p95 híbrida |
| --- | ---: | ---: | ---: | ---: |
| Regresión | 80/80 | 80/80 | 3,50 s | 3,49 s |
| Primer banco reservado | 8/18 | 9/18 | 2,15 s | 2,14 s |
| Contraste anterior | 6/12 | 6/12 | 5,04 s | 4,89 s |
| Nuevo banco reservado | 5/11 | 5/11 | 3,44 s | 3,43 s |

En 121 consultas sobre la misma revisión, la búsqueda léxica acertó 99 y la híbrida con unión acertó 100, con evidencia completa entre los cinco primeros resultados. El pasaje de garantías quedó tercero en la híbrida. La paráfrasis del Archivo de la Memoria quedó quinta y conservó la ganancia frente a la léxica. La API usa la variante híbrida por defecto en revisiones con índice denso preparado y FastEmbed disponible. [Comparativo de la unión por consulta](../.data/sin-completar-adjuntos/evaluacion-hibrida-candidatos.json)

## Ejecutar el primer recorrido

Desde la raíz del repositorio, preparar el entorno y configurar DEEPSEEK_API_KEY en el entorno del proceso. La indexación y la recuperación calculan los vectores dispersos con Python y Qdrant, sin credenciales de proveedores. La extracción requiere pdftoppm de Poppler en PATH. Qdrant se puede ejecutar en modo local para esta primera prueba. Los comandos de indexación y el servidor deben abrir el almacenamiento local por separado.

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install ".[test]"
.\.venv\Scripts\python.exe -m rag_sin extraer --documento 14500 --paginas 1,2,3 --informe .data/piloto-inicial/ingesta.json
.\.venv\Scripts\python.exe -m rag_sin indexar --documento 14500 --paginas 1,2,3
$env:SIN_INDEX_ALIAS = 'sin_judicial_demo'
.\.venv\Scripts\python.exe -m uvicorn rag_sin.api:app --host 127.0.0.1 --port 8000
~~~

Al abrir http://127.0.0.1:8000/docs en el entorno local, enviar esta consulta desde POST /consultas.

~~~json
{"pregunta":"Según el artículo 1 de la Ley 14.500, ¿qué dispuso sobre el Juzgado de Circuito 38?"}
~~~

El resultado esperado en el recorrido inicial es una respuesta que cite el artículo 1 y la página física 1. La evaluación completa requiere ingerir el manifiesto entero y ejecutar el banco de 20 preguntas.

- [Especificación y criterios de aceptación](especificacion-piloto-rag-judicial-sin.md)
- [Manifiesto del lote](datos/lote-piloto-organizacion-judicial-sin.json)
- [Banco de 20 preguntas](datos/evaluacion-piloto-organizacion-judicial-sin.json)

## Primera ejecución comprobada

Se procesaron tres páginas escaneadas de la Ley 14.500 con DeepSeek Flash. El índice de demostración contiene 15 pasajes. Una segunda ejecución de la ingesta reutilizó las tres extracciones. El primer recorrido se comprobó desde FastAPI. La implementación vigente permite reconstruir el índice léxico desde las extracciones guardadas con el mismo comando de indexación y usa DeepSeek Flash para la respuesta.

- La pregunta sobre el Juzgado de Circuito 38 devolvió la Ley 14.500, artículo 1, página física 1.
- La pregunta sobre el inicio de atención produjo una abstención que identificó la falta de una constancia de puesta en funcionamiento.

## Piloto judicial completo

El lote de seis PDF y 138 páginas está disponible en el alias `sin_judicial_activo` del almacenamiento local del piloto. Para ejecutar FastAPI contra ese índice, indicá la ruta del almacenamiento y el alias.

~~~powershell
$env:SIN_QDRANT_PATH = '.data/piloto-inicial/qdrant'
$env:SIN_INDEX_ALIAS = 'sin_judicial_activo'
.\.venv\Scripts\python.exe -m uvicorn rag_sin.api:app --host 127.0.0.1 --port 8000
~~~

En el banco de 20 preguntas, la recuperación inicial reunió la evidencia completa de 11 de las 16 respondibles entre los primeros cinco pasajes. El reranking local llegó a 15 de 16 y la recuperación de la apertura del artículo llegó a 16 de 16. Los cuatro casos con evidencia insuficiente identificaron la fuente faltante. Estos resultados corresponden al piloto judicial. Queda por medir la cobertura en otros lotes y en paráfrasis con poco vocabulario compartido.

## Ejemplos de alcance

| Pregunta | Tipo de respuesta |
| --- | --- |
| ¿Qué documentos tienen en su base? | Inventario de las fuentes del índice activo. |
| ¿Qué documentos tienen escaneados? | Inventario filtrado por páginas escaneadas detectadas. |
| ¿Cuánto vale una hamburguesa en McDonald's? | Mensaje que invita a consultar la documentación. |
| ¿Cuándo empezó a atender el juzgado de Gobernador Crespo? | Respuesta normativa que identifica la evidencia faltante. |
