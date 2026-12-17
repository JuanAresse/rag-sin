# Recuperación semántica y reranking del SIN

El [ticket #5](https://github.com/JuanAresse/rag-sin/issues/5) mide recuperación sobre los bancos de desarrollo de la revisión de entrega. El banco final reservado permanece congelado desde el ticket #4. Los resultados de este informe corresponden a evidencia recuperada, no a respuestas generadas.

## Revisión documental

En la publicación original `ac805991428a8465c33be95f`, la primera corrida recuperó 78/80 regresiones con el flujo híbrido y 20/41 consultas de los bancos temáticos. Dos regresiones fallaron por enmascaramiento durante el cierre del corpus. El índice no podía recuperar el código de actividad 452700 del anexo de la Resolución API 0036/2026 ni el plazo formulado en el Dictamen 003/2013.

Se cotejaron visualmente los originales del inventario y sus huellas. La página física 258 del anexo de API, numerada 257 en el documento, contiene trece códigos en la primera columna y las descripciones en la segunda. Se cotejaron las trece filas de la página. La página física 3 del Dictamen 003/2013 contiene el plazo de veinte días hábiles, la referencia al artículo 21 del Decreto 692/09 y la posibilidad de prórroga. El carácter de prosa del párrafo se comprobó directamente.

El [registro suplementario](datos/cotejo-adicional-recuperacion-sin.json) conserva las asociaciones documentales, la página, la huella del PDF y la de la extracción de origen. El publicador comprueba la correspondencia exacta con la extracción DeepSeek Flash archivada de esas páginas. La revisión derivada `fc6504b8a67a5cc9311bce2c` conserva los 4.959 pasajes anteriores y suma únicamente dos pasajes cotejados. Los 61 PDF y sus 1.502 páginas físicas son los mismos. Se conservaron la instantánea, el alias de cierre y las huellas del banco final del ticket #4. El alias de la revisión derivada es `sin_portafolio_recuperacion`. Los 4.961 identificadores léxicos y densos coinciden. La republicación local recuperó la misma revisión con ambos índices reutilizados. [Resultado de publicación](datos/publicacion-recuperacion-sin.json).

La pregunta histórica `tanda03-03` vuelve a ser respondible con su propia evidencia, y `tanda05-06` vuelve a contar con el párrafo original como alternativa acreditada a la composición de evidencias anotada en el ticket #4. El registro histórico y las preguntas se conservan íntegros. La evaluación reservada posterior deberá registrar la revisión derivada efectivamente utilizada.

## Comparación

Las 121 preguntas respondibles comprenden las 80 regresiones históricas y las 41 consultas de los tres bancos temáticos de desarrollo. Los 13 casos históricos de insuficiencia se conservan para evaluar generación y abstención. No tienen evidencia completa anotada cuya recuperación permita atribuirles un acierto positivo en este experimento. No se consultó el banco final reservado.

Cada variante usa la misma colección física y el mismo presupuesto de cinco pasajes. La recuperación compara los documentos, las páginas y las anclas esperadas, incluyendo las reanotaciones del registro histórico y las [precisiones adicionales](datos/reanotaciones-recuperacion-sin.json). Cuando se anotó un artículo se verifica también el artículo y, si se pide expresamente, su continuación. Para las cifras de tablas se exige la asociación de fila, columna y valor en una misma fila del pasaje. El evaluador verifica que cada cita remita a la huella documental, página física y URL de su inventario vigente. Los tiempos se miden desde la búsqueda hasta la selección final, con el modelo de embeddings previamente calentado, ejecución secuencial y rotación del orden de las variantes. No se invoca DeepSeek para generar respuestas; las comparaciones no realizan llamadas a proveedores externos y su costo variable de API es cero. El tiempo de cómputo local queda medido en el p95. La medición utiliza la colección replicada en Qdrant Server v1.16.3 con Qdrant Client 1.20.0 y MiniLM local multilingüe. El cliente advierte sobre la diferencia de versiones; las búsquedas y controles de procedencia concluyeron correctamente. Las latencias se refieren a esta máquina y a ese backend.

| Variante | Regresiones (80) | Temáticas (41) | p95 total (ms) | p95 temáticas (ms) |
| --- | ---: | ---: | ---: | ---: |
| Léxica simple | 56 | 15 | 36.4 | 36.4 |
| Densa simple | 34 | 12 | 100.6 | 81.9 |
| Fusión híbrida RRF | 56 | 19 | 115.1 | 107.4 |
| Híbrida con rutas estructuradas | 69 | 23 | 148.3 | 148.3 |
| Reranking por términos y referencias | 79 | 21 | 165.9 | 165.9 |
| Reranking y continuación de artículo | 80 | 21 | 206.9 | 208.1 |
| Flujo léxico estructurado completo | 80 | 20 | 184.8 | 169.4 |
| Reranking temático ponderado | 80 | 22 | 214.9 | 237.2 |
| Ponderado y expansión de páginas | 80 | 23 | 251.9 | 298.9 |
| Ponderado y expansión de vocabulario | 80 | 32 | 218.4 | 226.4 |
| Seleccionada (vocabulario y páginas) | 80 | 33 | 237.3 | 254.0 |

La variante seleccionada obtiene **80/80 regresiones y 33/41 temáticas (80,5 %)**, con p95 de 237,3 ms para las 121 consultas y de 254,0 ms en los bancos temáticos. Frente al flujo híbrido anterior en esta misma revisión, mejora doce consultas y no pierde ninguna. El diagnóstico en la revisión base registraba 20/41; el reconocimiento del código cotejado en el cuadro aporta un acierto adicional antes de la comparación de ranking.

Las mejoras de la configuración seleccionada en la revisión derivada fueron `h01`, `h03`, `h04`, `h05`, `h09`, `h10`, `c06`, `c07`, `a03`, `a04`, `a05`, `a06`. La fusión ponderada preserva 80/80. La expansión de vocabulario aporta diez aciertos temáticos sobre esa variante y la selección contextual aporta uno más. La expansión del artículo recupera la regresión que falta sin ella.

**Resultados por familia en la configuración seleccionada**

| Familia | Aciertos / total | p95 (ms) |
| --- | ---: | ---: |
| judicial | 16/16 | 218.6 |
| texto | 3/3 | 150.1 |
| tabla | 8/8 | 186.3 |
| comparacion | 6/7 | 188.5 |
| parafrasis | 18/22 | 254.5 |
| decreto | 7/7 | 154.0 |
| resolucion | 5/5 | 151.3 |
| disposicion | 4/4 | 135.5 |
| dictamen | 4/4 | 153.8 |
| ley | 3/3 | 155.2 |
| anexo | 3/3 | 187.4 |
| articulo | 5/5 | 163.1 |
| lista | 1/1 | 223.9 |
| procedimiento | 1/1 | 123.1 |
| definicion | 1/1 | 220.7 |
| referencia | 7/7 | 229.2 |
| condicion | 1/1 | 195.0 |
| cruce | 2/2 | 196.2 |
| codigo | 1/1 | 57.5 |
| presupuesto | 2/2 | 127.2 |
| organismo | 1/1 | 68.1 |
| planilla | 1/1 | 79.9 |
| alcance | 1/1 | 90.7 |
| incompatibilidad | 1/1 | 127.0 |
| autoridad historica | 1/1 | 138.9 |
| competencia de rechazo | 1/1 | 68.2 |
| tramite en un expediente | 1/1 | 65.4 |
| criterio de un dictamen | 1/1 | 78.2 |
| participacion ciudadana | 1/1 | 91.2 |
| referencia entre normas | 1/1 | 106.0 |
| tematica | 5/8 | 242.1 |

El [informe reproducible completo](datos/evaluacion-recuperacion-sin.json) contiene resultados de todas las variantes por familia, las ganancias y pérdidas de cada etapa, las posiciones anotadas y los identificadores, documentos, páginas y enlaces de los cinco resultados por pregunta.

**Ocho consultas temáticas todavía sin evidencia completa**

- En `h02` se recupera el acto. Falta el pasaje del dictamen que aplica el criterio a solicitudes redactadas como pregunta.
- En `h12` se recupera el plazo del adjunto. Falta el pasaje preciso de la disposición que acredita el destino del inmueble.
- En `c02` falta priorizar la página de afiliación del personal de las dos circunscripciones.
- En `c03` falta recuperar la conclusión que ordena la notificación. El cross-encoder exploratorio sí recuperó esa evidencia.
- En `c08` falta reunir los dos tramos del dictamen sobre colaboración interadministrativa.
- En `c11` falta el acto de transformación en la página anotada junto a la versión anterior.
- En `a02` el párrafo cotejado ya está indexado; no llega al top cinco para esta paráfrasis.
- En `a08` falta priorizar la disposición sobre publicación de decisiones judiciales.

Los resultados pendientes se conservan para desarrollo posterior. La descomposición y el recorrido de relaciones documentadas corresponden al ticket #6.

## Decisiones

- Las consultas con referencias explícitas, artículos, versiones, cláusulas, códigos y tablas conservan la recuperación estructurada. El reconocimiento de números en cuadros de actividades incorpora el identificador explícito dentro de la norma indicada.
- La ruta temática amplía sinónimos de lenguaje cotidiano con términos jurídicos y administrativos, preservando las palabras de la consulta. Por ejemplo, préstamo de uso se relaciona con comodato y correo electrónico con mail. La expansión se aplica a la rama léxica y al reranking; el embedding conserva la consulta original.
- Se usa RRF con una lista de 20 candidatos léxicos y 20 densos. El ranking temático combina el orden fusionado y el reranking por términos con pesos 0,7 y 0,3. Las rutas estructuradas mantienen su ranking y sus reservas de evidencia por fuente.
- Se conserva la expansión del mismo artículo. La ruta temática puede reservar un pasaje para una página cercana del mismo documento y revisión (hasta dos páginas a cada lado de uno de los dos pasajes mejor posicionados). Busca primero con los términos de consulta y admite contexto documental acotado si no hay otra coincidencia. La cita se resuelve siempre contra la evidencia materializada. Si no hay una coincidencia léxica en la página adicional, se prioriza la menor distancia física.
- Se evaluó también el cross-encoder multilingüe BGE v2 M3 INT8 sobre los primeros 16 candidatos fusionados. El [experimento](datos/experimento-reranking-multilingue-sin.json), cuyos pasajes se puntuaron nuevamente con las anotaciones precisadas, conservó 80/80 regresiones y obtuvo 26/41 temáticas. Su p95 por banco temático fue de unos 18–19 segundos bajo la carga de desarrollo, frente a latencias inferiores a un segundo de las variantes ligeras. Se descarta como configuración predeterminada. Este experimento es exploratorio y se ejecutó antes de reconocer la forma «número» en cuadros de actividades.

## Reproducción

Partir de la revisión publicada en el ticket #3; si falta, reproducirla con el comando descrito en [cierre del corpus](cierre-corpus-sin.md). Desde la raíz del repositorio:

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/publicar_cotejo_adicional_sin.py --output .data/cierre-sin/publicacion-recuperacion.json
.\.venv\Scripts\python.exe -X utf8 scripts/evaluar_recuperacion_sin.py --output .data/cierre-sin/evaluacion-recuperacion.json --modes lexica densa hibrida estructurada reranking expansion lexica_actual balance contexto terminos terminos_contexto
```

Para replicar el backend de la medición, iniciar una instancia dedicada y copiar la revisión de base preservando sus identificadores y vectores (Docker debe estar en ejecución):

```powershell
docker run -d --name rag-sin-eval-qdrant -p 127.0.0.1:6335:6333 qdrant/qdrant:v1.16.3
.\.venv\Scripts\python.exe -X utf8 scripts/publicar_cotejo_adicional_sin.py --url http://127.0.0.1:6335 --copiar-base --output .data/cierre-sin/publicacion-servidor.json
.\.venv\Scripts\python.exe -X utf8 scripts/evaluar_recuperacion_sin.py --url http://127.0.0.1:6335 --output .data/cierre-sin/evaluacion-recuperacion-servidor.json --modes lexica densa hibrida estructurada reranking expansion lexica_actual balance contexto terminos terminos_contexto
```

El modo `semantica` mide adicionalmente el cross-encoder experimental. Requiere descargar el modelo BGE de FastEmbed la primera vez.

Para consultar la revisión local desde FastAPI:

```powershell
$env:SIN_QDRANT_PATH = '.data/cierre-sin/qdrant-final'
$env:SIN_INDEX_ALIAS = 'sin_portafolio_recuperacion'
$env:SIN_HYBRID_SEARCH = '1'
.\.venv\Scripts\python.exe -m uvicorn rag_sin.api:app
```

La API usa la configuración temática seleccionada al habilitar recuperación híbrida. Se verificó el recorrido local de POST /consultas con tres casos de desarrollo (información parcial, código y plazo), comprobando sus pasajes, páginas y citas sin una llamada a generación. Las 81 pruebas automatizadas pasaron. La generación y la evaluación de faltantes corresponden a los tickets posteriores.
