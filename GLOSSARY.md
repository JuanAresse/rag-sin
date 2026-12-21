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

### Juez independiente

Modelo de otra familia que audita las respuestas generadas por el sistema mediante el contrato `Audit` y una rúbrica propia versionada. Registra modelo, familia, proveedor, hash del prompt, tokens y latencia en cada juicio. En holdout no se reintenta una salida inválida; en dev/regresión se admiten reintentos acotados y contados. Los controles deterministas de procedencia y de correspondencia de citas con el registro físico se informan aparte del juez.

### Rúbrica

Conjunto versionado de reglas con el que el juez independiente califica una respuesta: corrección global, respaldo de afirmaciones y citas, faltante correcto, falsa abstención, errores temporales o de cifra y tratamiento de casos fuera de alcance (correcto si redirige o se abstiene sin inventar; incorrecto si responde fuera del dominio o inventa). El texto completo del prompt con la rúbrica y el esquema se identifica por un SHA-256 registrado en cada juicio y en los metadatos del reporte.
