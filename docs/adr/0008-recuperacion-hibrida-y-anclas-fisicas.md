# Recuperación híbrida con anclas físicas y reglas declarativas

La recuperación combina vectores léxicos y de trigramas en Qdrant con embeddings densos locales, fusión RRF, reranking y búsquedas adicionales acotadas a cinco pasajes y cuatro búsquedas lógicas. Cada pasaje conserva norma, revisión, artículo inferido, página física, URL oficial y, en tablas, fila, columna y valor cotejado. Las citas que devuelve la API se validan contra los pasajes recuperados y el registro físico del índice.

Las reglas de vocabulario y los patrones de consulta viven en `rag_sin/domain_rules.py` y `rag_sin/config.py`. Son reglas de producto explícitas para un corpus acotado de normativa y presupuesto santafesino: sinónimos temáticos, términos fiscales, referencias a leyes, decretos, resoluciones, disposiciones y dictámenes, años, artículos, cláusulas, circuitos y distritos. No son parámetros aprendidos ni datos de evaluación filtrados. Cambiarlas es un cambio de código revisable y cubierto por la suite de regresión. La consulta se analiza en `rag_sin/query_analysis.py` y el ordenamiento en `rag_sin/ranking.py`; la publicación y búsqueda de Qdrant quedan en `rag_sin/index.py`.

## Alternativa considerada

Un pipeline puramente semántico o un reranker entrenado podrían generalizar mejor a vocabulario nuevo, pero el corpus es pequeño, los identificadores legales y las cifras exactas exigen coincidencia determinista, y la evaluación prioriza citas verificables y abstención sobre fluidez. El reranker semántico local es opcional y se evalúa como complemento; no reemplaza los filtros estructurados ni las anclas literales.

## Consecuencias

- El comportamiento es reproducible y auditable en un entorno local, y la evaluación puede exigir anclas por página, artículo o celda.
- Las reglas están sesgadas al dominio y al corpus evaluados. Generalizar a otras jurisdicciones o a preguntas abiertas requiere medir el efecto y probablemente reemplazar parte de las reglas por modelos o índices adicionales.
- El identificador de artículo inferido por segmentación es una ayuda de localización; la respuesta final debe apoyarse en el texto del pasaje, el título y la página física.
- La recuperación mantiene un presupuesto fijo de evidencia y registra fallos de completitud o respaldo sin ocultarlos en métricas agregadas.
