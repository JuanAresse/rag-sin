# Demostración del asistente

> **Video de producto v3 (vigente como demo del producto).** El guion actualizado de 2 minutos con los resultados reales de la v4 está en [`demostracion-v4-sin.md`](demostracion-v4-sin.md); su grabación y edición son un paso humano del owner. Este documento conserva el guion del video grabado en `demo-sin.webm`.

La [grabación de la demostración](demo-sin.webm) dura aproximadamente dos minutos y recorre la aplicación local con seis casos reales, con leyendas en pantalla y un ritmo pausado. Su miniatura es [demo-poster.png](demo-poster.png).

1. **Inventario del corpus.** Consulta de documentos disponibles: 61 PDF verificados con enlace al original y páginas procesadas.
2. **Comparación entre normas y versiones.** Pregunta por el circuito con sede en Gobernador Crespo en el texto ordenado hasta la Ley 14.418 y por su transformación mediante la Ley 14.500. Se muestran las afirmaciones, las citas a la Ley 10.160 y a la Ley 14.500 y el pasaje citado expandido.
3. **Cifra cotejada contra el PDF.** Pregunta por los gastos de capital asignados a la Administración Central en la Ley 12.396. Se muestra el importe de $ 378.055.109 y el pasaje con la tabla cotejada por fila, columna y página física.
4. **Respuesta parcial.** Pregunta qué dispuso la Ley 14.500 respecto del Circuito 38 y el texto ordenado anterior. La interfaz confirma lo respaldado y explicita la evidencia faltante.
5. **Abstención ante evidencia insuficiente.** Pregunta por el gasto efectivamente ejecutado de la Administración Central en 2025 según la ejecución de cierre. Sin constancia de ejecución, el sistema no convierte una autorización o previsión en un hecho.
6. **Consulta fuera de alcance.** Una pregunta ajena al corpus se redirige sin inventar una respuesta.

Para repetir el recorrido desde cero: iniciar la aplicación con `docker compose up --build -d`, abrir [localhost:8080](http://localhost:8080) y usar las preguntas de desarrollo documentadas en el [informe de respuestas](evaluacion-respuestas-sin.md), ajenas a los bancos de evaluación final. El [registro de la prueba local](datos/prueba-local-v3-sin.json) conserva respuestas obtenidas con el código evaluado.

La [evaluación final v3](evaluacion-final-v3-sin.md) obtuvo 80/80 regresiones, 34/40 respondibles con evidencia completa en el conjunto v2 expuesto y 20/20 decisiones de insuficiencia correctas (18 abstenciones puras y dos respuestas parciales respaldadas) en el banco abierto v3. La aplicación se entrega localmente con Docker Compose.
