# Diseño de recuperación profunda

> Documento histórico del asistente de migración de Django. El proyecto vigente es el [RAG de normativa de Santa Fe](especificacion-piloto-rag-judicial-sin.md).

El asistente usará una **arquitectura RAG multietapa en LangGraph**, con búsqueda híbrida en Qdrant, recuperación a varias escalas y consultas estructuradas sobre símbolos y cambios de Django. Las búsquedas adicionales se decidirán según la evidencia que falte. Este documento propone cómo combinar esas técnicas y qué demostrar antes de fijar algoritmos y parámetros.

## Construcción del índice

- **Segmentación contextual a varias escalas.** Detectar límites temáticos dentro del texto y formar pasajes que mantengan juntas las afirmaciones y sus condiciones. Mantener unidades pequeñas para localizar evidencia y grupos mayores para recuperar contexto y relaciones. La jerarquía del HTML, los encabezados y las anclas aportan procedencia. Comparar los límites contextuales con los [métodos de referencia estudiados](investigacion-fragmentacion-rag.md).
- **Dos representaciones de búsqueda.** Indexar señales léxicas para nombres de API, configuraciones y códigos exactos, junto con embeddings densos para paráfrasis y consultas en español sobre fuentes en inglés. Conservar el pasaje original y su rango para que las citas se puedan auditar. Una descripción generada puede aportar contexto a la búsqueda; las citas se resuelven contra la fuente original. [Búsqueda híbrida en Qdrant](https://qdrant.tech/documentation/search/hybrid-queries/).
- **Catálogo de símbolos y cambios.** Asociar símbolos y alias con la versión, el tipo de cambio y su evidencia. Representar relaciones documentadas, como un ajuste que modifica el valor predeterminado de un campo o una opción eliminada en una versión. La ubicación física del catálogo queda abierta. Sus registros comparten la revisión y la procedencia del índice documental.

## Flujo de consulta

```mermaid
flowchart TD
    A["Consulta"] --> B["Resolver versión y requisitos de evidencia"]
    B -->|Versión ambigua| P["Pedir aclaración y guardar estado"]
    P -->|Versión confirmada| B
    B -->|Versión fuera de cobertura| V["Informar cobertura y ofrecer una versión admitida"]
    B -->|Versión admitida| C["Planificar subconsultas si hacen falta"]
    C --> D["Consulta estructurada de símbolos y cambios"]
    C --> E["Búsqueda léxica y densa por versión"]
    D --> F["Fusionar candidatos y aplicar reranking"]
    E --> F
    F --> G["Comprobar cobertura y deduplicar evidencia"]
    G -->|Falta evidencia y admite otra búsqueda| H["Expandir contexto o recorrer relaciones documentadas"]
    H --> E
    G -->|Evidencia suficiente o parcial sin otra búsqueda disponible| I["Generar y validar citas"]
    G -->|Sin respaldo y sin otra búsqueda disponible| K["Abstención explicada"]
    I --> J["Respuesta completa o parcial"]
```

1. **Planificar.** Resolver la versión antes de recuperar. Conservar los nombres exactos de API de la pregunta original. Para consultas complejas, crear subconsultas por símbolo, versión y comportamiento que se necesita confirmar. En comparaciones, cada versión tiene su propia búsqueda y comprobación de evidencia. [Patrones de arquitectura RAG](https://docs.langchain.com/oss/python/deepagents/retrieval#rag-architectures).
2. **Recuperar y ordenar.** Buscar en paralelo por términos y significado. Usar filtros exactos de versión y revisión en todas las ramas. El catálogo estructurado aporta candidatos verificables por símbolo o tipo de cambio. Probar RRF como fusión inicial de listas y un reranker que evalúe los candidatos frente a cada subconsulta. La selección final conserva fuentes complementarias dentro del presupuesto de contexto. [Qdrant sobre RRF](https://qdrant.tech/documentation/search/hybrid-queries/#reciprocal-rank-fusion-rrf), [guía de recuperación y reranking](https://learn.microsoft.com/en-us/azure/architecture/ai-ml/guide/rag/rag-information-retrieval).
3. **Profundizar según el faltante.** Si un fragmento menciona una regla sin explicar su excepción, recuperar contexto en su grupo padre. Si falta la relación entre un símbolo y una configuración, seguir una relación documentada o formular otra búsqueda orientada a ese punto. El modelo puede proponer la acción; LangGraph aplica los filtros, deduplica búsquedas y controla cuántas llamadas, tiempo y tokens quedan. [RAPTOR, referencia de recuperación jerárquica](https://arxiv.org/abs/2401.18059).
4. **Responder y verificar.** Construir la respuesta con las afirmaciones respaldadas. Validar que cada cita corresponda al pasaje, a la versión y a la revisión usadas, y evaluar si ese pasaje respalda la afirmación. La falta de respaldo para una versión produce la [respuesta parcial o abstención acordada](glosario-django.md). Distinguir en la respuesta y en las trazas una búsqueda válida con evidencia insuficiente de un fallo de infraestructura.

### Recuperación por relaciones

El caso de uso propuesto es un recorrido acotado sobre relaciones entre símbolos, opciones y cambios respaldados por citas. Por ejemplo, una consulta de migración puede localizar un campo, seguir su relación con una opción de configuración y recuperar la nota de versión que explica su eliminación. Evaluar esa ruta en preguntas que necesiten varios saltos. La generación de comunidades y los resúmenes globales de Microsoft GraphRAG quedan como una variante experimental si el conjunto de preguntas incluye consultas que realmente necesiten síntesis sobre todo el corpus. [Modos de consulta de Microsoft GraphRAG](https://microsoft.github.io/graphrag/query/overview/).

## Caso de aceptación

> Al migrar de Django 5.2 a 6.0, ¿qué cambia en el esquema de un `URLField` sin `assume_scheme` y qué pasa con `FORMS_URLFIELD_ASSUME_HTTPS`?

La consulta requiere localizar el campo y la opción, contrastar las dos versiones y respaldar cada afirmación. Si la primera recuperación encuentra el valor actual y omite la eliminación de la opción, el flujo registra ese faltante y hace una búsqueda orientada a la configuración. Al agotar el presupuesto, indica qué quedó pendiente y cita lo confirmado. [Referencia de Django 5.2](https://docs.djangoproject.com/en/5.2/ref/forms/fields/#urlfield), [referencia de Django 6.0](https://docs.djangoproject.com/en/6.0/ref/forms/fields/#urlfield), [notas de Django 6.0](https://docs.djangoproject.com/en/6.0/releases/6.0/#features-removed-in-6-0).

## Qué medir para elegir

- Comparar el flujo completo con búsquedas léxica, densa e híbrida de una pasada. Repetir por separado sin descomposición, sin reranking y sin expansión o recorrido de relaciones. Así se puede atribuir la diferencia a una etapa.
- Usar el mismo corpus, anotaciones de evidencia por versión y presupuesto comparable. Medir cuántos casos tienen respaldo completo, cuántas citas son correctas y cuántos errores o abstenciones ocurren. Desglosar por idioma y tipo de consulta.
- Medir latencia p95, costo por consulta, llamadas adicionales y proporción de faltantes recuperados en la segunda búsqueda. Guardar en las trazas la revisión documental y las decisiones del flujo para reproducir los resultados.
