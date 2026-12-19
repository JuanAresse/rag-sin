# Embeddings locales con FastEmbed y MiniLM multilingüe

La búsqueda densa usa `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` mediante FastEmbed. El modelo se ejecuta localmente, produce vectores de 384 dimensiones y se cachea en `.data/fastembed`. Cada revisión publicada en Qdrant tiene su colección densa asociada (`{revision}_minilm_multilingue_v1`) y un alias de preparación. La recuperación híbrida combina la rama léxica y trigramas con la densa mediante RRF y luego aplica el reranking.

El nombre del modelo y el layout están versionados en `rag_sin/dense.py`. Si la colección densa no está preparada, la aplicación usa la búsqueda léxica por defecto cuando el paquete opcional `hybrid` está ausente; `SIN_HYBRID_SEARCH=1` exige la ruta densa y `SIN_HYBRID_SEARCH=0` fuerza la léxica.

## Alternativa considerada

La propuesta inicial usaba embeddings de OpenAI (`text-embedding-3-small`). Se descartó porque los vectores locales eliminan el costo y la cuota de indexación, permiten reconstruir el índice sin llamadas a un proveedor y encajan con el criterio de reanudación desde la caché documental. El modelo queda sujeto a la licencia de sus artefactos y se descarga en el primer uso.

## Consecuencias

- Preparar el índice denso es una etapa separada de la publicación léxica y se verifica contra los mismos identificadores de pasaje.
- El primer arranque descarga el modelo; las ejecuciones posteriores lo reutilizan desde el volumen de caché.
- La comparación entre configuraciones debe mantener el mismo modelo, layout y revisión. Cambiar el modelo obliga a preparar una nueva colección densa.
- La ruta densa sigue acotada por filtros estructurados cuando la consulta cita una norma, artículo, versión, cláusula, tabla o código.
