# Notas de release v4.0.0 — rag-sin

**Estado: release v4.0.0 publicada** (aprobación del owner, 22/12/2026). El tag `v4.0.0` y la release de GitHub fueron creados sobre `main` (`6241e03`); la página estática y la demo pública siguen sin activar. El paquete MCP ya se publicó el 22/12/2026 con el tag `mcp-v0.1.0`: PyPI `rag-sin` y `rag-sin-mcp` 0.1.0, imagen pública `ghcr.io/juanaresse/rag-sin-mcp:0.1.0`, MCP Registry oficial `io.github.JuanAresse/rag-sin-mcp` 0.1.0 y ficha reclamada en Glama. Fecha de publicación: 2026-12-22.

Esta release cierra la Fase B del workstream P1: convierte el RAG del SIN en un sistema evaluado sin autoengaño, observable y operable por agentes, sin agregar features de producto ni cambiar el corpus. El código y los reportes son los de `feat/rag-sin-v4`; la **calibración #23** la completó un **agente externo con modelo OpenAI** (no una persona): acuerdo crudo 33/39 = 84,6 %, κ de Cohen 0,110, 6 desacuerdos adjudicados (0 pendientes). Es acuerdo juez–agente externo, **no calibración humana**; el κ bajo indica acuerdo cerca del azar.

## Qué cambió

- **Holdout ciego v4 pre-registrado:** 60 casos nuevos (30 respondibles, 20 insuficiencias, 10 fuera de alcance) anotados contra la instantánea documental cerrada y guardados fuera del repositorio hasta la corrida única. Pre-registro publicado antes de correr (SHA-256 del banco, estratos, commit de configuración, revisión del índice, modelos, prompts, tarifas y plan de métricas). Después de la corrida, el banco se publica como benchmark abierto en `docs/evaluacion-bancos/`.
- **Juez independiente de otra familia:** `claude-haiku-5-5` (Anthropic, rúbrica v4 y prompt propios) frente al generador `deepseek-v4.1-flash` (DeepSeek), ambos vía OpenCode Go. Hasta 2 reintentos acotados solo ante salida inválida o desalineada, registrados; la respuesta evaluada nunca se regenera. Los controles deterministas de procedencia y de cita contra Qdrant se informan aparte.
- **Proveedor conmutable y presupuesto:** `SIN_PROVIDER=opencode_go|deepseek|fake`; registro por llamada con modelo, proveedor, tokens, latencia y costo (`usage.opencode.list_cost` o tarifas explícitas; si faltan, «no disponible»). El proveedor falso determinista permite tests, CI y demo sin red ni claves.
- **Perfil limpio:** corrida de condiciones normales sobre el banco dev/regresión (80 regresiones + 40 respondibles v2 + 20 insuficiencias v3), válida solo con 0 errores, 0 fallos de generación/transporte y 100 % de llamadas con uso y costo. Se publican dos corridas, ambas degradadas y documentadas como tales.
- **MCP para agentes:** servidor `rag-sin-mcp` (transporte stdio; HTTP interno opcional; extra `[mcp]`; entrypoint `rag-sin-mcp`; Docker no root) con las herramientas `buscar_normativa`, `obtener_pasaje` y `responder_con_citas` sobre el servicio de consulta compartido con FastAPI (ADR 0009).
- **Evaluación de tool-use del MCP:** banco `mcp-v1` de 26 tareas congeladas y evaluación con `deepseek-v4.1-flash` y `claude-haiku-5-5` (selección de herramienta, validez de argumentos, éxito, errores, llamadas, tokens, latencia y costo).
- **Observabilidad OTel GenAI:** spans opt-in (`extra [otel]`) para retrieval léxico/denso/fusión/rerank, generación, validación y juez, con atributos `gen_ai.*` según OpenTelemetry GenAI semantic conventions v0.1.0 y extensión local `rag_sin.*`; sin contenido por defecto; traza de ejemplo sanitizada; perfil Compose `observability` con colector OTLP + Jaeger (ADR 0010).
- **Empaquetado visible:** `make eval`, `make page`, `make eval-fake`, `make trace`, `make mcp-eval`, `make test` y equivalentes Windows con `python -X utf8 scripts\eval_sin.py reproducir|page|fake|verify`; página estática `site/` generada solo desde los JSON publicados; demo read-only con tope de consultas, tope de tokens de salida y HTTP 429, overlay `compose.public.yaml` y runbook (deploy-ready, sin activar).
- **Documentación v4:** README EN/ES reescritos con resultados primero, informe final consolidado, resumen EN, guion de video actualizado, índices, glosario, write-up ES + resumen EN, estas notas de release y test reproducible de consistencia entre JSON, README y página.
- **Video v4 (2 min):** video publicado el 23/12/2026 sobre la app real con proveedor real y la interfaz nueva; en el repo en [`rag-sin-v4-demo-2min.mp4`](rag-sin-v4-demo-2min.mp4) con [SRT](rag-sin-v4-demo-2min.srt) y [portada](rag-sin-v4-poster.png), y adjunto como asset de esta release.
- **Correcciones de robustez:** razonamiento desactivado en modelos DeepSeek por OpenCode Go (`thinking: disabled`) para evitar truncamientos; reintentos acotados del juez solo ante salida inválida o desalineada (los errores de transporte/HTTP/timeout/clave/`finish_reason != stop` no se reintentan); mensajes `role=tool` sin `name` para compatibilidad con la traducción Anthropic de OpenCode Go (`dcd4880`); paquete HITL sin archivo de clave en la carpeta pública (mapeo y veredicto reconstruidos determinísticamente desde el reporte y la semilla).

## Qué se midió (números reales)

Todas las cifras provienen de los JSON publicados en `docs/datos/` y de las tablas generadas por `rag_sin.reporte`; los IC son intervalos de Wilson al 95 %.

| Corrida | Estado | N | Métrica primaria | Otras cifras | Costo | Informe |
| --- | --- | ---: | --- | --- | ---: | --- |
| Holdout ciego v4 (corrida única pre-registrada, commit `387291c`) | **degradada** (`errores=2`: dos fallos finales del juez, `v4-04` y `v4-18`) | 60 | 53/60 = 88,3 % (77,8 %–94,2 %) | respondibles completa y respaldada 26/30 = 86,7 %; top-5 28/30 = 93,3 %; insuficiencias 17/20 = 85,0 %; fuera de alcance 10/10 = 100 %; discrepancias deterministas de citas 0; p50/p95 6.675,8 ms / 42.050,8 ms; 126 llamadas, 10 reintentos del juez | USD 0,1451 (completo) | [evaluacion-final-v4-sin.md](evaluacion-final-v4-sin.md) |
| Primera corrida limpia v4 (dev/regresión expuesto, commit `bf9c5d9`) | **degradada** (`errores=16`, `fallos_proveedor=16`: 5 generaciones truncadas + 11 auditorías inválidas o desalineadas) | 140 | 119/140 = 85,0 % (78,2 %–90,0 %) | respondibles 95/120 = 79,2 %; top-5 110/120 = 91,7 %; insuficiencias 17/20 = 85,0 %; p50/p95 14.560,6 ms / 49.532,7 ms; 275/275 llamadas con uso y costo | USD 0,2640 (completo) | [evaluacion-limpia-v4-sin.md](evaluacion-limpia-v4-sin.md) |
| Corrida limpia de confirmación v4 (dev/regresión expuesto, commit `387291c`) | **degradada** (`errores=2`: dos fallos finales de formato del juez; 0 fallos de generación y de transporte) | 140 | 132/140 = 94,3 % (89,1 %–97,1 %) | respondibles 108/120 = 90,0 %; top-5 114/120 = 95,0 %; insuficiencias 20/20 = 100 %; p50/p95 7.161,2 ms / 43.975,3 ms; 300/300 llamadas con uso y costo; 20 reintentos del juez | USD 0,3156 (completo) | [evaluacion-limpia-confirmacion-v4-sin.md](evaluacion-limpia-confirmacion-v4-sin.md) |
| Tool-use de `rag-sin-mcp` (banco `mcp-v1`, commit `dcd4880`, 2 modelos) | completa (1 corrida por modelo) | 26 tareas | éxito de tarea 22/26 = 84,6 % (66,5 %–93,8 %) en ambos modelos | `deepseek-v4.1-flash`: selección 23/26 = 88,5 %, argumentos 24/26 = 92,3 %, p50/p95 13.162,5/40.793,5 ms, costo combinado USD 0,053249 · `claude-haiku-5-5`: selección/argumentos/éxito 22/26 = 84,6 %, p50/p95 9.314,4/26.228,8 ms, costo combinado USD 0,032873. Insuficiencias 2/4 vs 0/4; recuperación de error 1/3 vs 3/3. La preliminar (bug del arnés, 3/26 = 11,5 % en Claude) queda como anexo | USD 0,086122 combinado | [evaluacion-mcp-sin.md](evaluacion-mcp-sin.md) |
| Calibración ciega con agente externo (no humana, #23) | **completa** | 40 respuestas (39 pares) | Acuerdo crudo 33/39 = 84,6 % (IC 95 % 70,3 %–92,8 %); κ de Cohen 0,110; esperado por azar 82,7 %; 6 desacuerdos adjudicados, 0 pendientes | Evaluador: agente externo con modelo OpenAI (no una persona); 1 caso sin veredicto del juez; dimensiones: respaldo 21/21, faltante correcto 25/39, falsa abstención 39/39 | — | [calibracion-humana-v4-sin.md](calibracion-humana-v4-sin.md) · [JSON](datos/calibracion-humana-v4-sin.json) |

- **Ninguna corrida v4 cumple 0 errores:** el holdout es de corrida única y no se repite; las dos corridas limpias no cumplen el criterio de validez y se publican como degradadas, sin presentarlas como condiciones normales. La brecha entre la confirmación (94,3 %) y el holdout ciego (88,3 %) se documenta en el [write-up](writeups/lo-que-aprendi-rompiendo-mi-eval.md). Los fallos de auditoría reclasificados como error en la revisión del 22/12/2026 quedan en `fallos_proveedor`/`fallos_auditoria_formato`: holdout 12, confirmación 22 y primera limpia 16 (5 de generación + 11 de auditoría).
- **Enmienda de protocolo del holdout:** la especificación original fijaba 0 reintentos del juez en el holdout; antes de la corrida única el orquestador registró `reintentos_juez: 2` en el pre-registro (commit `387291c`) solo ante salida inválida o desalineada del juez, sin regenerar nunca la respuesta evaluada. Quedó pendiente de ratificación formal del owner y fue **ratificada el 23/12/2026** (ADR 0010).
- **Anexo histórico v3:** la corrida v3 degradada (commit `c7e21c8`, `deepseek-flash` directo con auto-juicio, 140 casos, 424 llamadas, 144 intentos fallidos, 142 llamadas sin uso, p50/p95 5,634/11,934 s, USD 0,147073 como cota inferior, 80/80 regresiones, 34/40 respondibles v2, 20/20 insuficiencias) queda separada en [evaluacion-final-v3-sin.md](evaluacion-final-v3-sin.md) y no se compara 1:1 con v4.
- **Gasto de lista de la Fase B:** USD 0,8839 de un tope de USD 3,00 (ledger de presupuesto del programa al 2026-12-22; incluye sondas de contrato, holdout, las dos corridas limpias, evaluación MCP vigente y su preliminar), todo con `usage.opencode.list_cost` de OpenCode Go. Sin gasto en efectivo ni claves pagas nuevas.

## Evidencia y enlaces

- Informe consolidado: [docs/evaluacion-final-v4-sin.md](evaluacion-final-v4-sin.md) · [resumen EN](en/evaluation.md)
- Datos por caso: [holdout](datos/evaluacion-final-v4-sin.json) · [confirmación limpia](datos/evaluacion-limpia-confirmacion-v4-sin.json) · [primera limpia](datos/evaluacion-limpia-v4-sin.json) · [MCP vigente](datos/evaluacion-mcp-sin.json) · [MCP preliminar](datos/evaluacion-mcp-sin-preliminar.json) · [v3 histórico](datos/evaluacion-final-v3-sin.json) · [calibración #23](datos/calibracion-humana-v4-sin.json)
- Bancos abiertos y pre-registro: [docs/evaluacion-bancos/README.md](evaluacion-bancos/README.md) · [banco v4](evaluacion-bancos/banco-final-v4.json) · [manifiesto v4](evaluacion-bancos/manifiesto-v4.json) · [pre-registro v4](evaluacion-bancos/preregistro-v4.json) · [banco MCP](evaluacion-bancos/banco-mcp-v1.json) · [manifiesto MCP](evaluacion-bancos/manifiesto-mcp-v1.json)
- Decisiones: [ADR 0009 — servidor MCP](adr/0009-servidor-mcp-rag-sin.md) · [ADR 0010 — juez independiente y OTel GenAI](adr/0010-juez-independiente-y-otel-genai.md) (con addendum de reintentos y razonamiento) · [ADR 0001–0008](README.md)
- Observabilidad: [guía](observabilidad.md) · [traza de ejemplo sanitizada (JSON)](datos/traza-ejemplo-v4-sin.json) · [captura PNG](traza-ejemplo-v4-sin.png)
- MCP: [guía del servidor](mcp.md) · [evaluación de tool-use](evaluacion-mcp-sin.md)
- Página y demo: [site/index.html](../site/index.html) · [guía de la página](pagina-resultados.md) · [runbook de despliegue público](despliegue-publico.md) · [operación](operacion-sin.md) · [operations EN](en/operations.md)
- Contenido: [write-up ES](writeups/lo-que-aprendi-rompiendo-mi-eval.md) · [resumen EN](writeups/lo-que-aprendi-rompiendo-mi-eval-en.md) · [video v4 (2 min)](rag-sin-v4-demo-2min.mp4) con [SRT](rag-sin-v4-demo-2min.srt) y [portada](rag-sin-v4-poster.png) · [recorrido del video v4](demostracion-v4-sin.md) · [demo de producto v3 grabada](demo-sin.webm)
- Código: [evaluador v4](../rag_sin/evaluacion_v4.py) · [juez](../rag_sin/juez.py) · [proveedores](../rag_sin/providers.py) · [reporte](../rag_sin/reporte.py) · [página](../rag_sin/pagina.py) · [calibración](../rag_sin/calibracion.py) · [evaluación MCP](../rag_sin/mcp_eval.py) · [observabilidad](../rag_sin/observabilidad.py) · [orquestador](../scripts/eval_sin.py)

## Changelog breve

### Agregado

- Pre-registro v4, banco holdout v4 publicado como benchmark abierto, evaluador de holdout/perfil limpio, estadística de Wilson y κ de Cohen, generador de reportes Markdown desde JSON.
- Juez independiente `claude-haiku-5-5` con rúbrica v4, reintentos acotados y registro de intentos.
- Servicio de consulta compartido, servidor `rag-sin-mcp` con tres herramientas y evaluación de tool-use `mcp-v1`.
- Instrumentación OpenTelemetry GenAI v0.1.0 opt-in, traza de ejemplo sanitizada, perfil Compose `observability`.
- Comandos `make eval`, `page`, `eval-fake`, `trace`, `mcp-eval`, `test` y orquestador `scripts/eval_sin.py` con equivalentes Windows.
- Página estática de resultados en `site/`, guía de publicación, modo demo read-only, overlay `compose.public.yaml`, `deploy/nginx.public.conf` y runbook de activación.
- Paquete HITL de calibración humana de 40 respuestas y analizador de acuerdo.
- ADR 0009 y 0010; glosario ampliado; README EN/ES v4; informe consolidado; resumen EN; guion de video v4; write-up ES + resumen EN; notas de release; test de consistencia documental.

### Cambiado

- Los bancos v1, v2 y v3 pasan a etiquetarse explícitamente como benchmark abierto **dev/regresión**; los informes históricos no se reescriben.
- En OpenCode Go, los modelos de familia `deepseek` se llaman con `thinking: disabled`; para `claude`/`gpt`/`glm` no se envía `thinking`.
- El juez admite hasta 2 reintentos solo ante salida inválida o desalineada en holdout y perfil limpio (0 para la evaluación legada `--final`).
- `make eval` verifica offline bancos abiertos, pre-registro, consistencia de reportes y regenera/verifica `site/`.

### Corregido

- Mensajes `role=tool` sin campo `name` para compatibilidad con la traducción Anthropic de OpenCode Go (`dcd4880`).
- Truncamientos de generación por razonamiento activo en DeepSeek mediante `thinking: disabled`.
- El juez solo reintenta salidas inválidas o desalineadas; HTTP, timeout, conexión, clave faltante y `finish_reason != stop` no se reintentan. Las desalineaciones quedan marcadas como error en el `CallRecord` de auditoría.
- El paquete HITL ya no escribe `_clave.json`: el análisis reconstruye la clave desde el reporte y la semilla y valida los hashes de muestra/planilla/rúbrica/instructivo. La tarifa efectiva verificada se registra en lugar de `tarifas_usd_millon`.
- `make eval` regenera y verifica los cuatro informes Markdown publicados y la página desde los JSON; el pre-registro verifica tarifas efectivas, reintentos y que el archivo sea el versionado en Git.
- nginx declara `server_name _;` para que las zonas globales y de concurrencia basadas en `$server_name` estén activas; imágenes de observabilidad fijadas por digest.

### No incluido / pendiente

- **Calibración humana real:** no se realizó. El #23 se completó con un **agente externo con modelo OpenAI** (no una persona): acuerdo crudo 33/39 = 84,6 %, κ de Cohen 0,110, 6 desacuerdos adjudicados (0 pendientes). No es calibración humana y el κ bajo no valida al juez contra un estándar humano.
- **Publicación:** el tag y la release `v4.0.0` ya están publicados (22/12/2026); la activación de la página o de la demo pública requieren aprobación del owner. El paquete `rag-sin-mcp` ya está publicado (PyPI, GHCR, MCP Registry oficial y Glama; PRs de listado en Cline Marketplace y awesome-mcp-servers en revisión). El post de LinkedIn del write-up v4 fue publicado por el owner el 23/12/2026; el texto versionado es la versión del repo (sin publicación registrada en Dev.to u otros canales).
- **Limitaciones de proceso de la Fase B:** el checkpoint de #19 no tuvo firma separada previa (redacción agéntica bajo aprobación del owner «dale»; la autoría agéntica fue ratificada por el owner el 23/12/2026) y el arranque en frío <10 min de `docker compose up` no se volvió a medir en la Fase B; el CI existente verifica el smoke de inventario de 61 documentos. El arranque en frío queda documentado como pendiente explícito.

## Verificación local antes de la release

```powershell
python -X utf8 scripts\eval_sin.py verify
python -m pytest -q --cov=rag_sin --cov-fail-under=80
python -m ruff check .
python -m mypy
```

## Publicación de la release (ejecutada el 22/12/2026)

1. El owner revisó y aprobó estas notas, el informe v4 y la tabla de límites.
2. La calibración #23 se documenta como acuerdo juez–agente externo (no humana; 33/39 = 84,6 % crudo, κ = 0,110) y no valida al juez contra un estándar humano.
3. Se creó el tag anotado `v4.0.0` y la release de GitHub sobre `main` (`6241e03`), con estas notas.
4. La página estática y la demo read-only siguen deploy-ready sin activar; el paquete MCP ya está publicado (P5). El video v4 se publicó el 23/12/2026 en el repo y como asset de la release; el post de LinkedIn del write-up v4 fue publicado por el owner el 23/12/2026 (versión versionada en el repo; sin publicación registrada en Dev.to u otros canales).
