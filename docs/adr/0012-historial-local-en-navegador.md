# Historial de conversaciones local en el navegador

## Contexto

El rediseño de la interfaz web como chat (ticket #36) pide una barra lateral con historial de consultas para poder retomar conversaciones. El ADR 0006 dejó el servidor acotado a cada solicitud y estableció que un historial de conversaciones requeriría definir un almacén, su retención y su política de respaldo en un ADR nuevo. La interfaz también se publica como demo read-only sin autenticación ni multiusuario.

## Decisión

- **Almacenamiento solo en el navegador:** la interfaz guarda hasta **30 conversaciones** (pregunta, respuesta, estados de error y marcas de tiempo de los mensajes) en `window.localStorage`, bajo la clave `rag-sin-chat-history-v1`. No hay endpoint, base de datos ni estado de conversación en el servidor; `POST /consultas` sigue siendo independiente por solicitud.
- **Retención y control del usuario:** las conversaciones se ordenan de la más nueva a la más vieja; el usuario puede abrir cualquiera, eliminarla con el botón × o iniciar una nueva. Al superar 30, se descartan las más viejas en memoria y en el almacenamiento. Borrar los datos del sitio en el navegador elimina todo el historial.
- **Aislamiento y robustez:** el historial es por navegador y por origen (no se sincroniza entre dispositivos ni usuarios). Un evento `storage` sincroniza cambios entre pestañas (incluido `localStorage.clear()`, que llega con clave nula); cada alta, actualización o eliminación relee el almacenamiento y aplica el cambio sobre la versión más reciente, con ids estables por mensaje, sin pisar conversaciones o mensajes de otra pestaña. Las consultas en curso se registran con su id de mensaje y vencimiento de 180 s para que otra pestaña no las marque como interrumpidas mientras siguen activas; al cerrar o recargar la pestaña se convierten en consultas interrumpidas. Si `localStorage` no está disponible o falla la cuota, el historial vive solo en la pestaña actual.
- **Privacidad:** el historial no sale del navegador, pero las preguntas y pasajes recuperados se siguen enviando al proveedor para generar la respuesta. La advertencia de no ingresar datos sensibles o personales aplica también al historial local, que puede quedar legible en un dispositivo compartido hasta que se elimine o se borren los datos del sitio. Los logs de la API no incluyen pregunta, pasajes ni respuesta por defecto.

## Alternativas consideradas

- **PostgreSQL/SQLite/Redis en el servidor:** descartado. Agregaría un servicio o archivo a operar, respaldar y limpiar, y exigiría cuentas o identificadores de usuario para separar historiales; contradice el alcance read-only sin autenticación y el ADR 0006.
- **Historial solo en memoria de la pestaña:** más simple, pero el owner pidió explícitamente que las consultas se conserven al recargar y se puedan retomar desde la sidebar.
- **Historial en la URL o en el servidor con sesiones anónimas:** la URL no permite listar varias conversaciones y las sesiones anónimas en servidor reintroducen estado persistente y retención de datos de usuarios.

## Consecuencias

- El servidor sigue sin estado de conversación: ADR 0006 continúa vigente para API, MCP y despliegue; este ADR solo acota el alcance del historial local de la interfaz.
- El historial no está disponible en otro navegador/dispositivo ni sobrevive a borrar datos del sitio; no tiene respaldo. Es un trade-off aceptado para mantener el despliegue simple, gratuito y sin cuentas.
- La demo read-only y el glosario se actualizan para distinguir “sin estado persistente en servidor” del historial local acotado en el navegador.
- No cambia el contrato de la API ni la configuración de despliegue.
