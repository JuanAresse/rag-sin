# Operación del RAG del SIN

## Arranque

Con Docker Desktop o Docker Engine y Compose v2.17 o posterior activos:

1. Desde un clon nuevo, copiar `.env.example` a `.env` (`Copy-Item .env.example .env` en PowerShell o `cp .env.example .env` en una shell Unix). Configurar `DEEPSEEK_API_KEY` en el archivo local ignorado por Git.
2. Ejecutar `docker compose up --build -d`.
3. Revisar `docker compose logs -f index`. El inicializador reconstruye la revisión cerrada con los scripts de publicación existentes, conserva el caché y comprueba la revisión derivada. Puede tardar varios minutos.
4. Ejecutar `docker compose ps` y consultar `http://localhost:8080/salud`.
5. Abrir `http://localhost:8080` y consultar el inventario. Deben aparecer 61 documentos.

Los volúmenes conservan el índice Qdrant, el índice local de preparación y el modelo MiniLM. Para detener los servicios, ejecutar `docker compose stop`.

## Observabilidad y entrega

`docker compose logs -f api` muestra eventos JSON de arranque, recuperación, generación y consulta con duraciones, revisión, errores por clase y consumo de tokens cuando el proveedor lo devuelve. El resultado registra estado y número de pasajes. Las claves y las preguntas no forman parte de estos eventos.

Nginx expone solamente la interfaz, la salud y las consultas en la dirección de loopback `127.0.0.1`. Configura límites por dirección IP (5 consultas/minuto con ráfaga de 2), globales (30/minuto con ráfaga de 5), y cuatro consultas concurrentes. Superar el límite devuelve HTTP 429. FastAPI y Qdrant permanecen en la red interna de Compose. El puerto local se puede cambiar con `SIN_PORT`.

GitHub Actions comprueba pruebas, sintaxis de JavaScript, configuración Compose, construcción de imagen, arranque HTTP local e inventario real de 61 documentos a través del gateway. El flujo manual Release image permite distribuir una imagen etiquetada con el SHA del commit en GHCR. El despliegue local se construye con `docker compose build` y se inicia con `docker compose up -d`; las credenciales permanecen en el entorno local.

## Evaluación final

La configuración de entrega usa la revisión física `sin_judicial_fc6504b8a67a5cc9311bce2c`, MiniLM multilingüe, DeepSeek Flash sin razonamiento, recuperación multietapa y un máximo de cinco pasajes. El evaluador comprueba el banco y registra el commit limpio, sus huellas, el modelo, la revisión y resultados por categoría y habilidad.

El evaluador se ejecuta desde un checkout de desarrollo independiente del arranque de la aplicación. El índice interno de Compose no se expone al host. Para reproducir la medición, preparar el índice local siguiendo [cierre del corpus](cierre-corpus-sin.md#reproducción-de-la-revisión) y [reproducción de recuperación](recuperacion-semantica-sin.md#reproducción). Esos pasos permiten reconstruir la revisión sin nuevas extracciones y replicar el servidor Qdrant de evaluación en `127.0.0.1:6335`. Usar una copia de trabajo dedicada para conservar los informes de publicación generados y dejar limpio el commit del código evaluado.

Con las dependencias Python instaladas, el servidor local de evaluación publicado y la clave del proveedor exportada a la variable de entorno `DEEPSEEK_API_KEY` (el archivo `.env` de Compose solo se carga automáticamente en Compose):

```powershell
$env:HF_HUB_OFFLINE = '1'
python -X utf8 scripts/evaluar_respuestas_sin.py --final --version-banco 3 --url http://127.0.0.1:6335 --workers 8 --output .data/cierre-sin/evaluacion-final-v3.json
```

Ejecutar una sola evaluación por configuración congelada. Si se interrumpe, reanudar usando el mismo archivo, commit y parámetros. Registrar las métricas y publicar los fallos sin usar los casos reservados para ajustar el sistema. Los criterios del ticket #10 son 80/80 regresiones con evidencia completa, 34/40 respondibles finales con evidencia completa entre cinco pasajes y 19/20 insuficiencias correctamente identificadas. El informe también registra la corrección de las respuestas y las citas.

Verificar que la configuración de generación y recuperación, revisión física del índice y presupuesto coincidan con el [informe final](evaluacion-final-v3-sin.md). El objetivo de entrega es el entorno local reproducible de portafolio.
