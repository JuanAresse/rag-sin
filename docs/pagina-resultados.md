# Página estática de resultados y publicación

La página pública de resultados es un sitio estático autocontenido en `site/` (HTML + CSS + JSON) generado **exclusivamente desde los JSON publicados** del repositorio. No requiere Docker, JavaScript, red, claves ni backend para verse: se puede abrir `site/index.html` en un navegador o publicar en cualquier hosting estático. **La publicación y la activación las decide el owner**; este ticket deja el sitio deploy-ready sin activar nada. **Decisión del owner (23/12/2026):** no activar el despliegue por ahora; el sitio queda deploy-ready para cuando se decida publicar.

## Archivos generados

| Archivo | Contenido |
| --- | --- |
| `site/index.html` | Página en español con tablas, condiciones, límites y un resumen breve en inglés. Sin scripts ni recursos externos; todo texto proveniente de los JSON se escapa con `html.escape`. |
| `site/style.css` | Hoja de estilos local (modo claro/oscuro del sistema, responsive, estilos de impresión). |
| `site/datos.json` | Modelo de datos determinista que alimenta la página (mismos números y estados), útil para revisión o para el modo demo de #26. |

El generador es `rag_sin/pagina.py` (funciones puras y testeables); el CLI es `scripts/generar_pagina_resultados.py` y el orquestador `scripts/eval_sin.py` lo invoca con `page`/`reproducir`.

## Fuentes de datos y estados pendientes

| Sección | Archivo leído | Si falta |
| --- | --- | --- |
| Holdout ciego v4 | `docs/datos/evaluacion-final-v4-sin.json` | «Pendiente: la corrida única del holdout v4 todavía no está publicada.» |
| Corrida limpia dev/regresión | `docs/datos/evaluacion-limpia-confirmacion-v4-sin.json` si existe; si no `docs/datos/evaluacion-limpia-v4-sin.json` | «Pendiente: la corrida limpia v4 todavía no está publicada.» |
| Calibración ciega (evaluador externo) | `docs/datos/calibracion-humana-v4-sin.json`, luego `docs/calibracion-humana-v4/analisis.json` (o `--calibracion`) | «Pendiente de calibración con evaluador externo (#23).» |
| Evaluación de tool-use MCP | `docs/datos/evaluacion-mcp-sin.json` (o `--mcp`) | «Pendiente de evaluación MCP (#24).» |
| Referencia histórica v3 | `docs/datos/evaluacion-final-v3-sin.json` | Se omite la sección como pendiente; nunca se presenta como resultado vigente. |

Los reportes v4 se leen con su esquema (`perfil`, `fecha_utc`, `commit`, `commit_configuracion`/`commit_corrida`, `generador`, `juez`, `banco_sha256`, `preregistro`, `resumen` con `primaria`/`secundarias`/IC de Wilson, desgloses `por_grupo`/`por_categoria`/`por_resultado_esperado`/`por_habilidad`, `discrepancias_citas`, `tasa_error`, `latencia_api_ms`, `tokens`, `costo`, `llamadas`, `degradada`/`motivos_degradada`, `errores`). Un JSON presente pero inválido o incoherente falla con mensaje claro en lugar de mostrar números dudosos.

- **Calibración con evaluador externo**: lee `resumen` (`n`, `n_pares`, `acuerdo_crudo`, `acuerdo_crudo_coincidencias`, `acuerdo_crudo_intervalo`, `kappa`, `kappa_indefinido`, `kappa_explicacion`), `desacuerdos` y `adjudicacion` (si existe). Si κ es indefinido muestra «indefinido» y la explicación. No publica las notas del evaluador de los desacuerdos; en la corrida publicada el evaluador fue un agente externo (modelo OpenAI), no una persona.
- **Evaluación MCP**: se lee de forma defensiva porque su esquema lo define #24. Reconoce `por_modelo`/`modelos`/`resultados_por_modelo` como mapa (o `resultados`/`modelos` como lista) con `primaria` o `n`/`aciertos`/`tasa_exito` y métricas conocidas (`seleccion_herramienta`, `validez_argumentos`, `errores`, `llamadas`, tokens, latencia p50/p95, costo). Si el esquema no se reconoce, muestra el enlace al JSON sin romper.
- **Histórico v3**: se recalcula con `rag_sin.reporte.resumen_global`/`resumen_por_grupo` y se etiqueta como benchmark abierto dev/regresión con auto-juicio y condiciones degradadas.

## Qué muestra la página

- Título, explicación breve, enlaces al repositorio, informes v4/limpio, bancos de evaluación, pre-registro, guía de observabilidad, traza OTel de ejemplo y write-up si existe en `docs/writeups/`.
- Por cada reporte v4: estado (válida/degradada/pendiente), condiciones (fecha UTC, commits, proveedor, generador, juez, reintentos del juez, colección, revisión, huella del banco, pre-registro, configuración), métrica primaria del juez (N, aciertos, proporción, IC 95 % de Wilson), métricas secundarias, desgloses por grupo, categoría SIN, resultado esperado y habilidad, tasa de error, latencia p50/p95, tokens, costo (o «no disponible»/cota inferior), discrepancias de citas y errores por caso.
- Calibración ciega con evaluador externo (N, pares, acuerdo crudo con IC, κ de Cohen de 3 clases, desacuerdos, adjudicación) cuando está publicada; es acuerdo juez–evaluador, no calibración humana.
- Evaluación MCP y referencia histórica v3.
- Límites honestos: muestras pequeñas e IC amplios, banco v4 de corrida única publicado como benchmark abierto, reintentos acotados del juez, controles deterministas separados, costo no estimado a ciegas, calibración estratificada no aleatoria y límites históricos de v3.
- Resumen breve en inglés con los mismos números.

Ningún número está escrito a mano: todos salen de los JSON y se formatean en español (coma decimal, IC de Wilson con z = 1,959964 desde `rag_sin.reporte`). El HTML solo incluye campos permitidos de los JSON (no publica `casos[].pregunta`, `casos[].respuesta`, notas humanas, ni claves; el generador no lee variables de entorno ni credenciales).

## Regenerar y verificar

```sh
# Linux/macOS o CI (make)
make page      # regenera site/
make eval      # verificación offline de bancos/pre-registro/reportes + site/ + consistencia
make eval-fake # dry-run con proveedor falso en carpeta temporal (no toca docs/datos ni site/)
```

Equivalentes en Windows/PowerShell sin `make`:

```powershell
python -X utf8 scripts/eval_sin.py page
python -X utf8 scripts/eval_sin.py reproducir
python -X utf8 scripts/eval_sin.py verify        # no escribe: falla si site/ difiere de los JSON
python -X utf8 scripts/eval_sin.py fake          # sale a carpeta temporal; --workdir .data/eval-fake para conservar
python -X utf8 scripts/generar_pagina_resultados.py --salida site
```

- `reproducir` (`make eval`) corre sin red ni claves: verifica bancos abiertos v1–v3, valida el pre-registro v4 publicado (formato, composición, estratos, hashes de bancos previos e instantánea, prompts/modelos/colección congelados), comprueba consistencia de los JSON v4 publicados y de su Markdown hermano si existe, regenera `site/` y confirma que quedó al día.
- `verify` hace lo mismo sin escribir y falla si `site/` no coincide; CI ejecuta `make eval` y `git diff --exit-code site/` para detectar páginas desactualizadas.
- La salida es determinista (mismo JSON → mismos bytes, sin fecha de generación ni orden aleatorio).

Para regenerar con los resultados reales publicados (#20/#21/#23/#24):

```powershell
python -X utf8 scripts/eval_sin.py page
python -X utf8 scripts/eval_sin.py reproducir
```

Si hay que reemplazar un JSON publicado, se actualiza el JSON (y su Markdown hermano si es reporte v4), se corre `make page` y se commitea `site/` junto con el cambio; nunca se edita `site/` a mano.

## Publicación en GitHub Pages (requiere OK del owner)

Estado en #25: **deploy-ready, no publicado ni activado**. **Decisión del owner (23/12/2026):** no activar el despliegue por ahora; los pasos siguientes quedan documentados para cuando el owner apruebe publicar (regla del programa, ADR 0004/0005). Pasos sugeridos cuando el owner lo apruebe:

1. Verificar que `make eval` y `python -m pytest -q --cov=rag_sin --cov-fail-under=80` pasan y que `site/` commiteado está al día (`git diff --exit-code site/`).
2. En GitHub, *Settings → Pages → Build and deployment → Source*: elegir **GitHub Actions** (Publicar desde una rama solo permite `/` o `/docs`, no `/site/`, por eso se usa Actions o un hosting que acepte el directorio `site/`).
3. Agregar un workflow de Pages (por ejemplo `.github/workflows/pages.yaml`) que, solo tras el OK, haga checkout, instale nada o solo Python si quiere regenerar, suba el artefacto con `actions/upload-pages-artifact` apuntando a `path: site` y despliegue con `actions/deploy-pages`. El sitio no necesita build ni secretos.
4. Alternativa sin Actions: conectar GitHub Pages a una rama con carpeta `/docs` (copiar `site/` allí no es parte de este ticket) o un hosting estático (Netlify, Cloudflare Pages, S3+CDN) con **publish directory = `site`**, sin comando de build y sin variables de entorno.
5. Verificar en la URL publicada los enlaces y que el pie muestre el generador; opcionalmente configurar dominio y HTTPS desde el panel del owner.

### Rollback y regeneración

- **Contenido desactualizado o incorrecto**: corregir el JSON fuente, ejecutar `make page` (o `python -X utf8 scripts/eval_sin.py page`), revisar `git diff site/` y commitear. El sitio anterior se recupera con `git checkout <commit-anterior> -- site/` o revirtiendo el commit del sitio.
- **Rollback del despliegue**: en GitHub Actions, re-ejecutar el workflow sobre el commit anterior; en un hosting estático, redesplegar el commit previo o el artefacto `site/` guardado. El sitio es estático y sin estado, por lo que no hay datos que migrar.
- **Retirar una publicación**: desactivar Pages en *Settings → Pages* o retirar el despliegue del hosting; el repositorio conserva `site/` generado y reproducible.
- Si falta un JSON (corrida pendiente), la página lo muestra como «pendiente» y puede publicarse igualmente; al llegar el JSON real se regenera y se redespliega.

## Pruebas

`tests/test_pagina.py` cubre: JSON v4 completo, ausencia de holdout/limpio/MCP/calibración (pendientes sin romper), corrida degradada y costo como cota inferior, calibración con κ definido e indefinido, MCP con esquema conocido y desconocido, referencia histórica v3, escapado de HTML/XSS en errores y habilidades, ausencia de preguntas/respuestas/notas privadas en la salida, números que cambian al cambiar los JSON (sin constantes hardcodeadas), determinismo byte a byte y enlaces. `tests/test_eval_sin.py` cubre las verificaciones offline, `fake`, `run`, `run-compose` y el lanzador Compose.
