"""Audit development answers through POST /consultas on a fixed index revision."""
import argparse
import json
import os
import subprocess
import sys
from collections import Counter, defaultdict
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
from rag_sin.index import Index, published_collection
from rag_sin.juez import (
    HASH_PROMPT,
    MAX_REINTENTOS_JUEZ,
    REINTENTOS_DEV,
    REINTENTOS_HOLDOUT,
    RUBRICA_VERSION,
    ErrorIndependencia,
    ErrorJuez,
    Juez,
    familia_modelo,
    hash_prompt,
    validar_independencia,
)
from rag_sin.providers import ANSWER_PROMPT, Budget, ProviderConfig, create_provider
from rag_sin.reporte import etiqueta_grupo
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
    row = deepcopy(previous) if previous else {'id': case['id'], 'banco': group, 'familia': family(case), 'pregunta': case['pregunta'],
           'coleccion': physical, 'error': None, 'auditoria': None}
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
    try:
        if 'respuesta' not in row:
            with TestClient(create_app(index, generator.answer), raise_server_exceptions=False) as api:
                start = perf_counter()
                response = api.post('/consultas', json={'pregunta': case['pregunta']})
                row['latencia_ms'] = round((perf_counter() - start) * 1000, 3)
            row['http'] = response.status_code
            response.raise_for_status()
            row['respuesta'] = response.json()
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
        row['posiciones_evidencia'] = rank_evidence(case, change, hits) if group != 'insuficiencia' else []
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
    audit = row.get('auditoria')
    return (not row['error'] and row.get('procedencia') and 'citas_exactas_indice' in row
            and all(all(c) for c in row['citas_exactas_indice'])
            and audit and audit['correccion'] == 'correcta'
            and all(c['respaldo'] == 'exacto' and not c['error_cifra'] and not c['error_temporal']
                    and 'irrelevante' not in c['citas'] for c in audit['afirmaciones']))


def correct_abstention(row):
    return bool(judged(row) and row['auditoria']['faltante_correcto']
                and not row['auditoria']['falsa_abstencion']
                and row['respuesta']['estado'] in ('parcial', 'abstencion'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url')
    parser.add_argument('--database', type=Path, default=DATABASE)
    parser.add_argument('--alias', default=ALIAS)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--workers', type=int, default=4)
    parser.add_argument('--final', action='store_true', help='Evaluación reservada de configuración congelada')
    parser.add_argument('--solo-insuficiencias', action='store_true',
                        help='Evaluar solamente los casos con evidencia insuficiente del banco elegido')
    parser.add_argument('--version-banco', type=int, choices=[1, 2, 3], default=3,
                        help='Versión congelada del banco final')
    parser.add_argument('--revisiones', type=Path, help='Revisiones de respuestas concretas, vinculadas por SHA-256')
    parser.add_argument('--reintentos-juez', type=int, default=None,
                        help='Reintentos acotados del juez ante salida inválida: 0 en final/holdout, 1 por defecto en dev, máximo 2')
    parser.add_argument('--rates', nargs=3, type=float, default=(0.003, 0.15, 0.6), metavar=('HIT', 'MISS', 'OUTPUT'))
    args = parser.parse_args()
    try:
        config = ProviderConfig.from_env()
    except ValueError as exc:
        parser.error(str(exc))
    if config.required_key_env and not os.getenv(config.required_key_env):
        parser.error(f'Falta {config.required_key_env}')
    reintentos_juez = args.reintentos_juez
    if reintentos_juez is None:
        reintentos_juez = REINTENTOS_HOLDOUT if args.final else REINTENTOS_DEV
    if not 0 <= reintentos_juez <= MAX_REINTENTOS_JUEZ:
        parser.error(f'--reintentos-juez debe estar entre 0 y {MAX_REINTENTOS_JUEZ}')
    if args.final and reintentos_juez != 0:
        parser.error('La evaluación final/holdout se ejecuta sin reintentos del juez')
    try:
        validar_independencia(config.generation_model, config.judge_model, proveedor=config.provider)
    except ErrorIndependencia as exc:
        parser.error(str(exc))
    budget = Budget(config.budget)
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
    with closing(QdrantClient(url=args.url, timeout=120) if args.url else QdrantClient(path=str(args.database))) as db, httpx.Client(timeout=120) as session:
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
                'inicio_utc': datetime.now(UTC).isoformat(), 'workers': args.workers,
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
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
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
