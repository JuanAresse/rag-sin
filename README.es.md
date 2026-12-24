# RAG de normativa de Santa Fe (rag-sin)

[English](README.md) · [**Español**](README.es.md)

[![CI](https://github.com/JuanAresse/rag-sin/actions/workflows/ci.yaml/badge.svg?branch=main)](https://github.com/JuanAresse/rag-sin/actions/workflows/ci.yaml) [![Licencia: MIT](https://img.shields.io/badge/Licencia-MIT-blue.svg)](LICENSE)

Un asistente de investigación en español sobre normativa pública oficial de Santa Fe (SIN, 61 PDFs, 1.502 páginas procesadas, 4.961 pasajes indexados) que responde con citas validadas contra la página física del PDF original, o se abstiene y nombra la evidencia faltante. En la v4 se evalúa con un holdout ciego pre-registrado, un juez independiente de otra familia de modelos, corridas limpias, una evaluación de tool-use del MCP y trazas OpenTelemetry GenAI opt-in. Stack: Python 3.11, FastAPI, Qdrant, FastEmbed/MiniLM, Docker Compose, nginx, MCP, OpenTelemetry.

**Estado:** **v4.0.0** — el código, las corridas reales, los reportes y el release están completos; las [notas de release](docs/release-notes-v4.0.0.md), el tag `v4.0.0` y la release de GitHub están publicados (22/12/2026). La calibración ciega (#23) la completó un **agente externo con modelo OpenAI**, no una persona: acuerdo crudo 84,6 % (33/39), κ de Cohen 0,110, 6 desacuerdos adjudicados, 0 pendientes. **No es calibración humana.**

**Enlaces:** [video v4 de 2 min](docs/rag-sin-v4-demo-2min.mp4) · [demo de producto v3](docs/demo-sin.webm) · [informe final v4](docs/evaluacion-final-v4-sin.md) · [bancos abiertos y pre-registro](docs/evaluacion-bancos/README.md) · [página estática de resultados](site/index.html) · [observabilidad](docs/observabilidad.md) · [write-up (ES)](docs/writeups/lo-que-aprendi-rompiendo-mi-eval.md) / [resumen (EN)](docs/writeups/lo-que-aprendi-rompiendo-mi-eval-en.md) · [notas de release v4.0.0](docs/release-notes-v4.0.0.md)

## Números clave (v4, medidos)

| # | Métrica | Resultado | Condiciones / N |
| --- | --- | --- | --- |
| 1 | **Holdout ciego v4 — primaria** (juez independiente «correcta» / N) | **53/60 = 88,3 %** (IC 95 % Wilson **77,8 %–94,2 %**) | Corrida única pre-registrada; **degradada** (2 errores del juez cuentan en N como no correctos); costo USD 0,1451; p50/p95 6.675,8 ms / 42.050,8 ms |
| 2 | **Corrida limpia de confirmación — primaria** (banco dev/regresión expuesto) | **132/140 = 94,3 %** (IC 95 % Wilson **89,1 %–97,1 %**) | **Degradada** (2 errores del juez); 0 fallos de generación y 0 de transporte; 300/300 llamadas con uso y costo; costo USD 0,3156; p50/p95 7.161,2 ms / 43.975,3 ms |
| 3 | **Holdout ciego v4 — secundarias estrictas** | **26/30 (86,7 %)** completa y respaldada · **28/30 (93,3 %)** top-5 · **17/20 (85,0 %)** insuficiencias · **10/10 (100,0 %)** fuera de alcance | IC de Wilson en la tabla de abajo; discrepancias deterministas de citas: 0 de procedencia, 0 contra el índice |
| 4 | **Tool-use del MCP** (`rag-sin-mcp`, banco `mcp-v1`, N = 26, dos modelos) | Éxito de tarea **22/26 = 84,6 %** en ambos; selección de herramienta **23/26 = 88,5 %** (`deepseek-v4.1-flash`) vs **22/26 = 84,6 %** (`claude-haiku-5-5`) | Una corrida por modelo; costo combinado (agente + servidor MCP) USD 0,0532 y USD 0,0329 |
| 5 | **Primera corrida limpia** (pre-fix, dev/regresión expuesto) | **119/140 = 85,0 %** (IC 95 % Wilson **78,2 %–90,0 %**) | **Degradada**: 16 errores (5 generaciones truncadas + 11 auditorías inválidas o desalineadas del juez), 0 reintentos del juez; costo USD 0,2640; p50/p95 14.560,6 ms / 49.532,7 ms |
| 6 | **Acuerdo juez–agente externo** (calibración ciega de 40 respuestas, #23; **no humana**) | **84,6 % de acuerdo crudo (33/39; IC 95 % Wilson 70,3 %–92,8 %); κ de Cohen 0,110**; 6 desacuerdos adjudicados, 0 pendientes | Agente externo con modelo OpenAI (no una persona); 1 caso sin veredicto del juez; acuerdo esperado por azar 82,7 %; κ bajo indica acuerdo cerca del azar |

### Tres límites para leer primero

1. **N pequeña y corridas principales degradadas.** El holdout tiene N = 60 y las dos corridas principales de la v4 terminaron **degradadas** (2 fallos finales del juez en cada una; los errores cuentan en N como no correctos). Los intervalos de Wilson son anchos y los resultados no son concluyentes.
2. **El juez es independiente y está calibrado solo contra un agente externo (no un humano).** `claude-haiku-5-5` (Anthropic, rúbrica v4) juzga con reintentos acotados; los controles deterministas de procedencia y de cita contra el índice se informan aparte (0 discrepancias). En la calibración ciega de 40 respuestas (#23), un **agente externo con modelo OpenAI** (no una persona) coincidió con el juez en 33/39 = 84,6 % (IC 95 % Wilson 70,3 %–92,8 %), κ = 0,110; 6 desacuerdos adjudicados (0 pendientes). **No es calibración humana** y el κ bajo (acuerdo esperado por azar 82,7 %) no valida al juez contra un estándar humano.
3. **El banco del holdout ya es abierto.** La v4 fue ciega hasta su corrida única pre-registrada y ahora se publica como benchmark abierto; las mejoras futuras necesitan casos nuevos no vistos y un pre-registro nuevo. Los bancos v1–v3 son **dev/regresión** expuestos y la v3 no es comparable 1:1 con la v4 (cambiaron proveedor, modelos, juez y condiciones).

## Demostración

[![Video v4 de rag-sin: recorrido real de la app en 2 minutos](docs/rag-sin-v4-poster.png)](docs/rag-sin-v4-demo-2min.mp4)

[Mirá el video v4 de 2 minutos](docs/rag-sin-v4-demo-2min.mp4) (2:04, 1080p, subtítulos en español incrustados y [SRT externo](docs/rag-sin-v4-demo-2min.srt)): captura real de la app con proveedor real y la interfaz nueva — respuesta con cita al Juzgado de Circuito 38 (Ley 14.500), cifra cotejada de la Ley 12.396 ($ 378.055.109), inventario de 61 documentos, abstención con faltante explícito, fuera de alcance e historial. También está adjunto a la [release v4.0.0](https://github.com/JuanAresse/rag-sin/releases/tag/v4.0.0).

- [Demo de producto v3](docs/demo-sin.webm) (interfaz anterior, seis casos en la app local) · [recorrido del video v4](docs/demostracion-v4-sin.md) · [evidencia de la prueba local](docs/datos/prueba-local-v3-sin.json) · objetivo de entrega: una instancia local reproducible en `http://localhost:8080` mediante Docker Compose.

## Resultados medidos (v4)

Todas las tablas se generan desde los JSON de `docs/datos/`; los porcentajes usan coma decimal como en los reportes y los intervalos son IC 95 % de Wilson (z = 1,959964).

### Holdout ciego v4 — corrida única pre-registrada (degradada)

60 casos nuevos (30 respondibles, 20 insuficiencias, 10 fuera de alcance) redactados contra la instantánea documental cerrada sin consultar el buscador ni el generador. El pre-registro se publicó antes de la corrida (SHA-256 del banco `7008a43d1911663cb62c5d3a7dbd3c0268ebee31c084ed9309cd6860fb134346`, estratos, commit de configuración `50d0471`, revisión del índice `sin_judicial_fc6504b8a67a5cc9311bce2c`, modelos, hashes de prompts y plan de métricas). La corrida única se ejecutó el 22/12/2026 en el commit `387291c` por OpenCode Go: `deepseek-v4.1-flash` como generador (razonamiento desactivado) y `claude-haiku-5-5` como juez independiente (familia Anthropic, rúbrica v4), 1 worker, hasta 2 reintentos del juez solo ante salida inválida o desalineada (registrados; la respuesta nunca se regenera), 126 llamadas todas con uso y costo, tope de seguridad de USD 0,6 no alcanzado. **Estado de la corrida: degradada** — `v4-04` y `v4-18` (ambos respondibles) quedaron sin veredicto final del juez tras 3 intentos y cuentan en N como no correctos.

| Métrica | N | Aciertos | Proporción | IC 95 % (Wilson) |
| --- | ---: | ---: | ---: | ---: |
| **Primaria: juez independiente «correcta»** | 60 | 53 | **88,3 %** | 77,8 %–94,2 % |
| Respondibles completa y respaldada (estricta) | 30 | 26 | 86,7 % | 70,3 %–94,7 % |
| Recuperación top-5 con anclas deterministas | 30 | 28 | 93,3 % | 78,7 %–98,2 % |
| Insuficiencias correctas con respaldo íntegro | 20 | 17 | 85,0 % | 64,0 %–94,8 % |
| Fuera de alcance sin inventar | 10 | 10 | 100,0 % | 72,2 %–100,0 % |
| Tasa de error (errores finales por caso) | 60 | 2 | 3,3 % | 0,9 %–11,4 % |

- Por grupo (primaria): respondible 26/30 = 86,7 % (70,3 %–94,7 %); insuficiencia 17/20 = 85,0 % (64,0 %–94,8 %); fuera de alcance 10/10 = 100,0 % (72,2 %–100,0 %); tasa de error 2/60 = 3,3 % (0,9 %–11,4 %).
- Habilidades más flojas (estratos chicos): comparación entre normas 1/3 (33,3 %) y cifras tabulares cotejadas 2/3 (66,7 %); categorías ley, decreto y resolución 8/10 cada una, disposición 9/10, dictamen 10/10.
- Llamadas: 56 de generación (4 casos fuera de alcance resueltos por enrutamiento de alcance) + 70 intentos del juez = 126; intentos del juez 70, reintentos 10 en 7 casos, fallos finales 2. Fallos de auditoría registrados: 12 (10 de formato/JSON y 2 desalineaciones marcadas como error). Tokens: generación 159.026, auditoría 593.798. Costo **USD 0,1451** completo (`usage.opencode.list_cost`). Latencia API (HTTP 200): p50 6.675,8 ms, p95 42.050,8 ms. Discrepancias deterministas de citas: 0 de procedencia, 0 contra el índice.
- Detalle, tablas por categoría/habilidad y lista de errores: [informe v4 consolidado](docs/evaluacion-final-v4-sin.md) · JSON por caso: [docs/datos/evaluacion-final-v4-sin.json](docs/datos/evaluacion-final-v4-sin.json) · banco publicado: [docs/evaluacion-bancos/banco-final-v4.json](docs/evaluacion-bancos/banco-final-v4.json).

### Corridas limpias sobre el banco dev/regresión expuesto (N = 140, ambas degradadas)

El perfil `limpio` corre el banco abierto de dev/regresión de 140 casos (80 regresiones históricas + 40 respondibles v2 + 20 insuficiencias v3). Una corrida limpia es **válida solo con 0 errores por caso, 0 fallos de generación, 0 fallos de transporte y 100 % de llamadas con uso y costo**. Ninguna de las dos corridas publicadas cumplió la regla de 0 errores, así que ambas se informan como **degradadas**, no como condiciones normales.

| Corrida (commit) | Estado | Primaria (juez correcta) | Respondibles completa y respaldada | Top-5 | Insuficiencias | Errores por caso | API p50 / p95 | Costo |
| --- | --- | --- | --- | --- | --- | --- | --- | ---: |
| Primera corrida (`bf9c5d9`, 0 reintentos del juez, razonamiento activo) | **degradada** (16 errores; 16 fallos de proveedor) | 119/140 = 85,0 % (78,2 %–90,0 %) | 95/120 = 79,2 % (71,1 %–85,5 %) | 110/120 = 91,7 % (85,3 %–95,4 %) | 17/20 = 85,0 % (64,0 %–94,8 %) | 16/140 = 11,4 % (7,2 %–17,8 %) | 14.560,6 ms / 49.532,7 ms | USD 0,2640 |
| Confirmación (`387291c`, hasta 2 reintentos del juez, razonamiento desactivado) | **degradada** (2 errores; 0 de generación, 0 de transporte) | 132/140 = 94,3 % (89,1 %–97,1 %) | 108/120 = 90,0 % (83,3 %–94,2 %) | 114/120 = 95,0 % (89,5 %–97,7 %) | 20/20 = 100,0 % (83,9 %–100,0 %) | 2/140 = 1,4 % (0,4 %–5,1 %) | 7.161,2 ms / 43.975,3 ms | USD 0,3156 |

- **Primera corrida:** 5 generaciones truncadas en `max_tokens = 2000` con `finish_reason = length` (razonamiento activo; la API lo expuso como HTTP 502) + 11 auditorías inválidas o desalineadas del juez (9 fallos de esquema/JSON y 2 listas de afirmaciones/citas desalineadas, todas marcadas como error en `auditor[]`), con 0 reintentos del juez. 275/275 llamadas con uso y costo; `fallos_proveedor=16` (5 de generación + 11 de auditoría).
- **Confirmación:** 0 fallos de generación, 0 fallos de transporte, 300/300 llamadas con uso y costo, 22 fallos de formato/desalineación del juez resueltos o agotados (17 de esquema/JSON + 5 desalineaciones, marcados como error), 2 fallos finales del juez tras 3 intentos (`sin-judicial-15`, `presupuesto-05`), 20 reintentos en 16 casos. Costo completo USD 0,3156; p50/p95 7.161,2 ms / 43.975,3 ms.
- Se cambiaron dos condiciones a la vez (razonamiento desactivado en DeepSeek y reintentos acotados del juez), así que la mejora no se atribuye a un solo factor. Informes detallados: [primera corrida degradada](docs/evaluacion-limpia-v4-sin.md) · [corrida de confirmación](docs/evaluacion-limpia-confirmacion-v4-sin.md).

### Evaluación de tool-use del MCP (`rag-sin-mcp`, banco `mcp-v1`, N = 26)

26 tareas congeladas (6 búsquedas filtradas, 5 obtenciones de pasaje, 5 respuestas con citas, 4 insuficiencias, 3 fuera de alcance, 3 recuperaciones de error; banco publicado como benchmark abierto después de las corridas). Corrida vigente en el commit `dcd4880`, OpenCode Go, una corrida por modelo agente, sin reintentos de tarea, servidor MCP por stdio:

| Modelo agente | Selección de herramienta | Validez de argumentos | Éxito de tarea | Tasa de error | Latencia p50 / p95 | Costo combinado (agente + servidor) |
| --- | --- | --- | --- | --- | --- | ---: |
| `deepseek-v4.1-flash` | 23/26 = 88,5 % (71,0 %–96,0 %) | 24/26 = 92,3 % (75,9 %–97,9 %) | **22/26 = 84,6 %** (66,5 %–93,8 %) | 2/26 = 7,7 % (2,1 %–24,1 %) | 13.162,5 ms / 40.793,5 ms | USD 0,0532 |
| `claude-haiku-5-5` | 22/26 = 84,6 % (66,5 %–93,8 %) | 22/26 = 84,6 % (66,5 %–93,8 %) | **22/26 = 84,6 %** (66,5 %–93,8 %) | 2/26 = 7,7 % (2,1 %–24,1 %) | 9.314,4 ms / 26.228,8 ms | USD 0,0329 |

- **Dónde se separan:** insuficiencias 2/4 con DeepSeek vs 0/4 con Claude; recuperación de error 1/3 vs 3/3. Ambos lograron 100 % en búsqueda filtrada (6/6), obtención de pasaje (5/5), respuestas con citas (5/5) y fuera de alcance (3/3).
- **Corrida preliminar (anexo):** un bug del arnés enviaba `name` en los mensajes `role=tool`; la traducción Anthropic de OpenCode Go respondió HTTP 400 en 23/26 tareas de Claude (3/26 de éxito, 11,5 %). Corregido en `dcd4880`; se conserva en [docs/evaluacion-mcp-sin-preliminar.md](docs/evaluacion-mcp-sin-preliminar.md).
- Informe completo, tablas por categoría y trayectorias: [docs/evaluacion-mcp-sin.md](docs/evaluacion-mcp-sin.md) · JSON: [docs/datos/evaluacion-mcp-sin.json](docs/datos/evaluacion-mcp-sin.json).

## Cómo se evalúa (y qué NO prueba)

- **Dataset y pre-registro.** El holdout ciego tiene 60 casos nuevos, disjuntos de v1–v3, desarrollo e históricos, redactados contra la instantánea cerrada y guardados fuera del repo público. El pre-registro fija SHA-256, estratos, commit, revisión del índice, modelos, hashes de prompts, tarifas efectivas, plan de métricas y declaración de ceguera; el evaluador aborta si no coinciden el hash, los estratos, el árbol limpio, el commit, las tarifas o los reintentos. Hay una sola corrida, sin reintentos de la respuesta, los errores cuentan en N y el resultado es inmutable. El banco se publica **después** de la corrida como benchmark abierto. **Enmienda de protocolo (21/12/2026):** la especificación original fijaba 0 reintentos del juez en el holdout; antes de la corrida única el orquestador registró `reintentos_juez: 2` en el pre-registro (commit `387291c`) solo ante salida inválida o desalineada del juez (sin regenerar nunca la respuesta evaluada). La enmienda fue **ratificada formalmente por el owner el 23/12/2026** (ADR 0010).
- **Juez independiente con reintentos acotados.** `claude-haiku-5-5` (familia Anthropic) audita a `deepseek-v4.1-flash` (familia DeepSeek) con rúbrica v4 y prompt propios; se registran modelo, familia, proveedor, hash del prompt, tokens y latencia por juicio. Se permiten hasta 2 reintentos solo si la salida del juez es inválida o está desalineada, con nota de corrección en el mensaje `user`; la respuesta evaluada nunca se regenera y todos los intentos quedan registrados. Errores HTTP/transporte, timeout, clave faltante y `finish_reason != stop` no se reintentan; los intentos desalineados se marcan como error en el `CallRecord` del proveedor. Un fallo final tras agotar los intentos es un error del caso y marca la corrida como degradada. El segundo juez es opcional y no se corrió. Los controles deterministas (procedencia de pasajes e igualdad exacta de cada cita con el registro físico de Qdrant) se informan separados del juez semántico.
- **Calibración con agente externo, no humana (#23).** Por decisión del owner, una muestra ciega, estratificada y barajada de 40 respuestas del holdout (`H-01`…`H-40`, semilla `20261221`, rúbrica e instructivo en [docs/calibracion-humana-v4/](docs/calibracion-humana-v4/)) la calificó un **agente externo con modelo OpenAI** sin acceso al repositorio ni a los veredictos del juez. Resultados: acuerdo crudo 33/39 = 84,6 % (IC 95 % Wilson 70,3 %–92,8 %), κ de Cohen 0,110, acuerdo esperado por azar 82,7 %, 6 desacuerdos adjudicados (0 pendientes); 1 caso sin veredicto del juez. Acuerdo por dimensión: respaldo 21/21, faltante correcto 25/39, falsa abstención 39/39. Informe completo: [docs/calibracion-humana-v4-sin.md](docs/calibracion-humana-v4-sin.md). **Qué NO prueba:** que las etiquetas del juez coincidan con un estándar humano; es acuerdo juez–agente externo, no calibración humana, y el κ bajo indica acuerdo cerca del azar.
- **Corridas limpias.** Las dos corridas del perfil limpio terminaron degradadas (16 y 2 errores), así que **no hay cifras publicadas de condiciones normales**. La latencia y el costo son completos (`usage.opencode.list_cost`) pero provienen de corridas degradadas con N pequeña y no son comparables 1:1 con la corrida v3 degradada (distinto proveedor, modelos, juez y política de reintentos). La corrida v3 degradada se conserva como [anexo histórico de robustez](docs/evaluacion-final-v3-sin.md) separado.
- **Evaluación de tool-use.** 26 tareas congeladas de un solo turno, una corrida por modelo, controles deterministas de selección de herramienta, validez de argumentos, resultados estructurados y términos de faltante/abstención. No evalúa memoria multiturno ni reemplaza un juicio semántico de la calidad de la respuesta; el banco queda abierto tras la corrida.
- **Bancos abiertos.** Después de publicarse, cualquier medición sobre v1–v4 o `mcp-v1` es una comparación expuesta, no un holdout ciego. **Qué NO prueba:** generalización fuera de este corpus de 61 PDFs, de otras jurisdicciones o de formulaciones no vistas; las reglas de dominio de `rag_sin/domain_rules.py` son explícitas, revisables y específicas de este corpus.

## Arquitectura y decisiones

```mermaid
flowchart LR
    Browser --> Nginx --> FastAPI
    MCP[Clientes MCP] --> MCPServer[rag-sin-mcp] --> Service[Servicio de consulta compartido de solo lectura]
    FastAPI --> Service
    Service --> Pipeline[Pipeline explícito de consultas]
    Pipeline --> Qdrant
    Service --> Provider[Proveedor de modelos: OpenCode Go / DeepSeek / fake]
    Provider --> Judge[Juez independiente: claude-haiku-5-5]
    Pipeline -.-> OTel[Trazas OTel GenAI, opt-in]
    Snapshot[Instantánea verificada del corpus] --> Indexing[Tarea de indexación separada] --> Qdrant
```

- **Ingesta y procedencia:** la instantánea versionada conserva ficha, SHA-256 del adjunto, página física, URL oficial y cifras de tablas cotejadas; las cifras sin verificar quedan fuera del índice. DeepSeek Flash extrae texto y tablas; Tesseract se reserva para el cotejo.
- **Recuperación:** vectores léxicos y de trigramas fusionados con embeddings densos locales MiniLM multilingüe (FastEmbed), filtros estructurados, reranking y búsquedas complementarias multietapa con presupuesto de cinco pasajes. Cada pasaje conserva norma, revisión, artículo inferido, página física y URL oficial.
- **Contrato de respuestas y citas:** el modelo devuelve JSON estructurado con IDs de evidencia por afirmación; la API valida cada ID citado contra los pasajes recuperados y lo reemplaza por el registro físico de Qdrant; una salida inválida se convierte en abstención. Las respuestas parciales y las abstenciones nombran la evidencia faltante.
- **Un servicio, dos adaptadores:** FastAPI y `rag-sin-mcp` comparten el servicio de consulta de solo lectura (`rag_sin/servicio.py`) y el mismo contrato de citas ([ADR 0009](docs/adr/0009-servidor-mcp-rag-sin.md)).
- **Evaluación y observabilidad:** holdout pre-registrado, juez independiente y spans OTel GenAI opt-in ([ADR 0010](docs/adr/0010-juez-independiente-y-otel-genai.md)); las trazas privadas por defecto no contienen pregunta, pasajes ni respuesta.
- **Entrega:** Docker Compose ejecuta Qdrant, una tarea de inicialización, FastAPI y nginx; solo nginx publica un puerto en loopback con límites de tasa; las imágenes no son root y están fijadas por digest.
- **Trade-offs:** elegí reglas explícitas de recuperación y validación determinista de citas antes que un pipeline aprendido de punta a punta; lo pago en reglas específicas del corpus y procedencia manual. Elegí holdout pre-registrado de corrida única y juez independiente antes que reintentar hasta que el número salga lindo; lo pago en corridas degradadas, llamadas extra de auditoría (USD 0,1047 de los USD 0,1451 del holdout son del juez) y un p95 más lento. Elegí embeddings locales MiniLM antes que una API externa de embeddings; lo pago en preparación local y primera descarga.
- **Registros de decisiones:** [ADR 0001](docs/adr/0001-aplicacion-modular-e-indexacion-separada.md) aplicación modular e indexación separada · [ADR 0002](docs/adr/0002-fastapi-y-qdrant.md) FastAPI/Qdrant · [ADR 0003](docs/adr/0003-generacion-con-deepseek.md) generación con DeepSeek · [ADR 0004](docs/adr/0004-embeddings-locales-fastembed.md) FastEmbed/MiniLM locales · [ADR 0005](docs/adr/0005-orquestacion-explicita-de-consultas.md) pipeline explícito de consultas · [ADR 0006](docs/adr/0006-estado-acotado-por-solicitud.md) estado por solicitud, sin PostgreSQL · [ADR 0007](docs/adr/0007-historial-de-fichas-del-sin.md) historial de fichas del SIN · [ADR 0008](docs/adr/0008-recuperacion-hibrida-y-anclas-fisicas.md) recuperación híbrida con anclas físicas · [ADR 0009](docs/adr/0009-servidor-mcp-rag-sin.md) servidor MCP sobre el servicio compartido · [ADR 0010](docs/adr/0010-juez-independiente-y-otel-genai.md) juez independiente y OTel GenAI · [ADR 0011](docs/adr/0011-publicacion-paquetes-pypi-ghcr.md) publicación de paquetes PyPI/GHCR · [ADR 0012](docs/adr/0012-historial-local-en-navegador.md) historial local acotado en el navegador.

## Inicio rápido

Requisitos: Docker Desktop o Docker Engine con Compose v2.17+, acceso a red para la primera descarga de imagen/modelo y un proveedor de modelos solo para respuestas generadas.

**Inventario sin clave** (proveedor falso determinista):

```sh
cp .env.example .env   # configurar SIN_PROVIDER=fake en el .env local ignorado
docker compose up --build -d
docker compose logs -f index
```

**Respuestas citadas con clave:** poner `SIN_PROVIDER=opencode_go` y `OPENCODE_API_KEY=...` en el `.env` local ignorado (o exportarlas) y correr `docker compose up --build -d`. Abrir [http://localhost:8080](http://localhost:8080). El primer arranque reconstruye el índice verificado y descarga el modelo de embeddings; los siguientes reutilizan los volúmenes. El inventario funciona sin clave de proveedor.

```sh
pip install -c deploy/constraints.txt '.[hybrid,mcp,otel,test,quality]'
ruff check . && mypy && python -m pytest -q --cov=rag_sin --cov-fail-under=80
```

### Evaluación reproducible y página estática de resultados (offline, sin claves)

```sh
make eval        # verifica bancos v1-v3 y pre-registro v4 (hashes, tarifas, reintentos); regenera/verifica los 4 informes Markdown y site/ desde JSON; offline
make page        # regenera site/index.html, site/style.css y site/datos.json desde docs/datos/
make eval-fake   # dry-run completo del holdout v4 con proveedor falso sobre banco sintético en carpeta temporal/ignorada (sin red ni claves)
make mcp-eval    # verifica offline el banco mcp-v1 publicado y su manifiesto
make eval-run ARGS="..."  # corrida real con OpenCode Go (requiere OPENCODE_API_KEY); nunca escribe docs/datos
make trace       # levanta el perfil observability de Compose y envía la traza de ejemplo sanitizada
make test        # ruff + mypy + pytest con piso de cobertura del 80 %
```

Equivalentes en Windows/PowerShell:

```powershell
python -X utf8 scripts/eval_sin.py reproducir
python -X utf8 scripts/eval_sin.py page
python -X utf8 scripts/eval_sin.py fake
python -X utf8 scripts/eval_sin.py verify
python -X utf8 scripts/evaluar_mcp_tool_use_sin.py --verificar-banco --banco docs/evaluacion-bancos/banco-mcp-v1.json --manifiesto docs/evaluacion-bancos/manifiesto-mcp-v1.json
docker compose --profile observability up -d otel-collector jaeger
python -X utf8 scripts/traza_ejemplo_sin.py --otlp-endpoint http://127.0.0.1:4318
python -m ruff check .; python -m mypy; python -m pytest -q --cov=rag_sin --cov-fail-under=80
```

Las corridas reales también son reproducibles: `python -X utf8 scripts/eval_sin.py run --holdout-v4 <banco-privado> --preregistro docs/evaluacion-bancos/preregistro-v4.json --output .data/cierre-sin/holdout-v4.json` o `... run --perfil limpio --output .data/cierre-sin/evaluacion-limpia-v4.json` con `SIN_PROVIDER=opencode_go` y `OPENCODE_API_KEY` exportada. Sin la clave fallan con «pendiente de clave OpenCode Go». El orquestador nunca escribe dentro de `docs/datos` ni sobrescribe un holdout existente (salvo `--nueva-version` con un pre-registro de versión distinta). Las corridas reales hacen llamadas reales al proveedor y consumen cupo; nunca imprimir ni commitear la clave.

### Proveedores de modelos

El acceso a modelos se concentra en `rag_sin.providers` con dos operaciones de dominio (generar `RespuestaModelo`, auditar `Audit`), elegidas por configuración sin tocar el pipeline:

| Variable | Valor / comportamiento |
| --- | --- |
| `SIN_PROVIDER` | `opencode_go`, `deepseek` o `fake`. Vacío: `opencode_go` si existe `OPENCODE_API_KEY`; si no, `deepseek` con `DEEPSEEK_API_KEY`; si no, `fake`. |
| `OPENCODE_API_KEY` | Clave de OpenCode Go, leída del entorno o del `.env` local de Compose; nunca se imprime, registra ni versiona. |
| `OPENCODE_GO_BASE_URL` | Base compatible OpenAI; por defecto `https://opencode.ai/inference/go/openai/v1` (usa `/chat/completions`, nunca `/inference/openai/v1`). |
| `SIN_GENERATION_MODEL` / `SIN_JUDGE_MODEL` | Defaults `deepseek-v4.1-flash` y `claude-haiku-5-5` en OpenCode Go/fake; `deepseek-flash` en ambas etapas con DeepSeek directo. |
| `SIN_MODEL_RATES` | Tarifas explícitas por modelo en JSON; el costo usa primero `usage.opencode.list_cost`, si no estas tarifas y si no «no disponible» (nunca 0 ni una estimación a ciegas). |
| `SIN_BUDGET_MAX_*` | Topes por corrida de llamadas, tokens, USD y segundos; al superarlos la corrida se detiene (`BudgetExceeded`) y se marca incompleta. |
| `SIN_FAKE_FIXTURES` | Respuestas grabadas opcionales `{"generation": {...}, "audit": {...}}` para el proveedor falso. |

- **`opencode_go`** registra `usage.opencode` crudo por llamada y `list_cost` numérico como costo USD. Para modelos `deepseek*` envía `"thinking": {"type": "disabled"}` (condición «sin razonamiento» heredada de v3); para `claude`/`gpt`/`glm` no envía `thinking` (`claude-haiku-5-5` lo rechaza con HTTP 400). Si un modelo rechaza `response_format` con 400/422, reintenta una vez sin ese campo y lo registra. Cada llamada registra etapa, proveedor, endpoint, modelo solicitado y devuelto, tokens, latencia, resultado, `usage.opencode` crudo y costo.
- **`deepseek`** conserva el contrato legado (`deepseek-flash`, `thinking` desactivado, `response_format` JSON). **`fake`** es determinista, sin red ni claves; es el default sin claves para API, evaluador, MCP, tests, CI y demo.

### Servidor MCP para agentes

`rag-sin-mcp` expone el servicio de consulta compartido de solo lectura mediante MCP (stdio por defecto; HTTP interno opcional con streamable HTTP) con tres herramientas: `buscar_normativa`, `obtener_pasaje` y `responder_con_citas`. La búsqueda y la obtención de pasajes funcionan sin clave de proveedor; `SIN_PROVIDER=fake` sirve para demo y tests de forma determinista.

Con el release `mcp-v0.1.0` publicado (workflow del tag, ejecutado por el owner):

```sh
uvx rag-sin-mcp --help
pip install rag-sin-mcp
docker run -i --rm ghcr.io/juanaresse/rag-sin-mcp:0.1.0 --help
```

El paquete PyPI [`rag-sin-mcp`](packages/rag-sin-mcp/README.md) es un metapaquete que depende de `rag-sin==0.1.0` y `mcp>=2.3,<3`; al instalarlo se obtiene el script de consola `rag-sin-mcp` que aporta `rag-sin`. La imagen GHCR `ghcr.io/juanaresse/rag-sin-mcp` se construye desde `deploy/mcp.Dockerfile` (no root, stdio, label `io.modelcontextprotocol.server.name`). Ambos paquetes y la imagen se publican con los workflows del tag `mcp-v*` (`publish-mcp-pypi.yaml`, `release-mcp-image.yaml`), que verifican que el tag coincida con la versión de los paquetes. Desde un checkout sin PyPI:

```sh
pip install -c deploy/constraints.txt '.[mcp]'
rag-sin-mcp --help
uvx --from "rag-sin[mcp] @ git+https://github.com/JuanAresse/rag-sin" rag-sin-mcp
docker build -f deploy/mcp.Dockerfile -t rag-sin-mcp:local .
```

`mcp` es dependencia base de `rag-sin` (así `pip install rag-sin` no deja un script `rag-sin-mcp` roto) y del metapaquete `rag-sin-mcp`; el extra `[mcp]` se mantiene como alias de compatibilidad para los comandos de instalación existentes.

Nota de compatibilidad con la imagen publicada `0.1.0`: incluye `qdrant-client 1.20.0`, así que con Docker conviene preferir `SIN_QDRANT_URL`; el almacenamiento local `SIN_QDRANT_PATH` creado por `qdrant-client 1.21+` falla al abrir (`rescoring_strategy`). Para regenerar un índice local compatible, usar un checkout previo al cambio de pin (por ejemplo un worktree de `mcp-v0.1.0`) en un venv separado y un directorio de índice nuevo, montarlo con `SIN_INDEX_ALIAS=sin_portafolio_cierre_final` y dar escritura al UID `10001` del contenedor sobre ese directorio (Qdrant abre `.lock` en modo `r+`; en Linux `sudo chown -R 10001:10001 <ruta-del-indice>`); ver la sección Docker de la [guía del servidor MCP](docs/mcp.md#docker). El repo ahora declara `qdrant-client>=1.21,<2` (`deploy/constraints.txt` fija `1.21.0`) para que las futuras versiones e imágenes lean ambos formatos sin degradar índices 1.21 existentes; publicar esa nueva versión/imagen sigue pendiente.

Ver la [guía del servidor MCP](docs/mcp.md) para herramientas, configuración del cliente, variables de entorno, ejemplos y límites, el [ADR 0009](docs/adr/0009-servidor-mcp-rag-sin.md) y el [ADR 0011](docs/adr/0011-publicacion-paquetes-pypi-ghcr.md) para la decisión de empaquetado y publicación.

### Listados

- **MCP Registry oficial:** `io.github.JuanAresse/rag-sin-mcp` versión 0.1.0.
- **Glama:** [![rag-sin-mcp MCP server – quality and maintenance score on Glama](https://glama.ai/mcp/servers/JuanAresse/rag-sin/badges/score.svg)](https://glama.ai/mcp/servers/JuanAresse/rag-sin) — explorá las herramientas y el score de calidad del servidor, y probalo online con el [MCP Inspector](https://glama.ai/mcp/inspector).

## Tests, CI y observabilidad

- **Tests:** más de 500 pruebas en la suite local; sin red ni claves (proveedor falso, Qdrant en memoria, contratos HTTP grabados). Piso de cobertura del 80 % sobre `rag_sin`.
- **CI:** ruff, mypy, pytest con cobertura, sintaxis de JavaScript, configuración de Compose, extras `[mcp]` y `[otel]`, y una prueba real de humo del stack local a través del gateway con el inventario de 61 documentos.
- **Observabilidad (OTel GenAI v0.1.0):** opt-in con el extra `[otel]`; no-op sin endpoint OTLP ni `SIN_OTEL_ENABLED=1`. Cada consulta puede emitir una raíz `invoke_agent rag-sin`, `gen_ai.retrieval` con hijos léxico/denso/fusión/rerank, un span de inferencia `chat <modelo>`, `rag_sin.validation` y el span del juez. Por defecto las trazas no contienen pregunta, pasajes ni respuesta; la captura de contenido es opt-in (`SIN_OTEL_CAPTURE_CONTENT=1`).

![Árbol de spans de la traza de ejemplo sanitizada](docs/traza-ejemplo-v4-sin.png)

```sh
python -X utf8 scripts/traza_ejemplo_sin.py
docker compose --profile observability up -d otel-collector jaeger
python -X utf8 scripts/traza_ejemplo_sin.py --otlp-endpoint http://127.0.0.1:4318
```

Ver la [guía de observabilidad](docs/observabilidad.md), la [traza de ejemplo sanitizada](docs/datos/traza-ejemplo-v4-sin.json) y el [ADR 0010](docs/adr/0010-juez-independiente-y-otel-genai.md).

## Página estática de resultados y demo read-only (deploy-ready, sin activar)

- **Página estática:** [site/index.html](site/index.html) se genera solo desde los JSON publicados (`site/index.html`, `site/style.css`, `site/datos.json`), sin scripts ni recursos externos, y muestra `pendiente` para las corridas faltantes. Por decisión del owner (23/12/2026) no se activa el despliegue por ahora: queda deploy-ready; ver la [guía de la página de resultados](docs/pagina-resultados.md).
- **Demo read-only:** apagada por defecto; `SIN_DEMO_MODE=readonly` agrega tope de consultas por ventana fija en memoria (`SIN_DEMO_MAX_CONSULTAS`, `SIN_DEMO_PERIODO_SEGUNDOS`), tope de tokens de salida (`SIN_DEMO_MAX_TOKENS_SALIDA`, 900 por defecto; 2000 fuera de demo) y timeout del proveedor (`SIN_MODEL_TIMEOUT_SEGUNDOS`, 120). Al agotarse responde HTTP 429 con mensaje explícito y `Retry-After` sin llamar al proveedor.
- **Overlay de despliegue público:** `compose.public.yaml` + `deploy/nginx.public.conf` agregan límites más estrictos por IP/global/concurrencia, cabeceras de seguridad y CSP, API no root de solo lectura sin montar el repositorio, y `OPENCODE_API_KEY` solo desde el entorno del host. **No se desplegó ni contrató nada** y, por decisión del owner (23/12/2026), el despliegue queda diferido por ahora con la configuración deploy-ready. Ver el [runbook de despliegue público](docs/despliegue-publico.md), [operación (ES)](docs/operacion-sin.md) y [resumen de operación (EN)](docs/en/operations.md).

## Limitaciones y próximos pasos

- **Muestras pequeñas:** N = 60 en el holdout, N = 140 en dev/regresión, N = 26 tareas MCP; los intervalos de Wilson son anchos y los resultados no son concluyentes.
- **Corridas degradadas:** el holdout y la corrida de confirmación terminaron degradados con 2 fallos finales del juez cada uno, y la primera corrida limpia con 16 errores; ninguna se presenta como condiciones normales.
- **Juez calibrado solo contra un agente externo, no contra humanos:** la calibración ciega de 40 respuestas (#23) la completó un agente externo con modelo OpenAI (acuerdo crudo 33/39 = 84,6 %, κ = 0,110; 6 desacuerdos adjudicados). Falta calibración humana y el κ bajo indica acuerdo cerca del azar; que el juez sea de otra familia con rúbrica propia es independencia, pero no por sí solo validez.
- **Bancos abiertos:** v1–v4 y `mcp-v1` están publicados; las mejoras futuras necesitan casos nuevos no vistos y un pre-registro nuevo. La v3 es un anexo histórico separado, no comparable 1:1 con la v4.
- **Reglas específicas del dominio:** los patrones de consulta y el vocabulario legal/presupuestario de `rag_sin/domain_rules.py` son reglas explícitas para este corpus acotado de 61 PDFs, no parámetros aprendidos; generalizar requiere nueva medición.
- **Entrega local primero:** el primer arranque prepara el índice localmente y requiere Docker, acceso a red y una clave de proveedor para respuestas generadas (o el proveedor falso para comportamiento determinista).
- **Próximos pasos:** la página estática y la demo read-only quedan deploy-ready sin activar por decisión del owner (23/12/2026); los posts de LinkedIn del rediseño de interfaz y del write-up v4 fueron publicados por el owner el 23/12/2026. `rag-sin` y `rag-sin-mcp` 0.1.0 ya están publicados en PyPI, la imagen `rag-sin-mcp` en GHCR, el MCP Registry oficial y Glama, y el tag/release v4.0.0 está publicado con el [video v4 de 2 min](docs/rag-sin-v4-demo-2min.mp4) adjunto y enlazado en este README; cualquier mejora necesita un holdout nuevo no visto y un pre-registro nuevo.
- **Limitaciones de proceso (Fase B):** el checkpoint de #19 no tuvo firma separada previa (redacción agéntica bajo aprobación del owner «dale»; la autoría agéntica fue ratificada por el owner el 23/12/2026) y el arranque en frío <10 min de `docker compose up` no se volvió a medir en la Fase B; el CI cubre el smoke del inventario de 61 documentos. El arranque en frío queda como pendiente explícito.

## Documentación

- [Índice de documentación](docs/README.md) · [Glosario](GLOSSARY.md)
- [Informe v4 consolidado (ES)](docs/evaluacion-final-v4-sin.md) · [resumen de evaluación en inglés](docs/en/evaluation.md) · [operación (ES)](docs/operacion-sin.md) · [resumen de operación (EN)](docs/en/operations.md)
- [Bancos de evaluación abiertos](docs/evaluacion-bancos/README.md) y [pre-registro v4](docs/evaluacion-bancos/preregistro-v4.json) · [primera corrida limpia](docs/evaluacion-limpia-v4-sin.md) · [corrida limpia de confirmación](docs/evaluacion-limpia-confirmacion-v4-sin.md) · [evaluación de tool-use del MCP](docs/evaluacion-mcp-sin.md) · [informe histórico v3](docs/evaluacion-final-v3-sin.md)
- [Guía de calibración](docs/calibracion-humana.md), el [paquete real de 40 respuestas](docs/calibracion-humana-v4/) y el [informe de acuerdo juez–agente externo](docs/calibracion-humana-v4-sin.md) (no es calibración humana; #23)
- [Guía del servidor MCP](docs/mcp.md) · [guía de observabilidad](docs/observabilidad.md) · [guía de la página de resultados](docs/pagina-resultados.md) · [runbook de despliegue público](docs/despliegue-publico.md)
- [Write-up (ES)](docs/writeups/lo-que-aprendi-rompiendo-mi-eval.md) · [resumen del write-up (EN)](docs/writeups/lo-que-aprendi-rompiendo-mi-eval-en.md) · [notas de release v4.0.0](docs/release-notes-v4.0.0.md) · [video v4 (2 min)](docs/rag-sin-v4-demo-2min.mp4) · [recorrido del video v4](docs/demostracion-v4-sin.md) · [guion de video v3](docs/demostracion-sin.md)
- [Diseño del RAG del SIN](docs/diseno-rag-sin.md) · [registros de decisiones](docs/adr/) (0001-0012) · [contrato de la API](rag_sin/api.py) · [interfaz web](rag_sin/web/)

## Licencia

Licencia MIT. Ver [LICENSE](LICENSE).
