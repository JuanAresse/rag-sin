# Video v4 (2 min): recorrido del video publicado

> **Estado: publicado (23/12/2026).** El video v4 está en [`rag-sin-v4-demo-2min.mp4`](rag-sin-v4-demo-2min.mp4) (con [SRT externo](rag-sin-v4-demo-2min.srt) y [portada](rag-sin-v4-poster.png)) y adjunto como asset de la [release v4.0.0](https://github.com/JuanAresse/rag-sin/releases/tag/v4.0.0); el README EN/ES lo enlaza. Reemplaza al guion anterior de motion graphics, descartado por el owner; ese borrador se conserva solo en el historial de Git. El video v3 [`demo-sin.webm`](demo-sin.webm) con su miniatura [`demo-poster.png`](demo-poster.png) se conserva como demo de producto anterior.

## Ficha técnica

- **Archivo:** `docs/rag-sin-v4-demo-2min.mp4` — 12.844.297 bytes; SHA-256 `5C6A23F4CD901B4DB3C9F681DA606842A3AB6590F78F87FD3E88F6B6A195F346`.
- **Duración y formato:** 2:03,88 (123,88 s), 1920 × 1080 (16:9), 30 fps, H.264 High / yuv420p; audio AAC estéreo 48 kHz, 192 kb/s.
- **Audio:** español, voz sintética `es-AR-TomasNeural` (Edge TTS, velocidad +22 %) más música ambiental sintetizada localmente con NumPy; pista con *ducking* bajo la voz.
- **Subtítulos:** español incrustado en una banda negra inferior de 84 px (la app ocupa 1920 × 996) y pista externa [`rag-sin-v4-demo-2min.srt`](rag-sin-v4-demo-2min.srt) de 20 bloques, sincronizada con las marcas de palabra de la síntesis y los tiempos reales de la grabación.
- **Portada:** [`rag-sin-v4-poster.png`](rag-sin-v4-poster.png), fotograma de cierre en la pantalla principal, 1920 × 1080, sin subtítulos.
- **Toma:** captura real de la app con Docker Compose en `http://localhost:8080` (índice `sin_judicial_fc6504b8a67a5cc9311bce2c`: 61 PDFs, 4.961 pasajes, búsqueda híbrida), proveedor real `opencode_go` con la clave del owner cargada en el entorno del contenedor y la interfaz nueva aprobada (opción 3; PR #37, merge `ea8e183`, grabada en el commit `13d4460`). No se usó `SIN_PROVIDER=fake` ni se recrearon pantallas o respuestas.
- **Sin datos sensibles:** no se muestran claves, `.env`, tokens, rutas locales ni PII.

## Recorrido del video

| Inicio | Bloque | Qué se ve |
| --- | --- | --- |
| 0:00 | Inicio | Pantalla principal con la interfaz nueva, sidebar vacía y hover sobre las tres consultas sugeridas. |
| 0:13 | Respuesta con cita — Juzgado de Circuito 38 | Clic en la sugerencia 03: respuesta **RESPUESTA COMPLETA** con la transformación del Juzgado de Circuito Nº 38 (Ley 14.500, art. 1, página 1 del PDF); se expande «Ver pasaje citado» y queda en el historial. |
| 0:32 | Pregunta escrita — Presupuesto 2005 | «Nueva consulta» y pregunta de la Ley 12.396: respuesta **RESPUESTA COMPLETA**, `$ 378.055.109`, con la cita y la tabla cotejada contra el PDF (fila `Administración Central | Gastos de capital | 378.055.109`). |
| 0:51 | Inventario del índice | Clic en la sugerencia 01: «Encontré 61 documentos en el índice actual» con la lista desplazable por tipo (dictámenes, disposiciones, leyes, decretos). |
| 1:06 | Abstención ante evidencia insuficiente | Pregunta escrita por la ejecución efectiva del presupuesto 2025: badge **EVIDENCIA INSUFICIENTE** con el detalle real de qué falta (constancias de ejecución; menciona la Ley 14.385, art. 35, pág. 16 como previsión que no acredita ejecución). |
| 1:23 | Fuera de alcance | Pregunta escrita «¿Cuál es la capital de Francia?»: badge **FUERA DE ALCANCE** y redirección a preguntas sobre la documentación. |
| 1:35 | Historial en la sidebar | Se abren consultas del historial, se elimina la consulta fuera de alcance (el contador baja de 05 a 04) y se inicia «Nueva consulta». |
| 1:48 | Cierre | Vuelta a la pantalla principal con 4 chats en el historial y cierre hablado: 61 PDFs, 4.961 pasajes, citas a la página física del PDF y versión 4.0.0 publicada en el repositorio. |

Las respuestas reales del proveedor pueden variar en redacción y latencia si se repite la corrida; el video muestra la toma registrada el 23/12/2026.

## Producción y verificación

- **Captura:** una toma continua de la ventana de Chrome (Playwright, viewport 1920 × 996, VP9 25 fps) con interacciones reales (clics, escritura carácter por carácter, hover, scroll y apertura de citas) y un indicador de cursor superpuesto; un marcador temporal permitió alinear las escenas y se cubrió en el render final.
- **Render:** `ffmpeg` (libx264 High, CRF 18, preset medium, yuv420p, 30 fps, faststart; audio AAC 192 kb/s), subtítulos con `libass` sobre la banda inferior.
- **Verificación:** `ffprobe` confirma duración `00:02:03.88`, video `h264 (High)` 1920 × 1080 a 30 fps y audio `aac (LC)` 48 kHz estéreo; decodificación completa sin errores; niveles de audio `mean_volume -19,9 dB`, `max_volume -0,9 dB`; SRT UTF-8 con 20 bloques.
- **Límite honesto:** la voz es sintética y no hubo escucha humana de control; conviene revisar pronunciación de siglas y números si se produce otra versión.
