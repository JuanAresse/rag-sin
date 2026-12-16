# Inventario del Sistema de Información de Normativa

El inventario puede ser consultado para las cinco categorías públicas del [SIN](https://www.santafe.gov.ar/normativa/). El corpus del portafolio selecciona fichas y adjuntos por los casos que permiten demostrar. El [censo](censo-sin.md) demuestra que los conteos por organismo se solapan y que los filtros pueden hacer visibles fichas que otras consultas omiten.

## Identidad y cobertura

- Unir los resultados por ID del SIN. Conservar la URL de la ficha, sus metadatos de origen y todas las rutas de descubrimiento observadas. Número, tipo, año y organismo sirven para buscar y reconciliar casos ambiguos.
- Combinar la paginación de los listados generales con las consultas por año y por los filtros de organismo expuestos en el portal. Registrar por filtro el conteo informado, las páginas visitadas, los IDs encontrados y los fallos. Un total de resultados sirve para verificar un recorrido, mientras que la unión de IDs mide el inventario.
- Conservar las fichas públicas aunque el texto no esté disponible. Registrar si se accedió a la ficha, qué adjuntos declaró la fuente y cuáles se pudieron verificar. Distinguir una ausencia observada de un error de acceso o una comprobación pendiente.
- Registrar las referencias que no resuelvan a una ficha del SIN con su enlace y relación de origen, si están disponibles. La cobertura del inventario se mide sobre el SIN; el acceso a otras fuentes se podrá definir por separado.

## Reanudación y primera prueba

Guardar el avance por ruta de descubrimiento y página, junto con los IDs y errores obtenidos. Confirmar una página cuando sus hallazgos estén persistidos. Reprocesar una página debe conservar una sola ficha por ID y agregar solo hallazgos nuevos. Si el portal cambia el listado durante el recorrido, registrar la diferencia para reconciliarla antes de informar cobertura. Validar el recorrido con una categoría paginada y una ficha visible mediante filtro de organismo. Estos casos verifican el mecanismo antes de procesar todo el SIN.

## Historial de fichas

Conservar el estado actual y el historial de [revisiones observadas](../GLOSSARY.md#revisión-observada) por ID de ficha. Registrar una nueva revisión cuando cambien los metadatos relevantes, las relaciones, los adjuntos declarados o el contenido de un archivo verificado. Usar huellas de contenido para reconocer una observación repetida y conservar el material original que pueda respaldar una cita. [Decisión sobre historial](adr/0007-historial-de-fichas-del-sin.md)

## Criterios de aceptación

1. Una ficha descubierta en dos listados aparece una sola vez en el inventario y conserva ambas rutas de descubrimiento.
2. Al interrumpir la carga y reiniciarla, el recorrido continúa desde el punto persistido. Repetir la última página conserva la unicidad de las fichas y de sus rutas.
3. Una ficha pública sin adjuntos se puede buscar por sus metadatos y figura con disponibilidad documental pendiente o ausente, según lo observado.
4. Dos lecturas consecutivas con el mismo contenido conservan una sola revisión observada. Si el portal cambia los datos comprobados bajo el mismo ID, el inventario conserva la revisión anterior y la nueva.
5. Si una consulta al portal falla, queda registrada como incidencia y la última revisión comprobada sigue siendo recuperable.
6. Cada revisión conserva su fecha de observación. Las fechas jurídicas ausentes quedan sin valor hasta que una fuente las respalde.
