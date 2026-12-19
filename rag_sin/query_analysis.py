"""Pure query analysis: normalization, normative references and lexical vectors."""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Iterable
from hashlib import blake2s
from math import sqrt

from qdrant_client import models

from .domain_rules import (
    ARTICLE_LIST,
    ARTICLE_NUMBER,
    ARTICLE_SEPARATOR,
    FISCAL_TERMS,
    NORM_DIGITS,
    NORM_LIST,
    NORM_NUMBER,
    NORM_PLURAL,
    NORM_YEAR,
    RANK_STOP,
    STOP_WORDS,
    THEMATIC_TERMS,
    VERSION,
    VERSION_BASE,
    VERSION_THROUGH,
)


def _plain_text(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text.casefold())
    return "".join(character for character in plain if not unicodedata.combining(character))


def _reference(match: re.Match[str]) -> str:
    kind = _plain_text(match.group("tipo"))
    number = match.group("numero").replace(".", "").lstrip("0") or "0"
    return f"{kind}:{number}"


def _sparse(terms: Iterable[str]) -> models.SparseVector:
    counts = Counter(
        int.from_bytes(blake2s(term.encode(), digest_size=4).digest(), "little")
        for term in terms
    )
    norm = sqrt(sum(counts.values())) or 1.0
    indices = sorted(counts)
    return models.SparseVector(indices=indices, values=[sqrt(counts[index]) / norm for index in indices])


def search_vectors(text: str) -> dict[str, models.SparseVector]:
    words = [word for word in re.findall(r"[a-z0-9]+", _plain_text(text)) if word not in STOP_WORDS]
    padded_words = (f"^{word}$" for word in words if len(word) >= 3 and word.isalpha())
    grams = (word[i:i + 3] for word in padded_words for i in range(len(word) - 2))
    numbers = {match.group("numero").replace(".", "") for match in NORM_NUMBER.finditer(text)}
    return {"lexica": _sparse([*words, *sorted(numbers)]), "trigramas": _sparse(grams)}


def main_reference(title: str) -> str | None:
    match = NORM_NUMBER.search(title)
    return _reference(match) if match else None


def _reference_year(text: str, reference: str) -> int | None:
    years = {
        int(year.group(1))
        for match in NORM_NUMBER.finditer(text)
        if _reference(match) == reference and (year := NORM_YEAR.match(text, match.end()))
    }
    return next(iter(years)) if len(years) == 1 else None


def _listed_references(text: str) -> set[str]:
    return {
        f"{NORM_PLURAL[_plain_text(match.group('tipo'))]}:{number.replace('.', '').lstrip('0') or '0'}"
        for match in NORM_LIST.finditer(text)
        for number in re.findall(NORM_DIGITS, match.group("lista"))
    }


def norm_references(text: str) -> set[str]:
    return {_reference(match) for match in NORM_NUMBER.finditer(text)} | _listed_references(text)


def _version_scope(text: str) -> tuple[str | None, str | None]:
    marker = VERSION.search(text)
    if not marker:
        return None, None
    position = marker.end()
    origin = None
    if introductory := VERSION_BASE.match(text, position):
        if base := NORM_NUMBER.match(text, introductory.end()):
            origin = _reference(base)
            position = base.end()
    through = VERSION_THROUGH.match(text, position)
    match = NORM_NUMBER.match(text, through.end()) if through else None
    return (_reference(match), origin) if match else (None, None)


def _version_reference(text: str) -> str | None:
    return _version_scope(text)[0]


def _article_references(text: str) -> set[str]:
    values = ARTICLE_NUMBER.findall(text)
    for listing in ARTICLE_LIST.findall(text):
        values.extend(ARTICLE_SEPARATOR.split(listing))
    return {" ".join(re.sub(r"[º°ª]", "", value.lower()).split()) for value in values}


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", _plain_text(text))


def _rank_terms(words: list[str]) -> set[str]:
    terms = set()
    for word in words:
        if word in RANK_STOP or len(word) < 3 or word.isdigit():
            continue
        if word.startswith(("reemplaz", "supl", "sustitu")):
            terms.add("suplencia")
        elif word.startswith("notific"):
            terms.add("notificacion")
        else:
            terms.add(word.removesuffix("es") if word.endswith(("les", "res")) else word.removesuffix("s"))
    return terms


def _entities(text: str) -> set[tuple[str, str]]:
    from .domain_rules import ENTITY

    return {(kind, number) for kind, first, second in ENTITY.findall(text) for number in (first, second) if number}


def _entity_labels(text: str) -> set[str]:
    return {f"{kind}:{number}" for kind, number in _entities(" ".join(_words(text)))}


def _thematic_query(question: str) -> str:
    normalized = " ".join(_words(question))
    matches = [terms for pattern, terms in THEMATIC_TERMS if re.search(pattern, normalized)]
    return " ".join([question, *matches])


def _fiscal_table_query(question: str) -> tuple[str, list[str]]:
    query = " ".join(_words(question))
    phrases = [phrase for pattern, phrase in FISCAL_TERMS if re.search(pattern, query)]
    return query, phrases
