# Documentación del RAG del SIN

Esta guía ordena la documentación vigente del proyecto. El [README principal](../README.md) presenta el resumen para portafolio y los resultados medidos. Los informes de investigación y experimentos históricos se conservan para auditoría; las decisiones vigentes están en los ADR y en el diseño del RAG.

## Primeros pasos

- [README principal](../README.md): problema, arquitectura, inicio rápido y tabla final de resultados.
- [README en español](../README.es.md).
- [Operación local](operacion-sin.md): Docker Compose, red, límites, CI, comandos `make eval`/`page`/`eval-fake`/`trace` con equivalentes Windows y reproducción de la evaluación.
## Página estática de resultados y publicación

- [Página estática de resultados](pagina-resultados.md): generación desde los JSON, estados pendientes, verificación de consistencia y runbook de publicación con OK del owner; sitio generado en [site/index.html](../site/index.html).
- [Despliegue público de la demo read-only](despliegue-publico.md): modo demo con presupuesto y rate limit, overlay `compose.public.yaml`, `deploy/nginx.public.conf`, variables, secretos, costos, operación y runbook de activación con OK del owner (deploy-ready, sin desplegar).
- [Servidor MCP](mcp.md): herramientas `buscar_normativa`, `obtener_pasaje` y `responder_con_citas`, configuración de cliente MCP, variables de entorno, Docker y `uvx`.
- [Observabilidad OTel GenAI](observabilidad.md): spans `gen_ai.*` y `rag_sin.*`, variables de entorno, privacidad, traza de ejemplo sanitizada, colector OTLP + Jaeger y huecos del estándar.
- [English summary: operations](en/operations.md) y [English summary: evaluation](en/evaluation.md).
- [Demostración](demostracion-sin.md) y [video local](demo-sin.webm).
- [Glosario del dominio](../GLOSSARY.md).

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
- [ADR 0010: juez independiente y observabilidad OpenTelemetry GenAI](adr/0010-juez-independiente-y-otel-genai.md)
- [Especificación del piloto judicial](especificacion-piloto-rag-judicial-sin.md)

## Evaluación y evidencia

> **Nota de reetiquetado (dev/regresión):** los bancos v1, v2 y v3 se denominan explícitamente **dev/regresión** (benchmark abierto, no holdout ciego). Los informes históricos v1/v2/v3 enlazados abajo se conservan intactos con sus resultados originales. En las salidas y reportes nuevos los grupos usan las etiquetas `dev`, `regresion` y `dev (insuficiencia)`; el evaluador mantiene los códigos internos de `casos[].banco` para reanudar JSON históricos.

- [Evaluación final v4 — holdout ciego](evaluacion-final-v4-sin.md): pre-registro, corrida única, resultados, errores, límites y calibración pendiente (#23).
- [Corrida limpia de confirmación v4 (dev/regresión)](evaluacion-limpia-confirmacion-v4-sin.md): perfil limpio tras el fix de robustez, comparación con la primera corrida degradada y anexo de robustez v3.
- [Evaluación de tool-use del MCP](evaluacion-mcp-sin.md): 26 tareas, dos modelos vía OpenCode Go, tablas por modelo y categoría con IC de Wilson, errores, tokens, latencia y costo, resumen en inglés y límites; corrida preliminar como [anexo](evaluacion-mcp-sin-preliminar.md).
- [Evaluación final v3 (dev/regresión)](evaluacion-final-v3-sin.md): configuración congelada, resultados, costos y límites.
- [Perfil limpio v4 sobre dev/regresión](evaluacion-limpia-v4-sin.md): corrida real del perfil limpio con OpenCode Go (`deepseek-v4.1-flash` generando, `claude-haiku-5-5` auditando); resultado degradado documentado con honestidad (no se presenta como condiciones normales), tablas con IC de Wilson, latencia, tokens, costo, límites y anexo separado de robustez de la corrida v3 degradada. El ticket #27 consolidará este contenido en el informe v4 final.
- [Evaluación final v1](evaluacion-final-sin.md) y [evaluación v2](evaluacion-final-v2-sin.md): historial de métricas y fallos (dev/regresión, benchmark abierto).
- [Bancos de evaluación abiertos](evaluacion-bancos/README.md): distribución, protocolo, manifiestos, reetiquetado dev/regresión y comandos de verificación.
- [Calibración humana ciega](calibracion-humana.md): muestreo estratificado determinista, paquete HITL (muestra, planilla, rúbrica, instructivo, manifiesto), ceguera, analizador de acuerdo juez-humano (acuerdo crudo, κ de Cohen, matriz de confusión, dimensiones, desacuerdos y adjudicación) y límites.
- [Evaluación de respuestas, citas y abstenciones](evaluacion-respuestas-sin.md).
- [Recuperación semántica](recuperacion-semantica-sin.md), [multietapa](recuperacion-multietapa-sin.md) y [comparación complementaria v2](recuperacion-complementaria-v2-sin.md).
- [Abstención v3](abstencion-v3-sin.md).

## Corpus, ingesta y procedencia

- [Cierre del corpus](cierre-corpus-sin.md), [alcance del portafolio](alcance-portafolio-sin.md), [plan de cobertura](plan-cobertura-sin.md), [inventario](inventario-sin.md) y [censo](censo-sin.md).
- [Ingesta tanda 01](ingesta-sin-tanda-01.md), [02](ingesta-sin-tanda-02.md), [03](ingesta-sin-tanda-03.md), [04](ingesta-sin-tanda-04.md) y [05](ingesta-sin-tanda-05.md).
- [Muestra documental](muestra-documental-sin.md), [validación presupuesto](validacion-presupuesto-sin.md), [validación ampliada](validacion-ampliada-sin.md) y [validación conjunta](validacion-conjunta-sin.md).
- [Presupuesto de validación](validacion-presupuesto-sin.md), [benchmark de extracción](benchmark-extraccion-sin.md) y [prueba local de extracción](prueba-local-extraccion-sin.md).

## Investigación y experimentos

Estos documentos registran comparaciones y decisiones de diseño; cuando mencionan proveedores o configuraciones que no están en el stack vigente, prevalecen los ADR y el [diseño del RAG](diseno-rag-sin.md).

- [Investigación de OCR](investigacion-ocr-sin.md), [visión](investigacion-vision-sin.md) y [extracción estructurada](investigacion-extraccion-estructurada-sin.md).
- [Pruebas de extracción con Muse Ember](prueba-muse-ember-sin.md), [GPT-6 Luna](prueba-gpt-6-luna-sin.md) y [datos de optimización de tablas](datos/prueba-optimizacion-deepseek-tablas-sin-2026-12-10.json).

## Evidencia de evaluación y datos

- [Salidas por caso de la evaluación final v3](datos/evaluacion-final-v3-sin.json) y [prueba local v3](datos/prueba-local-v3-sin.json).
- [Instantánea documental comprimida](datos/corpus-cierre-sin.json.gz) y registros de cotejo.
- [Manifiestos de bancos](evaluacion-bancos/) y [resultados v1/v2](datos/evaluacion-final-v2-sin.json).
