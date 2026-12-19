"""Deterministic lexical, structured and optional semantic reranking."""
from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Iterable
from math import log

from .config import SEMANTIC_RERANK_LIMIT
from .domain_rules import (
    ANNEX_NUMBER,
    CLAUSE_QUERY,
    CONCLUSION,
    DECISIVE_QUESTION,
    FISCAL_STOP,
    SEAT,
)
from .query_analysis import (
    _article_references,
    _entities,
    _rank_terms,
    _version_reference,
    _version_scope,
    _words,
    norm_references,
)


def rerank(question: str, candidates: list[dict]) -> list[dict]:
    query = " ".join(_words(question))
    query_terms = _rank_terms(query.split())
    requested_entities = _entities(query)
    asks_seat = bool(re.search(r"\b(?:donde|sede|sedes|asiento)\b", query))
    version, version_base = _version_scope(question)
    norms = norm_references(question) - {version, version_base}
    articles = _article_references(question)
    terms = [_rank_terms(_words(row["text"])) for row in candidates]
    frequency = Counter(term for chunk in terms for term in chunk)
    clauses = set(CLAUSE_QUERY.findall(question))
    decision = bool(DECISIVE_QUESTION.search(query))

    def score(position: int) -> float:
        row = candidates[position]
        text = " ".join(_words(row["text"]))
        signals = sum(log((len(candidates) + 1) / (frequency[term] + 1)) + 1
                      for term in query_terms & terms[position])
        correct_version = (version is not None and _version_reference(row["title"]) == version
                           and (version_base is None or row.get("norma_referencia") == version_base))
        named_norm = row.get("norma_referencia") in norms
        article = row["article"]
        exact = (correct_version or named_norm) and article in articles
        discussed = articles & _article_references(text)
        entities = requested_entities & _entities(text)
        local_seat = asks_seat and bool(requested_entities & set(SEAT.findall(text)))
        exact_clause = bool(clauses.intersection(row.get("clausulas") or []))
        conclusion = decision and named_norm and (row.get("conclusion") or bool(CONCLUSION.search(row["text"])))
        return (signals + 18 * exact_clause + 10 * conclusion + 4 / (1 + position / 4) + 6 * correct_version + 3 * named_norm
                + 12 * exact + 4 * bool(named_norm and discussed) + 3 * len(entities) + 6 * local_seat)

    return [candidates[position] for position in sorted(range(len(candidates)), key=score, reverse=True)]


def rank_fiscal_tables(question: str, phrases: list[str], candidates: list) -> list:
    terms = _rank_terms(question.split()) - FISCAL_STOP
    annex = ANNEX_NUMBER.search(question)
    asks_summary = bool(re.search(r"\b(?:en total|todos los organismos|sumando)\b", question))
    asks_summary |= "distribucion geografica" in phrases and "programa" not in terms
    asks_entity = "gastos de capital" in phrases and not terms.intersection({"programa", "proyecto"})
    scored = []
    for rank, point in enumerate(candidates):
        text = point.payload["text"]
        normalized = " ".join(_words(text))
        found_annex = ANNEX_NUMBER.search(normalized)
        exact_annex = annex and found_annex and annex[1] == found_annex[1]
        # Prefer overlap within a single row instead of matching words scattered across a page.
        rows = [_rank_terms(_words(row)) & terms for row in text.splitlines() if "|" in row]
        best_row = max(map(len, rows), default=0)
        phrase_hits = sum(f" {phrase} " in f" {normalized} " for phrase in phrases)
        institutional_summary = asks_summary and "nivel institucional" in normalized and (
            "administracion central" in normalized and "organismos descentralizados" in normalized
        )
        entity_summary = asks_entity and "por entidad" in normalized and "gastos de capital" in normalized
        compares_funding = "recursos afectados" in phrases and "fuente de financiamiento" in normalized
        funding_summary = compares_funding and bool(found_annex) and "impuestos nacionales" in normalized
        overlap = len(_rank_terms(normalized.split()) & terms)
        if overlap or phrase_hits:
            score = 8 * bool(exact_annex) + 3 * phrase_hits + 1.5 * best_row + 0.5 * overlap + 2 / (1 + rank / 4)
            score += 5 * institutional_summary + 5 * entity_summary + 4 * funding_summary
            if phrase_hits and "celdas verificadas contra el pdf original" in normalized:
                score += 4
            scored.append((score, point))
    return [point for _, point in sorted(scored, key=lambda item: item[0], reverse=True)]


def thematic_rerank(question: str, candidates: list[dict], ranked: list[dict], *,
                    balance_thematic: bool,
                    semantic_ranker: Callable[[str, list[str]], Iterable[float]] | None) -> list[dict]:
    if balance_thematic:
        lexical_ranks = {row["id"]: rank for rank, row in enumerate(ranked, 1)}
        fused_ranks = {row["id"]: rank for rank, row in enumerate(candidates, 1)}
        ranked = sorted(candidates, key=lambda row: (
            0.7 / (4 + fused_ranks[row["id"]]) + 0.3 / (4 + lexical_ranks[row["id"]])
        ), reverse=True)
    if semantic_ranker and ranked:
        shortlist = candidates[:SEMANTIC_RERANK_LIMIT]
        documents = [f"{row['title']}\n{row['text']}" for row in shortlist]
        scored = list(zip(shortlist, semantic_ranker(question, documents), strict=True))
        semantic = [row for row, _ in sorted(scored, key=lambda item: item[1], reverse=True)]
        semantic_ids = {row["id"] for row in semantic}
        ranked = semantic + [row for row in ranked if row["id"] not in semantic_ids]
    return ranked
