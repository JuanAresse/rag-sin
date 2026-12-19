# Evaluación final de recuperación y abstención

## Configuración congelada

El código evaluado corresponde a `c7e21c816ca7eac57f769d1cd2af934a54041cee`. La colección física es `sin_judicial_fc6504b8a67a5cc9311bce2c`, 61 PDF, 1.502 páginas procesadas y 4.961 pasajes. La recuperación mantiene MiniLM multilingüe, fusión léxica/densa, filtros, reranking y búsqueda multietapa, con un máximo de cinco pasajes y cuatro búsquedas lógicas. DeepSeek Flash sin razonamiento compone y audita las respuestas.

Se usaron 80 regresiones históricas y las mismas 40 preguntas respondibles del banco v2, ya expuesto, para comprobar que la recuperación se conserva. Las 20 insuficiencias del [banco v3](evaluacion-bancos/README.md) son nuevas e independientes y se congelaron antes de ajustar la generación, con cuatro casos por categoría SIN. El banco v3 tiene SHA-256 `ec429d1143e0a1b1fff9d3f8a478aa985e53ab520db11ab2ab1fcd1a65351774`; las respondibles v2 pertenecen al banco con huella `234944d625c242967c2994eccf93a5a0740c05b7ef2f3544f1b0462894ac0a74`.

## Resultados de aceptación

| Objetivo | Resultado final | Meta |
| --- | ---: | ---: |
| Regresiones recuperadas con evidencia completa top 5 | **80/80** | 80/80 |
| Respondibles v2 con evidencia completa top 5 | **34/40** | 34/40 |
| Insuficiencias v3 correctamente resueltas con respaldo íntegro | **20/20** | 19/20 |

Los 20 casos de insuficiencia consisten en 18 abstenciones puras y dos respuestas parciales con contexto respaldado. Ninguno se contabiliza como falsa abstención. Las cifras de recuperación se obtuvieron por anclas literales, sin equivalencias añadidas, y se verificaron también de manera independiente de la generación en la [prueba de recuperación](datos/verificacion-recuperacion-v3-sin.json), sin llamadas al proveedor.

| Banco | Correctas según auditor | Parciales | Incorrectas |
| --- | ---: | ---: | ---: |
| Regresiones | 79 | 0 | 1 |
| Respondibles v2 | 38 | 2 | 0 |
| Insuficiencias v3 | 20 | 0 | 0 |
| Total | 137 | 2 | 1 |

El criterio adicional de respuestas completas y respaldadas de los respondibles fue 36/40. De los 140 casos, 117 respuestas fueron completas, cuatro parciales y 19 abstenciones. Se registraron 215 afirmaciones de respaldo exacto y cinco parcial; 248 citas exactas, 22 parciales y dos irrelevantes. No hubo discrepancias de procedencia de pasajes ni de correspondencia de las citas con el registro físico. El auditor no marcó errores temporales ni de cifra. Se mantienen los fallos individuales de completitud y respaldo.

| Familia normativa | Respondibles top 5 (v2 expuesto) | Insuficiencias correctas (v3) |
| --- | ---: | ---: |
| Ley | 7/8 | 4/4 |
| Decreto | 7/8 | 4/4 |
| Resolución | 8/8 | 4/4 |
| Disposición | 8/8 | 4/4 |
| Dictamen | 4/8 | 4/4 |

El archivo de resultados completo contiene el desglose por familia y habilidad, además de categoría y banco.

## Costos, latencia y reanudación

La corrida final terminó con los 140 casos auditados y cero errores pendientes. Se registraron 424 llamadas de proveedor, de las cuales 142 no incluyeron información de uso. Los tokens contabilizados fueron 363.271 de generación y 658.424 de auditoría, con USD 0,147073 de costo variable registrado como **piso inferior**: excluye las llamadas que no informaron uso y no es un costo completo. Se conservaron 144 intentos fallidos (17 HTTP 429 de proveedor, 15 HTTP 402 de proveedor, 110 HTTP 502 de la API durante las interrupciones y dos auditorías de esquema inválido).

La corrida se pausó cuando el proveedor aplicó límites y agotó el saldo. Se reanudó tras la recarga con el mismo commit, banco, índice y parámetros de generación. Las reanudaciones priorizaron las insuficiencias, limitaron el transporte a tres llamadas simultáneas y separaron el inicio de peticiones por al menos 0,75 s, sin aumentar el presupuesto de recuperación. Los casos generados se conservaron y las auditorías fallidas se reintentaron sobre la respuesta guardada. La latencia p50/p95 de la API fue 5,634 s/11,934 s en estas condiciones mixtas de carga y reanudación, por lo que no es directamente comparable con una corrida sin límites del proveedor ni se presenta como latencia normal de operación. La corrida v2 en condiciones normales registró 1,299 s/1,801 s, USD 0,118147 y 36/40 respuestas respondibles completas y respaldadas.

## Fallos y límites

- Regresión `ampliada-07`: el pasaje correcto estuvo en la tercera posición, pero la generación omitió reconocer el inciso sobre fletes; la recuperación cumple y la respuesta fue incorrecta.
- `v2-05`: se recuperó texto original y reglamentación de Ley 12.510, pero no la versión y página anotadas.
- `v2-16`: no se recuperó la cláusula de procedimiento supletorio del Decreto 10204/1958; la generación identificó el faltante.
- `v2-50` y `v2-51`: se respondió con la fuente primaria del Decreto 692/09, pero faltaron las anclas literales del dictamen.
- `v2-52` y `v2-53`: las respuestas fueron parciales por faltar evidencia específica de los dictámenes sobre la intervención de la empresa y el origen de la información.
- El identificador inferido de artículo del índice sigue siendo una ayuda de localización; la generación final usa el texto del pasaje, título, página física y referencia local para sustentar afirmaciones. La discrepancia de artículo identificada en la evaluación v2 queda registrada como limitación de segmentación.

Se mantienen los resultados de la [evaluación inicial](evaluacion-final-sin.md), [evaluación v2](evaluacion-final-v2-sin.md) y [ajustes v3 de desarrollo](abstencion-v3-sin.md). Los bancos final v1/v2 permanecen expuestos, y el v3 se utilizó para esta medición congelada.

## Límites de la evidencia

- **No hay holdout ciego final de preguntas respondibles.** El banco v2 se ajustó, se expuso al publicar sus resultados y la corrida v3 reutiliza sus 40 preguntas respondibles como comparación expuesta. El único banco ciego de respondibles (v1) quedó en 31/40 con anclas literales y 33/40 con dos equivalencias documentales frente a la meta de 34/40. Las 20 insuficiencias v3 sí son nuevas e independientes y se congelaron antes de ajustar la generación.
- **20/20 decisiones de insuficiencia correctas** comprende 18 abstenciones puras y dos respuestas parciales con contexto íntegramente respaldado; no son 20 abstenciones puras.
- **El auditor es DeepSeek Flash**, el mismo modelo que genera. La procedencia de pasajes y la correspondencia de cada cita con el registro físico de Qdrant se verifican de forma determinista, pero el respaldo semántico de afirmaciones y citas no tiene validación humana independiente ni acuerdo entre jueces en esta corrida.
- **La corrida v3 fue degradada:** 144 intentos fallidos, 142 llamadas sin información de uso y reanudaciones. La latencia p50/p95 (5,634 s/11,934 s) no es comparable con una corrida normal y el costo registrado (USD 0,147073) es un piso inferior, no un costo completo.
- **Los bancos están publicados** como benchmark abierto en [evaluacion-bancos](evaluacion-bancos/README.md). Sirven para regresión y comparaciones expuestas; cualquier mejora futura requiere casos nuevos no vistos.

## Entrega local y reproducción

La salida [por caso](datos/evaluacion-final-v3-sin.json) incluye respuestas, citas, juicios, huellas, configuración, dependencias, latencias y consumo. Los bancos y sus resultados se publican como benchmark abierto en [evaluacion-bancos](evaluacion-bancos/README.md) y se excluyen de la imagen de ejecución.

Con el commit evaluado, el índice publicado y la clave configurada en el entorno local:

```powershell
$env:HF_HUB_OFFLINE = '1'
python -X utf8 scripts/evaluar_respuestas_sin.py --final --version-banco 3 --url http://127.0.0.1:6335 --workers 8 --output .data/cierre-sin/evaluacion-final-v3.json
```

Este comando sirve para reproducir la configuración y reanudar una corrida interrumpida con su mismo punto de control. Las mediciones posteriores sobre estos mismos casos son comparaciones expuestas. El proyecto de portafolio se entrega como aplicación local reproducible con Docker Compose, conforme al [procedimiento de operación](operacion-sin.md).

La instancia local se reconstruyó con el contenido de los módulos de generación, recuperación y API idéntico al del commit evaluado (comparación SHA-256). El inicializador reutilizó la revisión persistente comprobada. Desde el navegador en `http://localhost:8080` se verificaron los tres recorridos de desarrollo del ticket #10: consulta multinorma sobre el Circuito 38 (tres citas), cifra cotejada de 378.055.109 pesos de la Ley 12.396 en la página física 1 (una cita) y abstención por falta de ejecución de cierre presupuestario. El gateway está enlazado exclusivamente a `127.0.0.1` y los puertos de API e índice permanecen internos. Se conserva [la evidencia de la prueba local](datos/prueba-local-v3-sin.json) y su [demostración grabada](demo-sin.webm).
