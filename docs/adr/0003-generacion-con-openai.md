# Generación de respuestas con OpenAI

La aplicación usará la Responses API de OpenAI para redactar respuestas a partir de los fragmentos que recupere Qdrant. El usuario eligió OpenAI para aprovechar los créditos de API que ya tiene. El modelo de generación será configurable para poder evaluar calidad, latencia y costo con el mismo conjunto de casos.

La aplicación solicitará una salida estructurada con referencias a los identificadores de los fragmentos recuperados y comprobará que esos identificadores correspondan a la evidencia enviada al modelo. La evaluación medirá también si esa evidencia respalda las afirmaciones. Para la recuperación, consultá la [decisión sobre embeddings](0004-embeddings-openai-como-referencia.md).

## Referencias

- [Generación de texto con la API de OpenAI](https://developers.openai.com/api/docs/guides/text)
- [Salidas estructuradas](https://developers.openai.com/api/docs/guides/structured-outputs)
