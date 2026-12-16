---
name: rag-django-recuperacion-avanzada
description: Aplica los requisitos técnicos del asistente de migración de Django al decidir, especificar, implementar o evaluar la segmentación, recuperación, ranking, citas, rendimiento o alcance de entrega de este RAG.
---

# Recuperación avanzada para el RAG de Django

El producto de portafolio debe demostrar un RAG de alta exigencia técnica que funcione de punta a punta. Diseñá la recuperación para consultas que necesitan desambiguar términos, reunir evidencia distribuida o comparar versiones. Hacé que el aporte de cada etapa se pueda observar y medir.

## Requisitos de diseño

- **Segmentación avanzada a varias escalas.** Diseñá unidades de búsqueda con límites semánticos o contextuales y vinculación trazable al texto original. Conservá representaciones a distintas granularidades para localizar evidencia concreta y recuperar sus condiciones, excepciones y dependencias. Reservá los fragmentos definidos únicamente por la estructura oficial, las ventanas fijas y los grupos simples de oraciones para comparaciones de referencia. Usá encabezados, anclas y versión como datos de procedencia.
- **Búsqueda profunda.** Combiná recuperación léxica y densa con fusión de candidatos. Para preguntas complejas, incorporá reformulación o descomposición en subconsultas, recuperación de evidencia adicional y expansión de contexto condicionada por lo que falte. Aplicá el filtro de versión consultada antes de recuperar y durante la expansión. En las comparaciones, buscá y evaluá evidencia por versión.
- **Ranking en varias etapas.** Separá la recuperación de candidatos, la fusión de rankings y el reranking sensible a la consulta. Seleccioná evidencia que cubra las partes de la pregunta, deduplicá pasajes y controlá el presupuesto de llamadas, tiempo y contexto. Aplicá el trabajo adicional donde pueda mejorar la cobertura de evidencia.
- **Respuestas rastreables.** Citá el pasaje original, su versión y su enlace. Comprobá por separado que la cita pertenece a la evidencia recuperada y que respalda la afirmación. Si falta evidencia, aplicá las reglas de abstención y respuesta parcial del [glosario de Django](../../../docs/glosario-django.md).
- **Operación verificable.** Instrumentá las etapas con trazas, medí recursos y comprobá la reanudación tras fallos y la actualización del índice durante el servicio según la [arquitectura del proyecto](../../../docs/arquitectura.md).

## Cómo decidir y evaluar

Consultá el [diseño de recuperación profunda](../../../docs/diseno-recuperacion.md) al decidir cómo combinar búsquedas, niveles de evidencia, ranking y rutas de LangGraph.

Al comparar métodos, explicá qué consulta difícil resuelve cada uno, qué añade al flujo, cómo puede fallar y qué medirías para elegirlo. Para fundamentar la elección de segmentación, consultá la [investigación de estudios](../../../docs/investigacion-fragmentacion-rag.md). Tratá sus variantes simples como controles experimentales.

Usá el mismo corpus versionado, preguntas y presupuesto para las comparaciones. Incluí casos en español e inglés, evidencia repartida entre pasajes, nombres técnicos exactos, comparaciones y evidencia insuficiente. Medí cobertura de evidencia, corrección de citas y versiones, latencia p95, costo y tiempo de indexación. Compará el flujo avanzado con controles simples y desactivá por separado las etapas avanzadas para medir el aporte de cada una. Reservá casos para la evaluación final.

El alcance final debe incluir el flujo avanzado integrado, pruebas de los casos difíciles y resultados reproducibles. Trasladá estos requisitos a la especificación y a los criterios de aceptación de los tickets. Elegí algoritmos, modelos y parámetros con resultados del corpus, dentro de las decisiones de arquitectura vigentes.
