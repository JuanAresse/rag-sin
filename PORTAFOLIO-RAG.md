# Proyecto de portafolio para AI Engineer

> Documento histórico del asistente de migración de Django. El proyecto vigente es el [RAG de normativa de Santa Fe](docs/especificacion-piloto-rag-judicial-sin.md).

Para postularte como AI Engineer, te recomiendo construir un **asistente de soporte para migrar de Django 5.2 a 6.0**. Un desarrollador selecciona su versión, hace una consulta y recibe una respuesta con fragmentos y enlaces a la documentación correspondiente. Puede comparar dos versiones, aclarar cuál usa o ver que falta evidencia. Una pregunta verificable en una entrevista es qué hace `forms.URLField` con una URL sin esquema. En 5.2 asume `http` por defecto y en 6.0 asume `https`. En 5.2 existía un ajuste transitorio para adoptar `https`, que se eliminó en 6.0. [Referencia 5.2](https://docs.djangoproject.com/en/5.2/ref/forms/fields/#urlfield), [Cambios en 6.0](https://docs.djangoproject.com/en/6.0/releases/6.0/#features-removed-in-6-0)

## Señales de contratación

Muestra intencional de cuatro anuncios publicados en canales oficiales, consultados el **9 de diciembre de 2026**. Describe requisitos de estas vacantes y sirve para orientar el portafolio. La muestra incluye roles con experiencia profesional y carece de datos sobre tasas de contratación, preferencias de reclutadores o el retorno de cada proyecto.

- **Newsweek, AI Engineer remoto desde Argentina.** Pide RAG, búsqueda híbrida o vectorial, servicios Python y evaluación con casos curados y pruebas de regresión. También pide medir precisión, latencia, fiabilidad y costo. [Vacante de Newsweek](https://job-boards.greenhouse.io/newsweek/jobs/4731801006)
- **Day10, AI Engineer remoto con preferencia por LATAM.** Pide diseñar la recuperación, incluida búsqueda híbrida y reranking, exponerla por API, desplegarla y evaluar cambios en prompts, modelos o recuperación. [Vacante de Day10](https://day10.ai/careers/ai-engineer)
- **Globant, AI Engineer híbrido en Buenos Aires.** Menciona RAG, evaluación, trazas, CI/CD, versionado y controles de acceso, dentro de un puesto con mayor énfasis en agentes y Azure. También pide inglés B2. [Vacante de Globant](https://career.globant.com/job/AIEngineerArgentina/78470)
- **Anthropic, Applied AI Engineer, Enterprise en París.** Como referencia internacional, vincula evaluación y arquitectura con criterios acordados con clientes, seguridad, despliegue e impacto medible. Es un puesto con un componente de asesoramiento comercial. [Vacante de Anthropic](https://job-boards.greenhouse.io/anthropic/jobs/5390754008)

## Comparación de casos de uso

| Proyecto | Qué demuestra | Viabilidad para un proyecto individual |
| --- | --- | --- |
| **Soporte de migración para Django** | Recuperación por versión, citas a secciones exactas, consultas sobre APIs y respuestas ante evidencia insuficiente. | Alta. El corpus oficial permite fijar versiones y etiquetar respuestas con fuentes reproducibles. [Documentación 5.2](https://docs.djangoproject.com/en/5.2/), [Documentación 6.0](https://docs.djangoproject.com/en/6.0/) |
| **Asistente de triaje de incidentes de disponibilidad** | Ubica el runbook y el responsable a partir de una alerta. Puede presentar casos históricos y derivar el incidente a un operador humano. | Media. Es más convincente con un equipo de guardia que valide escenarios. Un piloto individual puede usar alertas y runbooks de ejemplo con fallas de disponibilidad. [Google SRE sobre respuesta a incidentes](https://sre.google/workbook/incident-response/) |
| **Lector de pliegos para proveedores argentinos** | Extrae requisitos, fechas y cambios entre pliego y circulares. Genera una lista de revisión con evidencia por página. | Media. Ofrece un flujo local concreto. Hay que verificar el acceso a cada anexo, fijar el conjunto documental y revisar manualmente qué texto prevalece. [Portal argentino de compras públicas](https://www.argentina.gob.ar/comprar/soy-proveedor/compras-electronicas) |

Si ya tenés acceso a un usuario de compras o de guardia que pueda aportar casos y probar el producto, ese proyecto te permitiría evaluar el flujo con alguien que realiza la tarea en su trabajo.

## Alcance del producto

1. **Corpus.** Indexá las notas de versión y un conjunto acotado de referencias de formularios y administración. Fijá un commit por versión, registrá URL, sección y versión de cada fragmento, y documentá cómo reindexar cuando cambian las fuentes.
2. **Flujo de soporte.** Publicá una interfaz sencilla y una API. Aplicá el filtro de versión antes de recuperar, mostrale al usuario el fragmento citado y pedí la versión si falta. En una comparación, mostrale de qué versión viene cada afirmación. Si faltan fuentes o falla el proveedor del modelo, devolvé un estado explícito.
3. **Operación.** Usá Python, búsqueda de texto de PostgreSQL, pgvector y un proveedor de LLM. Entregá un despliegue reproducible con Docker, un comando para correr las evaluaciones y comprobaciones en CI. Registrá el tiempo por etapa, la versión del índice y los errores del proveedor. Si la instancia es pública, poné un límite de consultas y mantené la clave del proveedor en el servidor.

La entrega está completa cuando otra persona puede abrir el producto o levantarlo localmente, repetir los ejemplos, rastrear las citas y correr la evaluación. Reservá una prueba de regresión para el caso `URLField` y otra para la falta de evidencia.

## Evidencia que conviene publicar

- **Comparación reproducible.** Prepará unas 60 preguntas anotadas con la versión, las secciones esperadas y el resultado correcto. Incluí identificadores exactos, paráfrasis, comparaciones entre versiones y consultas sin evidencia. Reservá casos para la evaluación final. Compará búsqueda léxica, vectorial e híbrida con el mismo corpus y el mismo modelo. Probá un reranker si los primeros resultados recuperan evidencia relevante pero la ordenan mal. [Microsoft Foundry sobre evaluación de recuperación](https://learn.microsoft.com/en-us/azure/foundry/concepts/evaluation-evaluators/rag-evaluators#document-retrieval), [OpenAI sobre diseño de evaluaciones](https://developers.openai.com/api/docs/guides/evaluation-best-practices)
- **Calidad y costo.** Reportá presencia de evidencia etiquetada en los primeros cinco resultados, proporción de respuestas correctas con citas que las respalden, errores de versión, abstenciones correctas y abstenciones ante consultas respondibles. Publicá recuentos por tipo de pregunta, latencia p95 con tamaño de muestra y costo variable por consulta con modelo y tarifa usados. Si conseguís usuarios de prueba, compará cuánto tardan en encontrar una respuesta verificable con el asistente y con la documentación oficial.
- **Primer filtro.** Prepará un README en inglés para candidaturas remotas, con el problema, un enlace al producto, un video de 90 segundos y una tabla breve de resultados medidos. Mostrá la misma consulta en ambas versiones y un caso donde el asistente informa que falta evidencia. [Guía de GitHub para presentar proyectos](https://docs.github.com/en/account-and-profile/tutorials/using-your-github-profile-to-enhance-your-resume#step-4-improve-your-showcased-projects)
- **Entrevista técnica.** Mostrá una traza desde la consulta hasta las citas. Elegí un fallo observado, explicá si se originó en la recuperación o en la generación, reproducilo con un caso de evaluación y enseñá qué cambió en calidad, latencia y costo al corregirlo.
