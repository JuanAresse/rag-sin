# Recuperación multinorma, temporal y multietapa

El [ticket #6](https://github.com/JuanAresse/rag-sin/issues/6) incorpora una segunda etapa de recuperación al flujo seleccionado en el [ticket #5](recuperacion-semantica-sin.md). `POST /consultas` usa `Index.search_multistage` y conserva la búsqueda de referencia con `Index.search` para medir las contribuciones de cada técnica.

## Flujo

1. Se fija la colección física publicada y se realiza la búsqueda híbrida habitual. Los resultados conservan los identificadores de los pasajes originales, su documento, artículo, página física y revisión.
2. En comparaciones se forman ramas por norma, año de identificación y artículo cuando se identifica en la pregunta. Se reserva evidencia de cada rama y se busca evidencia adicional para las ramas ausentes. Si la consulta identifica un texto ordenado, se protege su evidencia. Las consultas temáticas con varias preguntas se dividen en cláusulas que conservan el contexto original y se buscan de nuevo cuando faltan términos representativos de una cláusula.
3. En una consulta relacional o temporal se examinan los dos primeros pasajes para localizar referencias en frases que expresan una relación normativa, por ejemplo, modificación, sustitución, derogación o reglamentación. Se recupera la norma referenciada con su año cuando el acto lo identifica. El pasaje que expresa la relación se conserva junto con el pasaje complementario. El recorrido es de un salto y el registro de la búsqueda identifica el pasaje que lo originó.
4. Las búsquedas dirigidas comprueban si hay pasajes de la norma que traten la sanción, publicación, vigencia, habilitación o transformación requerida. Cada tipo de fecha genera su búsqueda independiente si falta evidencia representativa. La generación debe citar el acto y el pasaje que prueben cada hecho temporal e identificar cualquier evidencia faltante. El año de identificación, la fecha de observación de una ficha, la sanción, publicación, entrada en vigor y puesta en funcionamiento se distinguen expresamente.

Por defecto se permiten cuatro búsquedas lógicas en total (una inicial y hasta tres adicionales), con 20 candidatos léxicos por búsqueda adicional y cinco pasajes finales. Se deduplican las búsquedas por consulta y filtro y los resultados por ID. La comprobación del tiempo usa un reloj monotónico y el tiempo restante se transmite como timeout de Qdrant para las búsquedas adicionales. El presupuesto de dos segundos gobierna la admisión de las búsquedas adicionales, y la búsqueda inicial conserva las políticas de tiempo ya configuradas en el cliente. Las ramas no invocan un proveedor de generación ni embeddings adicionales. El presupuesto de evidencia se expresa en unidades de pasaje de la colección publicada, igual que en la evaluación de referencia.

La detección de relaciones y tipos de fecha usa las expresiones del documento y de la pregunta como señales de recuperación. Una coincidencia textual por sí sola no acredita una fecha jurídica ni garantiza que se haya localizado toda norma modificatoria. La respuesta final depende del contenido de las citas y debe abstenerse o presentar una respuesta parcial ante una falta de evidencia. La evaluación de generación y abstención queda para el ticket correspondiente.

## Reproducción

Sobre la colección física de la revisión `fc6504b8a67a5cc9311bce2c`, publicada con el alias `sin_portafolio_recuperacion` (ver [reproducción del ticket #5](recuperacion-semantica-sin.md#reproducción)):

```powershell
$env:HF_HUB_OFFLINE = '1' # si el modelo MiniLM ya está en caché
.\.venv\Scripts\python.exe -X utf8 scripts/evaluar_recuperacion_sin.py --url http://127.0.0.1:6335 --output docs/datos/evaluacion-multietapa-sin.json --modes terminos_contexto descomposicion relaciones adicional multietapa
.\.venv\Scripts\python.exe -m pytest -q
```

El [resultado completo](datos/evaluacion-multietapa-sin.json) registra las consultas, el top cinco, sus comprobaciones de procedencia, la posición de las anclas, las búsquedas adicionales y sus filtros, las ganancias y pérdidas y el p95 por familia. Cada técnica se activa por separado sobre la misma revisión y el mismo límite de evidencia. El banco final reservado no se lee durante esta comparación.

## Resultados

| Variante | Regresiones / 80 | Temáticas / 41 | p95 total (ms) |
| --- | ---: | ---: | ---: |
| Flujo del ticket #5 | 80 | 33 | 245.3 |
| Descomposición | 80 | 33 | 299.7 |
| Relaciones | 80 | 33 | 278.1 |
| Búsqueda dirigida al faltante | 80 | 34 | 275.6 |
| Flujo multietapa | 80 | 34 | 285.2 |

Se conservaron las 80 regresiones históricas y se recuperó evidencia completa para 34 de las 41 consultas temáticas. La ganancia corresponde a `c11`: junto al texto ordenado se recupera el artículo 1 de la Ley 14.500, en la página física 1, que contiene la transformación solicitada. La descomposición y el recorrido de relaciones por separado conservaron los aciertos de referencia. Las pruebas específicas con fuentes controladas verifican la recuperación de normas distintas, un mismo número con años distintos, el seguimiento de una relación con cita y la búsqueda temporal.

El flujo completo registró 13 búsquedas adicionales en las 121 consultas (8 de descomposición, 3 de relaciones y 2 dirigidas al faltante), con un máximo de 2 búsquedas adicionales por consulta. Todas las citas recuperadas respetaron el presupuesto y la procedencia. La evaluación de recuperación ejecutó cero llamadas a proveedores externos y tuvo costo variable de API de USD 0.

Casos pendientes de evidencia completa en los cinco primeros pasajes: h02, h12, c02, c03, c08, a02, a08. Se conservan sus anotaciones como banco de desarrollo. No se evaluó la generación de respuestas ni se abrió el banco final reservado.

La medición se realizó con Qdrant Server 1.16.3, cliente 1.20.0 y el modelo MiniLM local. El cliente emitió una advertencia de compatibilidad por la diferencia de versiones; la corrida final completó todos los controles de procedencia y las 121 consultas. Las 86 pruebas automatizadas pasaron.
