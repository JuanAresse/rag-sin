# Orquestación explícita de consultas en Python

FastAPI resuelve cada consulta con un flujo explícito en `rag_sin/api.py` (`build_query_pipeline`). El pipeline enruta a inventario, a un mensaje de fuera de alcance o a recuperación seguida de generación y validación. La recuperación multietapa, la selección de pasajes y el contrato de citas permanecen en módulos separados; la orquestación no guarda estado entre solicitudes.

El proyecto retiró LangGraph y su dependencia de runtime. El flujo vigente es lineal y acotado: no usa herramientas dinámicas, ramificación recursiva ni reanudación de conversaciones. Un grafo con puntos de control agregaba superficie de configuración y un almacén externo sin un caso de uso real en este producto.

## Alternativa considerada

La primera propuesta usaba un grafo de LangGraph con checkpoints y PostgreSQL para retomar consultas que pedían aclaraciones. Ese comportamiento no forma parte del alcance acordado: las preguntas son independientes, las aclaraciones tributarias se resuelven dentro de la misma respuesta y la evaluación mide una solicitud por caso. Si en el futuro se incorporan conversaciones con estado persistente, herramientas o reintentos reanudables, la decisión debe reevaluarse en un ADR nuevo.

## Consecuencias

- El runtime tiene una dependencia menos y el camino de una consulta es fácil de seguir y probar de punta a punta.
- No hay historial conversacional ni reanudación de una consulta después de un reinicio del proceso.
- El enrutamiento por inventario, fuera de alcance y consulta normativa, junto con la validación de citas, se prueba en la suite de API y de recuperación.
