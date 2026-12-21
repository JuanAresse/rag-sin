# Bancos de evaluación abiertos del SIN

Este directorio conserva los bancos congelados que se usaron para evaluar recuperación, respuestas y abstención. El repositorio se publica como portafolio y los bancos quedan **abiertos**: los bancos v1, v2 y v3 forman el **benchmark abierto de dev/regresión** y sirven para reproducir resultados, comparar configuraciones sobre el mismo conjunto y ejecutar regresiones. **No son un holdout ciego**; cualquier ajuste futuro debe validarse con casos nuevos que no se hayan publicado.

> **Nota de reetiquetado (dev/regresión):** los informes históricos v1/v2/v3 no se reescriben y conservan sus resultados originales. En las salidas y reportes nuevos los grupos históricos se etiquetan `final` → `dev`, `regresion` → `regresion` e `insuficiencia` → `dev (insuficiencia)`. El evaluador conserva los códigos originales en `casos[].banco` para poder reanudar JSON históricos y escribe `por_banco` con las etiquetas nuevas. El generador `rag_sin.reporte` produce las tablas Markdown (N, aciertos, proporción e IC 95 % de Wilson) desde el JSON sin transcribir números.

Cada manifiesto registra los SHA-256 de los bytes del banco y del registro de desarrollo, con saltos de línea normalizados a LF, y de la instantánea documental comprimida. La verificación es offline, sin recuperación ni generación.

## Distribución v1 (dev/regresión)

| Categoría SIN | Respondibles | Evidencia insuficiente |
| --- | ---: | ---: |
| Ley | 8 | 4 |
| Decreto | 8 | 4 |
| Resolución | 8 | 4 |
| Disposición | 8 | 4 |
| Dictamen | 8 | 4 |
| Total | 40 | 20 |

Las preguntas se construyeron leyendo las extracciones publicables de la revisión definitiva y su inventario; las cifras tabulares se seleccionaron exclusivamente de los registros de cotejo visual admitidos por el cierre del corpus. Las respuestas mínimas son anotaciones documentales, con ubicación, páginas físicas y URL; las celdas indican fila, columna y valor. Las fechas se acotan al acto o versión consultados. En los casos de insuficiencia se identifica el documento o dato concreto faltante y se registra evidencia contextual que permite distinguir una autorización, obligación o previsión de su ejecución efectiva. Se incluyen también consultas ambiguas que requieren precisar el supuesto y consultas que remiten a una versión normativa cuyo texto íntegro falta.

## Protocolo de anotación y uso

1. Ejecutar `python -X utf8 scripts/verificar_bancos_evaluacion_sin.py` desde la raíz. Comprobar hashes, recuentos, disjunción respecto de los bancos históricos y referencias a la instantánea. Estos controles validan las anotaciones, no miden el sistema.
2. Los bancos históricos y los tres bancos híbridos de ajuste, candidatos y evaluación anteriores pertenecen al desarrollo. El [registro de desarrollo](../datos/registro-evaluacion-desarrollo-sin.json) identifica las 80 regresiones respondibles y 13 registros históricos de evidencia insuficiente, junto con sus reanotaciones por cambio de extracción, procedencia y reservas. Los casos históricos conservan su clasificación original.
3. Para evaluar una configuración congelada se usan las 80 regresiones históricas, las 40 preguntas respondibles de v2 y las 20 insuficiencias nuevas de v3. Los tres bancos son dev/regresión. Los resultados se registran por caso, familia y habilidad. Al estar publicados, estos casos son comparaciones expuestas: no deben usarse como holdout ciego para afirmar una mejora no vista.
4. En cada respondible se exige evidencia de todas las referencias necesarias en los primeros cinco pasajes, admitiendo anclas equivalentes solo si sostienen exactamente la misma afirmación y procedencia. Para las tablas se comprueba conjuntamente valor, fila, columna, documento y página. Una respuesta completa requiere todas las afirmaciones mínimas, sin afirmaciones materiales carentes de respaldo. Una respuesta parcial identifica tanto lo confirmado como lo que falta.
5. En casos insuficientes se exige que la respuesta identifique el faltante anotado de manera específica y que evite inventar el dato solicitado. La abstención correcta puede acompañarse de contexto sustentado; se registran separadamente las respuestas parciales, las abstenciones puras, las falsas abstenciones y las respuestas sin respaldo. Los objetivos de referencia son 34/40 respondibles con evidencia completa dentro de cinco pasajes, al menos 19/20 decisiones de insuficiencia correctas y 80/80 regresiones. Un caso histórico cuyo ancla fue enmascarada conserva su esperado y se informa como falla si la evidencia no se recupera.
6. Se registra por caso pregunta, revisión, configuración, pasajes y posiciones, respuesta, afirmaciones y citas, juicio de completitud, exactitud y respaldo de cada afirmación, error temporal o de cifra cuando corresponda, faltante, latencia y tokens/costo. Se agregan resultados por categoría y habilidad, latencia p50/p95 y errores. Se conservan salidas brutas y decisiones del evaluador con el hash del banco.

No se ejecutaron consultas contra el buscador ni contra el generador al construir los bancos v1, v2 y las insuficiencias v3. La anotación se basa en la instantánea documental cerrada previamente; la evaluación de recuperación y de respuesta corresponde a tickets posteriores.

## Revisión derivada del ticket #5

La [publicación suplementaria](../recuperacion-semantica-sin.md) conserva la revisión documental usada para anotar el banco v1 y agrega dos pasajes cotejados del mismo inventario bajo el alias `sin_portafolio_recuperacion` (revisión `fc6504b8a67a5cc9311bce2c`). Si se utiliza para la evaluación, registrar esa revisión efectiva junto a la revisión base y las huellas congeladas. Las consultas y sus anotaciones se mantienen fijadas; no se emplearon para el ajuste de recuperación.

## Evaluación v2 (dev/regresión)

El banco inicial se utilizó una vez y sus resultados quedaron publicados en `docs/datos/`. Para medir una nueva configuración se congeló el 18 de diciembre de 2026 [un segundo banco](banco-final-v2.json) con 40 respondibles y 20 insuficiencias (8 y 4 en cada categoría). Se mantiene el mismo corpus y el presupuesto de cinco pasajes. Las preguntas se redactaron a partir de páginas de la instantánea documental seleccionadas con una semilla fija, priorizando páginas ajenas a las anclas previas. DeepSeek Flash asistió en la formulación y la selección se cotejó contra la transcripción y los registros de celdas admitidas. Se incorporaron consultas comparativas, de texto jurídico, cifras cotejadas y ausencia de constancia de ejecución. No se ejecutó la recuperación durante su construcción.

El [manifiesto v2](manifiesto-v2.json) fija las huellas del banco nuevo, el anterior y la instantánea. Verificar mediante:

```powershell
python -X utf8 scripts/verificar_bancos_evaluacion_sin.py --version 2
```

La evaluación de la configuración v2 se ejecutó con `scripts/evaluar_respuestas_sin.py --final --version-banco 2`. El banco v2 quedó expuesto al publicarse sus resultados; cualquier medición posterior allí es una comparación sobre un conjunto ya expuesto. Las mejoras deben seleccionarse con los 121 casos de desarrollo y las 80 regresiones, o con casos nuevos no publicados.

## Evaluación de abstención v3 (dev/regresión)

Tras la evaluación v2, que alcanzó 34/40 respondibles en top 5, se congelaron [20 nuevas insuficiencias](banco-final-v3.json), cuatro por categoría SIN, con preguntas sobre ejecución efectiva, identificación de actos y supuestos individuales o tributarios incompletos. Sus anclas contextuales se cotejaron contra la instantánea documental sin consultar el buscador y sin ejecutar generación. El [manifiesto v3](manifiesto-v3.json) fija el nuevo banco y las huellas de los dos anteriores.

La recuperación permanece fijada en la configuración v2. El evaluador v3 incluye las 80 regresiones históricas, las 40 preguntas respondibles v2 como comparación ya expuesta y las 20 insuficiencias independientes. Se informan por separado la recuperación sobre ese conjunto fijo y las abstenciones nuevas. Una repetición de v2 es una comparación expuesta en ambos grupos.

```powershell
python -X utf8 scripts/verificar_bancos_evaluacion_sin.py --version 3
python -X utf8 scripts/evaluar_respuestas_sin.py --final --version-banco 3 --output .data/cierre-sin/evaluacion-final-v3.json
```

En el entorno local con el stack Compose levantado, la forma reproducible en un comando es `python -X utf8 scripts/evaluar_final_compose_sin.py` (ver [operación](../operacion-sin.md)).
