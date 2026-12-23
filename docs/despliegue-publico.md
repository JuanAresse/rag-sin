# Despliegue público de la demo read-only: runbook de activación

> **Estado: deploy-ready, no desplegado ni contratado nada.** Este documento describe cómo activar la demo pública cuando el owner decida hacerlo en el futuro. El ticket #26 entrega la configuración y este runbook; no se creó ningún servidor, dominio, túnel, cuenta ni clave nueva, no se contrató hosting y no se publicó nada. La activación —contratar servidor/dominio, cargar secretos, configurar DNS/TLS y desplegar— la decide y hace el owner al activar (ADR 0005 del programa; publicación con OK del owner según ADR 0004). **Decisión del owner (23/12/2026): no desplegar por ahora; la configuración y este runbook quedan deploy-ready para una activación futura.**

## Deploy-ready vs. activación

| Ya está listo en el repositorio | Queda para la activación (decisión y pasos humanos del owner) |
| --- | --- |
| Modo demo read-only en la API (`SIN_DEMO_MODE=readonly`), apagado por defecto. | Elegir y contratar el servidor/hosting y el dominio (si se usa). |
| Tope de consultas por ventana fija en memoria y tope de tokens de salida por consulta; HTTP 429 con mensaje y `Retry-After`. | Exportar una `OPENCODE_API_KEY` real en el entorno del host (plan OpenCode Go; nunca commitearla). |
| Overlay `compose.public.yaml` con API no root, `read_only`, límites de recursos, sin montar el repositorio y solo el gateway publicando un puerto. | Abrir el puerto público o configurar el proxy inverso con TLS/dominio. |
| `deploy/nginx.public.conf` con límites más estrictos, respuestas 429 y cabeceras de seguridad/CSP. | Verificar el smoke test contra el host real y monitorear consumo/latencia. |
| Tests y validación de Compose en CI; `.env.example` actualizado; este runbook. | Aprobar el presupuesto de cupo OpenCode Go y el período de la demo; decidir cuándo retirarla. |

El objetivo de presupuesto del programa es costo en efectivo USD 0: la demo solo usa `OPENCODE_API_KEY` (plan OpenCode Go) que el owner ya provea en el entorno del host. No se requieren claves pagas nuevas. Sin la clave, el stack local sigue funcionando con `SIN_PROVIDER=fake`; el overlay público fija `SIN_PROVIDER=opencode_go`, por lo que el inventario y las preguntas fuera de alcance funcionan sin clave, pero una consulta normativa que necesite generación devuelve HTTP 502 con un mensaje estable hasta que la clave esté configurada.

## Arquitectura del overlay público

El despliegue público es el `compose.yaml` base más el overlay `compose.public.yaml`:

```sh
docker compose -f compose.yaml -f compose.public.yaml up -d --build
```

Servicios activos por defecto (los perfiles `eval` y `observability` del archivo base no se levantan en este overlay):

| Servicio | Rol | Cambios del overlay |
| --- | --- | --- |
| `qdrant` | Almacén vectorial interno; no publica puertos. | Límites de recursos y `restart: unless-stopped`. |
| `index` | Inicializador de una sola vez que materializa la revisión verificada del corpus en Qdrant. | Límites de recursos; termina y queda detenido. No se reinicia en bucle. |
| `api` | FastAPI en imagen no root (`USER app` del `Dockerfile`). | `SIN_DEMO_MODE=readonly`, topes demo, `SIN_PROVIDER=opencode_go`, modelos por defecto, `SIN_MODEL_TIMEOUT_SEGUNDOS`, `OPENCODE_API_KEY` desde el entorno del host, `read_only: true`, `tmpfs` en `/tmp`, límites y `restart: unless-stopped`. No monta el repositorio. |
| `web` | Gateway nginx con `deploy/nginx.public.conf` montado en solo lectura. | Publica únicamente `SIN_PUBLIC_BIND:SIN_PUBLIC_PORT` (por defecto `0.0.0.0:8080`) hacia el puerto 8080 del contenedor mediante `ports: !override`; reemplaza `deploy/nginx.conf`; `read_only: true`, `tmpfs` para caché/pid, límites y `restart: unless-stopped`. No monta el repositorio. |

Red y exposición:

- `qdrant`, `index` y `api` quedan en la red interna de Compose; no publican puertos al host.
- Solo `web` publica un puerto. El binding base de loopback (`127.0.0.1`) se reemplaza con `!override`; el overlay requiere Compose v2.24 o posterior (el `compose.yaml` base pide v2.17+).
- El nginx público sirve HTTP en el puerto 8080 del contenedor. TLS y dominio, si se usan, se terminan en un proxy inverso delante (Caddy, nginx u otro) o en un túnel como Cloudflare Tunnel.
- Rutas permitidas por `deploy/nginx.public.conf`, iguales que el gateway local: `POST /consultas`, `GET /`, `/web/` y `GET /salud`; el resto responde 404.

### Límites de la demo (dos capas)

| Capa | Límite por defecto | Variable / archivo | Respuesta al exceder |
| --- | --- | --- | --- |
| API: presupuesto de consultas | 200 consultas por ventana fija de 86.400 s (24 h) por proceso | `SIN_DEMO_MAX_CONSULTAS`, `SIN_DEMO_PERIODO_SEGUNDOS` en `compose.public.yaml` | HTTP 429 con `detail: "Se alcanzó el límite de consultas de la demo; probá más tarde."` y cabecera `Retry-After` (segundos restantes de la ventana), sin llamar al proveedor. |
| API: generación acotada | 900 tokens de salida por consulta; timeout HTTP del proveedor 120 s | `SIN_DEMO_MAX_TOKENS_SALIDA`, `SIN_MODEL_TIMEOUT_SEGUNDOS` | Se envía `max_tokens` al proveedor con el tope demo; fuera de demo sigue en 2000. |
| nginx: por IP | 2 r/min con ráfaga 1 | `deploy/nginx.public.conf` (`limit_req_zone ... rate=2r/m`, `burst=1 nodelay`) | HTTP 429 de nginx. |
| nginx: global | 10 r/min con ráfaga 2 | `deploy/nginx.public.conf` (`rate=10r/m`, `burst=2 nodelay`) | HTTP 429 de nginx. |
| nginx: concurrencia | 2 consultas simultáneas | `deploy/nginx.public.conf` (`limit_conn concurrent 2`) | HTTP 429 de nginx. |

Reglas de conteo y alcance del modo demo:

- Cuenta **cada `POST /consultas` válido**: preguntas normativas, de inventario y fuera de alcance consumen 1 consulta. Una solicitud inválida rechazada con HTTP 422 por validación del cuerpo no llega al contador.
- El contador vive en memoria del proceso de la API, es thread-safe, usa ventana fija y se reinicia al cambiar la ventana o al reiniciar/recrear el contenedor. No hay estado persistente ni escrituras: el modo demo no agrega endpoints de escritura ni cambia el contrato de `/consultas`.
- Las consultas fuera de alcance se manejan como hoy (redirección sin inventar) y el inventario funciona sin clave de proveedor.
- Los errores del proveedor siguen siendo mensajes estables (HTTP 502/503 con `detail` acotado, sin trazas ni claves). Las respuestas y los logs JSON no incluyen `OPENCODE_API_KEY`, preguntas ni pasajes.
- Cabeceras de seguridad del gateway público en todas las respuestas: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer` y `Content-Security-Policy` con recursos solo del propio origen (`default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; font-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'`). La página actual no usa estilos ni scripts inline.

## Variables de entorno

| Variable | Default / valor | Dónde se configura |
| --- | --- | --- |
| `SIN_DEMO_MODE` | Vacío u `off` = apagado; `readonly` = demo de solo lectura. Otro valor falla al arrancar con error claro. | Entorno de la API; el overlay público fija `readonly`. |
| `SIN_DEMO_MAX_CONSULTAS` | `200` (entero positivo) | Opcional; el overlay usa el default o el valor del entorno del host. |
| `SIN_DEMO_PERIODO_SEGUNDOS` | `86400` (número positivo de segundos) | Opcional; ventana fija del contador en memoria. |
| `SIN_DEMO_MAX_TOKENS_SALIDA` | `900` (entero positivo) en modo demo; fuera de demo, 2000 | Opcional; se propaga como `max_tokens` de la generación. |
| `SIN_MODEL_TIMEOUT_SEGUNDOS` | `120` (número positivo de segundos) | Opcional; timeout del cliente HTTP del proveedor. Un valor inválido falla al arrancar. |
| `SIN_PUBLIC_BIND` | `0.0.0.0` | Solo overlay público; IP del host donde escucha nginx. Usar `127.0.0.1` si hay proxy inverso en el mismo host. |
| `SIN_PUBLIC_PORT` | `8080` | Solo overlay público; puerto publicado en el host. |
| `OPENCODE_API_KEY` | Sin valor por defecto; se toma del entorno del host | **Solo en el entorno del host** (gestor de secretos, `systemd EnvironmentFile` con permisos 600 o export manual). Nunca en Git, en `compose.public.yaml`, en la imagen ni en el `.env` versionado. |
| `SIN_PROVIDER` | El overlay fija `opencode_go` | No se sobrescribe desde el host para la demo pública. |
| `SIN_GENERATION_MODEL` / `SIN_JUDGE_MODEL` | `deepseek-v4.1-flash` / `claude-haiku-5-5` | Opcionales; el overlay pasa estos defaults. La API solo genera (no usa el juez). |
| `SIN_OPENCODE_SESSION` | `rag-sin-demo-public` en el overlay | Opcional; identificador del header `x-opencode-session`. |

## Requisitos para activar

- Servidor Linux con Docker Engine y el plugin `docker compose` v2.24 o posterior (por `!override`), acceso a `https://opencode.ai` por HTTPS saliente y el repositorio en el commit revisado.
- Puerto público elegido (por defecto TCP 8080) o un proxy inverso/Túnel delante. Si hay dominio: registro DNS y certificado TLS a cargo del proxy (el nginx incluido no configura TLS).
- Capacidad de cómputo acorde a los límites del overlay: 512 MiB para Qdrant, hasta 2 GiB para el inicializador, 1 GiB para la API y 128 MiB para nginx; sumados en el peor caso son unos 3,6 GiB, además de margen para el sistema y la descarga inicial del modelo de embeddings. Para una demo acotada alcanza un host pequeño; la elección y el costo del hosting los define el owner y no se cotizan en este documento.
- `OPENCODE_API_KEY` vigente en el plan OpenCode Go del owner. Sin clave, las respuestas generadas no funcionan (el inventario sí).

## Pasos exactos de activación (con OK del owner)

### 1. Preparar el checkout y el secreto en el host

```sh
git clone https://github.com/JuanAresse/rag-sin.git rag-sin
cd rag-sin
git checkout <commit-revisado>
```

Exportá la clave **solo en el entorno del proceso del host**; no la escribas en `.env` del repositorio ni en `compose.public.yaml`:

```sh
# Opción interactiva: la clave no queda en el historial ni en archivos del repo
read -rsp 'OPENCODE_API_KEY: ' OPENCODE_API_KEY; echo; export OPENCODE_API_KEY

# Opción systemd/gestor de secretos: archivo fuera del repo, root:root 0600
# /etc/rag-sin/public.env con una línea OPENCODE_API_KEY=...
# y en la unidad: EnvironmentFile=/etc/rag-sin/public.env
```

Si querés fijar topes o binding, exportá también `SIN_PUBLIC_BIND`, `SIN_PUBLIC_PORT`, `SIN_DEMO_MAX_CONSULTAS`, `SIN_DEMO_PERIODO_SEGUNDOS`, `SIN_DEMO_MAX_TOKENS_SALIDA` o `SIN_MODEL_TIMEOUT_SEGUNDOS`.

> Seguridad: `docker compose config` resuelve e imprime los valores del entorno, incluida `OPENCODE_API_KEY` si ya está exportada. Validá la configuración **antes** de exportar la clave o redirigí la salida a un archivo temporal privado; no pegues esa salida en issues, logs ni chat.

### 2. Validar la configuración antes de arrancar

```sh
docker compose -f compose.yaml -f compose.public.yaml config --quiet
# Opcional: comprobar que solo web publica el puerto público
docker compose -f compose.yaml -f compose.public.yaml config --format json \
  | python -c "import json,sys; s=json.load(sys.stdin)['services']; print({n: s[n].get('ports') for n in s}); print(s['api']['environment']['SIN_DEMO_MODE'])"
```

Sin variables de clave definidas el comando `config --quiet` también debe terminar sin errores (la clave queda vacía hasta exportarla para el arranque).

### 3. Construir y arrancar

```sh
docker compose -f compose.yaml -f compose.public.yaml up -d --build
docker compose -f compose.yaml -f compose.public.yaml logs -f index
```

Esperá a que `index` termine de materializar la revisión verificada en Qdrant (puede tardar varios minutos la primera vez, mientras descarga el modelo y publica los 4.961 pasajes). Verificá el estado:

```sh
docker compose -f compose.yaml -f compose.public.yaml ps
```

`qdrant`, `api` y `web` deben quedar `running`/`healthy`; `index` queda `exited (0)`.

### 4. Smoke tests

Reemplazá `<host>` por la IP o dominio y `<puerto>` por `SIN_PUBLIC_PORT` (8080 por defecto). Los chequeos a `/consultas` consumen el presupuesto demo y el límite por IP de nginx (2 r/min con ráfaga 1): espacialos o hacelos desde otra IP si necesitás más de dos seguidos.

```sh
curl -fsS http://<host>:<puerto>/salud
# {"estado":"disponible"}

curl -fsS http://<host>:<puerto>/ >/dev/null

curl -fsS -X POST http://<host>:<puerto>/consultas \
  -H 'Content-Type: application/json' \
  -d '{"pregunta":"¿Qué documentos hay disponibles en el índice?"}'
# JSON con "tipo":"inventario" y 61 documentos; no llama al proveedor.

curl -fsS -X POST http://<host>:<puerto>/consultas \
  -H 'Content-Type: application/json' \
  -d '{"pregunta":"¿Dónde tiene sede el juzgado de Gobernador Crespo?"}'
# Con clave válida: JSON con afirmaciones y citas verificadas; consume cupo OpenCode Go.
```

Verificación de HTTP 429:

- **Nginx (por IP):** tras dos consultas rápidas a `/consultas` desde la misma IP, una tercera inmediata devuelve HTTP 429 del gateway; esperá ~30–60 s o probá desde otra IP.
- **Presupuesto de la API (opcional, sin esperar 200 llamadas):** recreá temporalmente la API con un tope bajo y llamá por la red interna desde el propio contenedor (así no interviene el límite de nginx ni se llama al proveedor si usás la pregunta de inventario):

```sh
SIN_DEMO_MAX_CONSULTAS=2 docker compose -f compose.yaml -f compose.public.yaml up -d --force-recreate api
docker compose -f compose.yaml -f compose.public.yaml exec -T api python - <<'PY'
import httpx
for i in range(3):
    r = httpx.post("http://127.0.0.1:8000/consultas", json={"pregunta": "¿Qué documentos hay disponibles en el índice?"}, timeout=30)
    print(i + 1, r.status_code, r.headers.get("Retry-After"), r.text[:120])
PY
# 1 y 2: 200; 3: 429 con Retry-After y "Se alcanzó el límite de consultas de la demo; probá más tarde."
# Restaurar el tope por defecto (200) y recrear la API:
docker compose -f compose.yaml -f compose.public.yaml up -d --force-recreate api
```

Recordá que recrear o reiniciar la API reinicia el contador en memoria (la ventana vuelve a empezar).

### 5. Dominio y TLS (opcional, a cargo del owner)

El nginx incluido habla HTTP. Para HTTPS, colocá un proxy inverso delante y escuchá el gateway solo en loopback:

```sh
export SIN_PUBLIC_BIND=127.0.0.1
export SIN_PUBLIC_PORT=8080
docker compose -f compose.yaml -f compose.public.yaml up -d
```

Ejemplo mínimo con Caddy en el host (TLS automático con Let's Encrypt, sujeto al DNS del dominio):

```caddyfile
demo.example.org {
    reverse_proxy 127.0.0.1:8080
}
```

Alternativas: nginx con certificados propios, o Cloudflare Tunnel apuntando a `http://127.0.0.1:8080`. En todos los casos el firewall debe exponer solo 80/443 (o el túnel) y no el 8080 interno. **Limitación importante:** si el proxy no preserva la IP del cliente o nginx no está configurado con `real_ip_header`/`set_real_ip_from`, nginx ve la IP del proxy y el límite por IP se vuelve compartido para todos; el límite global y el de la API siguen aplicando. Si necesitás límite por IP real detrás de un proxy, personalizá `deploy/nginx.public.conf` o usá un balanceador que aplique el rate limit con la IP real.

## Gestión de secretos

- `OPENCODE_API_KEY` vive solo en el entorno del host (o archivo de secretos del servicio con permisos `0600` fuera del repo). No se versiona, no se escribe en `.env` del repositorio, no se pasa en la línea de comandos visible, no se agrega a `compose.public.yaml` ni a la imagen.
- El contenedor `api` la recibe por entorno; el adaptador no la imprime ni la registra en `CallRecord` ni en los eventos JSON. Para inspeccionar el entorno del contenedor hacelo solo como root del host y sin copiar valores a tickets/logs.
- **Rotación:** generá una clave nueva en el panel de OpenCode Go, revocá la anterior una vez que la nueva esté activa, actualizá el secreto del host y recreá solo la API:
  ```sh
  docker compose -f compose.yaml -f compose.public.yaml up -d --force-recreate api
  curl -fsS http://<host>:<puerto>/salud
  ```
  Hacé una consulta normativa de prueba y verificá en `logs api` que no aparezca la clave. Si la clave se filtró, revocala de inmediato y rotala antes de continuar.
- No subas `.env` ni archivos de secretos al repositorio; `.gitignore` ya ignora `.env`. Si se usa `docker compose config` con la clave exportada, evitá guardar la salida en artefactos o logs.

## Presupuesto y costos

- Cada consulta normativa de la demo hace **una generación** contra OpenCode Go con `max_tokens` acotado a `SIN_DEMO_MAX_TOKENS_SALIDA` (900 por defecto) más los tokens de entrada del prompt y los pasajes recuperados. El inventario y las preguntas fuera de alcance no llaman al proveedor. El juez independiente y las evaluaciones no corren en la API demo.
- El consumo se descuenta del cupo/plan OpenCode Go del owner. **No se inventan cifras de hosting ni tarifas**: el costo del servidor, dominio y plan del proveedor depende de lo que contrate el owner y de las tarifas vigentes en ese momento.
- Topes recomendados para una demo pública acotada: dejar los defaults del overlay (`SIN_DEMO_MAX_CONSULTAS=200`, `SIN_DEMO_PERIODO_SEGUNDOS=86400`, `SIN_DEMO_MAX_TOKENS_SALIDA=900`) o bajarlos si el cupo Go es limitado (por ejemplo 100 consultas/día y 600 tokens de salida, a criterio del owner). Los límites de nginx (2 r/min por IP, 10 r/min global, 2 concurrentes) acotan ráfagas y abuso, pero no reemplazan el tope diario de la API.
- Monitoreo con los logs JSON de la API (sin preguntas ni claves): cada llamada al proveedor emite un evento `proveedor` con `etapa`, `modelo`, `tokens_entrada`, `tokens_salida`, `tokens_total`, `latencia_ms`, `resultado`, `error` y `costo_usd` (si el proveedor informa `list_cost`):
  ```sh
  docker compose -f compose.yaml -f compose.public.yaml logs -f api | grep '"etapa": "proveedor"'
  docker compose -f compose.yaml -f compose.public.yaml logs --since 24h api | grep -c '"etapa": "proveedor"'
  ```
  El evento `demo_limite` registra `reintento_segundos` cuando la API rechaza por presupuesto. El proceso no expone métricas Prometheus ni panel de consumo; la lectura es por logs y `docker compose ps`.
- El contador de la API se reinicia al reiniciar el contenedor y es por proceso: no hay garantía de tope exacto si se reinicia, si se ejecutan réplicas o si se cambia la configuración.

## Operación

- **Logs:** `docker compose -f compose.yaml -f compose.public.yaml logs -f api`, `... logs -f web`, `... logs index`. Los eventos de la API son JSON; no contienen claves ni preguntas.
- **Salud:** `GET /salud` responde `{"estado":"disponible"}` sin tocar Qdrant ni el proveedor.
- **Actualizar:** traer el commit revisado, reconstruir y recrear:
  ```sh
  git fetch && git checkout <nuevo-commit-revisado>
  docker compose -f compose.yaml -f compose.public.yaml config --quiet
  docker compose -f compose.yaml -f compose.public.yaml up -d --build
  ```
  El inicializador `index` verifica la revisión publicada y no reindexa si ya está completa; la API nueva arranca con el contador demo en cero. Si la actualización falla, se puede volver al commit anterior con `git checkout <commit-anterior>` y `docker compose -f compose.yaml -f compose.public.yaml up -d --build` (los volúmenes se conservan).
- **Apagar / detener:**
  - `docker compose -f compose.yaml -f compose.public.yaml stop` detiene sin borrar volúmenes.
  - `docker compose -f compose.yaml -f compose.public.yaml down` elimina contenedores y red; conserva los volúmenes nombrados (`qdrant-data`, `model-cache`, `staging-data`).
  - `docker compose -f compose.yaml -f compose.public.yaml down -v` además borra los volúmenes: el próximo arranque reconstruye el índice y puede tardar varios minutos. No hay datos de usuarios ni estado persistente en el servidor que perder; el historial de la interfaz web vive solo en el `localStorage` del navegador (ADR 0012).
- **Retirar la demo:** apagar el stack, quitar DNS/túnel/proxy y revocar la clave usada si ya no se necesita.

## Riesgos y límites honestos

- **Sin SLA ni alta disponibilidad:** instancia única, sin réplicas ni balanceo. Un reinicio del host o del contenedor deja la demo fuera de servicio; el proveedor puede responder errores (se muestran como 502/503 estables).
- **Contador de presupuesto en memoria:** por proceso, sin persistencia y reseteable al reiniciar/recrear; con réplicas el tope se multiplica. No es un mecanismo de facturación ni un rate limit distribuido.
- **Rate limit de nginx basado en IP:** NAT/redes compartidas comparten cupo; detrás de un proxy sin IP real todos comparten el límite por IP. Los límites son configurables solo editando `deploy/nginx.public.conf` y reconstruyendo/reiniciando `web` (el archivo está montado en solo lectura).
- **Sin autenticación ni multiusuario:** cualquiera con la URL puede consumir el presupuesto público; no hay cuentas ni historial en el servidor ni escrituras del lado servidor. La interfaz guarda un historial local acotado (hasta 30 conversaciones) en el `localStorage` del navegador, sin enviarlo a la API (ADR 0012). El alcance es solo preguntas sobre el corpus del SIN embebido; preguntas fuera de alcance se redirigen y las insuficiencias se abstienen o responden parcialmente.
- **Privacidad:** las preguntas y los pasajes recuperados se envían al proveedor OpenCode Go para generar la respuesta. No ingreses datos sensibles o personales. El historial de la interfaz queda en el `localStorage` del navegador y puede ser legible en un dispositivo compartido hasta eliminarlo o borrar los datos del sitio. Los logs de la API por defecto no incluyen pregunta, pasajes, respuesta ni claves; la captura de contenido OTel está apagada y el overlay no habilita trazas.
- **Calidad:** es una demo de solo lectura de un corpus acotado; las respuestas pueden ser incompletas o abstenerse. El detalle de límites de evaluación está en el README y en los informes; no es un servicio de asesoramiento legal.
- **Dependencia de terceros:** la generación depende de OpenCode Go; una caída, cambio de cuota o rotación de clave afecta las consultas normativas. El inventario y las rutas estáticas siguen funcionando.
- **Exposición del puerto:** el overlay publica en `0.0.0.0:8080` por defecto; si hay un proxy en el mismo host, usá `SIN_PUBLIC_BIND=127.0.0.1` y firewall para no exponer HTTP sin TLS. TLS, certificados y DNS son responsabilidad del owner/proxy.
- **Costo variable:** el consumo de OpenCode Go y el costo del hosting/dominio los define el owner; no hay cifras garantizadas en este documento.

## Alternativa más simple: página estática de resultados

Si el objetivo es solo mostrar resultados sin backend ni consumo de proveedor, la página estática `site/` generada desde los JSON publicados puede publicarse en GitHub Pages u otro hosting estático **con OK del owner**: no requiere servidor, Docker, claves ni presupuesto de tokens. Instrucciones, estados pendientes, verificación y rollback en [página de resultados](pagina-resultados.md#publicación-en-github-pages-requiere-ok-del-owner). La página estática y el modo demo son complementarios: la página muestra la evidencia de evaluación; la demo permite consultar el corpus en vivo con presupuesto acotado. Ninguna de las dos está activada.

## Verificación local de este entregable

```sh
python -m pytest -q tests/test_demo.py tests/test_despliegue_publico.py
docker compose config --quiet
docker compose --profile eval config --quiet
docker compose --profile observability config --quiet
docker compose -f compose.yaml -f compose.public.yaml config --quiet
python -m ruff check .
python -m mypy
python -m pytest -q --cov=rag_sin --cov-fail-under=80
```

CI ejecuta además la validación del overlay público y verifica que solo `web` publique el puerto público y que la API tenga `SIN_DEMO_MODE=readonly`. **No se desplegó ni contrató nada para este ticket.**
