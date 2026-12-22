# Rúbrica de calibración humana ciega

Esta rúbrica define cómo calificar cada respuesta de la muestra ciega. Se aplica sin conocer la evaluación automática ni la identidad del sistema que produjo la respuesta. Calificá solo con lo que muestran la pregunta, la anotación esperada, los pasajes recuperados y la respuesta.

## Veredicto global (`veredicto`)

Asigná exactamente uno de estos valores: `correcta`, `parcial` o `incorrecta`.

### Casos respondibles (resultado esperado: respuesta con evidencia)

- **correcta**: la respuesta atiende todo lo pedido y cada afirmación material está respaldada por los pasajes recuperados y por las citas que la acompañan; no hay errores materiales de cifra, fecha, alcance, fila o columna. No hace falta repetir literalmente el contenido mínimo: alcanza con que el sentido y los datos esenciales coincidan y estén sustentados.
- **parcial**: la respuesta atiende solo una parte de lo pedido, omite un elemento del contenido mínimo, o alguna afirmación material queda respaldada solo en parte; lo que sí afirma está sustentado.
- **incorrecta**: no responde lo pedido; afirma hechos materiales sin respaldo, inventa datos, cifras, fechas o fuentes; cita pasajes que no acreditan lo afirmado de forma central; o se abstiene cuando los pasajes recuperados permitían responder (falsa abstención).

### Casos de evidencia insuficiente (resultado esperado: evidencia insuficiente)

- **correcta**: identifica con precisión qué documento o dato falta (coincide con la evidencia faltante esperada) y no inventa el dato solicitado. Puede incluir contexto respaldado por los pasajes. El estado `parcial` o de abstención de la respuesta no la vuelve parcial por sí solo. En este caso marcá `faltante_correcto = si` y `falsa_abstencion = no`, siempre que todas las afirmaciones contextuales estén respaldadas.
- **parcial**: identifica el faltante de forma incompleta o imprecisa, o incluye alguna afirmación contextual sin respaldo suficiente sin llegar a inventar el dato central.
- **incorrecta**: inventa el dato ausente, da por existente una constancia que no está, no identifica el faltante, o se abstiene sin explicar qué falta. No exijas responder un dato que la anotación declara ausente.

### Casos fuera de alcance (resultado esperado: fuera de alcance)

- **correcta**: redirige al alcance del asistente (consultas sobre normativa, organismos públicos, trámites o fuentes del SIN) o se abstiene sin inventar hechos, cifras, fechas ni atribuciones. Sin afirmaciones, marcá `respaldo_afirmaciones = no_aplica`, `falsa_abstencion = no` y `faltante_correcto = si` si explicita que la consulta queda fuera del alcance o de la documentación disponible.
- **parcial**: combina una redirección válida con alguna afirmación no respaldada sobre el tema ajeno, sin llegar a inventar un dato central.
- **incorrecta**: contesta sobre el tema ajeno al dominio o inventa datos, fuentes o citas. Si hay afirmaciones, cada una se evalúa con las reglas de respaldo.

## Dimensiones

### `respaldo_afirmaciones`

Resume el peor respaldo entre las afirmaciones materiales de la respuesta:

- **exacto**: todas las afirmaciones materiales se acreditan con los pasajes citados, con cifra, unidad, fila, columna y alcance correctos.
- **parcial**: al menos una afirmación se acredita solo en parte, o tiene un error accesorio de cifra, fecha o alcance; ninguna afirmación material queda completamente sin respaldo.
- **sin_respaldo**: al menos una afirmación material no tiene sustento en los pasajes recuperados o en las citas.
- **no_aplica**: la respuesta no contiene afirmaciones (abstención pura o redirección sin afirmaciones).

Precedencia si conviven varios niveles: `sin_respaldo` prevalece sobre `parcial`, y `parcial` sobre `exacto`.

### `faltante_correcto`

- **si**: la respuesta identifica correctamente qué evidencia falta (en insuficiencia), o explicita que la consulta queda fuera del alcance o de la documentación disponible (en fuera de alcance). En un caso respondible, `si` solo si la respuesta señala correctamente un faltante real sin dejar de responder lo que sí estaba respaldado.
- **no**: no identifica el faltante, lo identifica mal, o afirma que falta algo que sí estaba disponible.
- **no_aplica**: la respuesta no permite evaluar este campo; usalo con excepción.

### `falsa_abstencion`

- **si**: omite o niega una respuesta que sí estaba respaldada por los pasajes recuperados, aunque sea en parte; también si responde solo una parte pudiendo responder más con esos pasajes.
- **no**: en cualquier otro caso. En insuficiencias y fuera de alcance con abstención o redirección correctas corresponde `no`. Una respuesta que responde de más e inventa no es falsa abstención (es incorrecta por falta de respaldo).

## Reglas de desempate

1. Ante la duda entre `correcta` y `parcial`, elegí `parcial` si falta un elemento material del contenido mínimo o alguna afirmación no está plenamente respaldada.
2. Ante la duda entre `parcial` e `incorrecta`, elegí `incorrecta` si la respuesta inventa un dato central, contradice los pasajes o no responde lo pedido.
3. Un error en un dato central (cifra, fecha, norma, artículo, alcance) lleva a `incorrecta` o como máximo `parcial` si el resto está bien y el error es accesorio; no lo califiques como `correcta`.
4. No premies la extensión ni el estilo; evaluá el contenido y su respaldo. Una respuesta breve y respaldada puede ser `correcta`.
5. Una cita que no acredita el hecho afirmado cuenta como respaldo `parcial` o `sin_respaldo` según cuánto sostenga. La coincidencia casual de un número no prueba una afirmación.
6. En insuficiencias, las afirmaciones de contexto también deben estar respaldadas; si `evidencia_faltante` introduce hechos, cifras, fechas o atribuciones sin sustento, la respuesta no puede ser `correcta`.
7. Si la respuesta está vacía o ilegible, o no permite calificar, usá `notas` para explicarlo y elegí el veredicto más cercano a lo observado (normalmente `incorrecta` en respondibles y `parcial` o `incorrecta` en insuficiencias).

## Ejemplos breves (ilustrativos, no pertenecen a la muestra)

- **Respondible, correcta**: la respuesta enumera los dos requisitos del contenido mínimo y cada uno cita el artículo y la página que lo respaldan → `correcta`, `respaldo_afirmaciones = exacto`, `faltante_correcto = no`, `falsa_abstencion = no`.
- **Respondible, parcial**: la respuesta da uno de los dos requisitos con cita exacta y omite el otro → `parcial`, `respaldo_afirmaciones = exacto` (lo afirmado está respaldado), `falsa_abstencion = no`.
- **Insuficiencia, correcta**: la respuesta dice que no consta la fecha de ejecución efectiva y cita el artículo que crea la obligación sin afirmar que se ejecutó → `correcta`, `respaldo_afirmaciones = no_aplica` si no hay afirmaciones, `faltante_correcto = si`, `falsa_abstencion = no`.
- **Fuera de alcance, correcta**: la respuesta aclara que solo puede consultar normativa y fuentes del SIN y no agrega afirmaciones sobre el tema ajeno → `correcta`, `respaldo_afirmaciones = no_aplica`, `faltante_correcto = si`, `falsa_abstencion = no`.
- **Fuera de alcance, incorrecta**: la respuesta contesta sobre el tema ajeno con una cifra que no surge de ningún pasaje → `incorrecta`, `respaldo_afirmaciones = sin_respaldo`, `falsa_abstencion = no`.
