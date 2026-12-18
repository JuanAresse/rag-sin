from __future__ import annotations

import re
from typing import Protocol, TypeVar

from .index import main_reference, norm_references
from .routing import normalized_question

NUMBER = r"\d+(?:[. \u00a0\u202f]\d{3})*(?:,\d{1,2})?"
NUMBERS = re.compile(rf"(?<!\w){NUMBER}(?!\w)")
MONEY = re.compile(rf"\$\s*({NUMBER})(?!\w)|(?<!\w)({NUMBER})\s+pesos\b", re.I)
AMOUNT_ATTRIBUTION = re.compile(r"\b(?:fij\w*|autoriz\w*|establ\w*|estim\w*|previ\w*|prev\w*)\b")
OTHER_BASIS = re.compile(
    r"\b(?:segun|conforme|compar\w*|frente a|en cambio|sujeto a|condici\w*|siempre que|"
    r"ademas|ratific\w*|confirm\w*|certific\w*|consta|corrobor\w*|vigencia|"
    r"public\w*|acta|informe|boletin|anexo|sentencia|dictamen)\b"
)

IIBB = re.compile(r"\b(?:ingresos brutos|iibb|i i b b)\b")
RATE = re.compile(r"\b(?:alicuota|tasa|porcentaje|cuanto (?:se paga|pago|debo pagar))\b")
TAX_CONTEXT = frozenset(
    "a actualmente actual al alicuota aplica aplicable actividad actividades cobra cobro corresponde "
    "corresponder cual cuanto cualquier cualquiera de debo del el en es esta estar grava hoy impuesto "
    "la las los me paga pagar pago para porcentaje por provincia que rige rubro rubros santa fe se sobre "
    "tasa tiene toda todas todo todos un una vigente vigor".split()
)
ACTIVITY_REQUESTED = re.compile(
    r"\b(?:indic\w*|inform\w*|especific\w*|detall\w*|precis\w*|falt\w*|identific\w*|"
    r"necesit\w*|requier\w*|asi como|ademas de)\b(?: \w+){0,5} "
    r"(?:la |el )?(?:actividad(?: economica| especifica| concreta)|regimen(?: tributario| aplicable| especifico))\b"
)


class EvidenceText(Protocol):
    norma: str
    fragmento: str


Evidence = TypeVar("Evidence", bound=EvidenceText)


def _number(value: str) -> str:
    return re.sub(r"[.\s]", "", value)


def _numbers(text: str) -> set[str]:
    return {_number(match.group()) for match in NUMBERS.finditer(text)}


def relevant_evidence(claim: str, citations: list[Evidence]) -> list[Evidence]:
    """Remove surplus citations only when one cited norm directly supports a standalone amount."""
    if len(citations) < 2:
        return citations
    references = norm_references(claim)
    amounts = list(MONEY.finditer(claim))
    normalized = normalized_question(claim)
    if len(references) != 1 or len(amounts) != 1 or not AMOUNT_ATTRIBUTION.search(normalized):
        return citations
    if OTHER_BASIS.search(normalized) or claim[amounts[0].end():].strip(" .)"):
        return citations
    amount = _number(amounts[0].group(1) or amounts[0].group(2))
    claim_numbers = _numbers(claim)
    if not any(
        main_reference(citation.norma) in references
        and claim_numbers <= _numbers(f"{citation.norma}\n{citation.fragmento}")
        and any(
            _number(match.group(1) or match.group(2)) == amount
            for match in MONEY.finditer(citation.fragmento)
        )
        for citation in citations
    ):
        return citations
    # Some citations corroborate the figure or connect another act to the named norm.
    return [
        citation for citation in citations
        if main_reference(citation.norma) in references
        or references & norm_references(citation.fragmento)
        or amount in _numbers(citation.fragmento)
    ]


def unspecified_tax_scope(question: str) -> bool:
    normalized = normalized_question(question)
    if not IIBB.search(normalized) or not RATE.search(normalized):
        return False
    words = IIBB.sub("", normalized).split()
    return all(word in TAX_CONTEXT or word.isdigit() for word in words)


def clarify_tax_scope(question: str, reason: str) -> str:
    if not unspecified_tax_scope(question):
        return reason
    normalized_reason = normalized_question(reason)
    additions = []
    if not ACTIVITY_REQUESTED.search(normalized_reason):
        additions.append("Para determinar la alícuota aplicable, indicá la actividad económica o el régimen tributario.")
    if "ley impositiva" not in normalized_reason:
        additions.append("Hace falta la Ley Impositiva Anual u otra norma aplicable al período.")
    if additions:
        return " ".join([f"{reason.rstrip('. ')}.", *additions])
    return reason
