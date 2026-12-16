# Primera tanda de ampliación del SIN

La tanda reúne 203 páginas de ocho adjuntos oficiales. Abarca gobernanza de datos y acceso a la información, contrataciones provinciales y el régimen de retenciones y percepciones. Incluye las páginas físicas 197 a 229 del anexo de la Resolución 0036/2026. Los demás adjuntos seleccionados se procesaron completos.

El manifiesto conserva cada ficha del SIN, el enlace y SHA-256 del adjunto, y el rango de páginas. La colección de validación reúne esta tanda y los lotes anteriores, con 45 PDF y 550 páginas. El banco se fijó sobre los originales antes de consultar el RAG.

- [Manifiesto de la tanda](datos/lote-sin-tanda-01.json)
- [Banco de trece consultas](datos/evaluacion-sin-tanda-01.json)

## Resultado

Después de los ajustes, el ranking encontró toda la evidencia esperada entre los primeros cinco pasajes en las 10 preguntas respondibles. La fusión simple alcanzó 8 de 10. Los bancos anteriores conservaron la evidencia esperada en sus 43 preguntas respondibles (16 judiciales, 10 presupuestarias y 17 del lote ampliado). Las tres consultas con evidencia insuficiente se abstuvieron y señalaron la fuente o el dato faltante. Se cotejó la procedencia de las 22 citas emitidas con el adjunto, la huella y la página física.

La pregunta cruzada recuperó el artículo del decreto y la conclusión del dictamen en las posiciones uno y dos. La consulta por los documentos de una cláusula siguió el flujo normativo y citó la página 10 del pliego. La distinción entre cláusulas y listas del inventario también quedó cubierta por pruebas.

El texto público de una abstención elimina las referencias internas entre paréntesis. Si una referencia aparece en línea, la API indica la fuente y página. Los códigos documentales compuestos se conservan. La corrección se verificó con la respuesta original que mostraba `P2` y con pruebas de regresión.

La extracción registró 385.284 tokens y la reanudación reutilizó las 203 páginas sin llamadas al proveedor. La última corrida de consultas reutilizó doce respuestas y regeneró únicamente la consulta cruzada, con 2.516 tokens nuevos. Pasaron 64 pruebas automatizadas.

## Reanudar y verificar

Desde la raíz del repositorio, la ingesta reutiliza las páginas presentes en la caché. La evaluación local compara la fusión léxica y el ranking actual. Para generar las respuestas, agregar `--generar` y configurar `DEEPSEEK_API_KEY` en el proceso.

~~~powershell
.\.venv\Scripts\python.exe -m rag_sin extraer --manifiesto docs/datos/lote-sin-tanda-01.json
.\.venv\Scripts\python.exe scripts/evaluar_lote_ampliado_sin.py --lote docs/datos/lote-sin-tanda-01.json --banco docs/datos/evaluacion-sin-tanda-01.json --salida .data/sin-tanda-01 --alias sin_tanda_01_validacion
~~~

Los informes de la tanda se guardan en `.data/sin-tanda-01`.
