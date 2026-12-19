# Segunda evaluación de recuperación del SIN

## Configuración

La evaluación se congeló en el commit `1bf7e7b54796743e5e21f913288f05d9f6dc7f39`. Se mantuvo la colección física `sin_judicial_fc6504b8a67a5cc9311bce2c` con los 61 documentos y 4.961 pasajes. Se usó MiniLM multilingüe, Qdrant Server 1.16.3, Qdrant Client 1.20.0, DeepSeek Flash sin razonamiento y un presupuesto de cinco pasajes y cuatro búsquedas lógicas.

El [banco v2](evaluacion-bancos/README.md) contiene 40 respondibles y 20 insuficiencias nuevas, de las cinco categorías SIN. Se congeló antes de comparar modificaciones de recuperación sobre las 80 regresiones y 41 casos temáticos de desarrollo. Su huella es `234944d625c242967c2994eccf93a5a0740c05b7ef2f3544f1b0462894ac0a74`. El banco anterior se conserva como referencia expuesta. Ambos bancos quedan publicados como benchmark abierto, por lo que las mediciones posteriores sobre v2 son comparaciones expuestas y no un holdout ciego.

## Resultado

| Métrica | Banco inicial | Configuración v2, banco inicial expuesto | Configuración v2, banco independiente |
| --- | ---: | ---: | ---: |
| Regresiones top 5 | 80/80 | — | 80/80 |
| Respondibles con anclas literales | 31/40 | 31/40 | **34/40** |
| Respondibles con equivalencias documentales | 33/40 | 33/40 | 34/40 sin ajustes de equivalencia |
| Decisión de insuficiencia con faltante correcto según auditor | — | — | 19/20 |
| Abstenciones estrictas, incluido contexto íntegramente respaldado | 19/20 tras revisión | — | 18/20 por auditoría automática |

Se alcanza el objetivo de recuperación acordado de al menos 34 de 40 consultas respondibles con evidencia completa entre los cinco pasajes sobre el banco independiente. En desarrollo, se pasó de 34/41 a 37/41 casos temáticos, conservando las 80 regresiones. El banco anterior no mejoró en puntuación literal y se mantienen las dos equivalencias previamente registradas.

El auditor calificó 133 respuestas correctas, cinco parciales y dos incorrectas. La métrica de respuestas finales completas y respaldadas del evaluador fue 36/40. Hubo 211 afirmaciones exactas y dos parciales, 240 citas exactas, 14 parciales y una irrelevante. Ninguna cita difirió de su registro físico en Qdrant. La latencia API p50/p95 fue 1,299 s/1,801 s. El costo variable registrado fue USD 0,118147, con 328.607 tokens de generación y 626.543 de auditoría. Se reintentaron tres auditorías inválidas, conservando las respuestas originales. La salida terminó sin errores HTTP ni auditorías pendientes.

## Casos de recuperación sin ancla literal

| Caso | Diagnóstico |
| --- | --- |
| v2-05 | Se recuperó el texto original del artículo de Ley 12.510 y su reglamentación, pero faltó la página anotada en la versión posterior. |
| v2-16 | No se recuperó el Decreto 10204/1958 que fija el procedimiento supletorio. |
| v2-50 | Se recuperó la fuente primaria, el artículo 8 del Decreto 692/09, y se respondió correctamente. Faltó el dictamen anotado. |
| v2-51 | Se recuperó el artículo 18 del Decreto 692/09, que exige identificar la información, en lugar de la referencia del dictamen anotado. |
| v2-52 | Se recuperó una página del Dictamen 001/2019 sobre la falta de claridad de la solicitud; faltó su opinión sobre la intervención de la empresa. |
| v2-53 | Se recuperó una de las dos páginas anotadas, con el carácter público de la información, pero faltó la evidencia sobre su origen. |

En v2-50 y v2-51 la fuente normativa primaria sustenta la proposición pedida. Se mantiene el recuento literal conservador de 34/40 sin añadir equivalencias para alcanzar el objetivo.

## Insuficiencias y calidad del contexto

- v2-33 identificó el acto particular de baja de oficio como faltante. El contexto citó el artículo 387 aunque la continuación de página física 211 corresponde al artículo 388, encabezado en la página física 210. El contenido del párrafo y enlace son auténticos; queda un error de atribución del artículo que debe investigarse antes de volver a publicar el índice.
- v2-58 identificó correctamente la constancia de la decisión final y su órgano como faltantes. La cita acredita la opinión del dictamen. El identificador documental empleado en la pregunta fue repetido como si fuese un número de expediente; la página física 1 contiene un número SIE distinto. Se conserva la calificación parcial del auditor.
- El auditor marca 19/20 faltantes correctos; en v2-33 su explicación también reconoce el faltante correcto aunque el campo booleano indique falso. Con criterio estricto de contexto íntegro, se informan 18/20 y no se modifica el banco ni se ajusta el sistema sobre estos casos.

## Resultados y reproducción

- [Comparaciones de desarrollo y cambios](recuperacion-complementaria-v2-sin.md).
- [Evaluación independiente por caso, categoría y habilidad](datos/evaluacion-final-v2-sin.json).
- [Comparación del banco inicial expuesto](datos/comparacion-banco-publicado-v2-sin.json).

Con el commit congelado y el índice publicado, ejecutar `scripts/evaluar_respuestas_sin.py --final --version-banco 2` para la evaluación del banco v2 y `python -m scripts.comparar_recuperacion_banco_publicado_sin --output RUTA` para la comparación de recuperación del banco inicial. Los bancos y resultados se publican como benchmark abierto en [evaluación abierta](evaluacion-bancos/README.md) y `docs/datos/`. No se usaron para seleccionar cambios o medir repetidamente la configuración durante el desarrollo de v2; cualquier repetición posterior es una comparación expuesta.

Al concluir la evaluación v2 se alcanzó el objetivo de recuperación en el banco independiente; la cifra original de 33/40 con equivalencias y el control de contexto de las abstenciones quedaron documentados como limitaciones. La [evaluación final v3](evaluacion-final-v3-sin.md) registra la evaluación posterior de abstención y la entrega local reproducible definida para el portafolio.
