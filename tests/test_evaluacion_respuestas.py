from scripts.evaluar_respuestas_sin import audit_citations, cost_usd, development_bank


def test_development_bank_preserves_all_historical_cases():
    cases = list(development_bank())
    assert len(cases) == len({case['id'] for _, case, _ in cases}) == 134
    assert sum(group == 'insuficiencia' for group, _, _ in cases) == 13


def test_citation_must_match_retrieved_passage_and_physical_record():
    passage = {'id': 'x', 'documento': 'd', 'norma': 'Ley 1', 'revision': 'r',
               'articulo': '1', 'pagina_pdf': 2, 'url': 'https://example.org#page=2', 'fragmento': 'Texto'}
    result = {'pasajes_recuperados': [passage], 'afirmaciones': [
        {'texto': 'Texto', 'citas': [passage]},
        {'texto': 'Texto', 'citas': [passage | {'pagina_pdf': 3}]},
    ]}
    assert audit_citations(result, {'x': passage}) == [[True], [False]]
    assert audit_citations(result, {}) == [[False], [False]]


def test_cost_uses_cache_and_output_rates():
    assert cost_usd({'prompt_cache_hit_tokens': 1000000, 'prompt_cache_miss_tokens': 1000000,
                     'completion_tokens': 1000000}, (0.003, 0.15, 0.6)) == 0.753
