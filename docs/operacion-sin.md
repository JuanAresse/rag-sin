# Operación del RAG del SIN

## Arranque

Con Docker Desktop o Docker Engine y Compose v2 activos:

1. Configurar `DEEPSEEK_API_KEY` como variable de entorno o en un archivo local `.env`.
2. Ejecutar `docker compose up --build -d`.
3. Revisar `docker compose logs -f index`. El inicializador reconstruye la revisión cerrada con los scripts de publicación existentes, conserva el caché y comprueba la revisión derivada. Puede tardar varios minutos.
4. Ejecutar `docker compose ps` y consultar `http://localhost:8080/salud`.
5. Abrir `http://localhost:8080` y consultar el inventario. Deben aparecer 61 documentos.

Los volúmenes conservan el índice Qdrant, el índice local de preparación y el modelo MiniLM. Para detener los servicios, ejecutar `docker compose stop`.

## Observabilidad y entrega

`docker compose logs -f api` muestra eventos JSON de arranque, recuperación, generación y consulta con duraciones, revisión, errores por clase y consumo de tokens cuando el proveedor lo devuelve. El resultado registra estado y número de pasajes. Las claves y las preguntas no forman parte de estos eventos.

Nginx expone solamente la interfaz, la salud y las consultas. Configura límites por dirección IP (5 consultas/minuto con ráfaga de 2), globales (30/minuto con ráfaga de 5), y cuatro consultas concurrentes. Superar el límite devuelve HTTP 429. Cuando se use un proxy externo, su configuración debe conservar la identificación de clientes y terminación TLS. El índice no publica puertos al host.

GitHub Actions comprueba pruebas, sintaxis de JavaScript, configuración Compose, construcción de imagen, arranque HTTP e inventario real de 61 documentos a través del gateway. El flujo manual Release image publica una imagen etiquetada con el SHA del commit en GHCR. La revisión aprobada también se puede construir con `docker compose build` y desplegar con `docker compose up -d`; las credenciales se configuran en el entorno del servidor.

## Evaluación final

La configuración de entrega usa la revisión física `sin_judicial_fc6504b8a67a5cc9311bce2c`, MiniLM multilingüe, DeepSeek Flash sin razonamiento, recuperación multietapa y un máximo de cinco pasajes. El evaluador comprueba el banco y registra el commit limpio, sus huellas, el modelo, la revisión y resultados por categoría y habilidad.

Con el índice local publicado y la variable del proveedor configurada:

```powershell
$env:HF_HUB_OFFLINE = '1'
python -X utf8 scripts/evaluar_respuestas_sin.py --final --version-banco 3 --workers 4 --output .data/cierre-sin/evaluacion-final-v3.json
```

Ejecutar una sola evaluación por configuración congelada. Si se interrumpe, reanudar usando el mismo archivo, commit y parámetros. Registrar las métricas y publicar los fallos sin usar los casos reservados para ajustar el sistema. Los criterios del ticket #10 son 80/80 regresiones con evidencia completa, 34/40 respondibles finales con evidencia completa entre cinco pasajes y 19/20 insuficiencias correctamente identificadas. El informe también registra la corrección de las respuestas y las citas.

La publicación de la instancia requiere la plataforma de alojamiento, sus credenciales y TLS. Verificar que el commit, revisión física y configuración coincidan con el informe de evaluación.
