# RAG de normativa de Santa Fe

El asistente permite consultar la normativa publicada en el Sistema de Información de Normativa (SIN) y rastrear la evidencia que sustenta la respuesta.

## Lenguaje

### Ficha del SIN

Registro público identificado por el SIN. Puede contener metadatos de una norma, relaciones y acceso a texto o adjuntos.

### Inventario del SIN

Conjunto de **fichas del SIN** descubiertas por los filtros del portal, unificadas por el identificador que asigna la fuente. Registra por separado la disponibilidad de la ficha, su texto y sus adjuntos.

### Ruta de descubrimiento

Combinación de tipo, año, filtro de organismo y página que devolvió una **ficha del SIN** durante un recorrido.

### Revisión observada

Estado de los metadatos, relaciones y adjuntos de una **ficha del SIN** que el sistema pudo constatar en un momento determinado. La fecha de observación registra cuándo se obtuvo ese estado. Las fechas jurídicas se extraen de las fuentes que las respaldan.

### Abstención

Respuesta que identifica qué evidencia falta para resolver la consulta en el alcance solicitado.

### Respuesta parcial

Respuesta que cita lo que pudo confirmar e identifica qué parte de la consulta quedó sin evidencia suficiente.

### Pasaje

Unidad textual recuperable del corpus con procedencia física: identificador estable en la revisión publicada, documento, norma, revisión, artículo inferido cuando existe, página física del PDF, URL oficial y texto. Los pasajes de tabla se identifican como `tabla` y conservan sus metadatos de cotejo en el payload cuando existen.

### Extracto

Texto acotado de un pasaje que devuelve la búsqueda compacta para que un agente evalúe pertinencia sin recibir el fragmento completo; el texto íntegro se obtiene con el identificador del pasaje.

### Servicio de consulta

Módulo de `rag_sin` independiente de FastAPI y de MCP que expone operaciones de solo lectura sobre el índice publicado: buscar normativa con filtros, obtener un pasaje por identificador y responder con citas validadas o abstención. FastAPI y el servidor MCP lo consumen con el mismo contrato.

### Herramienta MCP

Operación expuesta por un servidor MCP a un agente cliente. En este proyecto son `buscar_normativa`, `obtener_pasaje` y `responder_con_citas`, adaptadores delgados del servicio de consulta con nombres, descripciones y esquemas en español.

### Juez independiente

Modelo de otra familia que audita las respuestas generadas por el sistema mediante el contrato `Audit` y una rúbrica propia versionada. Registra modelo, familia, proveedor, hash del prompt, tokens y latencia en cada juicio. En holdout y en el perfil limpio se admiten hasta 2 reintentos acotados y contados solo ante salida inválida o desalineada; la respuesta evaluada nunca se regenera y la evaluación legada no reintenta. Un fallo final tras agotar los intentos cuenta como error del caso (en N, no como acierto) y marca la corrida como degradada. Los controles deterministas de procedencia y de correspondencia de citas con el registro físico se informan aparte del juez.

### Rúbrica

Conjunto versionado de reglas con el que el juez independiente califica una respuesta: corrección global, respaldo de afirmaciones y citas, faltante correcto, falsa abstención, errores temporales o de cifra y tratamiento de casos fuera de alcance (correcto si redirige o se abstiene sin inventar; incorrecto si responde fuera del dominio o inventa). El texto completo del prompt con la rúbrica y el esquema se identifica por un SHA-256 registrado en cada juicio y en los metadatos del reporte.

### Calibración con evaluador externo (acuerdo juez–evaluador)

Medición del acuerdo entre el **juez independiente** y un evaluador que califica una **muestra ciega** de respuestas del holdout (40 respuestas en v4) sin ver el veredicto automático, la identidad del modelo ni el orden original. El paquete HITL incluye muestra legible, planilla CSV, rúbrica, instructivo y manifiesto con hashes; no incluye archivo de clave ni veredictos. El análisis valida los hashes del paquete y reconstruye determinísticamente el mapeo y el veredicto del juez desde el reporte y la semilla del manifiesto; reporta acuerdo crudo con IC de Wilson, κ de Cohen, matriz de confusión, acuerdo por dimensión, desacuerdos y adjudicación registrada aparte. El veredicto del juez no se modifica a posteriori. En rag-sin v4 (#23), por decisión del owner, la planilla la completó un **agente externo con modelo OpenAI**, no una persona: 33/39 = 84,6 % de acuerdo crudo (IC 95 % Wilson 70,3 %–92,8 %), κ de Cohen 0,110, 6 desacuerdos adjudicados (0 pendientes). Es acuerdo juez–agente externo, **no calibración humana**; el κ bajo indica acuerdo cerca del azar y no valida al juez contra un estándar humano. Los campos JSON conservan los nombres `veredicto_humano` y `humano_correcta` por compatibilidad.

### Acuerdo entre jueces y κ de Cohen

El acuerdo crudo es la proporción de coincidencias entre dos series de veredictos. El κ de Cohen no ponderado corrige ese acuerdo por el esperado por azar (`pe`): `κ = (po − pe) / (1 − pe)`. En rag-sin v4 se calcula sobre las tres clases `correcta`, `parcial` e `incorrecta`; queda indefinido cuando `pe = 1` (una sola clase observada en ambos) o no hay pares, y entonces se reporta solo el acuerdo crudo. El acuerdo por dimensión (`respaldo_afirmaciones`, `faltante_correcto`, `falsa_abstencion`) es acuerdo simple con exclusión de los pares `no_aplica`.

### Muestra ciega

Subconjunto estratificado y determinista de respuestas del holdout (estratos resultado esperado × categoría, semilla fija, IDs `H-01`…`H-40` asignados tras barajar) que se presenta al evaluador ciego con pregunta, anotación esperada, pasajes recuperados y respuesta citada. No incluye veredicto del juez, identidad del modelo, costos, tokens ni orden original; el mapeo a los IDs originales y los veredictos del juez se reconstruyen al analizar desde el reporte y la semilla del manifiesto, sin escribirse en la carpeta pública.

### Traza

Registro correlacionado de los spans emitidos durante una consulta o una auditoría, con un span raíz y spans hijos anidados por etapa (recuperación, generación, validación, juez). En `rag-sin` las trazas son opt-in, siguen OpenTelemetry GenAI semantic conventions v0.1.0 para los atributos `gen_ai.*` y usan atributos locales `rag_sin.*` para las etapas que el estándar no cubre. Por defecto no contienen pregunta, pasajes, respuesta ni claves.

### Span

Unidad de trabajo nombrada de una traza con padre, duración, estado y atributos. Los spans de `rag-sin` incluyen `invoke_agent rag-sin`, `gen_ai.retrieval` con sus ramas léxica/densa/fusión/rerank, los spans de inferencia `chat <modelo>` y el span de validación de citas `rag_sin.validation`.

### Holdout ciego

Banco de casos nuevos, anotados contra la instantánea documental cerrada sin consultar el buscador ni el generador, que el sistema no vio durante el ajuste y que vive fuera de todo repositorio público hasta después de su corrida única. En rag-sin v4 es el banco de 60 casos (30 respondibles, 20 insuficiencias, 10 fuera de alcance) con SHA-256 `7008a43d1911663cb62c5d3a7dbd3c0268ebee31c084ed9309cd6860fb134346`. Tras la corrida se publica como **benchmark abierto** y deja de ser un holdout reutilizable: cualquier medición posterior sobre él es una comparación expuesta.

### Pre-registro

Compromiso publicado en el repositorio antes de correr que congela la configuración y el banco sin revelar las preguntas: versión, fecha UTC, SHA-256 del banco normalizado a LF, N y estratos, hashes de bancos previos, commit de configuración, revisión e instantánea del corpus, proveedor, modelos, hashes de prompts, configuración de recuperación, tarifas, métricas primarias y secundarias con su plan de análisis y declaración de ceguera. El evaluador verifica el hash, los estratos, el árbol limpio y el commit antes de llamar al proveedor; cualquier diferencia aborta. El pre-registro v4 está en `docs/evaluacion-bancos/preregistro-v4.json`.

### Corrida única

Política del holdout v4: un intento por caso y etapa, sin reanudaciones ni reintentos de la respuesta generada, y resultado inmutable. Los errores finales cuentan en N y no como aciertos; una nueva corrida exige un banco nuevo y un pre-registro con otra versión. El juez puede reintentar su propia salida inválida según la política de reintentos acotados, lo que queda registrado en el reporte.

### Corrida limpia y corrida degradada

La **corrida limpia** (perfil `limpio`) es la evaluación sobre el banco dev/regresión expuesto en condiciones normales, sin reanudación. Es válida solo si termina con 0 errores por caso, 0 fallos de generación, 0 fallos de transporte y 100 % de llamadas con uso y costo. Si no cumple alguno de esos criterios, o si hubo reanudaciones, errores del juez o presupuesto agotado, la corrida se marca **degradada** (`degradada: true` con `motivos_degradada`) y sus cifras se informan como tales, sin presentarlas como condiciones normales ni mezclarlas con las válidas. En v4 ninguna corrida publicada quedó válida: holdout y confirmación terminaron degradados por 2 errores finales del juez, y la primera corrida limpia por 16 errores.

### Banco dev/regresión (benchmark abierto)

Bancos v1, v2 y v3 publicados en `docs/evaluacion-bancos/` que se usan para reproducir resultados, comparar configuraciones sobre el mismo conjunto y detectar regresiones. Están expuestos: no son un holdout ciego y no sirven para afirmar mejoras no vistas. En los reportes nuevos los grupos se etiquetan `dev`, `regresion` y `dev (insuficiencia)`.

### Evaluación de tool-use (MCP)

Medición de cómo un modelo agente usa las herramientas de `rag-sin-mcp` sobre un banco congelado de tareas (`mcp-v1`, 26 tareas: búsqueda filtrada, obtención de pasaje, respuesta con citas, insuficiencia, fuera de alcance y recuperación de error). Reporta por modelo selección de herramienta, validez de argumentos, éxito de tarea, errores por clase, llamadas, tokens, latencia p50/p95 y costo combinado (agente + llamadas del servidor MCP). Las reglas son deterministas y no sustituyen un juicio semántico de la calidad de la respuesta.

### Demo read-only

Modo de solo lectura de la API (`SIN_DEMO_MODE=readonly`) pensado para una demo pública: tope de consultas por ventana fija en memoria, tope de tokens de salida por consulta, timeout del proveedor, rate limit más estricto en el gateway y respuesta HTTP 429 explícita con `Retry-After` al agotar el presupuesto, sin escrituras ni estado persistente en el servidor y con la clave solo del lado servidor. La interfaz web puede guardar un historial local acotado de hasta 30 conversaciones en el `localStorage` del navegador (ADR 0012), que no se envía a la API. En v4 queda deploy-ready con el overlay `compose.public.yaml`, pero apagado y sin desplegar por ahora por decisión del owner (23/12/2026), con la configuración lista para una activación futura.

### Historial local de consultas

Lista de hasta 30 conversaciones (pregunta, respuesta, estados de error y marcas de tiempo de los mensajes) que la interfaz web guarda solo en el `localStorage` del navegador bajo la clave `rag-sin-chat-history-v1` (ADR 0012). El usuario puede abrir una conversación, eliminarla o iniciar una nueva; se sincroniza entre pestañas mediante el evento `storage` y, si el navegador no permite almacenamiento, vive solo en la pestaña. No es estado del servidor ni se comparte entre dispositivos o usuarios.

### Proveedor falso

Proveedor determinista (`SIN_PROVIDER=fake`) que no usa red ni claves y devuelve respuestas grabadas o configurables para generación y auditoría. Es el proveedor por defecto sin claves y permite correr API, evaluador, MCP, tests, CI y dry-runs (`make eval-fake`) sin gasto ni llamadas reales. Sus corridas no miden el rendimiento real de los modelos.

### Controles deterministas

Verificaciones independientes del juicio semántico que comprueban que cada cita corresponde a un pasaje recuperado (procedencia) y que su contenido coincide exactamente con el registro físico de Qdrant (cita contra índice). En los reportes v4 se informan aparte del juez, con objetivo 0 discrepancias.

### Intervalo de Wilson

Intervalo de confianza al 95 % para una proporción binomial que usa `z = 1,959964` y se comporta bien con N pequeñas y proporciones extremas (0 % o 100 %). Los reportes v4 lo calculan con `rag_sin.estadistica` y lo muestran junto a cada proporción; con N = 60 o 140 los intervalos son anchos y los resultados no se presentan como concluyentes. Un ámbito con N = 0 se informa como «—».
