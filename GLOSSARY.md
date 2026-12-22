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

Modelo de otra familia que audita las respuestas generadas por el sistema mediante el contrato `Audit` y una rúbrica propia versionada. Registra modelo, familia, proveedor, hash del prompt, tokens y latencia en cada juicio. En holdout no se reintenta una salida inválida; en dev/regresión se admiten reintentos acotados y contados. Los controles deterministas de procedencia y de correspondencia de citas con el registro físico se informan aparte del juez.

### Rúbrica

Conjunto versionado de reglas con el que el juez independiente califica una respuesta: corrección global, respaldo de afirmaciones y citas, faltante correcto, falsa abstención, errores temporales o de cifra y tratamiento de casos fuera de alcance (correcto si redirige o se abstiene sin inventar; incorrecto si responde fuera del dominio o inventa). El texto completo del prompt con la rúbrica y el esquema se identifica por un SHA-256 registrado en cada juicio y en los metadatos del reporte.

### Calibración humana

Medición del acuerdo entre el **juez independiente** y una persona que califica una **muestra ciega** de respuestas del holdout (40 respuestas en v4) sin ver el veredicto automático, la identidad del modelo ni el orden original. El paquete HITL incluye muestra legible, planilla CSV, rúbrica, instructivo, manifiesto con hashes y un archivo reservado `_clave.json` con el mapeo y el veredicto del juez. El análisis reporta acuerdo crudo con IC de Wilson, κ de Cohen, matriz de confusión, acuerdo por dimensión, desacuerdos y adjudicación registrada aparte; el veredicto del juez no se modifica a posteriori.

### Acuerdo entre jueces y κ de Cohen

El acuerdo crudo es la proporción de coincidencias entre dos series de veredictos. El κ de Cohen no ponderado corrige ese acuerdo por el esperado por azar (`pe`): `κ = (po − pe) / (1 − pe)`. En rag-sin v4 se calcula sobre las tres clases `correcta`, `parcial` e `incorrecta`; queda indefinido cuando `pe = 1` (una sola clase observada en ambos) o no hay pares, y entonces se reporta solo el acuerdo crudo. El acuerdo por dimensión (`respaldo_afirmaciones`, `faltante_correcto`, `falsa_abstencion`) es acuerdo simple con exclusión de los pares `no_aplica`.

### Muestra ciega

Subconjunto estratificado y determinista de respuestas del holdout (estratos resultado esperado × categoría, semilla fija, IDs `H-01`…`H-40` asignados tras barajar) que se presenta a la persona calibradora con pregunta, anotación esperada, pasajes recuperados y respuesta citada. No incluye veredicto del juez, identidad del modelo, costos, tokens ni orden original; el mapeo a los IDs originales y los veredictos del juez viven aparte en `_clave.json`, referenciado por el manifiesto con su SHA-256.

### Traza

Registro correlacionado de los spans emitidos durante una consulta o una auditoría, con un span raíz y spans hijos anidados por etapa (recuperación, generación, validación, juez). En `rag-sin` las trazas son opt-in, siguen OpenTelemetry GenAI semantic conventions v0.1.0 para los atributos `gen_ai.*` y usan atributos locales `rag_sin.*` para las etapas que el estándar no cubre. Por defecto no contienen pregunta, pasajes, respuesta ni claves.

### Span

Unidad de trabajo nombrada de una traza con padre, duración, estado y atributos. Los spans de `rag-sin` incluyen `invoke_agent rag-sin`, `gen_ai.retrieval` con sus ramas léxica/densa/fusión/rerank, los spans de inferencia `chat <modelo>` y el span de validación de citas `rag_sin.validation`.
