# FastAPI para la API y Qdrant para la recuperación

La aplicación modular expondrá su API con FastAPI y usará Qdrant como motor de recuperación. FastAPI permite documentar y validar el contrato que consumirá la interfaz web. Qdrant permite guardar los metadatos de cada fragmento, filtrar por la versión consultada y combinar búsquedas con vectores densos y dispersos, capacidades que usaremos para evaluar alternativas de recuperación.

## Alternativa considerada

PostgreSQL con pgvector habría reunido la búsqueda y los datos relacionales en una misma base. Elegimos Qdrant por las capacidades de un motor especializado en recuperación y por su soporte de consultas híbridas. Su función en esta decisión es alojar el índice documental.

## Referencias

- [Características de FastAPI](https://fastapi.tiangolo.com/features/)
- [Filtros de Qdrant](https://qdrant.tech/documentation/search/filtering/)
- [Consultas híbridas de Qdrant](https://qdrant.tech/documentation/search/hybrid-queries/)
