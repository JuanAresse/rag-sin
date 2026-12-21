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

GitHub Actions comprueba cobertura y calidad (`ruff`, `mypy`, suite con piso de 80 % de cobertura), sintaxis de JavaScript, configuración Compose (incluido el perfil de evaluación), construcción de imagen, arranque HTTP local e inventario real de 61 documentos a través del gateway. El flujo manual Release image distribuye una imagen etiquetada con el SHA del commit en GHCR. La imagen de ejecución corre como usuario no root, fija las imágenes base por digest y no incluye pruebas ni bancos de evaluación. El despliegue local se construye con `docker compose build` y se inicia con `docker compose up -d`; las credenciales permanecen en el entorno local.

## Evaluación final

La configuración de entrega usa la revisión física `sin_judicial_fc6504b8a67a5cc9311bce2c`, MiniLM multilingüe, DeepSeek Flash sin razonamiento, recuperación multietapa y un máximo de cinco pasajes. Los bancos v1, v2 y v3 son el benchmark abierto de dev/regresión, no un holdout ciego; los informes históricos no se reescriben. El evaluador comprueba los bancos abiertos y registra el commit limpio, sus huellas, el modelo, la revisión y resultados por categoría y habilidad. Los límites de la evidencia están en el [informe final v3](evaluacion-final-v3-sin.md) y en el [resumen en inglés](en/evaluation.md).

Las tablas publicadas se generan desde el JSON de resultados con `rag_sin.reporte` (resumen global, por grupo, por categoría SIN, por resultado esperado y por habilidad; N, aciertos, proporción e IC 95 % de Wilson con `rag_sin.estadistica`). El generador etiqueta `final` como `dev`, `regresion` como `regresion` e `insuficiencia` como `dev (insuficiencia)`. Para no romper la reanudación de JSON históricos, el evaluador conserva los códigos originales en `casos[].banco` y escribe `por_banco` con las etiquetas nuevas.

### Un comando con el perfil Compose

Con Docker, Python y un `.env` local con `DEEPSEEK_API_KEY`:

```powershell
python -X utf8 scripts/evaluar_final_compose_sin.py
```

El lanzador exige un árbol Git limpio, construye la imagen, inicia Qdrant y la tarea de inicialización del índice si hace falta, ejecuta el evaluador v3 dentro del perfil `eval` contra la red interna de Compose y deja la salida en `.data/cierre-sin/evaluacion-final-v3.json`. Los bancos y el repositorio se montan en solo lectura de datos para que la corrida use la copia exacta del checkout. La evaluación genera respuestas y auditorías reales contra DeepSeek, por lo que consume saldo del proveedor. El servicio `eval` no se inicia con `docker compose up` normal.

### Reproducción manual heredada

El evaluador también puede ejecutarse desde un checkout de desarrollo independiente del arranque de la aplicación. El índice interno de Compose no se expone al host. Para reproducir la medición, preparar el índice local siguiendo [cierre del corpus](cierre-corpus-sin.md#reproducción-de-la-revisión) y [reproducción de recuperación](recuperacion-semantica-sin.md#reproducción). Esos pasos permiten reconstruir la revisión sin nuevas extracciones y replicar el servidor Qdrant de evaluación en `127.0.0.1:6335`. Usar una copia de trabajo dedicada para conservar los informes de publicación generados y dejar limpio el commit del código evaluado.

Con las dependencias Python instaladas, el servidor local de evaluación publicado y la clave del proveedor exportada a la variable de entorno `DEEPSEEK_API_KEY` (el archivo `.env` de Compose solo se carga automáticamente en Compose):

```powershell
$env:HF_HUB_OFFLINE = '1'
python -X utf8 scripts/evaluar_respuestas_sin.py --final --version-banco 3 --url http://127.0.0.1:6335 --workers 8 --output .data/cierre-sin/evaluacion-final-v3.json
```

Ejecutar una sola evaluación por configuración congelada. Si se interrumpe, reanudar usando el mismo archivo, commit y parámetros. Registrar las métricas y publicar los fallos sin usar los casos abiertos para ajustar el sistema como si fueran un holdout ciego. Los criterios del ticket #10 son 80/80 regresiones con evidencia completa, 34/40 respondibles finales con evidencia completa entre cinco pasajes y 19/20 insuficiencias correctamente identificadas. El informe también registra la corrección de las respuestas y las citas.

Verificar que la configuración de generación y recuperación, revisión física del índice y presupuesto coincidan con el [informe final](evaluacion-final-v3-sin.md). El objetivo de entrega es el entorno local reproducible de portafolio.
