# Plan de cobertura del SIN

Este documento registra la estimación histórica de una cobertura exhaustiva. El [alcance vigente del portafolio](../MISSION.md) usa un corpus seleccionado por las capacidades que permite validar.

## Reconciliación al 14 de diciembre de 2026

Los cinco listados generales del [SIN](https://www.santafe.gov.ar/normativa/) devolvieron 44.823 resultados. El recorrido comprobó 2.494 identificadores en listados paginados y reunió 2.573 fichas distintas al incorporar el índice y la muestra de adjuntos. Se abrieron 146 fichas distintas y se identificaron 165 PDF con huellas distintas. Cuatro fichas carecían de adjuntos declarados. El consolidado conserva las rutas observadas, los enlaces, el cruce con el índice y las huellas. [Consolidado](../.data/reconciliacion-sin/consolidado.json)

| Tipo | Resultados del listado general | Fichas medidas para la proyección | Páginas medidas | Páginas proyectadas |
| --- | ---: | ---: | ---: | ---: |
| Leyes | 5.238 | 16 | 29 | 9.495 |
| Decretos | 13.000 | 16 | 112 | 91.000 |
| Disposiciones | 4.095 | 16 | 204 | 52.218 |
| Resoluciones | 22.449 | 16 | 45 | 63.138 |
| Dictámenes | 41 | 41 | 257 | 257 |
| Total | 44.823 | 105 | 647 | 216.108 |

La muestra tomó cuatro posiciones por cuartil de cada listado general grande y abrió todos los dictámenes del listado general. Sumó las páginas físicas de todos los adjuntos de cada ficha y ponderó la media de cada estrato por sus resultados. Los 113 PDF de la muestra tenían huellas distintas. La desviación estándar estimada del total es de unas 24.000 páginas. Esa medida solo refleja el muestreo dentro de los listados generales. La cobertura adicional que aportan los filtros por organismo y los PDF largos que no aparecieron en la muestra siguen sin cuantificarse. [Muestra ampliada y método](../.data/reconciliacion-sin/muestra-paginas-ampliada.md)

Los 59 PDF del SIN presentes en Qdrant coinciden con adjuntos declarados en 49 fichas. Hay 56 PDF completos y tres parciales. Esos tres tienen 347 páginas pendientes. El texto original de 97 páginas de la Ley 12.510 es un adjunto adicional de una ficha que ya aporta material al índice. Son 444 páginas pendientes confirmadas dentro de fichas parcialmente cubiertas. El PDF consolidado de 95 páginas publicado por Justicia Santa Fe se conserva en el corpus y queda fuera del cálculo de cobertura del SIN. [Texto original de la Ley 12.510](https://www.santafe.gov.ar/normativa/getFile.php?id=225007&item=110050&cod=dee37fc0c95c15dae951a3a5d0da92b2)

El recorrido exhaustivo sigue abierto. Los listados generales se sirven de diez en diez y requerirían 4.484 solicitudes de listado con los tamaños observados, más los filtros y la lectura individual de cada ficha. La ficha 165676 se obtuvo con 1997 y Administración Provincial de Impuestos, mientras que el año solo devolvió cero resultados. Las rutas públicas verificadas ofrecen búsqueda y descarga individual. La capacidad de exportación de los portales alternativos quedó sin verificar debido a errores de acceso. [Ficha 165676](https://www.santafe.gov.ar/normativa/item.php?id=165676&cod=d5b8d0d704ceebc4fcd25077ce0f71e0) · [Guía oficial del SIN](https://www.santafe.gov.ar/index.php/web/content/download/243213/1281204/file/Paso%20a%20paso-BIBLIOTECA%20DIGITAL%20DE%20NORMATIVAS.pdf#page=3) · [Comprobación de rutas](../.data/reconciliacion-sin/rutas.md)

## Tamaño y estimación de tandas

Una tanda textual de **150 páginas** es una unidad razonable para extraer, retomar fallos y evaluar. El consumo observado de 1.700 a 2.000 tokens de DeepSeek por página da **255.000 a 300.000 tokens** por tanda textual. Las planillas se dimensionan aparte. El punto de partida es **15 páginas** con un máximo inicial de **200 cifras** para cotejar contra el PDF. La revisión de la Ley 12.705 confirma la carga de ese cotejo y todavía no hay una medición reproducible de su tiempo humano. [Mediciones de ingesta y publicación](../.data/reconciliacion-sin/rendimiento.md)

Al descontar las 963 páginas ya indexadas de PDF del SIN, la proyección da **unas 215.000 páginas pendientes**, equivalentes a **1.435 tandas de 150 páginas**. Si se separan las planillas, el número operativo depende de qué proporción ocupen. Los porcentajes de la tabla son escenarios de planificación.

| Páginas pendientes en planillas | Tandas de texto y de planillas |
| ---: | ---: |
| 0 % | 1.435 |
| 5 % | 2.081 |
| 10 % | 2.726 |

El cálculo redondea por separado las páginas de texto divididas por 150 y las páginas de planillas divididas por 15. Las fichas sin PDF requieren inventario de metadatos y quedan fuera del cálculo de páginas. La incertidumbre del muestreo y la obligación de cotejar cifras impiden fijar una cantidad exacta de tandas. La publicación actual reconstruye la colección acumulada. El rendimiento medido en 3.274 pasajes sirve como punto de partida para probar la publicación a mayor escala. [Escenarios y datos de reconciliación](../.data/reconciliacion-sin/consolidado.json)

La recolección puede reanudarse desde los archivos guardados de cada página y ficha. El modo completo amplía el recorrido a los filtros de año y organismo del censo, además de los listados generales.

```powershell
python -X utf8 scripts/reconciliar_inventario_sin.py --paginas-por-tipo 48
python -X utf8 scripts/reconciliar_inventario_sin.py --todo
```
