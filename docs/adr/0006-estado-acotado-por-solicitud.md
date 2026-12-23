# Estado acotado a cada solicitud, sin PostgreSQL

Cada `POST /consultas` es independiente. La solicitud contiene la pregunta; la respuesta devuelve estado, afirmaciones, citas y evidencia faltante. El único estado persistente del producto es el índice documental en Qdrant, almacenado en el volumen `qdrant-data`. El inicializador y el caché de preparación usan el volumen `staging-data`, y el modelo de embeddings usa `model-cache`.

La publicación de revisiones usa alias de Qdrant y una tarea de inicialización separada del proceso que atiende consultas. La caché de extracción se identifica por huella del PDF, página, resolución y configuración del extractor, de modo que una ingesta interrumpida se reanuda sin repetir llamadas válidas.

## Alternativa considerada

La propuesta inicial incluía PostgreSQL para almacenar puntos de control de LangGraph y reanudar conversaciones. Se descartó junto con el checkpointing conversacional: agregaba un servicio a operar y respaldar sin un requisito de producto. Redis o SQLite para cuotas o historial tampoco se incorporaron; el despliegue local mantiene límites de tasa en nginx y no necesita estado de conversación.

## Consecuencias

- El despliegue local consta de Qdrant, la tarea de inicialización, FastAPI y nginx; no hay base relacional ni migraciones.
- La reproducibilidad se apoya en la instantánea documental versionada, los hashes de los bancos y la revisión física publicada en Qdrant.
- Un futuro historial de conversaciones, cuotas persistentes o reanudación de consultas exigiría elegir un almacén, su retención y su política de respaldo en un ADR nuevo.
- **Nota (23/12/2026):** el historial de conversaciones de la interfaz web se resolvió como historial local acotado en el navegador, sin estado en servidor, en el [ADR 0012](0012-historial-local-en-navegador.md); el estado del servidor sigue acotado a cada solicitud.
