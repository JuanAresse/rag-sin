# Orquestación de consultas con LangGraph

FastAPI invocará un grafo de LangGraph para resolver la versión consultada, recuperar evidencia en Qdrant, generar la respuesta con OpenAI y validar las citas. Elegimos LangGraph para demostrar y verificar la continuidad de las consultas cuando una ejecución queda en pausa y el proceso que la atiende se reinicia.

## Comportamiento verificable

Una consulta sin versión se pausa al pedir una aclaración. Al recibir la versión en la misma conversación después de reiniciar FastAPI, el grafo retoma la consulta original desde el estado persistido y aplica el filtro correspondiente. Las reglas de cobertura, abstención y respuesta parcial forman parte del comportamiento que se prueba desde FastAPI.

## Alternativa considerada

Un flujo explícito en Python puede implementar las mismas reglas de respuesta. LangGraph incorpora un mecanismo de puntos de control e interrupciones que evita diseñar el almacenamiento y la reanudación del grafo desde cero. La aplicación tendrá que configurar un almacén persistente y delimitar qué operaciones se pueden repetir durante una reanudación.

## Referencias

- [Puntos de control en LangGraph](https://docs.langchain.com/oss/python/langgraph/checkpointers)
- [Interrupciones y reanudación en LangGraph](https://docs.langchain.com/oss/python/langgraph/interrupts)
