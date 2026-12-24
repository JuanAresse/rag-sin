# Lo que aprendí rompiendo mi propio eval: holdout, juez independiente y 3 resultados incómodos

> **Versión versionada en el repositorio.** El post de LinkedIn de este write-up fue publicado por el owner el 23/12/2026; este texto es la versión del repo (sin publicación en Dev.to u otros canales). Los números salen de los JSON publicados.

## El problema: un eval que me daba la razón

rag-sin es un asistente sobre normativa pública de Santa Fe: 61 PDFs, 1.502 páginas y 4.961 pasajes indexados. Responde con citas a la página física del PDF o se abstiene cuando la evidencia no alcanza.

En v3 los números se veían bien: 80/80 regresiones históricas, 34/40 respondibles con evidencia completa en top 5, 20/20 insuficiencias y 137 de 140 juicios correctos del auditor. Pero no significaban lo que yo quería:

- **Banco expuesto.** Las 40 respondibles del banco v2 se ajustaron contra el sistema y después se publicaron: medía sobre preguntas que el sistema ya conocía.
- **Auto-juicio.** El auditor semántico era DeepSeek Flash, el mismo modelo que generaba.
- **Corrida degradada.** La v3 acumuló 144 intentos fallidos y 142 llamadas sin datos de uso, con pausas y reanudaciones; el costo (USD 0,147073) era una cota inferior.

Para la v4 no cambié el producto para que el número subiera: cambié el instrumento de medición y lo corrí en serio.

## El método: congelar antes de mirar

1. **Holdout ciego de 60 casos nuevos** (30 respondibles, 20 insuficiencias, 10 fuera de alcance), anotado contra la instantánea cerrada sin consultar el buscador ni el generador, y guardado fuera de todo repo público.
2. **Pre-registro publicado antes de correr:** SHA-256 del banco, estratos, commit de configuración (`50d0471`), revisión del índice, modelos, hashes de prompts, métricas y declaración de ceguera. Una sola corrida sobre el commit `387291c`; los errores cuentan en N y no se reintenta para mejorar el número. El banco se publicó recién después como **benchmark abierto**.
3. **Juez independiente de otra familia:** `claude-haiku-5-5` (Anthropic) frente a `deepseek-v4.1-flash` (DeepSeek), ambos vía OpenCode Go, con rúbrica y prompt propios. Hasta 2 reintentos solo ante salida inválida o desalineada; la respuesta nunca se regenera. La especificación fijaba 0 reintentos; antes de correr se enmendó a 2 en el pre-registro (ratificada por el owner el 23/12/2026). Los controles de procedencia y cita contra Qdrant van aparte.
4. **Corrida limpia sobre el banco dev/regresión expuesto** (140 casos): válida solo con 0 errores, 0 fallos de generación o transporte y 100 % de llamadas con uso y costo. Se intentó dos veces; la segunda, tras desactivar el razonamiento en DeepSeek y habilitar reintentos del juez.
5. **Evaluación de tool-use del servidor MCP** `rag-sin-mcp`: 26 tareas congeladas, dos modelos, una corrida por modelo.
6. **Calibración ciega de 40 respuestas del holdout (#23), con un agente externo.** Por decisión del owner, la completó un agente externo con modelo OpenAI que solo recibió el paquete ciego. Es acuerdo juez–agente externo, **no calibración humana**: 33/39 = 84,6 % crudo (IC 95 % 70,3 %–92,8 %), κ de Cohen 0,110, 6 desacuerdos adjudicados (0 pendientes).

Resultados principales: holdout **53/60 = 88,3 %** (IC 95 % de Wilson 77,8 %–94,2 %) y confirmación limpia **132/140 = 94,3 %** (IC 89,1 %–97,1 %). Las dos corridas terminaron **degradadas**: dos errores finales del juez en cada una.

## Tres resultados incómodos

### 1. La brecha entre dev/regresión y el holdout ciego

En la confirmación sobre el banco expuesto obtuve 132/140 (94,3 %), 108/120 respondibles completas y respaldadas (90,0 %), 114/120 con evidencia top-5 (95,0 %) y 20/20 insuficiencias (100,0 %). En el holdout ciego: 53/60 (88,3 %), 26/30 (86,7 %), 28/30 (93,3 %) y 17/20 (85,0 %).

Hay casi seis puntos de diferencia, pero los intervalos se solapan (89,1 %–97,1 % frente a 77,8 %–94,2 %). Las habilidades más flojas del holdout: comparación entre normas (1/3) y cifras tabulares (2/3). El holdout costó USD 0,1451 en 126 llamadas, con latencia p50/p95 de 6.675,8/42.050,8 ms.

**Aprendizaje:** el titular es el holdout con su intervalo y su estado degradado, no el 94,3 % del banco expuesto.

### 2. Ninguna corrida «limpia» terminó con cero errores

La primera corrida limpia (commit `bf9c5d9`) dio 119/140 (85,0 %, IC 78,2 %–90,0 %) con 16 errores: 5 generaciones truncadas en `max_tokens = 2000` porque el razonamiento activo se comía la salida, y 11 auditorías inválidas o desalineadas del juez, sin reintentos (9 fallos de formato/JSON y 2 desalineaciones, todas marcadas como error; `fallos_proveedor=16`). Latencia p50/p95 de 14.560,6/49.532,7 ms; costo USD 0,2640.

Desactivé el razonamiento en DeepSeek y permití hasta 2 reintentos del juez solo ante formato inválido. La confirmación (commit `387291c`) bajó a 2 errores de 140 (1,4 %): 0 fallos de generación, 0 de transporte, 300/300 llamadas con uso y costo, p50/p95 de 7.161,2/43.975,3 ms y USD 0,3156. Pero los dos errores son finales: el juez falló tres veces seguidas en `sin-judicial-15` y `presupuesto-05`. Con mi propia regla escrita (0 errores para llamarla limpia), la corrida es **degradada** y así la publiqué. El holdout tuvo el mismo final: 2/60 errores del juez (`v4-04` y `v4-18`).

**Aprendizaje:** el fallo de formato de un juez LLM es parte del error medido, no un detalle de implementación. Los reintentos ayudan (10 en 7 casos del holdout; 20 en 16 de la confirmación), pero cuestan tokens y no eliminan el fallo. Una corrida no es limpia porque yo la llame así: es limpia si cumple el criterio escrito antes. La confirmación registró 22 fallos de auditoría y el holdout 12.

### 3. El MCP y mi arnés también tenían bugs

En la corrida vigente de tool-use (26 tareas de `mcp-v1`), ambos modelos empataron en éxito: 22/26 (84,6 %) para `deepseek-v4.1-flash` y 22/26 (84,6 %) para `claude-haiku-5-5`; selección de herramienta 23/26 (88,5 %) frente a 22/26 (84,6 %); costo combinado USD 0,0532 y USD 0,0329.

La incomodidad está en el detalle: en insuficiencias, DeepSeek hizo 2/4 y Claude 0/4; en recuperación de errores, DeepSeek 1/3 y Claude 3/3. Y en la corrida preliminar Claude había sacado 3/26 (11,5 %): no era el modelo, era mi arnés. Los mensajes `role=tool` incluían un campo `name` y la traducción Anthropic de OpenCode Go los rechazaba con HTTP 400 en 23 de 26 tareas. Lo corregí en `dcd4880` y dejé la preliminar como anexo.

**Aprendizaje:** cuando un número es raro, primero sospechá del instrumento. Y cuando dos modelos empatan en el total, mirá las categorías: el promedio esconde dónde falla cada uno.

## Qué cambiaría

- **Calibrar el juez contra humanos antes de confiar en él.** La calibración #23 con agente externo dejó un acuerdo crudo alto (84,6 %) pero un κ de Cohen de 0,110, cerca del esperado por azar (82,7 %): no valida al juez contra un estándar humano y falta la calibración humana.
- **Más casos por habilidad en el holdout.** Tres casos de comparación entre normas no sostienen una conclusión.
- **Fijar el presupuesto del juez y su formato.** En `v4-04`, tres intentos terminaron con `finish=length`; conviene un esquema más estricto, decidido en el pre-registro.
- **Evaluar el arnés con el mismo rigor que al sistema:** el bug del `name` costó una corrida entera y casi me hace concluir que Claude era malo con herramientas.
- **No volver a mirar el holdout como banco de desarrollo.** Ya está publicado: cualquier mejora futura necesita casos nuevos y un pre-registro nuevo.

## Límites

N = 60 en el holdout y N = 140 en dev/regresión: los intervalos de Wilson son anchos y nada de esto es concluyente. Las dos corridas principales terminaron degradadas por dos errores finales del juez. El juez es de otra familia y tiene rúbrica propia, pero solo se calibró contra un agente externo (no un humano) con κ = 0,110; no está validado contra un estándar humano. Los bancos v1–v4 están publicados como benchmark abierto y las reglas de dominio son específicas de este corpus. La v3 degradada queda como anexo de robustez, no comparable 1:1 con v4. En tool-use, N = 26 tareas de un solo turno y reglas deterministas que no juzgan la calidad semántica. El gasto de lista de la Fase B (sondas, holdout, corridas limpias y MCP) fue USD 0,8839, con tope de USD 3,00.

## Cierre

Romper mi propio eval fue más útil que mejorarlo. Antes tenía un número que no significaba lo que yo quería; ahora tengo un 88,3 % incómodo, con intervalo, dos errores en contra, un juez de otra familia y una calibración que solo llegó a un acuerdo juez–agente externo con κ de 0,110. Sigue siendo pequeño y frágil, pero al menos sé qué mide y qué no.

## Enlaces

- Informe v4 consolidado: <https://github.com/JuanAresse/rag-sin/blob/main/docs/evaluacion-final-v4-sin.md>
- Holdout v4 por caso (JSON): <https://github.com/JuanAresse/rag-sin/blob/main/docs/datos/evaluacion-final-v4-sin.json>
- Corrida limpia de confirmación (JSON): <https://github.com/JuanAresse/rag-sin/blob/main/docs/datos/evaluacion-limpia-confirmacion-v4-sin.json>
- Primera corrida limpia degradada (JSON): <https://github.com/JuanAresse/rag-sin/blob/main/docs/datos/evaluacion-limpia-v4-sin.json>
- Evaluación de tool-use del MCP: <https://github.com/JuanAresse/rag-sin/blob/main/docs/evaluacion-mcp-sin.md>
- Calibración con agente externo (#23; no humana): <https://github.com/JuanAresse/rag-sin/blob/main/docs/calibracion-humana-v4-sin.md>
- Bancos abiertos y pre-registro: <https://github.com/JuanAresse/rag-sin/blob/main/docs/evaluacion-bancos/README.md>
- Código del evaluador v4 y del juez: <https://github.com/JuanAresse/rag-sin/blob/main/rag_sin/evaluacion_v4.py> y <https://github.com/JuanAresse/rag-sin/blob/main/rag_sin/juez.py>
- Página estática de resultados: <https://github.com/JuanAresse/rag-sin/blob/main/site/index.html>
