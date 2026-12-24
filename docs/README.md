# Documentación del RAG del SIN

Esta guía ordena la documentación vigente del proyecto. El [README principal](../README.md) (y su versión en [español](../README.es.md)) presenta el resumen para portafolio y los resultados medidos. Los informes de investigación y experimentos históricos se conservan para auditoría; las decisiones vigentes están en los ADR y en el diseño del RAG.

## Primeros pasos

- [README principal (EN)](../README.md) y [README en español](../README.es.md): qué es, números clave v4, límites, arquitectura, inicio rápido y documentación.
- [Evaluación final v4 consolidada](evaluacion-final-v4-sin.md): holdout ciego pre-registrado, corridas limpias sobre dev/regresión, evaluación de tool-use del MCP, calibración ciega con agente externo (#23; no humana), anexo de robustez v3 y límites.
- [Resumen de evaluación en inglés](en/evaluation.md) y [resumen de operación en inglés](en/operations.md).
- [Write-up: «Lo que aprendí rompiendo mi propio eval»](writeups/lo-que-aprendi-rompiendo-mi-eval.md) (ES) y [resumen EN](writeups/lo-que-aprendi-rompiendo-mi-eval-en.md): versión versionada en el repo; su post de LinkedIn fue publicado por el owner el 23/12/2026 (sin publicación registrada en Dev.to u otros canales).
- [Notas de release v4.0.0](release-notes-v4.0.0.md): qué cambió, qué se midió y changelog; tag y release v4.0.0 publicados el 22/12/2026.
- [Video v4 (2 min)](rag-sin-v4-demo-2min.mp4) con [SRT](rag-sin-v4-demo-2min.srt) y [portada](rag-sin-v4-poster.png), [recorrido del video v4](demostracion-v4-sin.md) y [guion/demo de producto v3](demostracion-sin.md) con [video local v3](demo-sin.webm). El video v4 está publicado en el repo y adjunto a la release v4.0.0.
- [Operación local](operacion-sin.md): Docker Compose, red, límites, CI, comandos `make eval`/`page`/`eval-fake`/`trace`/`mcp-eval` con equivalentes Windows y reproducción de la evaluación; `make eval` verifica bancos y pre-registro y regenera/verifica los informes Markdown y la página desde JSON.
- [Glosario del dominio y de evaluación](../GLOSSARY.md): ficha, pasaje, juez independiente, holdout ciego, pre-registro, corrida limpia, tool-use, demo read-only, traza, etc.

## Página estática de resultados, demo read-only y MCP

- [Página estática de resultados](pagina-resultados.md): generación desde los JSON, estados pendientes, verificación de consistencia y runbook de publicación con OK del owner; sitio generado en [site/index.html](../site/index.html). Deploy-ready; decisión del owner (23/12/2026): no activar por ahora.
- [Despliegue público de la demo read-only](despliegue-publico.md): modo demo con presupuesto y rate limit, overlay `compose.public.yaml`, `deploy/nginx.public.conf`, variables, secretos, costos, operación y runbook de activación con OK del owner (deploy-ready, sin desplegar; decisión del owner 23/12/2026: no desplegar por ahora).
- [Servidor MCP](mcp.md): herramientas `buscar_normativa`, `obtener_pasaje` y `responder_con_citas`, configuración de cliente MCP, variables de entorno, Docker, `uvx` y publicación PyPI/GHCR (`packages/rag-sin-mcp/README.md`).
- [Evaluación de tool-use del MCP](evaluacion-mcp-sin.md): banco `mcp-v1` de 26 tareas, dos modelos vía OpenCode Go, tablas por modelo y categoría con IC de Wilson, errores, tokens, latencia y costo, resumen en inglés y límites; la corrida preliminar con bug del arnés queda como [anexo](evaluacion-mcp-sin-preliminar.md).
- [Observabilidad OTel GenAI](observabilidad.md): spans `gen_ai.*` y `rag_sin.*`, variables de entorno, privacidad, traza de ejemplo sanitizada, colector OTLP + Jaeger y huecos del estándar.

## Arquitectura y decisiones

- [Diseño del RAG del SIN](diseno-rag-sin.md): ingesta, procedencia, segmentación, recuperación y consulta.
- [ADR 0001: aplicación modular e indexación separada](adr/0001-aplicacion-modular-e-indexacion-separada.md)
- [ADR 0002: FastAPI y Qdrant](adr/0002-fastapi-y-qdrant.md)
- [ADR 0003: generación con DeepSeek Flash](adr/0003-generacion-con-deepseek.md)
- [ADR 0004: embeddings locales con FastEmbed y MiniLM](adr/0004-embeddings-locales-fastembed.md)
- [ADR 0005: orquestación explícita de consultas](adr/0005-orquestacion-explicita-de-consultas.md)
- [ADR 0006: estado acotado por solicitud, sin PostgreSQL](adr/0006-estado-acotado-por-solicitud.md)
- [ADR 0007: historial de fichas del SIN](adr/0007-historial-de-fichas-del-sin.md)
- [ADR 0008: recuperación híbrida con anclas físicas y reglas declarativas](adr/0008-recuperacion-hibrida-y-anclas-fisicas.md)
- [ADR 0009: servidor MCP `rag-sin-mcp` sobre un servicio de consulta compartido](adr/0009-servidor-mcp-rag-sin.md)
- [ADR 0010: juez independiente y observabilidad OpenTelemetry GenAI](adr/0010-juez-independiente-y-otel-genai.md) (incluye addendum de reintentos acotados y razonamiento desactivado)
- [ADR 0011: publicación de `rag-sin-mcp` en dos distribuciones PyPI e imagen GHCR propia](adr/0011-publicacion-paquetes-pypi-ghcr.md)
- [Especificación del piloto judicial](especificacion-piloto-rag-judicial-sin.md)

## Evaluación v4 y evidencia

> **Nota de reetiquetado (dev/regresión):** los bancos v1, v2 y v3 se denominan explícitamente **dev/regresión** (benchmark abierto, no holdout ciego). Los informes históricos v1/v2/v3 enlazados abajo se conservan intactos con sus resultados originales. En las salidas y reportes nuevos los grupos usan las etiquetas `dev`, `regresion` y `dev (insuficiencia)`; el evaluador mantiene los códigos internos de `casos[].banco` para reanudar JSON históricos. El banco v4 fue holdout ciego hasta su corrida única y se publica después como benchmark abierto.

- [Evaluación final v4 consolidada](evaluacion-final-v4-sin.md): resumen de todas las mediciones v4, holdout ciego (pre-registro, corrida única, resultados, errores, reintentos del juez, latencia, tokens, costo), corridas limpias, tool-use MCP, calibración con agente externo (#23; no humana), anexo de robustez v3 y límites.
- [Holdout ciego v4 — datos por caso](datos/evaluacion-final-v4-sin.json) y [pre-registro v4](evaluacion-bancos/preregistro-v4.json) / [resumen del pre-registro](evaluacion-bancos/preregistro-v4.md) / [manifiesto v4](evaluacion-bancos/manifiesto-v4.json).
- [Corrida limpia de confirmación v4 (dev/regresión)](evaluacion-limpia-confirmacion-v4-sin.md): perfil limpio tras el fix de robustez (commit `387291c`), comparación con la primera corrida degradada, resultados, errores y límites.
- [Primera corrida limpia v4 (dev/regresión)](evaluacion-limpia-v4-sin.md): corrida real del perfil limpio en el commit `bf9c5d9`; resultado degradado documentado con honestidad (16 errores: 5 truncamientos y 11 auditorías inválidas o desalineadas), tablas con IC de Wilson, latencia, tokens, costo y límites.
- [Evaluación de tool-use del MCP](evaluacion-mcp-sin.md) y [datos por tarea](datos/evaluacion-mcp-sin.json); [corrida preliminar (anexo)](evaluacion-mcp-sin-preliminar.md) y [JSON preliminar](datos/evaluacion-mcp-sin-preliminar.json).
- [Calibración ciega (acuerdo juez–evaluador)](calibracion-humana.md): muestreo estratificado determinista, paquete HITL sin archivo de clave (muestra, planilla, rúbrica, instructivo, manifiesto con hashes), ceguera, analizador de acuerdo que reconstruye la clave desde el reporte y la semilla (acuerdo crudo, κ de Cohen, matriz de confusión, dimensiones, desacuerdos y adjudicación) y límites. El paquete real está en [`docs/calibracion-humana-v4/`](calibracion-humana-v4/); la planilla la completó un **agente externo con modelo OpenAI** (no una persona) y el resultado está en [`docs/calibracion-humana-v4-sin.md`](calibracion-humana-v4-sin.md): 33/39 = 84,6 % de acuerdo crudo, κ = 0,110, 6 desacuerdos adjudicados (0 pendientes). **No es calibración humana** (#23).
- [Bancos de evaluación abiertos](evaluacion-bancos/README.md): distribución, protocolo, manifiestos v1–v4 y `mcp-v1`, pre-registro v4, reetiquetado dev/regresión y comandos de verificación.
- [Evaluación final v3 (dev/regresión)](evaluacion-final-v3-sin.md): configuración congelada, resultados, costos y límites; anexo histórico de robustez, no comparable 1:1 con v4.
- [Evaluación final v1](evaluacion-final-sin.md) y [evaluación v2](evaluacion-final-v2-sin.md): historial de métricas y fallos (dev/regresión, benchmark abierto).
- [Evaluación de respuestas, citas y abstenciones](evaluacion-respuestas-sin.md).
- [Recuperación semántica](recuperacion-semantica-sin.md), [multietapa](recuperacion-multietapa-sin.md) y [comparación complementaria v2](recuperacion-complementaria-v2-sin.md).
- [Abstención v3](abstencion-v3-sin.md).

## Corpus, ingesta y procedencia

- [Cierre del corpus](cierre-corpus-sin.md), [alcance del portafolio](alcance-portafolio-sin.md), [plan de cobertura](plan-cobertura-sin.md), [inventario](inventario-sin.md) y [censo](censo-sin.md).
- [Ingesta tanda 01](ingesta-sin-tanda-01.md), [02](ingesta-sin-tanda-02.md), [03](ingesta-sin-tanda-03.md), [04](ingesta-sin-tanda-04.md) y [05](ingesta-sin-tanda-05.md).
- [Muestra documental](muestra-documental-sin.md), [validación presupuesto](validacion-presupuesto-sin.md), [validación ampliada](validacion-ampliada-sin.md) y [validación conjunta](validacion-conjunta-sin.md).
- [Benchmark de extracción](benchmark-extraccion-sin.md) y [prueba local de extracción](prueba-local-extraccion-sin.md).

## Investigación y experimentos

Estos documentos registran comparaciones y decisiones de diseño; cuando mencionan proveedores o configuraciones que no están en el stack vigente, prevalecen los ADR y el [diseño del RAG](diseno-rag-sin.md).

- [Investigación de OCR](investigacion-ocr-sin.md), [visión](investigacion-vision-sin.md) y [extracción estructurada](investigacion-extraccion-estructurada-sin.md).
- [Pruebas de extracción con Muse Ember](prueba-muse-ember-sin.md), [GPT-6 Luna](prueba-gpt-6-luna-sin.md) y [datos de optimización de tablas](datos/prueba-optimizacion-deepseek-tablas-sin-2026-12-10.json).

## Evidencia de evaluación y datos

- Salidas v4: [holdout](datos/evaluacion-final-v4-sin.json), [confirmación limpia](datos/evaluacion-limpia-confirmacion-v4-sin.json), [primera limpia](datos/evaluacion-limpia-v4-sin.json), [MCP vigente](datos/evaluacion-mcp-sin.json) y [MCP preliminar](datos/evaluacion-mcp-sin-preliminar.json).
- Salidas históricas: [evaluación final v3](datos/evaluacion-final-v3-sin.json), [prueba local v3](datos/prueba-local-v3-sin.json) y [resultados v1/v2](datos/evaluacion-final-v2-sin.json).
- Traza OTel de ejemplo: [JSON sanitizado](datos/traza-ejemplo-v4-sin.json) y [captura PNG](traza-ejemplo-v4-sin.png).
- [Instantánea documental comprimida](datos/corpus-cierre-sin.json.gz), [registro de desarrollo](datos/registro-evaluacion-desarrollo-sin.json) y registros de cotejo.
- [Manifiestos de bancos](evaluacion-bancos/) (v1–v4 y `mcp-v1`), [bancos](evaluacion-bancos/) y [pre-registro v4](evaluacion-bancos/preregistro-v4.json).
- [Write-up (ES) y resumen EN](writeups/) y [notas de release v4.0.0](release-notes-v4.0.0.md).
