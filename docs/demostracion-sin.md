# Demostración del asistente

Duración sugerida: tres minutos. Iniciar la aplicación con `docker compose up --build -d`, abrir [localhost:8080](http://localhost:8080) y usar preguntas de desarrollo documentadas en el [informe de respuestas](evaluacion-respuestas-sin.md), ajenas a los bancos de evaluación final.

1. Mostrar el inventario y los PDF disponibles.
2. Consultar los gastos de capital presupuestados para Administración Central en la Ley 12.396 de 2005. Abrir la cita a la página física 1 y comprobar el importe cotejado de 378.055.109 pesos, su fila y columna.
3. Consultar qué dispuso la Ley 14.500 respecto del Circuito 38 y el texto ordenado anterior. Mostrar la relación normativa y las citas.
4. Preguntar por la ejecución efectiva de cierre presupuestario. Mostrar cómo se identifica el dato faltante y se distingue de una autorización o previsión.

La recuperación avanzada combina varios métodos con cinco pasajes. El informe de evaluación conserva los casos recuperados y los fallos de generación y respaldo. La medición final registra p50 5,634 s, p95 11,934 s y USD 0,147073 contabilizados durante una corrida con límites del proveedor y reanudaciones; estas condiciones se detallan en el informe.

La [grabación de la demostración](demo-sin.webm) muestra las tres consultas reales en la aplicación local con el código evaluado, dos respuestas completas con tres citas y una cita, respectivamente, y una abstención con la evidencia de ejecución faltante. Los enlaces a cada PDF indican la página física y permiten expandir el pasaje recuperado. El [registro de la prueba](datos/prueba-local-v3-sin.json) conserva las respuestas obtenidas.

La [evaluación final v3](evaluacion-final-v3-sin.md) obtuvo 80/80 regresiones, 34/40 respondibles con evidencia completa en el conjunto v2 expuesto y 20/20 decisiones de insuficiencia correctas (18 abstenciones puras y dos respuestas parciales respaldadas) en el banco abierto v3. La aplicación se entrega localmente con Docker Compose.
