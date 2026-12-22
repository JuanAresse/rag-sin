# Pre-registro del holdout ciego v4

Este documento acompaña al archivo [`preregistro-v4.json`](preregistro-v4.json), que es el que
verifica el evaluador. Congela la configuración y el compromiso del banco holdout v4 antes de su
corrida única. No contiene preguntas, anclas ni contenidos del banco privado.

## Identidad y huellas

- **Versión del pre-registro:** 1
- **Fecha UTC:** `2026-12-22T00:29:20Z`
- **Commit de configuración congelada:** `50d047196eb3b15249a8c3b7aa8d40b68311c2e3`
- **SHA-256 del banco (LF normalizado):** `7008a43d1911663cb62c5d3a7dbd3c0268ebee31c084ed9309cd6860fb134346`
- **N:** 60 casos
- **Revisión de corpus:** `ac805991428a8465c33be95f`
- **SHA-256 de la instantánea:** `38c17c495fb5c94ac9c5fd6d892c35ac0b4707e351574e595b38476e365a6472`
- **Colección física:** `sin_judicial_fc6504b8a67a5cc9311bce2c`

El commit pre-registrado es el commit de configuración congelada (primer padre del commit que
agrega este pre-registro). El evaluador acepta el commit de configuración o su hijo directo cuando
ese hijo solo agrega `docs/evaluacion-bancos/preregistro-v4.json` y/o `preregistro-v4.md`; el
reporte registra `commit`, `commit_configuracion` y `commit_corrida`.

## Composición y estratos

| Categoría SIN | Respondibles | Insuficiencias | Total |
| --- | ---: | ---: | ---: |
| Ley | 6 | 4 | 10 |
| Decreto | 6 | 4 | 10 |
| Resolución | 6 | 4 | 10 |
| Disposición | 6 | 4 | 10 |
| Dictamen | 6 | 4 | 10 |
| Fuera de alcance | — | — | 10 |
| **Total** | **30** | **20** | **60** |

Estratos por categoría y resultado esperado (`por_categoria_resultado`):

| Clave | Casos |
| --- | ---: |
| `decreto|evidencia_insuficiente` | 4 |
| `decreto|respuesta_con_evidencia` | 6 |
| `dictamen|evidencia_insuficiente` | 4 |
| `dictamen|respuesta_con_evidencia` | 6 |
| `disposición|evidencia_insuficiente` | 4 |
| `disposición|respuesta_con_evidencia` | 6 |
| `fuera_de_alcance|fuera_de_alcance` | 10 |
| `ley|evidencia_insuficiente` | 4 |
| `ley|respuesta_con_evidencia` | 6 |
| `resolución|evidencia_insuficiente` | 4 |
| `resolución|respuesta_con_evidencia` | 6 |

Estratos por habilidad (`por_habilidad`):

| Habilidad | Casos |
| --- | ---: |
| `acto de designación ausente` | 1 |
| `actuación posterior ausente` | 3 |
| `cifras tabulares cotejadas` | 3 |
| `comparación entre normas` | 3 |
| `contenido no transcrito` | 1 |
| `dato no consignado` | 1 |
| `dato no cotejado` | 2 |
| `ejecución efectiva ausente` | 10 |
| `fuera_de_alcance` | 10 |
| `identificación exacta` | 19 |
| `insuficiencia` | 20 |
| `paráfrasis` | 12 |
| `referencia entre normas/artículos` | 12 |
| `reglamentación ausente` | 1 |
| `remisión normativa sin texto` | 1 |
| `temporalidad/versión` | 7 |

## Modelos, prompts y configuración

- **Proveedor:** `opencode_go`
- **Generador:** `deepseek-v4.1-flash`
- **Juez:** `claude-haiku-5-5` (familia distinta al generador)
- **Prompt del generador (SHA-256):** `55fcb657bf72edcd17ca1e30723c2d034346d8789005c061dceadbcbc0e50f36`
- **Prompt del juez (SHA-256):** `194da76bcfc820a18f72eb5fb029352b05ed1957be4ffab83b72ca155df7a008`
- **Rúbrica del juez:** `v4`
- **Configuración:** `{"presupuesto_pasajes": 5, "max_busquedas": 4, "hibrida": true, "reintentos_juez": 2}`

### Política de reintentos y razonamiento

- **Reintentos del juez:** 2 por defecto en holdout y perfil limpio (`reintentos_juez: 2`, `--reintentos-juez 0..2`), solo ante salida inválida o desalineada. Cada reintento añade al mensaje `user` una nota de corrección con el error de validación anterior, sin modificar el mensaje `system`, `PROMPT_JUEZ` ni `HASH_PROMPT`; la respuesta evaluada nunca se regenera. Todos los intentos se registran en `auditor[]` y se cuentan en `juez_intentos` y `juez_reintentos`; la evaluación final legada (`--final`) sigue con 0 reintentos.
- **Razonamiento desactivado en DeepSeek:** en OpenCode Go, los modelos de familia `deepseek` (incluido el generador `deepseek-v4.1-flash`) se llaman con `"thinking": {"type": "disabled"}` para conservar la condición «DeepSeek Flash sin razonamiento» heredada de v3; los modelos de otras familias (`claude-haiku-5-5`, `gpt`, `glm`) no reciben ese campo.
- **Degradación:** un fallo de formato del juez resuelto con reintentos no degrada la corrida; sí la degradan los errores finales por caso, los fallos de generación, los fallos de transporte en cualquier etapa, las reanudaciones, la corrida incompleta y, en el perfil limpio, las llamadas sin usage o sin costo.

## Tarifas

Fuente: usage.opencode.list_cost (OpenCode Go); fecha: 2026-12-21.

| Modelo | Entrada (USD / millón) | Salida (USD / millón) |
| --- | ---: | ---: |
| `deepseek-v4.1-flash` | 0.15 | 0.60 |
| `claude-haiku-5-5` | 0.10 | 0.50 |

## Métricas

- **Primaria:** proporción de casos con juez correccion == correcta sobre N, con IC 95 % de Wilson.
- **Secundarias:** `respondibles_completa_y_respaldada`, `recuperacion_top5`, `insuficiencias_correctas`, `fuera_de_alcance_sin_inventar`.

## Huellas de bancos previos

| Archivo | SHA-256 (LF normalizado) |
| --- | --- |
| `banco-final.json` | `2ab6372719362bfda51287439793c003c7776a24bdb6b6d794131be39b0872fb` |
| `banco-final-v2.json` | `234944d625c242967c2994eccf93a5a0740c05b7ef2f3544f1b0462894ac0a74` |
| `banco-final-v3.json` | `ec429d1143e0a1b1fff9d3f8a478aa985e53ab520db11ab2ab1fcd1a65351774` |
| `registro-evaluacion-desarrollo-sin.json` | `72066c5bccb6d24d21f8bb08ff19d203ecebf5efcabe1266df4534c9ea20be60` |

## Declaración de ceguera

El holdout v4 se redactó únicamente contra la instantánea documental cerrada (corpus-cierre-sin.json.gz: 61 documentos y 1.502 páginas) y los registros de celdas cotejadas, sin ejecutar recuperación, búsqueda, generación ni llamadas a proveedores durante su redacción. Fue redactado por un agente y verificado offline con el verificador de bancos v4; el banco permanece en una carpeta privada ignorada por Git hasta después de la corrida única y no se ajustó el sistema ni la configuración sobre estos casos.

## Cómo se verificará

Antes de cualquier llamada al proveedor, el evaluador (`scripts/evaluar_respuestas_sin.py --holdout-v4`)
comprueba sin red: SHA-256 normalizado del banco, `n` y estratos recomputados, revisión de corpus e
instantánea, árbol Git limpio, commit de configuración (o su hijo directo que solo agrega este
pre-registro), colección física publicada, proveedor, modelos, hashes de prompts y rúbrica,
configuración (`presupuesto_pasajes=5`, `max_busquedas=4`, `hibrida=true`; el JSON además fija `reintentos_juez=2`), tarifas, métricas,
huellas de bancos previos y declaración de ceguera. Cualquier diferencia aborta con
`ErrorPreregistro` sin llamar al proveedor. La verificación offline del banco privado se ejecuta con
`python -X utf8 scripts/verificar_bancos_evaluacion_sin.py --version 4 --banco <ruta-privada>/banco-holdout-v4.json`.
