"""Auditable domain vocabulary and query patterns for the bounded SIN corpus.

These constants are explicit product rules for Spanish legal/budgetary queries,
not learned parameters and not evaluation-only fixtures. They are versioned with
the code and covered by the retrieval regression suite; changes belong in code
review, not in runtime prompts or per-request tuning.
"""
from __future__ import annotations

import re

STOP_WORDS = frozenset(
    "a al ante como con cual cuando cuanto de del donde el en es esa ese esta este hay la las le lo los mas me "
    "mi o para por puedo que se segun si sin sobre son su sus un una unos unas y ya".split()
)

NORM_LABEL = r"(?:n(?:\.?[°ºo]\.?|ros?\.?|[úu]m(?:eros?)?\.?|\.)\s*)?"
NORM_DIGITS = r"\d+(?:\.\d{3})*"
NORM_NUMBER = re.compile(
    rf"\b(?P<tipo>ley|decreto|resoluci[oó]n|disposici[oó]n|dictamen)\s+(?:g[\s-]+)?{NORM_LABEL}(?P<numero>{NORM_DIGITS})\b",
    re.I,
)
NORM_YEAR = re.compile(r"(?:\s*/\s*|\s+de\s+)(\d{4}|\d{2})\b", re.I)
NORM_PLURAL = {
    "leyes": "ley", "decretos": "decreto", "resoluciones": "resolucion",
    "disposiciones": "disposicion", "dictamenes": "dictamen",
}
NORM_LIST = re.compile(
    rf"\b(?P<tipo>{'|'.join(NORM_PLURAL)}|dictámenes)\s+"
    rf"(?P<lista>{NORM_LABEL}{NORM_DIGITS}\b(?:(?:\s*,\s*|\s+(?:y|e)\s+){NORM_LABEL}{NORM_DIGITS}\b)+)",
    re.I,
)
ARTICLE_LABEL = r"\d+[º°ª]?(?:[ \t]+(?:bis|ter|qu[aá]ter))?(?!\w)"
ARTICLE_NUMBER = re.compile(rf"\bart[ií]culo\s+({ARTICLE_LABEL})", re.I)
ARTICLE_LIST = re.compile(rf"\bart[ií]culos\s+({ARTICLE_LABEL}(?:(?:\s*,\s*|\s+(?:y|e)\s+){ARTICLE_LABEL})+)", re.I)
ARTICLE_SEPARATOR = re.compile(r"\s*,\s*|\s+(?:y|e)\s+", re.I)
CODE_QUERY = re.compile(r"\bc[oó]digo(?:\s+de\s+actividad)?\s+(\d{4,})\b", re.I)
TABLE_QUERY = re.compile(r"\b(?:planillas?|tablas?|cuadros?)\b", re.I)
FISCAL_YEAR = re.compile(r"\b(?:19|20)\d{2}\b")
PERSONNEL_TABLE = re.compile(r"\b(?:planta\b.*\bcargos\b|cargos\b.*\bplanta|cargos\s+(?:temporarios|permanentes))\b", re.I)
FISCAL_TITLE = re.compile(r"\bpresupuesto(?:\s+provincial)?\s+((?:19|20)\d{2})\b", re.I)
AMOUNT_QUERY = re.compile(r"\b(?:monto|importe|cuant[oa]s?|plata|recaudacion|cifra|en cuanto)\b")
ANNEX_NUMBER = re.compile(r"\b(?:anexo|planilla anexa)\s+(\d+)\b")
FISCAL_TERMS = (
    (r"\b(?:iva|impuesto al valor agregado)\b", "valor agregado"),
    (r"\b(?:aportes|contribuciones)\b.*\bseguridad social\b", "contribuciones a la seguridad social"),
    (r"\b(?:fondos liquidos|liquidez|efectivo disponible)\b", "incremento de disponibilidades"),
    (r"\b(?:destino especifico|afectacion especifica)\b", "recursos afectados"),
    (r"\b(?:reparto geografico|departamento|distribucion territorial)\b", "distribucion geografica"),
    (r"\b(?:entes|entidades|organismos) descentralizad[oa]s\b", "organismos descentralizados"),
    (r"\b(?:inversiones?|bienes de capital)\b", "gastos de capital"),
    (r"\b(?:transferencias internas|otras partes del estado)\b", "contribuciones figurativas"),
    (r"\b(?:senado|camara de senadores)\b", "camara de senadores"),
    (r"\b(?:financi\w* con deuda|deuda publica|endeudamiento)\b", "endeudamiento publico"),
)
FISCAL_STOP = frozenset(
    "presupuesto santafe santafesino santafesina provincial provincia gobierno plata monto "
    "importe preveia previo esperaria esperaba cuanto cual cuanta cuantas todos anexo planilla ley".split()
)
BALANCE_COMPARISON = re.compile(r"\bque resultado financiero estim\w*\b")
PROVINCIAL_BALANCE = re.compile(
    r"\bresultado financiero (?:\w+ )?de la administracion provincial para el ejercicio\b",
)

VERSION = re.compile(r"\btexto ordenado\b", re.I)
VERSION_BASE = re.compile(r"\s+de\s+(?:la\s+)?", re.I)
VERSION_THROUGH = re.compile(r"\s+(?:actualizado\s+)?(?:hasta|al)\s+(?:la\s+)?", re.I)
ENTITY = re.compile(
    r"\b(circuito|distrito)s?(?: judicial(?:es)?)? (?:n(?:ro|o|ros)? )?(\d+)(?: y (\d+))?\b"
)
SEAT = re.compile(
    r"\b(circuito|distrito)(?: judicial)? (?:n(?:ro|o)? )?(\d+) (?:con sede|tiene sede)\b"
)
CLAUSE_QUERY = re.compile(r"\b(?:cl[aá]usula|apartado|numeral)\s+(\d+(?:\.\d+)+)\b", re.I)
CLAUSE_HEADING = re.compile(r"(?m)^[ \t]*(\d+(?:\.\d+)+)\.?[ \t]+(?=[^\W\d_])")
DECISIVE_QUESTION = re.compile(
    r"\b(?:concluy\w*|conclusiones|dispuso|recomend\w*|"
    r"notific\w*|comunic\w* formalmente|desestim\w*|rechaz\w*|invalid\w*|"
    r"(?:debe|debia|corresponde|tiene que) (?:comprobar|verificar|analizar))\b"
)
CONCLUSION = re.compile(r"(?im)^\s*(?:[IVXLCDM]+[\s.–—-]+)?CONCLUSI[ÓO]N(?:ES)?\b")
# Normalized legal vocabulary for thematic queries. Add synonyms without removing user terms.
THEMATIC_TERMS = (
    (r"\b(?:ocult\w*|tach\w*|reservad\w*|protegidos?)\b", "información parcial excepciones"),
    (r"\b(?:interrogaci[oó]n|interrogantes?)\b", "preguntas petición solicitud información"),
    (r"\bdesestim\w*\b", "rechazo solicitud"),
    (r"\b(?:mail|email|e-mail)\b", "correo electrónico"),
    (r"\b(?:casas?|viviendas?)\b", "inmobiliario inmueble"),
    (r"\b(?:autos?|automoviles?)\b", "patente vehículos"),
    (r"\brentas\b", "administración provincial impuestos"),
    (r"\bidentidad provincial\b", "id ciudadana"),
    (r"\b(?:agrand\w*|ampliacion\w*)\b", "ampliaciones reformas construcción inmueble"),
    (r"\b(?:deriv\w*|reenvi\w*)\b", "remitir actuaciones"),
    (r"\b(?:descont\w*|deduc\w*)\b", "retención aportes"),
    (r"\bprestamo de uso\b", "comodato"),
    (r"\boficina\w*\b.*\binstal\w*\b", "dependencia sede subdelegación funcionamiento"),
    (r"\b(?:por cuanto tiempo|duracion)\b", "plazo termino duración"),
    (r"\b(?:retirad\w*|jubil\w*)\b", "jubilados pensionados"),
    (r"\b(?:traspas\w*)\b", "transferencia acta"),
    (r"\bcontaduria\b", "inspección contable"),
    (r"\b(?:reproduccion|fotocopia)\b", "copia actuaciones expediente acceso información pública"),
    (r"\b(?:fallos?|sentencias?)\b", "decisiones judiciales"),
    (r"\bpublic\w*\b.*\b(?:fallos?|sentencias?|tribunales?)\b", "publicación decisiones judiciales transparencia activa"),
    (r"\b(?:intermediari\w*|corredor\w*)\b", "productor intermediación"),
    (r"\bseguros?\b", "aseguradoras productores seguros"),
    (r"\b(?:aval\w*|fianz\w*|caucion\w*)\b", "garantías aval bancario caución"),
    (r"\bobra social provincial\b", "instituto autárquico provincial obra social iapos afiliación"),
    (r"\bincorpor\w*\b.*\bobligatori\w*\b", "afiliados obligatorios personal dependiente"),
    (r"\b(?:comunicar\w*|comunicacion\w*)\b", "notificar notificación"),
    (r"\bpersonalidad propia\b", "personalidad jurídica colaboración interadministrativa"),
    (r"\bcanaliz\w*\b", "tramitar remitir"),
    (r"\bextend\w*\b.*\b(?:plazo|tiempo)\b", "prórroga plazo"),
    (r"\b(?:aceptad\w*|aceptacion)\b.*\b(?:silencio|sin manifest\w*)\b", "aceptación tácita"),
    (r"\b(?:servicios?|prestaciones?)\b.*\b(?:internet|en linea)\b", "servicios digitales"),
    (r"\b(?:exterior|extranjero\w*)\b", "sujetos no residentes"),
)


RANK_STOP = STOP_WORDS | {
    "articulo", "ley", "leyes", "norma", "texto", "ordenado", "actualizado", "hasta", "cual",
    "cuales", "cuantas", "cuantos", "judicial", "judiciales", "esa", "esas", "esta",
}
EXPLICIT_SOURCE = re.compile(r"\bseg[uú]n\s+(?:la\s+|el\s+)?", re.I)
