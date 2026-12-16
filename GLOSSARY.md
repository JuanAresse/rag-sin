# RAG de normativa de Santa Fe

El asistente permite consultar la normativa publicada en el Sistema de Información de Normativa (SIN) y rastrear la evidencia que sustenta la respuesta. El [glosario de Django](docs/glosario-django.md) conserva las definiciones del corpus anterior.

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
