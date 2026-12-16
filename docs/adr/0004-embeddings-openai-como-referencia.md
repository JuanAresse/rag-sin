# Embeddings de OpenAI como referencia inicial

Usaremos `text-embedding-3-small` para los vectores densos de los fragmentos y las consultas. Elegimos la API de OpenAI para aprovechar los créditos disponibles y ejecutar la indexación sin instalar un modelo local en el entorno inicial.

## Comparación prevista

Evaluaremos FastEmbed con MiniLM multilingüe sobre el mismo conjunto de fragmentos, preguntas y versiones, en un índice independiente. Con configuración de recuperación equivalente, compararemos la proporción de consultas con evidencia etiquetada entre los cinco primeros resultados, la latencia p95 y el costo medido de generar embeddings. Las consultas en español sobre fuentes en inglés se reportarán como un grupo separado.

## Referencias

- [Modelo de embeddings de OpenAI](https://developers.openai.com/api/docs/models/text-embedding-3-small)
- [Modelos compatibles con FastEmbed](https://qdrant.github.io/fastembed/examples/Supported_Models/)
