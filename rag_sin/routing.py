from __future__ import annotations

import re
import unicodedata

LEGAL = re.compile(
    r"\b(?:ley(?:es)?|decretos?|resoluciones?|resolucion|normas?|normativa|regul\w*|"
    r"ordenanzas?|articulos?|incisos?|municipal(?:idad)?|tramit\w*|sedes?|habilitacion(?:es)?|"
    r"impuestos?|sancion(?:es)?|tasas?|codigos?|juzgados?|boletin oficial|defensa del consumidor)\b"
)
FOOD_QUESTION = re.compile(r"\b(?:precio|cuanto (?:cuesta|cuestan|vale|valen|sale|salen)|recetas?|como (?:se )?(?:cocina|prepara|hace))\b")
FOOD = re.compile(r"\b(?:hamburguesas?|mcdonalds?|big mac|pizzas?|menu de comida)\b")
SPORTS_RESULT = re.compile(r"\b(?:gano|ganador|campeon)\b.*\bmundial\b")
WEATHER = re.compile(r"\b(?:pronostico del tiempo|prevision meteorologica|clima de hoy)\b")


def normalized_question(question: str) -> str:
    decomposed = unicodedata.normalize("NFKD", question.casefold())
    text = "".join(char for char in decomposed if not unicodedata.combining(char))
    return " ".join(re.findall(r"[a-z0-9]+", text))


def clearly_outside(question: str) -> bool:
    return not LEGAL.search(question) and bool(
        WEATHER.search(question) or SPORTS_RESULT.search(question)
        or (FOOD_QUESTION.search(question) and FOOD.search(question))
    )


CATALOG_OBJECT = re.compile(
    r"\b(?:documentos?|documentacion|pdfs?|archivos?|fuentes?|normas|leyes|base|corpus|indice|paginas?)\b"
)
CATALOG_ACTION = re.compile(
    r"\b(?:tenes|tienes|cargaste|procesaste|indexaste|escaneaste|"
    r"mostrame|muestrame|enumera|enumerame|disponibles?|indexad[oa]s?|cargad[oa]s?|"
    r"inventario|hay en (?:tu|la|esta|el)|figuran en (?:tu|la|el)|"
    r"tiene (?:el rag|el sistema|en (?:su|la) base|escane\w*))\b"
)
CATALOG_LIST = re.compile(r"^(?:(?:me )?(?:podes|puedes) )?lista(?:r|me)?\b|^dame la lista\b")
TEXT_REFERENCE = re.compile(r"\b(?:articulo|clausula|inciso|numeral) \d")
CORPUS_SCOPE = re.compile(r"\b(?:tu base|tu indice|este corpus|el rag)\b")
CATALOG_QUESTION = re.compile(
    r"^(?:que|cuales?|cuant[oa]s)\s+(?:documentos|pdfs|archivos|fuentes|normas|leyes|paginas)\s+"
    r"(?:hay|(?:(?:no )?(?:estan|son) )?(?:no )?escane\w*)\b"
)
DOCUMENT_REQUIREMENT = re.compile(
    r"\b(?:exige|requiere|necesito|hay que|tengo que|tiene que|tienen que|tienes que|tenes que|debo|debe|deben|"
    r"obligatori[oa]s?|presentar|adjuntar|validez|valid[oa]s?|acept\w*)\b"
)
SCANNED = re.compile(r"\bescane\w*\b")
UNSCANNED = re.compile(r"\b(?:sin (?:paginas )?escane|no (?:\w+ ){0,3}escane)")
PAGE_COUNT = re.compile(r"^cuantas paginas\b")


def inventory_request(text: str) -> bool:
    if TEXT_REFERENCE.search(text) and not CORPUS_SCOPE.search(text):
        return False
    return bool(
        not DOCUMENT_REQUIREMENT.search(text) and (
            CATALOG_QUESTION.search(text)
            or (CATALOG_OBJECT.search(text) and (CATALOG_ACTION.search(text) or CATALOG_LIST.search(text)))
        )
    )
