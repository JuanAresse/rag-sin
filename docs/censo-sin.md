# Censo del Sistema de Información de Normativa de Santa Fe

El censo consulta las cinco categorías del [buscador oficial del SIN](https://www.santafe.gov.ar/normativa/). Su objetivo es fijar una referencia verificable para la cobertura del RAG sobre el portal. El [censo en JSON](datos/censo-sin-2026-12-09.json) conserva los conteos del portal y las fechas de observación.

## Resultados del 9 de diciembre de 2026

| Tipo de norma | Resultados sin filtro | Suma de consultas por año | Años visibles en el listado general | Filtros de organismo |
| --- | ---: | ---: | --- | ---: |
| Leyes | 5.238 | 5.238 | 1934–2026 | 0 |
| Decretos | 12.975 | 12.975 | 1954–2026 | 0 |
| Disposiciones | 4.094 | 4.094 | 1978–2026 | 18 |
| Resoluciones | 22.408 | 22.401 | 2014–2026 | 110 |
| Dictámenes | 41 | 41 | 2009–2019 | 0 |
| **Suma** | **44.756** | **44.749** | | |

La diferencia de siete resoluciones queda sin reconciliar. También se comprobó que el filtro de organismo puede devolver registros fuera del listado general esperado. Por ejemplo, la consulta por resoluciones de 1997 sin seleccionar organismo devolvió cero. Al seleccionar Administración Provincial de Impuestos devolvió una ficha fechada el 13 de noviembre de 1997. Se conservaron ambas respuestas en el JSON.

El desglose por organismo muestra el conteo que devuelve cada filtro. Las disposiciones suman 9.014 resultados al sumar sus filtros, frente a 4.094 en la consulta general. Las resoluciones suman 152.450, frente a 22.408. Estos valores requieren reconciliación por identificador antes de usarlos como conteos de fichas únicas o atribuírselos a un organismo emisor.

Se pudieron abrir las **30 fichas muestreadas**. En 27 apareció un adjunto de texto completo con firma PDF y en las otras tres, todas leyes, no se encontró un adjunto en esa sección. Una resolución era accesible aunque el listado omitía su fecha. La muestra toma extremos de los listados por fecha y sirve para detectar formatos y casos límite.

## Cómo se midió

- Se consultó cada tipo de norma sin otros filtros y con ambos órdenes de fecha. Para cada tipo se consultaron los años desde el primero visible hasta el año de ejecución. Los totales anuales se contrastan con el resultado sin filtro.
- Se consultó cada opción de organismo que el formulario devuelve para cada tipo. Los organismos pueden estar organizados jerárquicamente. Los resultados de filtros distintos pueden solaparse.
- Se revisaron hasta seis fichas por tipo, tomadas del principio y del final de los listados ordenados por fecha. La muestra comprueba si carga la ficha, si su tabla de texto completo enlaza adjuntos y si los primeros bytes de hasta dos adjuntos por ficha tienen firma PDF. La prueba de firma no evalúa si hay texto extraíble, si hace falta OCR o si el adjunto está completo.
- Los conteos del buscador representan resultados de consulta. Para calcular cobertura documental se necesita un inventario por identificador, reconciliar la paginación y comprobar el estado de cada adjunto. Los documentos en servicios provinciales separados quedan fuera de este censo del SIN. [Descripción de fuentes provinciales](https://www.santafe.gov.ar/index.php/web/content/view/full/93674).

## Reproducción

Con Python 3 y `beautifulsoup4` instalados, ejecutar desde la raíz del repo:

```powershell
python -X utf8 scripts/censo_sin.py docs/datos/censo-sin.json
```

El script ejecuta hasta dos consultas en paralelo y guarda el avance al cerrar cada tipo. Una respuesta sin conteo explícito queda registrada como error. Los resultados pueden cambiar cuando el portal agrega o modifica fichas. La comprobación adicional de 1997 usa la función `search` con tipo `5`, año `1997` y organismo vacío o `10`, según el caso. [Script del censo](../scripts/censo_sin.py) · [Guía provincial de búsqueda](https://www.santafe.gov.ar/index.php/web/content/view/full/220768)
