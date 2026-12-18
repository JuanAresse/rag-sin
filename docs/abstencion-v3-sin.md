# Ajuste de abstención v3

El ticket #10 conserva la recuperación de la configuración v2 (80/80 regresiones y 34/40 respondibles con evidencia completa en cinco pasajes). Se trabaja exclusivamente sobre la composición de respuestas y la verificación de insuficiencias, sin cambiar el corpus, los vectores, el ranking, los filtros o el presupuesto de búsqueda.

## Cambios

- DeepSeek recibe el título documental, página física, texto y referencia local del pasaje. No recibe el identificador técnico de la ficha/PDF ni el artículo inferido por segmentación. La cita pública conserva su procedencia exacta en el índice.
- El generador comprueba los supuestos de la pregunta antes de afirmarlos. Separa hechos de ejecución de sus autorizaciones, evita presentar ejemplos tributarios no solicitados cuando falta individualizar el supuesto y requiere el acto o dato específico que permita resolverlo.
- El estado parcial contiene aspectos de la pregunta realmente acreditados y el faltante se registra separadamente. En auditoría se aplica la misma regla de evidencia: un faltante concreto correctamente identificado con contexto íntegramente respaldado cuenta como correcto aunque el estado de la API sea parcial. Un contexto sin respaldo sigue penalizado.
- Si la consulta general sobre la alícuota aplicable de Ingresos Brutos requiere individualizar la actividad o régimen y el generador devuelve una respuesta parcial, la API presenta la abstención con esos parámetros faltantes y la norma del período; conserva todos los pasajes originales. Las consultas de alícuota básica o actividad especificada conservan su flujo.
- El auditor comprueba también los hechos materiales del texto de evidencia faltante. El recuento estricto excluye falsas abstenciones incluso ante un juicio contradictorio del auditor.

## Desarrollo

Con la primera variante de generación se recorrieron los 134 casos de desarrollo. La recuperación conservó las 80 regresiones y 117/121 respondibles con evidencia completa. Se detectó una respuesta tributaria que identificaba el faltante pero ofrecía ejemplos que no acreditaban el supuesto de la consulta. Tras acotar esa instrucción se repitieron solamente las 13 insuficiencias históricas de desarrollo.

La [prueba definitiva de desarrollo](datos/evaluacion-abstencion-v3-desarrollo.json), con las verificaciones de auditoría y de supuesto tributario, obtuvo **13/13 insuficiencias correctas con contexto íntegramente respaldado**: 12 abstenciones puras y una respuesta parcial. No hubo auditorías inválidas. P95 de API 8,839 s y costo variable registrado USD 0,00784. Se congeló previamente el banco v3 de 20 insuficiencias nuevas; ninguna se consultó durante los cambios.

La evaluación final v3 mantiene las 40 preguntas respondibles de v2 como comparación expuesta y ejecuta las 20 nuevas insuficiencias reservadas. Se conserva el informe v2; no se altera su clasificación ni sus casos.
