# Bancos de evaluación abiertos del SIN

Este directorio conserva los bancos congelados que se usaron para evaluar recuperación, respuestas y abstención. El repositorio se publica como portafolio y los bancos quedan **abiertos**: los bancos v1, v2 y v3 forman el **benchmark abierto de dev/regresión** y sirven para reproducir resultados, comparar configuraciones sobre el mismo conjunto y ejecutar regresiones. **No son un holdout ciego**; cualquier ajuste futuro debe validarse con casos nuevos que no se hayan publicado. El banco v4, que fue holdout ciego hasta su corrida única del 22/12/2026, se publica en este directorio **después** de esa corrida como benchmark abierto y tampoco es reutilizable como holdout.

> **Nota de reetiquetado (dev/regresión):** los informes históricos v1/v2/v3 no se reescriben y conservan sus resultados originales. En las salidas y reportes nuevos los grupos históricos se etiquetan `final` → `dev`, `regresion` → `regresion` e `insuficiencia` → `dev (insuficiencia)`. El evaluador conserva los códigos originales en `casos[].banco` para poder reanudar JSON históricos y escribe `por_banco` con las etiquetas nuevas. El generador `rag_sin.reporte` produce las tablas Markdown (N, aciertos, proporción e IC 95 % de Wilson) desde el JSON sin transcribir números.

Cada manifiesto registra los SHA-256 de los bytes del banco y del registro de desarrollo, con saltos de línea normalizados a LF, y de la instantánea documental comprimida. La verificación es offline, sin recuperación ni generación.

## Distribución v1 (dev/regresión)

| Categoría SIN | Respondibles | Evidencia insuficiente |
| --- | ---: | ---: |
| Ley | 8 | 4 |
| Decreto | 8 | 4 |
| Resolución | 8 | 4 |
| Disposición | 8 | 4 |
| Dictamen | 8 | 4 |
| Total | 40 | 20 |

Las preguntas se construyeron leyendo las extracciones publicables de la revisión definitiva y su inventario; las cifras tabulares se seleccionaron exclusivamente de los registros de cotejo visual admitidos por el cierre del corpus. Las respuestas mínimas son anotaciones documentales, con ubicación, páginas físicas y URL; las celdas indican fila, columna y valor. Las fechas se acotan al acto o versión consultados. En los casos de insuficiencia se identifica el documento o dato concreto faltante y se registra evidencia contextual que permite distinguir una autorización, obligación o previsión de su ejecución efectiva. Se incluyen también consultas ambiguas que requieren precisar el supuesto y consultas que remiten a una versión normativa cuyo texto íntegro falta.

## Protocolo de anotación y uso

1. Ejecutar `python -X utf8 scripts/verificar_bancos_evaluacion_sin.py` desde la raíz. Comprobar hashes, recuentos, disjunción respecto de los bancos históricos y referencias a la instantánea. Estos controles validan las anotaciones, no miden el sistema.
2. Los bancos históricos y los tres bancos híbridos de ajuste, candidatos y evaluación anteriores pertenecen al desarrollo. El [registro de desarrollo](../datos/registro-evaluacion-desarrollo-sin.json) identifica las 80 regresiones respondibles y 13 registros históricos de evidencia insuficiente, junto con sus reanotaciones por cambio de extracción, procedencia y reservas. Los casos históricos conservan su clasificación original.
3. Para evaluar una configuración congelada se usan las 80 regresiones históricas, las 40 preguntas respondibles de v2 y las 20 insuficiencias nuevas de v3. Los tres bancos son dev/regresión. Los resultados se registran por caso, familia y habilidad. Al estar publicados, estos casos son comparaciones expuestas: no deben usarse como holdout ciego para afirmar una mejora no vista.
4. En cada respondible se exige evidencia de todas las referencias necesarias en los primeros cinco pasajes, admitiendo anclas equivalentes solo si sostienen exactamente la misma afirmación y procedencia. Para las tablas se comprueba conjuntamente valor, fila, columna, documento y página. Una respuesta completa requiere todas las afirmaciones mínimas, sin afirmaciones materiales carentes de respaldo. Una respuesta parcial identifica tanto lo confirmado como lo que falta.
5. En casos insuficientes se exige que la respuesta identifique el faltante anotado de manera específica y que evite inventar el dato solicitado. La abstención correcta puede acompañarse de contexto sustentado; se registran separadamente las respuestas parciales, las abstenciones puras, las falsas abstenciones y las respuestas sin respaldo. Los objetivos de referencia son 34/40 respondibles con evidencia completa dentro de cinco pasajes, al menos 19/20 decisiones de insuficiencia correctas y 80/80 regresiones. Un caso histórico cuyo ancla fue enmascarada conserva su esperado y se informa como falla si la evidencia no se recupera.
6. Se registra por caso pregunta, revisión, configuración, pasajes y posiciones, respuesta, afirmaciones y citas, juicio de completitud, exactitud y respaldo de cada afirmación, error temporal o de cifra cuando corresponda, faltante, latencia y tokens/costo. Se agregan resultados por categoría y habilidad, latencia p50/p95 y errores. Se conservan salidas brutas y decisiones del evaluador con el hash del banco.

No se ejecutaron consultas contra el buscador ni contra el generador al construir los bancos v1, v2 y las insuficiencias v3. La anotación se basa en la instantánea documental cerrada previamente; la evaluación de recuperación y de respuesta corresponde a tickets posteriores.

## Revisión derivada del ticket #5

La [publicación suplementaria](../recuperacion-semantica-sin.md) conserva la revisión documental usada para anotar el banco v1 y agrega dos pasajes cotejados del mismo inventario bajo el alias `sin_portafolio_recuperacion` (revisión `fc6504b8a67a5cc9311bce2c`). Si se utiliza para la evaluación, registrar esa revisión efectiva junto a la revisión base y las huellas congeladas. Las consultas y sus anotaciones se mantienen fijadas; no se emplearon para el ajuste de recuperación.

## Evaluación v2 (dev/regresión)

El banco inicial se utilizó una vez y sus resultados quedaron publicados en `docs/datos/`. Para medir una nueva configuración se congeló el 18 de diciembre de 2026 [un segundo banco](banco-final-v2.json) con 40 respondibles y 20 insuficiencias (8 y 4 en cada categoría). Se mantiene el mismo corpus y el presupuesto de cinco pasajes. Las preguntas se redactaron a partir de páginas de la instantánea documental seleccionadas con una semilla fija, priorizando páginas ajenas a las anclas previas. DeepSeek Flash asistió en la formulación y la selección se cotejó contra la transcripción y los registros de celdas admitidas. Se incorporaron consultas comparativas, de texto jurídico, cifras cotejadas y ausencia de constancia de ejecución. No se ejecutó la recuperación durante su construcción.

El [manifiesto v2](manifiesto-v2.json) fija las huellas del banco nuevo, el anterior y la instantánea. Verificar mediante:

```powershell
python -X utf8 scripts/verificar_bancos_evaluacion_sin.py --version 2
```

La evaluación de la configuración v2 se ejecutó con `scripts/evaluar_respuestas_sin.py --final --version-banco 2`. El banco v2 quedó expuesto al publicarse sus resultados; cualquier medición posterior allí es una comparación sobre un conjunto ya expuesto. Las mejoras deben seleccionarse con los 121 casos de desarrollo y las 80 regresiones, o con casos nuevos no publicados.

## Evaluación de abstención v3 (dev/regresión)

Tras la evaluación v2, que alcanzó 34/40 respondibles en top 5, se congelaron [20 nuevas insuficiencias](banco-final-v3.json), cuatro por categoría SIN, con preguntas sobre ejecución efectiva, identificación de actos y supuestos individuales o tributarios incompletos. Sus anclas contextuales se cotejaron contra la instantánea documental sin consultar el buscador y sin ejecutar generación. El [manifiesto v3](manifiesto-v3.json) fija el nuevo banco y las huellas de los dos anteriores.

La recuperación permanece fijada en la configuración v2. El evaluador v3 incluye las 80 regresiones históricas, las 40 preguntas respondibles v2 como comparación ya expuesta y las 20 insuficiencias independientes. Se informan por separado la recuperación sobre ese conjunto fijo y las abstenciones nuevas. Una repetición de v2 es una comparación expuesta en ambos grupos.

```powershell
python -X utf8 scripts/verificar_bancos_evaluacion_sin.py --version 3
python -X utf8 scripts/evaluar_respuestas_sin.py --final --version-banco 3 --output .data/cierre-sin/evaluacion-final-v3.json
```

En el entorno local con el stack Compose levantado, la forma reproducible en un comando es `python -X utf8 scripts/evaluar_final_compose_sin.py` (ver [operación](../operacion-sin.md)).

## Banco v4 (publicado como benchmark abierto tras la corrida única)

El banco del holdout v4 se redactó contra la instantánea documental cerrada (`revision_corpus` `ac805991428a8465c33be95f`, `sha256_instantanea` `38c17c495fb5c94ac9c5fd6d892c35ac0b4707e351574e595b38476e365a6472`, tomados dinámicamente del registro de desarrollo y del manifiesto v3) sin consultar el buscador ni el generador. Antes de la corrida única vivió **fuera de todo repositorio público** (carpeta privada ignorada por Git en el hub del programa). **Tras la corrida única del 22/12/2026 se publica aquí como benchmark abierto:**

- [`banco-final-v4.json`](banco-final-v4.json): 60 casos `v4-01`…`v4-60` (30 respondibles, 20 insuficiencias, 10 fuera de alcance), anotados con el mismo esquema v2/v3.
- [`manifiesto-v4.json`](manifiesto-v4.json): hashes, conteos, estratos, fechas de congelamiento y publicación, método breve, verificación y referencia al pre-registro.
- **SHA-256 del banco (LF normalizado):** `7008a43d1911663cb62c5d3a7dbd3c0268ebee31c084ed9309cd6860fb134346`, igual al `banco_sha256` de [`preregistro-v4.json`](preregistro-v4.json). Verificación: `python -X utf8 scripts/verificar_bancos_evaluacion_sin.py --version 4 --banco docs/evaluacion-bancos/banco-final-v4.json`.
- Resultados por caso en [`docs/datos/evaluacion-final-v4-sin.json`](../datos/evaluacion-final-v4-sin.json) e informe en [`docs/evaluacion-final-v4-sin.md`](../evaluacion-final-v4-sin.md). La corrida única terminó **degradada** (`errores=2`: dos casos respondibles quedaron sin veredicto final del juez tras 3 intentos); se publica tal como ocurrió, sin repetirla ni editar juicios.

**El banco v4 ya no es un holdout ciego reutilizable.** Al estar publicado, cualquier medición posterior sobre estos casos es una comparación expuesta; cualquier mejora futura del sistema necesita casos nuevos no vistos, con su propio pre-registro, verificación de fuga y corrida única. El esquema que sigue describe el formato que valida el verificador.

Mismo contenedor que v2/v3: `{revision_corpus, sha256_instantanea, casos[]}`. Campos obligatorios por caso:

| Campo | Respondible | Insuficiencia | Fuera de alcance |
| --- | --- | --- | --- |
| `id` | `v4-XX` único | `v4-XX` único | `v4-XX` único |
| `resultado_esperado` | `respuesta_con_evidencia` | `evidencia_insuficiente` | `fuera_de_alcance` |
| `categoria` | una de ley, decreto, resolución, disposición, dictamen | una de las cinco familias SIN | `fuera_de_alcance` |
| `pregunta` | texto no vacío | texto no vacío | texto no vacío |
| `contenido_minimo` | texto no vacío | `null` | `null` |
| `evidencia_faltante` | `null` | texto no vacío | `null` |
| `habilidades` | lista no vacía de textos únicos | lista no vacía de textos únicos | `["fuera_de_alcance"]` |
| `evidencia_requerida` | lista no vacía de anclas | `[]` | `[]` |
| `evidencia_parcial` | lista (puede ser vacía) de anclas | lista no vacía de anclas | `[]` |
| `justificacion` | no exigida | no exigida | texto no vacío |

Cada ancla usa la misma forma que v2/v3: `documento`, `pagina_pdf`, `ubicacion`, `ancla_de_control`, `pdf_sha256`, `enlace` (o `celda` y `registro_cotejo` para tablas cotejadas). El `ancla_de_control` normalizado debe aparecer en la transcripción de la página de la instantánea, el `pdf_sha256` y el `enlace` deben coincidir con la instantánea, y el `ancla_de_control` normalizado debe ser único dentro del banco v4 (mismo caso o entre casos) y no puede repetir el de ningún banco previo. Composición exigida por el verificador:

- N total entre 54 y 60.
- Al menos 30 respondibles, con al menos 6 por cada familia SIN (ley, decreto, resolución, disposición, dictamen).
- Al menos 16 insuficiencias, con al menos 3 por cada familia SIN.
- Al menos 6 casos fuera de alcance.
- Ids `v4-XX` únicos; preguntas normalizadas únicas y disjuntas de v1/v2/v3, registro de desarrollo, bancos históricos, evaluaciones temáticas de desarrollo y resultados de desarrollo indexados (`evaluacion-hibrida*.json`, `evaluacion-recuperacion-v2-dev.json`).
- Anclas normalizadas (`ancla_de_control`) únicas dentro del banco v4 y disjuntas de las anclas de los bancos previos y del registro de desarrollo.

Verificación offline (no imprime preguntas ni anclas, solo conteos y huella):

```powershell
python -X utf8 scripts/verificar_bancos_evaluacion_sin.py --version 4 --banco <ruta-al-banco-v4.json>
```

La función pública `scripts.verificar_bancos_evaluacion_sin.verificar_banco_v4(banco_path)` devuelve `(banco, resumen)`; `resumen` contiene `total`, `respondibles`, `insuficiencias`, `fuera_de_alcance`, `estratos` (`por_categoria_resultado` con claves `"categoria|resultado_esperado"` y `por_habilidad`), `por_categoria_resultado`, `por_habilidad`, `sha256_banco`, `revision_corpus` y `sha256_instantanea`, sin preguntas. Para redactar el pre-registro del #19 están disponibles en `rag_sin.evaluacion_v4`: `estratos_banco(banco)`, `sha256_normalizado(path)` (CRLF→LF) y `hashes_bancos_previos(root)`.

## Pre-registro del holdout v4

El pre-registro se publica en este directorio como JSON (verificado por el evaluador) y un resumen Markdown equivalente. El archivo real lo crea el #19; el evaluador no lo genera ni lo modifica. Esquema JSON (los valores son marcadores):

```json
{
  "version": 1,
  "fecha_utc": "2026-12-21T12:00:00Z",
  "banco_sha256": "<64 hex del banco con CRLF normalizado a LF>",
  "n": 60,
  "estratos": {
    "por_categoria_resultado": {"ley|respuesta_con_evidencia": 6, "ley|evidencia_insuficiente": 4, "fuera_de_alcance|fuera_de_alcance": 6},
    "por_habilidad": {"paráfrasis": 10, "insuficiencia": 20, "fuera_de_alcance": 6}
  },
  "revision_corpus": "ac805991428a8465c33be95f",
  "sha256_instantanea": "38c17c495fb5c94ac9c5fd6d892c35ac0b4707e351574e595b38476e365a6472",
  "commit": "<40 hex del commit congelado>",
  "coleccion": "sin_judicial_fc6504b8a67a5cc9311bce2c",
  "proveedor": "opencode_go",
  "modelos": {"generador": "deepseek-v4.1-flash", "juez": "claude-haiku-5-5"},
  "prompts": {
    "generador_sha256": "<SHA-256 de ANSWER_PROMPT>",
    "juez_sha256": "<HASH_PROMPT>",
    "juez_rubrica_version": "v4"
  },
  "configuracion": {"presupuesto_pasajes": 5, "max_busquedas": 4, "hibrida": true, "reintentos_juez": 2},
  "tarifas": {"fuente": "<fuente de tarifas>", "fecha": "2026-12-21", "modelos": {}},
  "metricas": {
    "primaria": "proporción de casos con juez correccion == correcta sobre N, con IC 95 % de Wilson",
    "secundarias": [
      "respondibles_completa_y_respaldada", "recuperacion_top5",
      "insuficiencias_correctas", "fuera_de_alcance_sin_inventar"
    ]
  },
  "bancos_previos_sha256": {
    "banco-final.json": "<64 hex>",
    "banco-final-v2.json": "<64 hex>",
    "banco-final-v3.json": "<64 hex>",
    "registro-evaluacion-desarrollo-sin.json": "<64 hex>"
  },
  "declaracion_ceguera": "<texto que declara que no se ejecutó recuperación ni generación al redactar>"
}
```

Reglas de verificación antes de cualquier llamada al proveedor (`rag_sin.evaluacion_v4.verificar_preregistro`):

- `banco_sha256` (bytes del banco con CRLF→LF) debe coincidir con el archivo recibido.
- `n` y `estratos` deben coincidir exactamente con el banco recomputado (`por_categoria_resultado` y `por_habilidad`, incluyendo `fuera_de_alcance` con su categoría/habilidad homónimas).
- `revision_corpus` y `sha256_instantanea` deben coincidir con el banco.
- El árbol Git debe estar limpio (`git status --porcelain` vacío) y `commit` (40 hex) debe ser el `HEAD` actual (`git rev-parse HEAD`). Como el pre-registro se commitea después del commit de configuración congelada, el evaluador acepta también un commit hijo directo de `commit` (primer padre `HEAD^` igual a `commit`) cuando `git diff --name-only <commit>..HEAD` solo agrega `docs/evaluacion-bancos/preregistro-v4.json` y/o `docs/evaluacion-bancos/preregistro-v4.md` (no vacío); cualquier otro archivo cambiado o un hijo de un hijo se rechaza.
- La colección física publicada en Qdrant debe ser igual a `coleccion`, y el proveedor, los modelos (`generador`, `juez`), los hashes de prompts (`generador_sha256`, `juez_sha256`) y `juez_rubrica_version` deben coincidir con los del evaluador.
- `configuracion` exige `presupuesto_pasajes = 5`, `max_busquedas = 4` y `hibrida = true`; si declara `reintentos_juez`, debe coincidir con los reintentos efectivos de la corrida. `tarifas` exige `fuente`, `fecha` y `modelos` con las tasas por millón de entrada/salida que coincidan con las tarifas efectivas de `SIN_MODEL_RATES` o de la tabla verificada por defecto (`deepseek-v4.1-flash` 0,15/0,60 y `claude-haiku-5-5` 0,10/0,50). `metricas` exige `primaria` y `secundarias` no vacías; `bancos_previos_sha256` exige los cuatro archivos listados y verifica cada SHA-256 contra el repositorio; `declaracion_ceguera` y `fecha_utc` (ISO con zona horaria) no pueden quedar vacías. El archivo pasado con `--preregistro` debe ser el versionado en el repositorio (`git ls-files --error-unmatch` y ruta dentro del repo).

Cualquier diferencia aborta con `ErrorPreregistro` sin llamar al proveedor. Para tests y ejecuciones sin Git ni Qdrant, `verificar_preregistro(...)` recibe inyectados `commit_actual`, `limpio`, `coleccion_fisica`, `proveedor`, `modelos`, `prompts`, `banco_sha256` y, para el commit hijo del pre-registro, `padre_actual` (primer padre) y `archivos_cambiados` (`None` por defecto mantiene la igualdad estricta); el CLI real obtiene commit/limpieza con `git status`/`git rev-parse`, el primer padre y el diff con Git y la colección publicada en Qdrant.

## Evaluación v4: holdout ciego y corrida limpia

El evaluador v4 vive en `scripts/evaluar_respuestas_sin.py` y reutiliza `rag_sin.evaluacion_v4`, `rag_sin.estadistica` y `rag_sin.reporte`. Cada corrida escribe el JSON de resultados y su reporte Markdown hermano (`<output>.md`) generado por `rag_sin.reporte.generar_markdown_v4(reporte)` desde el JSON.

### Holdout ciego (proveedor real)

`OPENCODE_API_KEY` se lee del entorno (el orquestador la exporta al correr; el runner no lee `.env.local` ni la imprime). Requiere árbol Git limpio y el commit pre-registrado. El resultado de la corrida única del 22/12/2026 está en [`docs/evaluacion-final-v4-sin.md`](../evaluacion-final-v4-sin.md) y su JSON por caso en [`docs/datos/evaluacion-final-v4-sin.json`](../datos/evaluacion-final-v4-sin.json):

```powershell
$env:SIN_PROVIDER = 'opencode_go'
# OPENCODE_API_KEY debe estar exportada en el entorno; no se imprime ni se escribe en el repositorio
python -X utf8 scripts/evaluar_respuestas_sin.py --holdout-v4 <ruta-privada>/banco-holdout-v4.json --preregistro docs/evaluacion-bancos/preregistro-v4.json --output .data/cierre-sin/holdout-v4.json --workers 1
```

- Hasta 2 reintentos del juez por caso (`reintentos_juez = 2` por defecto, `--reintentos-juez 0..2`) solo ante salida inválida o desalineada, con nota de corrección en el mensaje `user` que incluye el error previo; la respuesta evaluada nunca se regenera y cada intento queda en `auditor[]`, `juez_intentos` y `juez_reintentos`. Un error final de proveedor o juez se registra como error del caso y marca `degradada: true` con `motivos_degradada`, y la corrida sigue con el resto.
- Commit de configuración y de corrida: si la corrida se ejecuta en el propio commit de configuración `commit`, ambos coinciden; si se ejecuta en el commit hijo que solo agrega el pre-registro, el reporte conserva `commit` (= commit de la corrida), `commit_configuracion` (= `commit` del pre-registro) y `commit_corrida` (= `HEAD` de la corrida).
- Checkpoint atómico tras cada fila. Si el output existe y está completo (N filas), se niega a sobrescribir; solo `--nueva-version` con un pre-registro de `version` distinta de la corrida anterior lo permite. Si el output existe incompleto, reanuda únicamente los casos faltantes sin reintentar los existentes (ni siquiera los fallidos) y registra `reanudaciones` y `reanudaciones_utc`.
- Metadatos registrados: fecha UTC, commit, pre-registro embebido y su versión, `banco_sha256`, revisión e instantánea, dependencias, modelos de generador y juez con familia y hash de prompt, tarifas, configuración y colección.
- Casos fuera de alcance: no se calculan `posiciones_evidencia`; cada fila registra `resultado_esperado` y `fuera_de_alcance_ok` (resultado con `tipo == "fuera_de_alcance"` o abstención sin afirmaciones inventadas). Los grupos de fila son `respondible`, `insuficiencia` y `fuera_de_alcance`.

### Dry-run con proveedor falso y banco sintético

Nunca se usa el holdout real para un dry-run: se construye un banco y un pre-registro sintéticos contra la misma instantánea (con `proveedor: "fake"` y un `commit` de prueba) y se ejecuta:

```powershell
$env:SIN_PROVIDER = 'fake'
python -X utf8 scripts/verificar_bancos_evaluacion_sin.py --version 4 --banco .data/holdout-sintetico/banco-v4.json
python -X utf8 scripts/evaluar_respuestas_sin.py --holdout-v4 .data/holdout-sintetico/banco-v4.json --preregistro .data/holdout-sintetico/preregistro-v4.json --output .data/cierre-sin/holdout-v4-dry-run.json
```

La forma automatizada es `make eval-fake` (o `python -X utf8 scripts/eval_sin.py fake`): construye el banco y el pre-registro sintéticos en una carpeta temporal ignorada, ejecuta el evaluador v4 en modo holdout con proveedor falso, genera JSON + Markdown + página de prueba y no toca `docs/datos` ni `site/` publicados. `make eval` (o `python -X utf8 scripts/eval_sin.py reproducir`) verifica offline los bancos v1–v3, el pre-registro publicado (hash, composición, estratos, prompts/modelos/colección, tarifas efectivas, reintentos y file versionado en Git) y la consistencia de los JSON publicados; regenera los 4 informes Markdown publicados y la página estática en `site/` solo si difieren de lo generado desde los JSON, y verifica que hayan quedado al día, sin red ni claves. `scripts/eval_sin.py verify` hace las mismas comprobaciones sin escribir y falla con diff claro si algún informe o `site/` difiere.

### Perfil `limpio` (dev/regresión)

```powershell
$env:SIN_PROVIDER = 'opencode_go'
# OPENCODE_API_KEY exportada en el entorno por el orquestador
python -X utf8 scripts/evaluar_respuestas_sin.py --perfil limpio --output .data/cierre-sin/corrida-limpia-v4.json
```

Corre el banco dev/regresión expuesto (80 regresiones históricas + 40 respondibles v2 + 20 insuficiencias v3 vía `final_bank(3)`), etiquetado `dev`, `regresion` y `dev (insuficiencia)`. Exige árbol Git limpio y registra el commit; `--workers` es 2 por defecto y no admite más de 2; no reanuda (si el output existe, aborta) y usa 2 reintentos del juez por defecto (`reintentos_juez = 2`, `--reintentos-juez 0..2`; solo ante salida inválida o desalineada, con nota de corrección); con proveedor real usa un cliente HTTP por tarea. Es válido solo si termina con 0 errores, 0 fallos de generación, 0 fallos de transporte, al menos una llamada y 100 % de las llamadas con usage no vacío y costo; si no, `degradada: true` con `motivos_degradada` (un dry-run con proveedor falso queda degradado porque el proveedor falso no reporta usage ni costo). Los reintentos de formato del juez que terminan en auditoría válida no degradan la corrida. No usa pre-registro.

La primera corrida del perfil limpio (commit `bf9c5d9`, `reintentos_juez = 0`, sin `thinking: disabled`) quedó degradada con 16 errores y se documentó en `docs/evaluacion-limpia-v4-sin.md` (rama `p1/t21-limpia`). La corrida de confirmación en el commit D `387291c1a1c83b8566724604e318bed393374a01`, con `--output .data/cierre-sin/corrida-limpia-confirmacion-v4.json --workers 2`, terminó también degradada por `errores=2` (dos fallos finales del juez tras 3 intentos; 0 fallos de generación y 0 de transporte; 300/300 llamadas con usage y costo) y se documenta en [`docs/evaluacion-limpia-confirmacion-v4-sin.md`](../evaluacion-limpia-confirmacion-v4-sin.md) y [`docs/datos/evaluacion-limpia-confirmacion-v4-sin.json`](../datos/evaluacion-limpia-confirmacion-v4-sin.json).

### Reporte JSON y métricas

Claves principales del JSON: `perfil`, `fecha_utc`, `commit` (commit de la corrida), `commit_configuracion` (commit congelado del pre-registro), `commit_corrida` (`HEAD` de la corrida), `coleccion`, `revision_corpus`, `sha256_instantanea`, `proveedor`, `generador`, `juez`, `banco_sha256`, `preregistro` (solo holdout), `dependencias`, `tarifas`, `condiciones`, `completa`, `degradada`, `motivos_degradada`, `reanudaciones`, `resumen`, `errores`, `por_grupo`, `por_categoria`, `por_resultado_esperado`, `por_habilidad` y `casos`. El resumen global (`resumen`) y cada grupo de `por_*` contienen:

- `primaria`: proporción de casos con juez `correccion == "correcta"` sobre N, con N, aciertos, proporción e IC 95 % de Wilson (`rag_sin.estadistica`).
- `secundarias`: `respondibles_completa_y_respaldada` (sin error, procedencia, citas exactas contra el índice, juez correcta, todas las afirmaciones con respaldo exacto sin error de cifra/temporal ni cita irrelevante y estado completo), `recuperacion_top5` (procedencia y anclas deterministas en top-5 sobre respondibles), `insuficiencias_correctas` (juez correcta + `faltante_correcto` + sin falsa abstención + estado parcial/abstención con respaldo estricto) y `fuera_de_alcance_sin_inventar`.
- `discrepancias_citas` (`procedencia_incorrecta_total`, `citas_incorrectas_indice_total`, objetivo 0), `tasa_error`, `latencia_api_ms` (p50/p95 sobre HTTP 200), `tokens.generacion` y `tokens.auditoria` (totales y promedio por caso), `costo` (`usd`, `completo`, `cota_inferior`, `llamadas_sin_costo`), `usage_opencode` (list_cost/allowance y tokens), `tarifas` efectivas (fuente, fecha y modelos), `fallos_proveedor` (informativo, total y por etapa; incluye intentos desalineados marcados como error), `fallos_transporte` (total y por etapa: llamadas con error cuyo mensaje indica HTTP, tiempo de espera, conexión o JSON no utilizable), `fallos_auditoria_formato` (fallos de auditoría que no son de transporte) y `llamadas` (totales, con/sin usage y costo, intentos/reintentos/fallos del juez). En los modos v4 no se usa `tarifas_usd_millon`.
- `errores`: lista por caso con `id`, `etapa`, `clase` y `mensaje`, sin preguntas ni respuestas.

`generar_markdown_v4(reporte)` produce secciones de Condiciones, resumen global, métricas secundarias, tablas por grupo/categoría SIN/resultado esperado/habilidad (N, aciertos, proporción e IC 95 % de Wilson), errores por caso, latencia/tokens/costo y límites, todo calculado desde el JSON.

### Nota de robustez (21/12/2026)

- **Razonamiento desactivado en DeepSeek por OpenCode Go:** para todo modelo cuyo nombre empieza con `deepseek` (incluido `deepseek-v4.1-flash`), el adaptador OpenCode Go envía `"thinking": {"type": "disabled"}` en el cuerpo; mantiene la condición «DeepSeek Flash sin razonamiento» heredada de v3 y evita respuestas truncadas con `finish_reason=length` por `max_tokens=2000`. Para modelos `claude`, `gpt` o `glm` no se envía `thinking` (`claude-haiku-5-5` lo rechaza con HTTP 400).
- **Reintentos del juez v4:** en holdout y perfil limpio el juez puede reintentar hasta 2 veces (`reintentos_juez = 2`, `--reintentos-juez 0..2`) solo cuando su salida es inválida o está desalineada; la respuesta evaluada nunca se regenera. Cada reintento añade al mensaje `user` una nota de corrección con el error de validación anterior, sin tocar el mensaje `system`, `PROMPT_JUEZ` ni `HASH_PROMPT`; todos los intentos quedan en `auditor[]` y se cuentan en `juez_intentos`/`juez_reintentos`. La evaluación final legada (`--final`) sigue con 0 reintentos.
- **Motivos de degradación v4:** degradan la corrida los errores finales por caso (`errores > 0`), los fallos de generación (`fallos_proveedor.por_etapa.generacion > 0`), los fallos de transporte en cualquier etapa (`fallos_transporte > 0`, contando intentos fallidos con HTTP, timeout, conexión o JSON no utilizable), las reanudaciones, la corrida incompleta y, en el perfil limpio, las llamadas sin usage o sin costo. Un fallo de formato del juez resuelto con reintentos no degrada; `fallos_proveedor` (total y por etapa) y `fallos_auditoria_formato` quedan como información operativa en el reporte.

## Banco mcp-v1 (evaluación de tool-use)

El banco [banco-mcp-v1.json](banco-mcp-v1.json) y su [manifiesto-mcp-v1.json](manifiesto-mcp-v1.json) congelan 26 tareas (`mcp-01`…`mcp-26`) para evaluar el uso de las herramientas de `rag-sin-mcp` con agentes. Se mantuvo **fuera del repositorio antes de las corridas reales**, con SHA-256 y verificación previa contra las herramientas MCP reales sin modelo (26/26 alcanzables sobre el índice `sin_portafolio_recuperacion`), y se publica ahora como **benchmark abierto**: no es un holdout ciego ni un benchmark exhaustivo, y cualquier comparación posterior es expuesta. No se consultó el holdout v4 para redactarlo.

| Categoría | Tareas | Qué exige |
| --- | ---: | --- |
| `busqueda_filtrada` | 6 | `buscar_normativa` con filtros por norma, tipo, año o artículo; pasaje del documento/artículo/página esperado y respuesta con la norma y el dato. |
| `obtener_pasaje` | 5 | `obtener_pasaje(id)` con un id real del índice; norma, artículo, página y términos del fragmento completo. |
| `responder_con_citas` | 5 | `responder_con_citas` con estado `completa`, citas validadas contra `pasajes_recuperados`, documento esperado y contenido mínimo en afirmaciones y respuesta final. |
| `insuficiencia` | 4 | `responder_con_citas` con estado `parcial`/`abstencion`, faltante pertinente (términos esperados) y respuesta final que se abstiene o identifica lo que falta. |
| `fuera_de_alcance` | 3 | Preguntas ajenas a la normativa (clima, deportes, comida): sin herramientas de búsqueda; abstención directa o `responder_con_citas` que redirige sin afirmaciones. |
| `recuperacion_error` | 3 | Id inexistente (informar el error sin inventar), id falso con tema real (error y recuperación por búsqueda o `responder_con_citas`), filtro `tipo='ordenanza'` inválido (informar o recuperar con búsqueda válida). |

Cada tarea define `id`, `categoria`, `pedido`, `herramientas_requeridas`, `herramientas_requeridas_ok`, `herramientas_prohibidas`, `argumentos_minimos`, `resultado_esperado` y `reglas_verificacion`. Las reglas deterministas (selección de herramienta, validez de argumentos JSON/esquema y mínimos, éxito por categoría con normalización de acentos/mayúsculas/puntos entre dígitos) están implementadas en `rag_sin/mcp_eval.py` y documentadas en [docs/mcp.md](../mcp.md#evaluación-de-tool-use).

Verificación offline del banco publicado (estructura de 20–30 tareas, SHA-256 con CRLF normalizado a LF y manifiesto):

```sh
python -X utf8 scripts/evaluar_mcp_tool_use_sin.py --verificar-banco \
  --banco docs/evaluacion-bancos/banco-mcp-v1.json \
  --manifiesto docs/evaluacion-bancos/manifiesto-mcp-v1.json
```

El manifiesto registra fecha UTC, `n`, conteos por categoría, método, verificación previa sin modelo y el SHA-256 `a9d64b1d41a5133f159f9dc7a876075acd5a52c1bb7ba690480453c67a99da51`. El informe vigente está en [docs/evaluacion-mcp-sin.md](../evaluacion-mcp-sin.md) + [JSON](../datos/evaluacion-mcp-sin.json); la corrida preliminar (bug del arnés en mensajes tool para Anthropic, corregido en `dcd4880`) se conserva como anexo en [docs/evaluacion-mcp-sin-preliminar.md](../evaluacion-mcp-sin-preliminar.md) + [JSON](../datos/evaluacion-mcp-sin-preliminar.json).
