"""Audit development answers through POST /consultas on a fixed index revision."""
import argparse
import json
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing
from copy import deepcopy
from dataclasses import replace
from datetime import UTC, datetime
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter

import httpx
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient

sys.path.insert(0, str(Path.cwd()))
from rag_sin.api import Cita, create_app
from rag_sin.contracts import Audit, ClaimAudit  # noqa: F401 (reexportados)
from rag_sin.corpus import read_json, write_atomic
from rag_sin.dense import MODEL, DenseIndex
from rag_sin.evaluacion_v4 import (
    TARIFAS_FECHA_VERIFICADA,
    TARIFAS_FUENTE_VERIFICADA,
    TARIFAS_VERIFICADAS,
    ErrorCorrida,
    abstencion_correcta,
    construir_reporte_v4,
    dependencias_entorno,
    entradas_banco_v4,
    fuera_de_alcance_ok,
    hashes_bancos_previos,
    juicio_estricto_ok,
    planificar_reanudacion_v4,
    sha256_normalizado,
    verificar_preregistro,
)
from rag_sin.index import Index, published_collection
from rag_sin.juez import (
    HASH_PROMPT,
    MAX_REINTENTOS_JUEZ,
    REINTENTOS_DEV,
    REINTENTOS_HOLDOUT,
    REINTENTOS_V4,
    RUBRICA_VERSION,
    ErrorIndependencia,
    ErrorJuez,
    Juez,
    familia_modelo,
    hash_prompt,
    validar_independencia,
)
from rag_sin.providers import ANSWER_PROMPT, Budget, ProviderConfig, create_provider, timeout_proveedor
from rag_sin.reporte import etiqueta_grupo, generar_markdown_v4
from scripts.evaluar_recuperacion_sin import (
    ALIAS,
    ANNOTATIONS,
    BANKS,
    DATA,
    DATABASE,
    DEVELOPMENT,
    development_cases,
    digest,
    family,
    rank_evidence,
)


def development_bank():
    yield from development_cases()
    registry = read_json(DEVELOPMENT)
    for source in registry['fuentes']:
        path = DATA / source['archivo']
        if digest(path) != source['sha256']:
            raise ValueError(f'Banco histórico modificado: {path}')
        bank = read_json(path)
        for case in bank.get('preguntas', bank.get('casos')):
            if case['id'] in source['insuficiencias']:
                yield 'insuficiencia', case, registry['reanotaciones'].get(case['id'], {})


def final_bank(version=3):
    from scripts.verificar_bancos_evaluacion_sin import main as verify
    verify(version)
    yield from (entry for entry in development_cases() if entry[0] == 'regresion')
    if version == 3:
        verify(2)
        previous = read_json(Path('docs/evaluacion-bancos/banco-final-v2.json'))
        for case in previous['casos']:
            if case['resultado_esperado'] == 'respuesta_con_evidencia':
                yield 'final', case, {}
    suffix = '' if version == 1 else f'-v{version}'
    bank = read_json(Path(f'docs/evaluacion-bancos/banco-final{suffix}.json'))
    for case in bank['casos']:
        group = 'insuficiencia' if case['resultado_esperado'] == 'evidencia_insuficiente' else 'final'
        yield group, case, {}


def cost_usd(usage, rates):
    if usage is None:
        return None
    hit = usage.get('prompt_cache_hit_tokens', 0)
    miss = usage.get('prompt_cache_miss_tokens', usage.get('prompt_tokens', 0) - hit)
    return round((hit * rates[0] + miss * rates[1] + usage.get('completion_tokens', 0) * rates[2]) / 1e6, 9)


def audit_citations(result, physical):
    recovered = {c['id']: c for c in result['pasajes_recuperados']}
    return [[recovered.get(c['id']) == c == physical.get(c['id']) for c in claim['citas']]
            for claim in result['afirmaciones']]


def citation_from_point(point):
    p = point.payload
    return Cita(id=str(point.id), documento=p['document_id'], norma=p['title'], revision=p['revision'],
                articulo=p['article'], pagina_pdf=p['page'], url=p['url'], fragmento=p['text']).model_dump()


CLAVES_REANUDACION = (
    'coleccion', 'modelo', 'auditor', 'generador', 'juez', 'reintentos_juez',
    'tarifas_usd_millon', 'bancos_sha256', 'workers', 'solo_insuficiencias',
)


def metadatos_modelos(config):
    """Metadatos de generador y juez, conservando modelo/auditor como texto."""
    return {
        'modelo': config.generation_model,
        'auditor': config.judge_model,
        'proveedor': config.provider,
        'generador': {
            'proveedor': config.provider,
            'modelo': config.generation_model,
            'familia': familia_modelo(config.generation_model),
            'prompt_sha256': hash_prompt(ANSWER_PROMPT),
            'rubrica_version': None,
        },
        'juez': {
            'proveedor': config.provider,
            'modelo': config.judge_model,
            'familia': familia_modelo(config.judge_model),
            'prompt_sha256': HASH_PROMPT,
            'rubrica_version': RUBRICA_VERSION,
        },
    }


def evaluate(index, database, physical, session, entry, rates, catalog, previous=None, *, config=None, budget=None,
             reintentos_juez=REINTENTOS_HOLDOUT):
    group, case, change = entry
    resolved = config or ProviderConfig.from_env()
    validar_independencia(resolved.generation_model, resolved.judge_model, proveedor=resolved.provider)
    shared_budget = budget if budget is not None else Budget(resolved.budget)
    generator = create_provider(session, config=resolved, budget=shared_budget)
    judge_config = replace(resolved, generation_model=resolved.judge_model)
    judge_provider = create_provider(session, config=judge_config, budget=shared_budget)
    juez = Juez(
        judge_provider,
        modelo=resolved.judge_model,
        modelo_generador=resolved.generation_model,
        reintentos_permitidos=reintentos_juez,
    )
    metadatos_juez = juez.metadatos()
    resultado_esperado = case.get('resultado_esperado') or (
        'evidencia_insuficiente' if group == 'insuficiencia' else 'respuesta_con_evidencia')
    row = deepcopy(previous) if previous else {'id': case['id'], 'banco': group, 'familia': family(case), 'pregunta': case['pregunta'],
           'coleccion': physical, 'error': None, 'auditoria': None}
    row['resultado_esperado'] = resultado_esperado
    if resultado_esperado == 'fuera_de_alcance':
        row.setdefault('fuera_de_alcance_ok', False)
    row.update({
        'juez_modelo': metadatos_juez['modelo'],
        'juez_familia': metadatos_juez['familia'],
        'juez_proveedor': metadatos_juez['proveedor'],
        'juez_prompt_sha256': metadatos_juez['prompt_sha256'],
        'juez_rubrica_version': metadatos_juez['rubrica_version'],
    })
    intentos_previos = int(previous.get('juez_intentos') or 0) if previous else 0
    if row.get('auditoria') is None:
        row.setdefault('juez_intentos', intentos_previos)
    else:
        row.setdefault('juez_intentos', len(row.get('auditor', [])))
    row.setdefault('juez_error', None)
    if 'categoria' in case:
        row.update(categoria=case['categoria'], habilidades=case['habilidades'])
    if row['error']:
        row.setdefault('intentos_fallidos', []).append(row['error'])
    row['error'] = None
    for campo in ('error_etapa', 'error_clase', 'error_mensaje'):
        row[campo] = None
    etapa_actual = 'generacion'
    try:
        if 'respuesta' not in row:
            with TestClient(create_app(index, generator.answer), raise_server_exceptions=False) as api:
                start = perf_counter()
                response = api.post('/consultas', json={'pregunta': case['pregunta']})
                row['latencia_ms'] = round((perf_counter() - start) * 1000, 3)
            row['http'] = response.status_code
            response.raise_for_status()
            row['respuesta'] = response.json()
        etapa_actual = 'recuperacion'
        result = row['respuesta']
        retrieved = result['pasajes_recuperados']
        points = database.retrieve(physical, [c['id'] for c in retrieved], with_payload=True)
        originals = {str(p.id): citation_from_point(p) for p in points}
        row['procedencia'] = len(retrieved) <= 5 and len(originals) == len(retrieved) and all(
            originals.get(c['id']) == c and c['revision'] == catalog[c['documento']]['revision']
            and c['pagina_pdf'] in catalog[c['documento']]['paginas_procesadas']
            and c['url'] == f"{catalog[c['documento']]['url']}#page={c['pagina_pdf']}" for c in retrieved)
        row['citas_exactas_indice'] = audit_citations(result, originals)
        hits = [dict(p.payload, id=str(p.id)) for c in retrieved for p in points if str(p.id) == c['id']]
        row['posiciones_evidencia'] = (
            rank_evidence(case, change, hits)
            if resultado_esperado == 'respuesta_con_evidencia' else [])
        if resultado_esperado == 'fuera_de_alcance':
            row['fuera_de_alcance_ok'] = fuera_de_alcance_ok(row)
        etapa_actual = 'auditoria'
        if row['auditoria'] is None:
            try:
                row['auditoria'] = juez.auditar(case, result, cambio=change, grupo=group)
            except ErrorJuez as exc:
                row['juez_intentos'] = intentos_previos + exc.intentos
                row['juez_error'] = str(exc)
                raise
            except Exception as exc:
                registro = juez.ultimo_registro
                if registro is not None:
                    row['juez_intentos'] = intentos_previos + registro.intentos
                row['juez_error'] = str(exc)
                raise
            else:
                registro = juez.ultimo_registro
                if registro is not None:
                    row['juez_intentos'] = intentos_previos + registro.intentos
                row['juez_error'] = None
        else:
            row['juez_error'] = None
    except Exception as exc:
        row['error'] = f'{type(exc).__name__}: {exc}'
        row['error_etapa'] = etapa_actual
        row['error_clase'] = type(exc).__name__
        row['error_mensaje'] = str(exc)
    finally:
        for label, provider_obj, etapa in (('generacion', generator, 'generacion'),
                                           ('auditor', judge_provider, 'auditoria')):
            row[label] = row.get(label, []) + [call.to_dict() for call in provider_obj.calls if call.etapa == etapa]
    return row


def summarize(rows):
    audited = [r for r in rows if r['auditoria'] is not None]
    timings = [r['latencia_ms'] for r in rows if r.get('http') == 200]
    claims = [c for r in audited for c in r['auditoria']['afirmaciones']]
    costs = [c['costo_usd'] for r in rows for stage in ('generacion', 'auditor') for c in r[stage]]
    stages = {}
    for stage in ('generacion', 'auditor'):
        calls = [c for r in rows for c in r[stage]]
        stages[stage] = {'llamadas': len(calls),
                         'tokens': sum((c.get('tokens_total') if c.get('tokens_total') is not None
                                        else (c.get('usage') or {}).get('total_tokens', 0)) or 0 for c in calls),
                         'costo_usd': round(sum(c['costo_usd'] or 0 for c in calls), 9)}
    return {'casos': len(rows), 'auditados': len(audited), 'errores': sum(bool(r['error']) for r in rows),
            'intentos_fallidos': sum(len(r.get('intentos_fallidos', [])) for r in rows),
            'juez_intentos': sum(int(r.get('juez_intentos') or 0) for r in rows),
            'juez_reintentos': sum(max(int(r.get('juez_intentos') or 0) - 1, 0) for r in rows),
            'juez_fallos': sum(bool(r.get('juez_error')) for r in rows),
            'estados': dict(Counter(r['respuesta']['estado'] for r in rows if 'respuesta' in r)),
            'correccion': dict(Counter(r['auditoria']['correccion'] for r in audited)),
            'abstenciones_correctas': sum(r['banco'] == 'insuficiencia' and r['respuesta']['estado'] == 'abstencion'
                                         and r['auditoria']['correccion'] == 'correcta' for r in audited),
            'parciales_correctas': sum(r['respuesta']['estado'] == 'parcial' and r['auditoria']['correccion'] == 'correcta' for r in audited),
            'falsas_abstenciones': sum(r['auditoria']['falsa_abstencion'] and r['respuesta']['estado'] == 'abstencion' for r in audited),
            'abstenciones_en_respondibles': sum(r['banco'] != 'insuficiencia' and r['respuesta']['estado'] == 'abstencion' for r in audited),
            'omisiones_con_evidencia': sum(r['auditoria']['falsa_abstencion'] and r['respuesta']['estado'] != 'abstencion' for r in audited),
            'respaldo': dict(Counter(c['respaldo'] for c in claims)),
            'citas': dict(Counter(citation for c in claims for citation in c['citas'])),
            'errores_temporales': sum(c['error_temporal'] for c in claims), 'errores_cifra': sum(c['error_cifra'] for c in claims),
            'procedencia_incorrecta': sum(not r.get('procedencia', False) for r in rows if 'respuesta' in r),
            'citas_incorrectas_indice': sum(not ok for r in rows for claim in r.get('citas_exactas_indice', []) for ok in claim),
            'evidencia_completa': sum(bool(r.get('posiciones_evidencia')) and all(r['posiciones_evidencia']) for r in rows),
            'p50_ms': median(timings) if timings else None,
            'p95_ms': quantiles(timings, n=20, method='inclusive')[18] if len(timings) > 1 else next(iter(timings), None),
            'costo_variable_usd': round(sum(c for c in costs if c is not None), 9),
            'llamadas_sin_usage': costs.count(None), 'etapas': stages}


def response_digest(response):
    return sha256(json.dumps(response, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def apply_review(row, review):
    if response_digest(row['respuesta']) != review['respuesta_sha256']:
        raise ValueError(f"La revisión no corresponde a la respuesta de {row['id']}")
    audit = Audit.model_validate(review['auditoria']).model_dump()
    if len(audit['afirmaciones']) != len(row['respuesta']['afirmaciones']) or any(
        len(a['citas']) != len(c['citas']) for a, c in zip(audit['afirmaciones'], row['respuesta']['afirmaciones'], strict=False)
    ):
        raise ValueError(f"Revisión incompleta: {row['id']}")
    row.setdefault('auditoria_modelo', row['auditoria'])
    if row['error']:
        row.setdefault('intentos_fallidos', []).append(row['error'])
    row.update(auditoria=audit, error=None, revision_manual=review['motivo'])


def judged(row):
    return juicio_estricto_ok(row)


def correct_abstention(row):
    return abstencion_correcta(row)


def estado_git_actual():
    """Commit actual y limpieza del árbol Git mediante git status/rev-parse."""

    limpio = not subprocess.check_output(['git', 'status', '--porcelain'], text=True).strip()
    commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
    return commit, limpio


def datos_git_preregistro(preregistro_commit):
    """Primer padre de HEAD y archivos cambiados desde el commit del pre-registro."""

    padre = subprocess.check_output(['git', 'rev-parse', 'HEAD^1'], text=True).strip()
    diff = subprocess.check_output(
        ['git', 'diff', '--name-only', f'{preregistro_commit}..HEAD'], text=True,
    )
    archivos = [line.strip() for line in diff.splitlines() if line.strip()]
    return padre, archivos


def _tarifas_desde_config(config):
    """Tarifas efectivas del evaluador: SIN_MODEL_RATES o la tabla verificada por defecto."""
    fuente = TARIFAS_FUENTE_VERIFICADA
    fecha = TARIFAS_FECHA_VERIFICADA
    modelos: dict[str, dict[str, object]] = {}
    for modelo in (config.generation_model, config.judge_model):
        if modelo in modelos:
            continue
        rate = config.rates.get(modelo)
        if rate is not None:
            modelos[modelo] = {
                "input_usd_per_million": rate.input_usd_per_million,
                "output_usd_per_million": rate.output_usd_per_million,
                "source": rate.source or "SIN_MODEL_RATES",
                "date": rate.date or fecha,
            }
        elif modelo in TARIFAS_VERIFICADAS:
            base = TARIFAS_VERIFICADAS[modelo]
            modelos[modelo] = {
                "input_usd_per_million": base["input_usd_per_million"],
                "output_usd_per_million": base["output_usd_per_million"],
                "source": fuente,
                "date": fecha,
            }
    if config.rates:
        rate_fuentes = sorted({rate.source for rate in config.rates.values() if rate.source})
        rate_fechas = sorted({rate.date for rate in config.rates.values() if rate.date})
        fuente = ", ".join(rate_fuentes) if rate_fuentes else "SIN_MODEL_RATES"
        fecha = ", ".join(rate_fechas) if rate_fechas else fecha
    return {"fuente": fuente, "fecha": fecha, "modelos": dict(sorted(modelos.items()))}


def _tarifas_efectivas_desde_config(config):
    return _tarifas_desde_config(config)["modelos"]


def validar_preregistro_versionado(
    path: Path | str,
    *,
    root: Path | str | None = None,
    runner: Callable[..., object] = subprocess.run,
) -> str:
    """Exige que el pre-registro sea el archivo versionado dentro del repositorio."""

    raiz = (Path(root) if root is not None else Path.cwd()).resolve()
    resuelta = Path(path).expanduser()
    if not resuelta.is_absolute():
        resuelta = (raiz / resuelta).resolve()
    else:
        resuelta = resuelta.resolve()
    try:
        relativa = resuelta.relative_to(raiz)
    except ValueError:
        raise ValueError(
            f"El pre-registro debe estar dentro del repositorio y versionado en Git: {path}"
        ) from None
    rel_posix = relativa.as_posix()
    try:
        resultado = runner(
            ["git", "ls-files", "--error-unmatch", "--", rel_posix],
            cwd=raiz,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as exc:
        raise ValueError(
            f"No se pudo verificar que el pre-registro {rel_posix} esté versionado en Git: {exc}"
        ) from None
    if getattr(resultado, "returncode", 1) != 0:
        raise ValueError(f"El pre-registro {rel_posix} no es el archivo versionado en Git")
    return rel_posix


def _evaluar_caso_v4(index, database, physical, entry, rates, catalog, *, config, budget,
                     reintentos_juez=REINTENTOS_V4):
    """Evalúa un caso v4 con cliente HTTP propio de la tarea y reintentos acotados del juez."""

    if config.provider == 'fake':
        return evaluate(index, database, physical, None, entry, rates, catalog,
                        config=config, budget=budget, reintentos_juez=reintentos_juez)
    with httpx.Client(timeout=timeout_proveedor()) as client:
        return evaluate(index, database, physical, client, entry, rates, catalog,
                        config=config, budget=budget, reintentos_juez=reintentos_juez)


def _escribir_reporte_v4(output, reporte, *, markdown=True):
    write_atomic(output, json.dumps(reporte, ensure_ascii=False, indent=2).encode())
    if not markdown:
        return None
    texto = generar_markdown_v4(reporte)
    write_atomic(output.with_suffix('.md'), texto.encode())
    return texto


def ejecutar_holdout_v4(*, index, database, physical, banco_path, preregistro_path, output,
                        rates, config, budget, commit_actual, limpio, workers=1,
                        nueva_version=False, alias=ALIAS, padre_actual=None,
                        archivos_cambiados=None, reintentos_juez=REINTENTOS_V4,
                        validador_versionado: Callable[[Path], object] | None = None):
    """Corrida holdout v4: pre-registro, reintentos acotados del juez, checkpoint y reanudación."""

    from scripts.verificar_bancos_evaluacion_sin import verificar_banco_v4

    if not isinstance(workers, int) or isinstance(workers, bool) or workers < 1:
        raise ValueError('workers debe ser un entero >= 1')
    if (isinstance(reintentos_juez, bool) or not isinstance(reintentos_juez, int)
            or not 0 <= reintentos_juez <= MAX_REINTENTOS_JUEZ):
        raise ValueError(f'reintentos_juez debe estar entre 0 y {MAX_REINTENTOS_JUEZ}')
    if validador_versionado is not None:
        validador_versionado(Path(preregistro_path))
    preregistro = read_json(Path(preregistro_path))
    banco, resumen_banco = verificar_banco_v4(banco_path)
    banco_sha = sha256_normalizado(banco_path)
    modelos = {'generador': config.generation_model, 'juez': config.judge_model}
    prompts = {
        'generador_sha256': hash_prompt(ANSWER_PROMPT),
        'juez_sha256': HASH_PROMPT,
        'juez_rubrica_version': RUBRICA_VERSION,
    }
    commit_config = str(preregistro.get('commit') or '').strip()
    if (
        isinstance(commit_actual, str)
        and commit_actual.strip().lower() != commit_config.lower()
        and padre_actual is None and archivos_cambiados is None
    ):
        try:
            padre_actual, archivos_cambiados = datos_git_preregistro(commit_config)
        except (FileNotFoundError, subprocess.CalledProcessError):
            padre_actual, archivos_cambiados = None, None
    tarifas = _tarifas_desde_config(config)
    verificar_preregistro(
        preregistro, banco, banco_sha256=banco_sha, commit_actual=commit_actual, limpio=limpio,
        coleccion_fisica=physical, proveedor=config.provider, modelos=modelos, prompts=prompts,
        padre_actual=padre_actual, archivos_cambiados=archivos_cambiados,
        reintentos_juez=reintentos_juez, tarifas_efectivas=tarifas['modelos'],
    )
    validar_independencia(config.generation_model, config.judge_model, proveedor=config.provider)
    entries = entradas_banco_v4(banco)
    banco_ids = [case['id'] for _, case, _ in entries]
    catalog = {item['documento']: item for item in index.documents()}
    ahora = datetime.now(UTC).isoformat()
    commit_corrida = str(commit_actual).strip()
    meta_base = {
        'perfil': 'holdout_v4',
        'titulo': 'Holdout ciego v4',
        'fecha_utc': ahora,
        'inicio_utc': ahora,
        'commit': commit_corrida,
        'commit_configuracion': commit_config,
        'commit_corrida': commit_corrida,
        'coleccion': physical,
        'alias': alias,
        'revision_corpus': banco['revision_corpus'],
        'sha256_instantanea': banco['sha256_instantanea'],
        'embedding': MODEL,
        **metadatos_modelos(config),
        'reintentos_juez': reintentos_juez,
        'workers': workers,
        'tarifas': tarifas,
        'configuracion': preregistro['configuracion'],
        'dependencias': dependencias_entorno(),
        'banco_sha256': banco_sha,
        'banco_n': len(banco_ids),
        'estratos': resumen_banco['estratos'],
        'preregistro': preregistro,
        'preregistro_version': preregistro['version'],
        'reanudaciones': 0,
        'reanudaciones_utc': [],
    }
    rows = {}
    reanudaciones = 0
    reanudaciones_utc = []
    if output.exists():
        previo = read_json(output)
        modo, filas_previas = planificar_reanudacion_v4(
            previo, preregistro=preregistro, banco_ids=banco_ids,
            banco_sha256=banco_sha, meta=meta_base, nueva_version=nueva_version,
        )
        if modo == 'reanudar':
            rows = dict(filas_previas)
            reanudaciones = int(previo.get('reanudaciones') or 0) + 1
            reanudaciones_utc = list(previo.get('reanudaciones_utc') or []) + [ahora]
            meta_base['fecha_utc'] = previo.get('fecha_utc', ahora)
            meta_base['inicio_utc'] = previo.get('inicio_utc', ahora)
    meta = {**meta_base, 'reanudaciones': reanudaciones, 'reanudaciones_utc': reanudaciones_utc}

    def construir():
        actual = dict(meta)
        if budget.exceeded:
            actual['incompleta'] = True
            actual['motivo_incompleta'] = budget.exceeded_reason
            actual['presupuesto'] = budget.snapshot()
        else:
            actual['incompleta'] = False
        ordenadas = [rows[case_id] for case_id in banco_ids if case_id in rows]
        return construir_reporte_v4(
            actual, ordenadas, n_esperado=len(banco_ids), ids_esperados=banco_ids,
        )

    def guardar():
        reporte = construir()
        _escribir_reporte_v4(output, reporte, markdown=False)
        return reporte

    guardar()
    pendientes = [entry for entry in entries if entry[1]['id'] not in rows]
    if pendientes:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [
                pool.submit(_evaluar_caso_v4, index, database, physical, entry, rates, catalog,
                            config=config, budget=budget, reintentos_juez=reintentos_juez)
                for entry in pendientes
            ]
            for future in as_completed(futures):
                row = future.result()
                rows[row['id']] = row
                guardar()
                correccion = (row.get('auditoria') or {}).get('correccion')
                print(len(rows), row['id'], row['error'] or correccion, flush=True)
                if budget.exceeded:
                    for pending in futures:
                        pending.cancel()
                    break
    reporte = construir()
    _escribir_reporte_v4(output, reporte)
    return reporte


def ejecutar_perfil_limpio(*, index, database, physical, output, rates, config, budget,
                           commit_actual, limpio, workers=2, alias=ALIAS,
                           reintentos_juez=REINTENTOS_V4):
    """Corrida limpia dev/regresión: sin reanudación, reintentos acotados del juez, workers <= 2."""

    if limpio is not True:
        raise ErrorCorrida('La corrida limpia exige un árbol Git limpio')
    if not isinstance(commit_actual, str) or not re.fullmatch(r'[0-9a-fA-F]{40}', commit_actual.strip()):
        raise ErrorCorrida('La corrida limpia exige un commit registrado de 40 hex')
    if isinstance(workers, bool) or not isinstance(workers, int) or not 1 <= workers <= 2:
        raise ValueError('El perfil limpio admite 1 o 2 workers')
    if (isinstance(reintentos_juez, bool) or not isinstance(reintentos_juez, int)
            or not 0 <= reintentos_juez <= MAX_REINTENTOS_JUEZ):
        raise ValueError(f'reintentos_juez debe estar entre 0 y {MAX_REINTENTOS_JUEZ}')
    if output.exists():
        raise ErrorCorrida('El perfil limpio no admite reanudación: el archivo de salida ya existe')
    validar_independencia(config.generation_model, config.judge_model, proveedor=config.provider)
    entries = list(final_bank(3))
    if len(entries) != 140 or len({case['id'] for _, case, _ in entries}) != 140:
        raise ValueError('El banco dev/regresión cambió')
    catalog = {item['documento']: item for item in index.documents()}
    registry = read_json(DEVELOPMENT)
    manifest = read_json(Path('docs/evaluacion-bancos/manifiesto-v3.json'))
    ahora = datetime.now(UTC).isoformat()
    meta = {
        'perfil': 'limpio',
        'titulo': 'Corrida limpia dev/regresión',
        'fecha_utc': ahora,
        'inicio_utc': ahora,
        'commit': commit_actual.strip(),
        'coleccion': physical,
        'alias': alias,
        'revision_corpus': registry['revision_corpus'],
        'sha256_instantanea': manifest['sha256_instantanea'],
        'embedding': MODEL,
        **metadatos_modelos(config),
        'reintentos_juez': reintentos_juez,
        'workers': workers,
        'tarifas': _tarifas_desde_config(config),
        'configuracion': {
            'presupuesto_pasajes': 5, 'max_busquedas': 4, 'hibrida': True,
            'descomposicion': True, 'relaciones': True, 'busqueda_adicional': True,
            'embedding': MODEL,
        },
        'dependencias': dependencias_entorno(),
        'bancos_sha256': {
            **{path.name: digest(path) for path in (DEVELOPMENT, ANNOTATIONS, *(DATA / f for f in BANKS))},
            **hashes_bancos_previos(),
        },
        'banco_final_sha256': digest(Path('docs/evaluacion-bancos/banco-final-v3.json')),
        'banco_respondibles_sha256': digest(Path('docs/evaluacion-bancos/banco-final-v2.json')),
        'version_banco': 3,
        'banco_expuesto': True,
        'respondibles_expuestos': True,
        'banco_n': len(entries),
        'reanudaciones': 0,
        'reanudaciones_utc': [],
    }
    rows = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [
            pool.submit(_evaluar_caso_v4, index, database, physical, entry, rates, catalog,
                        config=config, budget=budget, reintentos_juez=reintentos_juez)
            for entry in entries
        ]
        for future in as_completed(futures):
            row = future.result()
            rows[row['id']] = row
            correccion = (row.get('auditoria') or {}).get('correccion')
            print(len(rows), row['id'], row['error'] or correccion, flush=True)
            if budget.exceeded:
                for pending in futures:
                    pending.cancel()
                break
    ids = [case['id'] for _, case, _ in entries]
    actual = dict(meta)
    if budget.exceeded:
        actual['incompleta'] = True
        actual['motivo_incompleta'] = budget.exceeded_reason
        actual['presupuesto'] = budget.snapshot()
    else:
        actual['incompleta'] = False
    ordenadas = [rows[case_id] for case_id in ids if case_id in rows]
    reporte = construir_reporte_v4(actual, ordenadas, n_esperado=len(ids), ids_esperados=ids)
    _escribir_reporte_v4(output, reporte)
    return reporte


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url')
    parser.add_argument('--database', type=Path, default=DATABASE)
    parser.add_argument('--alias', default=ALIAS)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--workers', type=int, default=None,
                        help='Workers concurrentes: 1 por defecto en holdout, 2 (máx. 2) en perfil limpio, 4 en el resto')
    parser.add_argument('--final', action='store_true', help='Evaluación reservada de configuración congelada')
    parser.add_argument('--solo-insuficiencias', action='store_true',
                        help='Evaluar solamente los casos con evidencia insuficiente del banco elegido')
    parser.add_argument('--version-banco', type=int, choices=[1, 2, 3], default=3,
                        help='Versión congelada del banco final')
    parser.add_argument('--revisiones', type=Path, help='Revisiones de respuestas concretas, vinculadas por SHA-256')
    parser.add_argument('--reintentos-juez', type=int, default=None,
                        help='Reintentos acotados del juez ante salida inválida: 2 por defecto en v4 y dev, 0 en final legado, máximo 2')
    parser.add_argument('--rates', nargs=3, type=float, default=(0.003, 0.15, 0.6), metavar=('HIT', 'MISS', 'OUTPUT'))
    parser.add_argument('--holdout-v4', type=Path, metavar='RUTA_BANCO',
                        help='Ruta externa del banco holdout v4 privado')
    parser.add_argument('--preregistro', type=Path, help='Pre-registro JSON versionado del holdout v4')
    parser.add_argument('--nueva-version', action='store_true',
                        help='Permite reemplazar una corrida holdout completa con un pre-registro de versión distinta')
    parser.add_argument('--perfil', choices=['limpio'], help='Perfil de corrida v4: limpio sobre banco dev/regresión expuesto')
    args = parser.parse_args()
    try:
        config = ProviderConfig.from_env()
    except ValueError as exc:
        parser.error(str(exc))
    if config.required_key_env and not os.getenv(config.required_key_env):
        parser.error(f'Falta {config.required_key_env}')
    if args.reintentos_juez is not None and not 0 <= args.reintentos_juez <= MAX_REINTENTOS_JUEZ:
        parser.error(f'--reintentos-juez debe estar entre 0 y {MAX_REINTENTOS_JUEZ}')
    try:
        validar_independencia(config.generation_model, config.judge_model, proveedor=config.provider)
    except ErrorIndependencia as exc:
        parser.error(str(exc))
    budget = Budget(config.budget)
    if args.holdout_v4 or args.perfil == 'limpio':
        if args.holdout_v4 and args.perfil == 'limpio':
            parser.error('--holdout-v4 no se combina con --perfil limpio')
        if args.holdout_v4 and not args.preregistro:
            parser.error('--holdout-v4 requiere --preregistro')
        if args.preregistro and not args.holdout_v4:
            parser.error('--preregistro solo se usa con --holdout-v4')
        if args.nueva_version and not args.holdout_v4:
            parser.error('--nueva-version solo se usa con --holdout-v4')
        if args.final:
            parser.error('--final no se combina con --holdout-v4 ni con --perfil limpio')
        if args.revisiones:
            parser.error('El modo v4 no admite --revisiones')
        if args.solo_insuficiencias:
            parser.error('El modo v4 no admite --solo-insuficiencias')
        reintentos_juez = REINTENTOS_V4 if args.reintentos_juez is None else args.reintentos_juez
        if args.holdout_v4:
            workers = 1 if args.workers is None else args.workers
            if workers < 1:
                parser.error('--workers debe ser al menos 1')
        else:
            workers = 2 if args.workers is None else args.workers
            if not 1 <= workers <= 2:
                parser.error('--perfil limpio admite --workers 1 o 2')
        try:
            commit_actual, limpio = estado_git_actual()
        except (FileNotFoundError, subprocess.CalledProcessError) as exc:
            parser.error(f'No se pudo consultar el estado Git: {exc}')
        with closing(QdrantClient(url=args.url, timeout=120) if args.url else QdrantClient(path=str(args.database))) as db:
            physical = published_collection(db, args.alias)
            dense = DenseIndex.local(db)
            if not dense.is_prepared(db, physical):
                raise ValueError('La revisión no tiene índice denso publicado')
            index = Index(db, physical, dense)
            index.search_multistage('Normativa de Santa Fe')
            if args.holdout_v4:
                try:
                    validar_preregistro_versionado(args.preregistro)
                except ValueError as exc:
                    parser.error(str(exc))
                reporte = ejecutar_holdout_v4(
                    index=index, database=db, physical=physical, banco_path=args.holdout_v4,
                    preregistro_path=args.preregistro, output=args.output, rates=args.rates,
                    config=config, budget=budget, commit_actual=commit_actual, limpio=limpio,
                    workers=workers, nueva_version=args.nueva_version, alias=args.alias,
                    reintentos_juez=reintentos_juez,
                    validador_versionado=lambda _path: None,
                )
            else:
                reporte = ejecutar_perfil_limpio(
                    index=index, database=db, physical=physical, output=args.output,
                    rates=args.rates, config=config, budget=budget, commit_actual=commit_actual,
                    limpio=limpio, workers=workers, alias=args.alias,
                    reintentos_juez=reintentos_juez,
                )
        print(f"Corrida {reporte['perfil']} escrita en {args.output} "
              f"({len(reporte['casos'])} casos; degradada={reporte['degradada']}).")
        return
    if args.final:
        if args.reintentos_juez not in (None, 0):
            parser.error('La evaluación final legada se ejecuta sin reintentos del juez')
        reintentos_juez = 0
    else:
        reintentos_juez = REINTENTOS_DEV if args.reintentos_juez is None else args.reintentos_juez
    workers = 4 if args.workers is None else args.workers
    if args.final and args.revisiones:
        parser.error('El banco final se ejecuta sin revisiones de desarrollo')
    if args.final and args.version_banco == 3 and args.solo_insuficiencias:
        parser.error('El banco independiente v3 exige evaluar también regresiones y respondibles')
    frozen_commit = None
    if args.final:
        try:
            if subprocess.check_output(['git', 'status', '--porcelain'], text=True).strip():
                parser.error('La evaluación final requiere una revisión Git limpia y congelada')
            frozen_commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
        except FileNotFoundError:
            frozen_commit = os.getenv('SIN_EVAL_COMMIT', '').strip()
            if not frozen_commit:
                parser.error('Sin git disponible, definir SIN_EVAL_COMMIT con el commit congelado')
    entries = list(final_bank(args.version_banco) if args.final else development_bank())
    if args.solo_insuficiencias:
        entries = [entry for entry in entries if entry[0] == 'insuficiencia']
    expected_count = (20 if args.final else 13) if args.solo_insuficiencias else (140 if args.final else 134)
    if len(entries) != expected_count or len({case['id'] for _, case, _ in entries}) != expected_count:
        raise ValueError('El banco de desarrollo cambió')
    with closing(QdrantClient(url=args.url, timeout=120) if args.url else QdrantClient(path=str(args.database))) as db, httpx.Client(timeout=timeout_proveedor()) as session:
        physical = published_collection(db, args.alias)
        dense = DenseIndex.local(db)
        if not dense.is_prepared(db, physical):
            raise ValueError('La revisión no tiene índice denso publicado')
        index = Index(db, physical, dense)
        catalog = {item['documento']: item for item in index.documents()}
        index.search_multistage('Normativa de Santa Fe')
        meta = {'coleccion': physical, 'alias': args.alias, 'embedding': MODEL,
                **metadatos_modelos(config),
                'reintentos_juez': reintentos_juez,
                'inicio_utc': datetime.now(UTC).isoformat(), 'workers': workers,
                'solo_insuficiencias': args.solo_insuficiencias,
                'tarifas_usd_millon': list(args.rates), 'bancos_sha256': {p.name: digest(p) for p in (DEVELOPMENT, ANNOTATIONS, *(DATA / f for f in BANKS))}}
        if args.final:
            if physical != 'sin_judicial_fc6504b8a67a5cc9311bce2c':
                parser.error('La revisión física no coincide con la configuración final')
            suffix = '' if args.version_banco == 1 else f'-v{args.version_banco}'
            meta.update(commit=frozen_commit, presupuesto_pasajes=5, version_banco=args.version_banco,
                        banco_expuesto=args.version_banco in (1, 2),
                        respondibles_expuestos=True,
                        configuracion={'modelo': config.generation_model, 'embedding': MODEL, 'hibrida': True,
                                       'descomposicion': True, 'relaciones': True, 'busqueda_adicional': True},
                        dependencias={name: version(name) for name in ('fastapi', 'qdrant-client', 'fastembed', 'httpx')},
                        qdrant_servidor=db.info().version if args.url else None,
                        banco_final_sha256=digest(Path(f'docs/evaluacion-bancos/banco-final{suffix}.json')))
            if args.version_banco == 3:
                meta['banco_respondibles_sha256'] = digest(Path('docs/evaluacion-bancos/banco-final-v2.json'))
        rows = {}
        if args.output.exists():
            prior = read_json(args.output)
            keys = CLAVES_REANUDACION
            for key in (*keys, 'commit', 'banco_final_sha256', 'banco_respondibles_sha256',
                        'version_banco', 'banco_expuesto', 'respondibles_expuestos',
                        'configuracion', 'dependencias', 'qdrant_servidor'):
                if prior.get(key) != meta.get(key):
                    raise ValueError(f'La corrida anterior difiere en {key}')
            meta = {key: prior.get(key, meta[key]) for key in meta}
            rows = {row['id']: row for row in prior['casos']}
        reviews = read_json(args.revisiones) if args.revisiones else {}
        for case_id, review in reviews.items():
            if case_id in rows:
                apply_review(rows[case_id], review)
        def save():
            ordered = [rows[case['id']] for _, case, _ in entries if case['id'] in rows]
            groups = defaultdict(list)
            families = defaultdict(list)
            for row in ordered:
                groups[row['banco']].append(row)
                families[row['familia']].append(row)
            report = meta | {'resumen': summarize(ordered),
                             'por_banco': {etiqueta_grupo(g): summarize(rs) for g, rs in groups.items()},
                             'etiquetas_banco': {g: etiqueta_grupo(g) for g in groups},
                             'por_familia': {f: summarize(rs) for f, rs in families.items()}, 'casos': ordered}
            if budget.exceeded:
                report['incompleta'] = True
                report['motivo_incompleta'] = budget.exceeded_reason
                report['presupuesto'] = budget.snapshot()
            if args.final:
                def complete_evidence(row):
                    return bool(row.get('procedencia') and row.get('posiciones_evidencia')
                                and all(row['posiciones_evidencia']))

                report['objetivos'] = {
                    'regresiones_top5': sum(complete_evidence(r) for r in groups['regresion']),
                    'respondibles_top5': sum(complete_evidence(r) for r in groups['final']),
                    'respondibles_correctos': sum(bool(judged(r) and r['respuesta']['estado'] == 'completa')
                                                   for r in groups['final']),
                    'abstenciones_correctas': sum(correct_abstention(r) for r in groups['insuficiencia']),
                }
                if args.solo_insuficiencias:
                    report['objetivos'] = {
                        'abstenciones_correctas': report['objetivos']['abstenciones_correctas']
                    }
                categories = defaultdict(list)
                skills = defaultdict(list)
                for row in ordered:
                    if 'categoria' in row:
                        categories[row['categoria']].append(row)
                        for skill in row['habilidades']:
                            skills[skill].append(row)
                report['por_categoria'] = {k: summarize(v) for k, v in categories.items()}
                report['por_habilidad'] = {k: summarize(v) for k, v in skills.items()}
            write_atomic(args.output, json.dumps(report, ensure_ascii=False, indent=2).encode())
        save()
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(evaluate, index, db, physical, session, e, args.rates, catalog,
                                   rows.get(e[1]['id']), config=config, budget=budget,
                                   reintentos_juez=reintentos_juez)
                       for e in entries if e[1]['id'] not in rows or rows[e[1]['id']]['error']]
            for future in as_completed(futures):
                row = future.result()
                if row['id'] in reviews:
                    apply_review(row, reviews[row['id']])
                rows[row['id']] = row
                save()
                print(len(rows), row['id'], row['error'] or row['auditoria']['correccion'], flush=True)
                if budget.exceeded:
                    for pending in futures:
                        pending.cancel()
                    break
        save()


if __name__ == '__main__':
    main()
