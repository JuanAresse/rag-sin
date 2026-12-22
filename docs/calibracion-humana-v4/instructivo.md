# Instructivo de calibración humana ciega

## Objetivo

Calificar 40 respuestas de la muestra ciega en unos 45 minutos, usando solo la muestra, la rúbrica y la planilla. El resultado permite medir cuánto coincide la evaluación humana con la evaluación automática.

## Regla de ceguera

- No abras el reporte JSON de resultados con juicios antes de terminar de llenar la planilla. Ese archivo contiene el veredicto automático y el orden original; mirarlo antes invalida la calibración. El paquete no incluye archivo de clave ni veredictos automáticos.
- No busques el veredicto automático en otros archivos del repositorio mientras calificás.
- Calificá en el orden H-01 a H-40; si necesitás pausar, anotá en `notas` dónde quedaste.
- Si tenés dudas sobre un caso, resolvelas con la rúbrica y dejá constancia en `notas`; no consultes la evaluación automática para decidir.
- Al terminar, guardá la planilla y recién entonces se corre el análisis.

## Materiales

- `muestra.md`: los 40 casos con pregunta, anotación esperada, pasajes recuperados y respuesta evaluada.
- `rubrica.md`: definiciones de veredicto y dimensiones, ejemplos y reglas de desempate.
- `planilla.csv`: una fila por caso (`H-01` a `H-40`) para completar.
- `manifiesto.json`: metadatos y hashes del paquete; no contiene el veredicto automático ni el orden original.

## Pasos

1. Leé `rubrica.md` completa (5 minutos).
2. Abrí `muestra.md` y recorré los casos en orden. Para cada uno leé la pregunta, la anotación esperada (qué se considera respuesta correcta), los pasajes recuperados y la respuesta evaluada.
3. Decidí primero el veredicto global (`correcta`, `parcial` o `incorrecta`) y después las tres dimensiones: `respaldo_afirmaciones`, `faltante_correcto` y `falsa_abstencion`.
4. Anotá en `notas` cualquier duda, regla de desempate aplicada o comentario breve (opcional). Evitá escribir ahí datos personales.
5. Repetí para los 40 casos. Tiempo objetivo: unos 45 minutos en total (aproximadamente un minuto por caso).

## Cómo llenar `planilla.csv`

- Mantené el encabezado exacto: `id_ciego,veredicto,respaldo_afirmaciones,faltante_correcto,falsa_abstencion,notas`.
- No cambies ni borres la columna `id_ciego` ni el orden de las filas `H-01` a `H-40`.
- Valores permitidos:
  - `veredicto`: `correcta`, `parcial` o `incorrecta`.
  - `respaldo_afirmaciones`: `exacto`, `parcial`, `sin_respaldo` o `no_aplica`.
  - `faltante_correcto`: `si`, `no` o `no_aplica`.
  - `falsa_abstencion`: `si` o `no`.
  - `notas`: texto libre; si contiene comas, encerralo entre comillas dobles.
- Completá las 40 filas: una fila incompleta o un valor fuera de la lista hace que el análisis rechace la planilla.
- Guardá el archivo como CSV UTF-8 en la misma carpeta del paquete, con el nombre `planilla.csv` (sobrescribí la plantilla vacía). Si usás una hoja de cálculo, verificá que las comillas y los acentos se conserven.

## Dónde guardar y qué sigue

- Guardá la planilla completada en la carpeta del paquete (por ejemplo, `docs/calibracion-humana-v4/planilla.csv`) y no la envíes por canales informales.
- Al terminar, avisá a quien analiza. El análisis se corre con:

```powershell
python -X utf8 scripts/calibracion_humana_sin.py analizar --paquete <carpeta-del-paquete> --reporte <resultado-holdout.json> --planilla <carpeta-del-paquete>/planilla.csv --evaluador "<quién completa la planilla>" --evaluador-tipo <persona|agente_externo|otro> --salida-json <analisis.json> --salida-md <analisis.md>
```

- Si aparecen desacuerdos, se genera `planilla-adjudicacion.csv` con una fila por desacuerdo para registrar la decisión final (`veredicto_final` y `nota`) y volver a correr el análisis con `--adjudicacion <ruta>`.
- El paquete se genera de forma reproducible con:

```powershell
python -X utf8 scripts/calibracion_humana_sin.py generar --reporte <resultado-holdout.json> --salida <carpeta-del-paquete> --n 40 --semilla 20261221
```
