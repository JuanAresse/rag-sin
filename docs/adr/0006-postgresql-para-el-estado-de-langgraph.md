# PostgreSQL para el estado de LangGraph

El despliegue usará PostgreSQL como almacenamiento de los puntos de control de LangGraph. Elegimos el adaptador de PostgreSQL para comprobar que el asistente puede recuperar el progreso de una conversación después de reiniciar FastAPI con el mismo mecanismo que usará el despliegue. Qdrant alojará el índice documental.

## Alternativa considerada

SQLite permite persistir el estado en un archivo local con una configuración más corta. PostgreSQL permite que el estado viva en una base accesible desde los procesos de la aplicación y añade un componente que hay que desplegar y operar.

## Referencia

- [Bibliotecas de puntos de control de LangGraph](https://docs.langchain.com/oss/python/langgraph/checkpointers#checkpointer-libraries)
