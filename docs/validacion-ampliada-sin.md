# Validación ampliada del SIN

El lote nuevo tiene 181 páginas de 28 PDF oficiales. Incluye 92 páginas de decretos, 32 de resoluciones, 31 de disposiciones y 26 de dictámenes. Se conservaron las fichas, los enlaces de cada adjunto y las huellas SHA-256. Las disposiciones con más de un adjunto tienen un identificador de documento por PDF.

La colección de evaluación reúne el lote nuevo y los dos pilotos anteriores, con 37 PDF y 347 páginas. Usa un almacenamiento local separado. DeepSeek Flash extrajo el lote nuevo. La reanudación reutilizó las 181 páginas sin llamadas al proveedor.

- [Manifiesto del lote](datos/lote-validacion-ampliada-sin.json)
- [Banco de 20 preguntas](datos/evaluacion-validacion-ampliada-sin.json)

## Controles

Se cotejan documento, página física y ancla textual entre los cinco primeros pasajes. Cuando una página se divide en varios pasajes, las anclas pueden quedar repartidas entre fragmentos de esa misma página. La auditoría comprueba además si las afirmaciones y citas respaldan la respuesta mínima. El banco incluye tres preguntas que requieren un acto o constancia ausente, como la fecha efectiva de firma de un contrato.

La primera corrida reveló que el buscador perdía adjuntos y conclusiones y que el segmentador omitía encabezados con el ordinal `º`. Se corrigieron la lectura de ordinales y las búsquedas por número de norma, año y versión consolidada. Las correcciones del banco documentan los cambios de ancla motivados por el cotejo de los originales. La reindexación usa el caché guardado.

## Resultado

| Verificación | Resultado |
| --- | --- |
| Anclas literales entre los cinco primeros pasajes, fusión simple | 13 de 17 |
| Anclas literales entre los cinco primeros pasajes, ranking actual | 16 de 17 |
| Evidencia suficiente dentro de los cinco primeros, tras cotejo manual | 17 de 17 |
| Consultas que identificaron la evidencia faltante | 3 de 3 |
| Evidencia completa de las preguntas respondibles de los pilotos anteriores | 26 de 26 |
| Procedencia comprobada de las citas emitidas | 35 citas |

El caso que falta en el cotejo literal cita el encabezado de la página 1 del Decreto 10.204/1958, que identifica el reglamento aprobado. La revisión independiente confirmó que ese encabezado respalda la respuesta. En el comodato de Vera se verificaron destino y plazo en dos adjuntos, y el acto citado también acredita su gratuidad. La respuesta sobre el acta de transferencia identificó correctamente la constancia faltante e incluyó un identificador interno en el texto.

La ingesta registró 324.184 tokens, incluidas llamadas con reintentos que informaron uso. Las dos corridas de consultas registraron 49.370 y 43.348 tokens nuevos. El índice de prueba contiene 1.174 pasajes y la batería automatizada pasó 56 pruebas.

## Repetir

Desde la raíz del repositorio, el comando de extracción usa el manifiesto y completa la caché. La evaluación local compara el ranking con la fusión léxica simple sobre la misma colección. El argumento `--generar` ejecuta las respuestas con DeepSeek Flash y requiere `DEEPSEEK_API_KEY` en el proceso.

~~~powershell
.\.venv\Scripts\python.exe -m rag_sin extraer --manifiesto docs/datos/lote-validacion-ampliada-sin.json
.\.venv\Scripts\python.exe scripts/evaluar_lote_ampliado_sin.py
~~~
