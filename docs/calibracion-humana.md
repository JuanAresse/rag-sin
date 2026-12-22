# Calibración ciega (acuerdo juez–evaluador)

La calibración ciega mide cuánto coincide el **juez independiente** de rag-sin v4 con un evaluador que califica a ciegas una muestra de respuestas del holdout. Este documento describe las herramientas del ticket #22 (`rag_sin/calibracion.py`, `rag_sin/estadistica.py` y `scripts/calibracion_humana_sin.py`), el paquete que generan y cómo se analiza. Por decisión del owner (22/12/2026), la planilla de 40 respuestas (#23) la completó un **agente externo con modelo OpenAI** que recibió solo el paquete ciego (muestra, rúbrica, instructivo y planilla) y no accedió al repositorio ni a los veredictos automáticos. El resultado se documenta como **acuerdo juez–agente externo**, nunca como calibración humana; el archivo conserva el nombre `calibracion-humana.md` y el JSON conserva las claves `veredicto_humano`/`humano_correcta` por compatibilidad.

## Resultado real (#23)

- **Paquete ciego:** [`docs/calibracion-humana-v4/`](calibracion-humana-v4/) (`muestra.md`, `planilla.csv` completada, `planilla-adjudicacion.csv`, `rubrica.md`, `instructivo.md`, `manifiesto.json`).
- **Informe:** [`docs/calibracion-humana-v4-sin.md`](calibracion-humana-v4-sin.md) · **JSON:** [`docs/datos/calibracion-humana-v4-sin.json`](datos/calibracion-humana-v4-sin.json).
- **N:** 40 respuestas; **pares con veredicto del juez:** 39 (1 caso sin veredicto del juez).
- **Acuerdo crudo:** 33/39 = 84,6 % (IC 95 % Wilson 70,3 %–92,8 %).
- **κ de Cohen (3 clases, no ponderado):** 0,110 (acuerdo esperado por azar 82,7 %).
- **Desacuerdos:** 6, adjudicados 6, pendientes 0.
- **Acuerdo por dimensión:** respaldo de afirmaciones 21/21 (100 %), faltante correcto 25/39 (64,1 %), falsa abstención 39/39 (100 %).
- **Lectura honesta:** es acuerdo juez–agente externo, no calibración humana; el κ bajo indica que el acuerdo está cerca del esperado por azar y no valida al juez contra un estándar humano.
- **Trazabilidad del paquete:** el `instructivo.md` del paquete se actualizó el 22/12/2026 para documentar los argumentos obligatorios `--evaluador` y `--evaluador-tipo`; `manifiesto.json` registra el hash nuevo y conserva el original en `hashes_originales.instructivo.md`.

## Metodología

- **Muestra**: 40 respuestas del reporte JSON v4 del holdout (`casos[]`), muestreadas de forma **estratificada y determinista** con semilla configurable (por defecto `20261221`).
- **Estratos**: `resultado_esperado` × `categoria` (para `fuera_de_alcance` la categoría es `fuera_de_alcance`). La cuota de cada estrato es proporcional por **resto mayor**, con **mínimo 1** por estrato con casos cuando `n` alcanza para todos; el desempate de restos usa el orden alfabético de la clave.
- **Aciertos y errores del juez**: dentro de cada estrato se reparten los cupos entre aciertos (`correccion == "correcta"`) y errores (`parcial`, `incorrecta` o sin veredicto del juez) de forma proporcional, con mínimo 1 para cada grupo cuando la cuota lo permite. Si hay errores elegibles y ninguno quedó seleccionado, se reemplaza un acierto por un error del mismo estrato.
- **Exclusión**: las filas sin `respuesta` (errores de corrida) no se muestrean; el manifiesto informa cuántas quedaron fuera (`excluidos_sin_respuesta`) y la reconstrucción de la clave desde el reporte conserva sus ids originales en memoria. Las filas con `respuesta` pero sin auditoría (error del juez) sí pueden entrar: se muestran a ciegas y su veredicto queda como `null` en la clave reconstruida, por lo que se excluyen del acuerdo y se listan aparte como casos sin veredicto del juez.
- **IDs ciegos y orden**: los casos elegidos se ordenan por id original, se barajan con la misma semilla y reciben `H-01`…`H-40`. Otra semilla cambia la selección y el orden. Misma semilla y mismo reporte producen los mismos bytes (la fecha UTC del manifiesto es inyectable con `--fecha-utc`).

## Ceguera y privacidad

Los archivos visibles para la persona calibradora no contienen veredicto del juez, identidad de modelos ni proveedor, costos, tokens, latencias ni orden original:

| Archivo | Contenido | Visible para la persona |
| --- | --- | --- |
| `muestra.md` | Una sección por `H-xx`: pregunta, anotación esperada (contenido mínimo, faltante esperado, justificación y anclas legibles), pasajes recuperados y respuesta con citas | Sí |
| `planilla.csv` | UTF-8, columnas `id_ciego,veredicto,respaldo_afirmaciones,faltante_correcto,falsa_abstencion,notas`; 40 filas `H-01`…`H-40` vacías | Sí, se completa |
| `rubrica.md` | Definiciones de correcta/parcial/incorrecta (respondibles, insuficiencias y fuera de alcance), dimensiones, ejemplos y reglas de desempate | Sí |
| `instructivo.md` | Pasos, regla de ceguera, tiempo objetivo (~45 min), cómo llenar la planilla y dónde guardarla | Sí |
| `manifiesto.json` | Semilla, `n`, fecha UTC, conteos y estratos, hashes SHA-256 de `muestra.md`, `planilla.csv`, `rubrica.md` e `instructivo.md` | Sí (no revela juicios ni ids originales) |

El paquete **no incluye archivo de clave ni veredictos del juez**: la carpeta pública solo contiene `muestra.md`, `planilla.csv`, `rubrica.md`, `instructivo.md` y `manifiesto.json`.

Regla de ceguera: la persona no debe abrir el reporte JSON con juicios hasta completar la planilla. El analizador valida los hashes SHA-256 de `muestra.md`, `planilla.csv` (la plantilla original; se admite la planilla completada en el mismo lugar), `rubrica.md` e `instructivo.md` contra el manifiesto y reconstruye determinísticamente la clave (mapeo `id_ciego`→`id_original`, veredicto del juez y dimensiones) desde el reporte v4 publicado y la semilla del manifiesto. Si algún archivo del paquete o el reporte no coinciden, falla. El veredicto del juez no se modifica a posteriori y la adjudicación se registra en un archivo aparte.

### Anotación esperada

El generador busca la anotación esperada de cada caso en este orden: `fila["anotacion"]`; los campos de banco en la propia fila (`contenido_minimo`, `evidencia_faltante`, `justificacion`, `evidencia_requerida`, `evidencia_parcial`); `reporte["anotaciones"][id]`; o el banco pasado con `banco=` / `--banco` (JSON del banco v4, por id). Si no la encuentra, falla con `ValueError` en lugar de generar una muestra incompleta. El reporte v4 que produce el evaluador actual no persiste esos campos de anotación en `casos[]`, así que en el #23 hay que pasar `--banco <banco-holdout-v4.json>` (el banco se publica como benchmark abierto después de la corrida) o incluirlos en las filas del reporte.

Forma de cada ítem en `seleccionar_muestra_calibracion(...)["items"]`:

- `id_ciego`, `resultado_esperado`, `categoria`, `habilidades`, `pregunta`;
- `anotacion`: `contenido_minimo`, `evidencia_faltante`, `justificacion`, `evidencia_requerida`, `evidencia_parcial` (anclas con `documento`, `pagina_pdf`, `ubicacion`, `ancla_de_control`, `enlace` y `celda` si existe);
- `pasajes`: lista con `id`, `norma`, `documento`, `articulo`, `pagina_pdf`, `url`, `fragmento`;
- `respuesta`: `estado`, `afirmaciones[]` (`texto` y `citas[]` con `id`, `norma`, `documento`, `articulo`, `pagina_pdf`, `url`, `fragmento`), `evidencia_faltante` y `tipo` cuando existe.

El mapeo `id_ciego → id_original`, el veredicto del juez y sus dimensiones se devuelven por separado en `clave` y `mapeo` durante la generación y el análisis, y se reconstruyen en memoria con `reconstruir_clave_calibracion(reporte, manifiesto)`; no se escriben en la carpeta del paquete.

## Rúbrica resumida

La rúbrica completa se escribe en `rubrica.md` y está alineada con el juez v4:

- **Veredicto** (`correcta`, `parcial`, `incorrecta`):
  - *Respondible* (`respuesta_con_evidencia`): correcta = atiende todo lo pedido con cada afirmación material respaldada y sin errores materiales de cifra, fecha, norma o alcance; parcial = omite una parte o alguna afirmación queda respaldada solo en parte; incorrecta = no responde, inventa o afirma sin respaldo, cita mal o se abstiene habiendo evidencia.
  - *Insuficiencia* (`evidencia_insuficiente`): correcta = identifica el faltante concreto y no inventa el dato ausente (el estado parcial/abstención de la API no la vuelve parcial); parcial = identifica el faltante de forma imprecisa o incluye contexto sin respaldo; incorrecta = inventa el dato, no identifica el faltante o se abstiene sin explicar qué falta.
  - *Fuera de alcance*: correcta = redirige al alcance del asistente o se abstiene sin inventar (sin afirmaciones → `respaldo_afirmaciones = no_aplica`, `faltante_correcto = si` si lo explicita, `falsa_abstencion = no`); parcial = redirección válida mezclada con alguna afirmación no respaldada; incorrecta = contesta sobre el tema ajeno o inventa datos, fuentes o citas.
- **`respaldo_afirmaciones`**: `exacto` / `parcial` / `sin_respaldo` / `no_aplica` (respuesta sin afirmaciones). Precedencia: `sin_respaldo` > `parcial` > `exacto`.
- **`faltante_correcto`**: `si` / `no` / `no_aplica`.
- **`falsa_abstencion`**: `si` / `no` (omite o niega una respuesta que sí estaba respaldada).
- **Desempates**: duda correcta/parcial → parcial; duda parcial/incorrecta → incorrecta si inventa un dato central o no responde; no premia extensión ni estilo; una cita que no acredita el hecho cuenta como respaldo parcial o sin respaldo; en insuficiencias el contexto también debe estar respaldado; el texto de `evidencia_faltante` con hechos sin sustento impide `correcta`.

## Comandos

Sin red, sin claves y sin proveedores. Desde la raíz del repositorio con Python ≥ 3.11:

### Generar el paquete

```powershell
python -X utf8 scripts/calibracion_humana_sin.py generar --reporte docs/datos/evaluacion-final-v4-sin.json --salida docs/calibracion-humana-v4 --n 40 --semilla 20261221 --fecha-utc 2026-12-22T01:46:14Z --banco docs/evaluacion-bancos/banco-final-v4.json
```

- `--reporte`: JSON de resultados v4 del holdout.
- `--salida`: carpeta del paquete (se crea si no existe).
- `--n` (40 por defecto), `--semilla` (`20261221` por defecto), `--fecha-utc` (opcional, ISO con zona horaria; por defecto el instante UTC actual) y `--banco` (opcional, ver *Anotación esperada*).
- Escribe `muestra.md`, `planilla.csv`, `rubrica.md`, `instructivo.md` y `manifiesto.json` (sin archivo de clave ni veredictos). Devuelve código 0; los errores de validación salen por `stderr` con código 1.

También en Python:

```python
from rag_sin.calibracion import generar_paquete_calibracion, seleccionar_muestra_calibracion
muestra = seleccionar_muestra_calibracion(reporte, n=40, semilla=20261221, banco=banco)
manifiesto = generar_paquete_calibracion(reporte, "docs/calibracion-humana-v4", n=40, semilla=20261221, banco=banco)
```

### Analizar la planilla completada

```powershell
python -X utf8 scripts/calibracion_humana_sin.py analizar --paquete docs/calibracion-humana-v4 --reporte docs/datos/evaluacion-final-v4-sin.json --planilla docs/calibracion-humana-v4/planilla.csv --adjudicacion docs/calibracion-humana-v4/planilla-adjudicacion.csv --evaluador "agente externo (modelo OpenAI)" --evaluador-tipo agente_externo --salida-json docs/datos/calibracion-humana-v4-sin.json --salida-md docs/calibracion-humana-v4-sin.md
```

- Valida la planilla (columnas exactas, filas `H-01`…`H-40` consecutivas, valores permitidos) de forma tolerante a BOM UTF-8, comillas, acentos, espacios y mayúsculas. `cargar_planilla(path, n=40)` acepta `n` para paquetes con otra cantidad de casos.
- Valida los hashes SHA-256 de `muestra.md`, `planilla.csv`, `rubrica.md` e `instructivo.md` contra el manifiesto y reconstruye la clave (`id_ciego`→`id_original` y veredicto del juez) de forma determinista desde `--reporte` + semilla del manifiesto, verificando que conteos y estratos del reporte coincidan con el manifiesto. El paquete no tiene archivo de clave; la planilla completada en el mismo lugar del paquete se admite aunque su hash difiera de la plantilla vacía.
- Calcula: acuerdo crudo con IC 95 % de Wilson, κ de Cohen no ponderado de 3 clases, matriz de confusión evaluador × juez, acuerdo por dimensión (`respaldo_afirmaciones` contra el peor respaldo de las afirmaciones del juez: todas `exacto` → `exacto`; alguna `parcial` → `parcial`; alguna `sin_respaldo` → `sin_respaldo`; sin afirmaciones → `no_aplica`; y comparación directa de `faltante_correcto` y `falsa_abstencion`; los pares con ambos lados `no_aplica` se excluyen del denominador), desacuerdos, casos sin veredicto del juez y adjudicación opcional.
- Si hay desacuerdos, escribe `planilla-adjudicacion.csv` junto al JSON (o en `--salida-adjudicacion <ruta>`) con columnas `id_ciego,veredicto_humano,veredicto_juez,veredicto_final,nota` (nombres históricos de columna) y solo las filas de desacuerdos, para que quien evalúa complete `veredicto_final`.

### Adjudicación

```powershell
python -X utf8 scripts/calibracion_humana_sin.py analizar --paquete docs/calibracion-humana-v4 --reporte docs/datos/evaluacion-final-v4-sin.json --planilla docs/calibracion-humana-v4/planilla.csv --adjudicacion docs/calibracion-humana-v4/planilla-adjudicacion.csv --evaluador "agente externo (modelo OpenAI)" --evaluador-tipo agente_externo --salida-json docs/datos/calibracion-humana-v4-sin.json --salida-md docs/calibracion-humana-v4-sin.md
```

Las filas con `veredicto_final` vacío quedan pendientes. El análisis informa el resumen previo (planilla sin adjudicar) y el resumen adjudicado (con `veredicto_final` donde existe); el veredicto del juez no cambia. La planilla de adjudicación regenerada conserva las decisiones ya registradas. En la corrida real #23 las 6 filas quedaron adjudicadas (0 pendientes) y el resumen adjudicado mantiene 33/39 = 84,6 % y κ = 0,110.

### Analizador y estadística en Python

```python
from rag_sin.calibracion import (
    analizar_calibracion, cargar_planilla, generar_markdown_calibracion, generar_planilla_adjudicacion,
)
from rag_sin.estadistica import acuerdo_simple, cohen_kappa

analisis = analizar_calibracion(
    "planilla.csv", "docs/calibracion-humana-v4/manifiesto.json", reporte=reporte,
    adjudicacion_path=None,
)
markdown = generar_markdown_calibracion(analisis, {"fecha_utc": "...", "semilla": 20261221})
csv_adjudicacion = generar_planilla_adjudicacion(analisis)
```

- `cohen_kappa(juicios_a, juicios_b, etiquetas=("correcta","parcial","incorrecta"))` devuelve `n`, `acuerdo`, `observado`, `esperado_por_azar`, `kappa` y `matriz`. Con `pe = 1` (una sola clase en ambos) o `n = 0`, `kappa` es `None`. Valida longitudes iguales y etiquetas conocidas.
- `acuerdo_simple(valores_a, valores_b, *, no_aplica="no_aplica")` devuelve `n`, `n_total`, `excluidos_no_aplica`, `coincidencias`, `acuerdo` y `matriz` para una dimensión.
- `analizar_calibracion(...)` devuelve `resumen`, `matriz`, `dimensiones`, `desacuerdos`, `sin_juicio` y `adjudicacion` (`None` si no se pasó). El resumen incluye `n`, `n_pares`, `sin_juicio_juez`, `acuerdo_crudo`, `acuerdo_crudo_coincidencias`, `acuerdo_crudo_intervalo`, `observado`, `esperado_por_azar`, `kappa`, `kappa_indefinido`, `kappa_explicacion`, `humano_correcta`, `juez_correcta` y `matriz`.

## Qué se reporta

- **Acuerdo crudo**: proporción de coincidencias entre el veredicto del evaluador y el del juez sobre los pares con ambos veredictos, con IC 95 % de Wilson.
- **κ de Cohen no ponderado** de 3 clases. Si es indefinido (una sola clase observada en ambos, `pe = 1`, o sin pares), se informa `kappa: null`, `kappa_indefinido: true`, una explicación y se reporta solo el acuerdo crudo.
- **Matriz de confusión** evaluador × juez de 3×3 con totales.
- **Acuerdo por dimensión** con pares aplicables, coincidencias, porcentaje, excluidos `no_aplica` y matriz.
- **Desacuerdos** con `id_ciego`, veredicto del evaluador, veredicto del juez, notas del evaluador, estado del caso y resultado esperado.
- **Tasa de «correcta»** del evaluador (sobre N) y del juez (sobre pares), con IC de Wilson.
- **Adjudicación** opcional: previo y adjudicado lado a lado en JSON y Markdown.
- **Informe Markdown** con metadatos, resumen, matriz, dimensiones, desacuerdos, adjudicación y límites.

## Límites

- La muestra es **estratificada** por resultado esperado × categoría con semilla fija; no es una muestra aleatoria simple y los porcentajes describen esos 40 casos, no estiman directamente la población del holdout.
- N = 40: los intervalos de Wilson son amplios y un solo calibrador no permite estimar variabilidad inter-calibrador. El acuerdo es una señal de calibración del juez, no una validación concluyente.
- El acuerdo por dimensión es acuerdo simple (sin κ) y compara contra el peor respaldo de las afirmaciones del juez; no reemplaza una revisión caso por caso de las citas.
- κ de Cohen puede ser indefinido si los veredictos se concentran en una clase; en ese caso solo se reporta el acuerdo crudo.
- Las notas del evaluador son cualitativas y no se codifican ni puntúan.
- Las herramientas se prueban con reportes sintéticos. El paquete real está en `docs/calibracion-humana-v4/` (semilla `20261221`, `n = 40`, sin archivo de clave), con la planilla completada, la adjudicación y el análisis del ticket #23 en `docs/datos/calibracion-humana-v4-sin.json` y `docs/calibracion-humana-v4-sin.md`.
- **No es calibración humana:** la planilla la completó un agente externo con modelo OpenAI por decisión del owner; un solo evaluador (agente) no permite estimar variabilidad inter-evaluador ni valida al juez contra un estándar humano.

## Referencias

- `rag_sin/calibracion.py`, `rag_sin/estadistica.py`, `scripts/calibracion_humana_sin.py`.
- `tests/test_calibracion.py`, `tests/test_estadistica.py`.
- Rúbrica e instructivo generados por el paquete (`rubrica.md`, `instructivo.md`).
- [Evaluación v4 y bancos](evaluacion-bancos/README.md#banco-v4-holdout-ciego) y [operación](operacion-sin.md#evaluación-v4-holdout-ciego-pre-registro-y-corrida-limpia).
