# Arquitectura del asistente de migración de Django

> Documento histórico del asistente de migración de Django. El proyecto vigente es el [diseño del RAG de normativa de Santa Fe](diseno-rag-sin.md).

El asistente responde consultas y compara Django 5.2 y 6.0 usando notas de versión y documentación oficial de formularios. El diseño permite comprobar de dónde salió cada respuesta, medir la calidad y reanudar consultas que esperan una aclaración.

```mermaid
flowchart LR
    UI["React · TypeScript · Vite"] --> API["FastAPI"]
    API --> Graph["Flujo de consultas · LangGraph"]
    Graph --> Qdrant["Qdrant · índice documental"]
    Graph --> DB["PostgreSQL · estado por conversación"]
    Graph --> OpenAI["OpenAI · embeddings y generación"]
    API --> Telemetry["OpenTelemetry · trazas y métricas"]
    Graph --> Telemetry
    Docs["Documentación oficial de Django"] --> Ingest["Tarea de ingesta e indexación"]
    Ingest --> OpenAI
    Ingest --> Qdrant
```

## Consultas y evidencia

El [diseño de recuperación profunda](diseno-recuperacion.md) especifica la segmentación a varias escalas, el uso de búsquedas híbridas y estructuradas, el reranking y las rutas de búsqueda adicional.

1. FastAPI identifica la conversación y LangGraph determina la versión consultada. Ante una ambigüedad, devuelve una aclaración y conserva el estado en PostgreSQL.
2. La búsqueda en Qdrant filtra por versión. Una comparación recupera evidencia para ambas versiones por separado. La evaluación compara búsqueda léxica, vectorial e híbrida con el mismo corpus.
3. OpenAI recibe los fragmentos recuperados. La aplicación comprueba que las citas apunten a los fragmentos y versiones habilitados para esa respuesta. La evaluación comprueba además si el contenido citado respalda cada afirmación.
4. La interfaz muestra citas y versiones. Si la evidencia es insuficiente, muestra una abstención o una respuesta parcial con el faltante concreto.

## Ingesta y actualización

La tarea de ingesta conserva la versión de Django, la revisión de las fuentes, la sección y el enlace de cada fragmento. La nueva revisión del índice se prepara y verifica antes de activarla. Las consultas siguen usando la revisión publicada durante la construcción de la siguiente. La revisión utilizada queda registrada para reproducir consultas y evaluaciones.

## Operación y evaluación

- **Docker Compose** reproduce el entorno. **GitHub Actions** verifica el contrato de FastAPI y los flujos de indexación, recuperación y reanudación. El proveedor de despliegue público queda pendiente.
- **OpenTelemetry** registra duración, estado y errores por etapa. Los resultados de evaluación relacionan los tiempos y el consumo de tokens con la revisión del corpus y los modelos usados.
- **Criterios de aceptación.** Retomar una consulta tras reiniciar FastAPI, recuperar evidencia de la versión solicitada, detectar contaminación entre versiones y seguir respondiendo mientras se prepara un índice nuevo.
- **Métricas.** Presencia de evidencia esperada entre los cinco primeros resultados, calidad de las citas, errores de versión, abstenciones y respuestas parciales correctas, latencia p95 y costo. FastEmbed se evaluará como alternativa al embedding inicial de OpenAI con el mismo conjunto de preguntas.

## Decisiones detalladas

- [Aplicación modular e indexación separada](adr/0001-aplicacion-modular-e-indexacion-separada.md)
- [FastAPI y Qdrant](adr/0002-fastapi-y-qdrant.md)
- [Generación con OpenAI](adr/0003-generacion-con-openai.md)
- [Embeddings de referencia](adr/0004-embeddings-openai-como-referencia.md)
- [Orquestación con LangGraph](adr/0005-orquestacion-con-langgraph.md)
- [Estado de LangGraph en PostgreSQL](adr/0006-postgresql-para-el-estado-de-langgraph.md)
