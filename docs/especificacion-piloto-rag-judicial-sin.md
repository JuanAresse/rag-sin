# Especificación de la primera entrega del RAG judicial del SIN

## Problema

El piloto de normativa judicial ya cuenta con seis PDF verificados y un banco de preguntas, pero todavía falta un servicio que convierta esas fuentes en evidencia recuperable y responda con citas comprobables. La primera entrega debe demostrar el recorrido completo con el lote acotado antes de ampliar el corpus.

## Solución

Procesar las 138 páginas físicas del manifiesto con DeepSeek Flash, conservar la procedencia de cada extracción, indexar artículos e incisos en Qdrant y exponer una consulta en FastAPI. La respuesta puede ser completa, parcial o una abstención. El servicio debe identificar la evidencia faltante cuando la solicitud exceda lo que el corpus permite sostener.

El manifiesto contiene el alcance acordado y las huellas de los archivos. El banco de evaluación fija las preguntas, las referencias requeridas y los casos con información insuficiente antes de indexar.

- [Manifiesto de fuentes](datos/lote-piloto-organizacion-judicial-sin.json)
- [Banco de evaluación](datos/evaluacion-piloto-organizacion-judicial-sin.json)

## Historias de usuario

1. Como operador, quiero cargar el lote fijado y detectar un PDF distinto del verificado.
2. Como operador, quiero reanudar una ingesta interrumpida desde la última página persistida.
3. Como operador, quiero corregir una extracción fallida sin repetir las llamadas de las páginas válidas.
4. Como operador, quiero conocer cuántas páginas se completaron, cuáles quedaron pendientes y qué consumió la extracción.
5. Como evaluador, quiero reconstruir de qué adjunto, revisión observada y página salió cada pasaje.
6. Como consultante, quiero ubicar una ley, un artículo o un inciso por su identificador.
7. Como consultante, quiero encontrar el mismo pasaje si hago la pregunta con otras palabras.
8. Como consultante, quiero comparar los textos publicados en fechas distintas y ver qué fuente respalda cada versión.
9. Como consultante, quiero distinguir lo que una ley dispone de una puesta en funcionamiento documentada.
10. Como consultante, quiero abrir el PDF en la página citada y comprobar la respuesta.
11. Como consultante, quiero obtener una respuesta parcial cuando solo parte de mi consulta tenga evidencia.
12. Como consultante, quiero que se me indique la fuente que falta cuando el corpus no alcanza.
13. Como evaluador, quiero repetir las mismas 20 preguntas contra una revisión identificable del índice y comparar los resultados.

## Decisiones de implementación

- El manifiesto fija el lote y permite comprobar PDF, huella, numeración física y fuente. El texto ordenado del Poder Judicial se identifica como una fuente con un límite de actualización declarado. Las modificatorias conservan su propia procedencia y fecha.
- La ingesta funciona como un proceso independiente, con DeepSeek Flash directo y sin razonamiento como configuración inicial medida. El resultado reutilizable se identifica por huella del PDF, página y versión de la configuración de extracción. Un cambio en alguno de esos elementos habilita una extracción nueva.
- Por página se conservan el resultado estructurado, el estado y la procedencia. Los errores recuperables quedan pendientes para reintento. Se registra consumo, latencia y resultado por llamada sin volcar transcripciones completas en la salida operativa del lote.
- Cada pasaje indexado conserva norma, artículo o inciso cuando se puede identificar, página física, enlace, revisión observada y texto de evidencia. Se podrán conservar varias páginas para pasajes que continúan en la siguiente.
- Qdrant combina señales léxicas de palabras y trigramas de caracteres, con prioridad para referencias exactas a norma y artículo. La indexación y la recuperación se calculan localmente sin embeddings generados por un modelo. Se mantiene el criterio de evidencia entre los cinco primeros resultados y se mide sobre el banco acordado.
- FastAPI es la interfaz de la primera entrega. La orquestación de consultas se resuelve con un pipeline explícito en Python (ver [ADR 0005](adr/0005-orquestacion-explicita-de-consultas.md)) para recuperar evidencia, decidir si alcanza y resolver las citas. El contrato devuelve la respuesta, el estado de cobertura y sus referencias.
- La fecha de observación, la fecha de publicación y la entrada en vigor son datos distintos. Las comparaciones temporales se sustentan con los textos publicados. Para afirmar vigencia o puesta en funcionamiento se exige evidencia explícita.
- Las citas provienen de pasajes recuperados y se comprueban contra la referencia persistida. La validación automática comprueba la procedencia. La evaluación con el banco comprueba si cada fuente efectivamente respalda la afirmación.

## Pruebas y aceptación

- Probar desde la ingesta y desde FastAPI, con el menor número de puntos de prueba internos necesario. Usar respuestas controladas de extracción para verificar reintentos y reanudación sin consumir la API.
- Ejecutar una corrida de punta a punta con el manifiesto y conservar el informe por página. Interrumpir y reanudar la ingesta para comprobar que los resultados válidos se reutilizan y que el índice evita duplicados.
- Recuperar todos los pasajes requeridos entre los cinco primeros resultados en al menos 15 de las 16 preguntas respondibles.
- En los cuatro casos de evidencia insuficiente, identificar qué documento o evidencia falta. Verificar que cada afirmación normativa esté respaldada por su cita.
- Conservar para cada evaluación la revisión del índice, las respuestas, las referencias recuperadas y el consumo del lote. Registrar latencia y costo como mediciones del piloto.

## Alcance posterior

La interfaz web, la carga masiva del SIN y las afirmaciones generales sobre vigencia fuera de las fuentes verificadas quedan para etapas posteriores.
