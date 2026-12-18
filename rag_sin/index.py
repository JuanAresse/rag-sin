from __future__ import annotations

from collections import Counter
from hashlib import blake2s, sha256
import json
from math import log, sqrt
from time import monotonic
import re
import unicodedata
from collections.abc import Callable, Iterable
from urllib.parse import urldefrag
from uuid import NAMESPACE_URL, uuid5

from qdrant_client import QdrantClient, models

from .corpus import ARTICLE, IndexedDocument, Passage
from .dense import DenseIndex

ALIAS = "sin_judicial_activo"
DEMO_ALIAS = "sin_judicial_demo"
LAYOUT = "lexica-local-v6"
VECTOR_FIELDS = ("lexica", "trigramas")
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
CANDIDATE_LIMIT = 20
SEMANTIC_RERANK_LIMIT = 16
EXPLICIT_SOURCE = re.compile(r"\bseg[uú]n\s+(?:la\s+|el\s+)?", re.I)


def _plain_text(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text.casefold())
    return "".join(character for character in plain if not unicodedata.combining(character))


def _reference(match: re.Match[str]) -> str:
    kind = _plain_text(match.group("tipo"))
    number = match.group("numero").replace(".", "").lstrip("0") or "0"
    return f"{kind}:{number}"


class IndexUnavailable(RuntimeError):
    """The index cannot serve the requested operation."""


class IndexEmpty(IndexUnavailable):
    """The selected corpus has not been published."""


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


def sparse_candidates(client: QdrantClient, collection: str, vectors: dict,
                      count: int, filters=None, *, timeout: int | None = None) -> list:
    fields = [models.Prefetch(query=vector, using=name, filter=filters, limit=count * 4)
              for name, vector in vectors.items() if vector.indices]
    if not fields:
        return []
    if len(fields) == 1:
        return client.query_points(collection, query=fields[0].query, using=fields[0].using,
                                   query_filter=filters, limit=count, with_payload=True, timeout=timeout).points
    return client.query_points(collection, prefetch=fields, query=models.FusionQuery(fusion=models.Fusion.RRF),
                               limit=count, with_payload=True, timeout=timeout).points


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


def _year_condition(question: str, reference: str) -> models.FieldCondition | None:
    year = _reference_year(question, reference)
    if year is None:
        return None
    match = models.MatchAny(any=[1900 + year, 2000 + year]) if year < 100 else models.MatchValue(value=year)
    return models.FieldCondition(key="norma_anio", match=match)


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
    return {(kind, number) for kind, first, second in ENTITY.findall(text) for number in (first, second) if number}



def _entity_labels(text: str) -> set[str]:
    return {f"{kind}:{number}" for kind, number in _entities(" ".join(_words(text)))}


def _norm_conditions(question: str, reference: str) -> list[models.FieldCondition]:
    conditions = [models.FieldCondition(key="norma_referencia", match=models.MatchValue(value=reference))]
    if year := _year_condition(question, reference):
        conditions.append(year)
    return conditions


def _rerank(question: str, candidates: list[dict]) -> list[dict]:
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


def _search_text(passage: Passage) -> str:
    article = f"Artículo {passage.article}" if passage.article else ""
    return f"{passage.title}\n{article}\n{passage.text}"


def _thematic_query(question: str) -> str:
    normalized = " ".join(_words(question))
    matches = [terms for pattern, terms in THEMATIC_TERMS if re.search(pattern, normalized)]
    return " ".join([question, *matches])


def _fiscal_table_query(question: str) -> tuple[str, list[str]]:
    query = " ".join(_words(question))
    phrases = [phrase for pattern, phrase in FISCAL_TERMS if re.search(pattern, query)]
    return query, phrases


def _rank_fiscal_tables(question: str, phrases: list[str], candidates: list) -> list:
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


def _documents_from_passages(passages: list[Passage]) -> list[IndexedDocument]:
    groups: dict[tuple[str, str], list[Passage]] = {}
    for passage in passages:
        groups.setdefault((passage.document_id, passage.revision), []).append(passage)
    catalog = []
    for chunks in groups.values():
        first = chunks[0]
        pages = sorted({item.page for item in chunks})
        catalog.append(IndexedDocument(
            first.document_id, first.title, first.revision, urldefrag(first.url).url,
            None, pages, [], pages,
        ))
    return catalog


def published_collection(client: QdrantClient, alias: str) -> str:
    return next((entry.collection_name for entry in client.get_aliases().aliases if entry.alias_name == alias), alias)


class Index:
    def __init__(self, client: QdrantClient, alias: str = ALIAS, dense: DenseIndex | None = None,
                 semantic_ranker: Callable[[str, list[str]], Iterable[float]] | None = None,
                 balance_thematic: bool = True, contextual_expansion: bool = True,
                 expand_terms: bool = True):
        self.client = client
        self.alias = alias
        self.dense = dense
        self.semantic_ranker = semantic_ranker
        self.balance_thematic = balance_thematic
        self.contextual_expansion = contextual_expansion
        self.expand_terms = expand_terms

    def publish(self, passages: list[Passage], documents: list[IndexedDocument] | None = None) -> dict:
        catalog = _documents_from_passages(passages) if documents is None else documents
        if not catalog:
            raise ValueError("El lote no contiene documentos publicables")
        catalog_payloads = [dict(doc.payload(), tipo_registro="documento") for doc in catalog]
        catalog_records = {json.dumps(value, ensure_ascii=False, sort_keys=True): value for value in catalog_payloads}
        records = [json.dumps(p.payload(), ensure_ascii=False, sort_keys=True) for p in passages]
        unique = dict(zip(records, passages))
        digest = sha256(f"{LAYOUT}\n".encode())
        for value in sorted([*unique, *catalog_records]):
            digest.update(value.encode())
            digest.update(b"\n")
        version = digest.hexdigest()[:24]
        collection = f"sin_judicial_{version}"
        if not self.client.collection_exists(collection):
            self.client.create_collection(
                collection,
                sparse_vectors_config={
                    name: models.SparseVectorParams(modifier=models.Modifier.IDF) for name in VECTOR_FIELDS
                },
            )
        active = next(
            (a.collection_name for a in self.client.get_aliases().aliases if a.alias_name == self.alias),
            None,
        )
        if active == collection:
            return {"revision": version, "pasajes": len(unique), "reutilizada": True}
        if self.client.count(collection, exact=True).count != len(unique) + len(catalog_records):
            items = list(unique.items())
            for i in range(0, len(items), 32):
                batch = items[i:i + 32]
                points = [
                    models.PointStruct(
                        id=str(uuid5(NAMESPACE_URL, serialized)),
                        vector=search_vectors(_search_text(passage)),
                        payload=passage.payload() | {
                            "norma_referencia": main_reference(passage.title),
                            "norma_anio": _reference_year(passage.title, main_reference(passage.title) or ""),
                            "norma_version_hasta": _version_reference(passage.title),
                            "entidades": sorted(_entity_labels(passage.text)),
                            "clausulas": sorted(set(CLAUSE_HEADING.findall(passage.text))),
                            "conclusion": bool(CONCLUSION.search(passage.text)),
                        },
                    )
                    for serialized, passage in batch
                ]
                self.client.upsert(collection, points, wait=True)
            entries = list(catalog_records.items())
            for i in range(0, len(entries), 100):
                self.client.upsert(collection, [
                    models.PointStruct(
                        id=str(uuid5(NAMESPACE_URL, serialized)), vector={}, payload=payload,
                    )
                    for serialized, payload in entries[i:i + 100]
                ], wait=True)
        operations = []
        if active is not None:
            operations.append(models.DeleteAliasOperation(delete_alias=models.DeleteAlias(alias_name=self.alias)))
        operations.append(models.CreateAliasOperation(create_alias=models.CreateAlias(
            collection_name=collection, alias_name=self.alias,
        )))
        self.client.update_collection_aliases(change_aliases_operations=operations)
        return {"revision": version, "pasajes": len(unique), "reutilizada": False}

    def documents(self) -> list[dict]:
        if not self.client.collection_exists(self.alias):
            return []
        document_filter = models.Filter(must=[
            models.FieldCondition(key="tipo_registro", match=models.MatchValue(value="documento")),
        ])
        offset = None
        entries = []
        while True:
            points, offset = self.client.scroll(
                self.alias, scroll_filter=document_filter, limit=100, offset=offset,
                with_payload=True, with_vectors=False,
            )
            entries.extend(dict(point.payload or {}) for point in points)
            if offset is None:
                break
        if not entries:
            raise IndexUnavailable("El índice necesita reconstruirse para consultar su inventario")
        return sorted(entries, key=lambda entry: (entry["titulo"].casefold(), entry["documento"]))

    def search(self, question: str, limit: int = 5, *, rerank: bool = True, expand: bool = True) -> list[dict]:
        collection = published_collection(self.client, self.alias)
        if not self.client.collection_exists(collection):
            raise IndexEmpty("Todavía no hay un índice judicial publicado")
        params = self.client.get_collection(collection).config.params
        if not set(VECTOR_FIELDS) <= (params.sparse_vectors or {}).keys():
            raise IndexUnavailable("El índice necesita reconstruirse desde las extracciones guardadas")
        vectors = {name: vector for name, vector in search_vectors(question).items() if vector.indices}
        if not vectors:
            return []
        primary = []
        refs = norm_references(question)
        version, version_base = _version_scope(question)
        norms = refs - {version, version_base}
        listed = _listed_references(question)
        articles = _article_references(question)
        exact_refs = norms if len(norms) == 1 else listed
        shared_article = next(iter(articles)) if len(articles) == 1 else None
        article_groups = []
        if len(norms) == 1 and len(articles) > 1 and not version:
            scope = _norm_conditions(question, next(iter(norms)))
            for article in sorted(articles)[:limit]:
                condition = models.FieldCondition(key="article", match=models.MatchValue(value=article))
                hits = self.client.query_points(
                    collection, query=vectors["lexica"], using="lexica",
                    query_filter=models.Filter(must=[*scope, condition]), limit=2, with_payload=True,
                ).points
                if hits:
                    article_groups.append(hits)
                    primary.extend(hits)
        if shared_article:
            for reference in sorted(exact_refs)[:limit]:
                exact_conditions = [
                    models.FieldCondition(key="norma_referencia", match=models.MatchValue(value=reference)),
                    models.FieldCondition(key="article", match=models.MatchValue(value=shared_article)),
                ]
                if year_condition := _year_condition(question, reference):
                    exact_conditions.append(year_condition)
                exact = models.Filter(must=exact_conditions)
                primary.extend(self.client.query_points(
                    collection, query=vectors["lexica"], using="lexica", query_filter=exact,
                    limit=min(2, limit) if len(exact_refs) == 1 else 1, with_payload=True,
                ).points)
        candidate_limit = max(CANDIDATE_LIMIT, limit)
        source = EXPLICIT_SOURCE.search(question)
        explicit_norm = len(refs) == 1 and source and NORM_NUMBER.match(question, source.end())
        clauses = sorted(set(CLAUSE_QUERY.findall(question)))
        codes = set(CODE_QUERY.findall(question))
        years = set(FISCAL_YEAR.findall(question))
        explicit_table = bool(TABLE_QUERY.search(question))
        if explicit_table and re.search(r"\bactividades?\b", question, re.I):
            codes.update(re.findall(r"\bn[uú]mero\s+(\d{4,})\b", question, re.I))
        personnel_table = bool(PERSONNEL_TABLE.search(question))
        fiscal_query, fiscal_phrases = _fiscal_table_query(question)
        budget = "presupuesto" in fiscal_query.split()
        budget_amount = bool(AMOUNT_QUERY.search(fiscal_query) and budget)
        # The dense rank can displace exact references or table rows before reranking.
        structured = bool(
            refs or version or articles or clauses or codes or explicit_table or personnel_table or (budget and years)
        )
        dense_vector = self.dense.query_vector(question) if self.dense and not structured else None
        rank_question = question
        if dense_vector is not None and expand and self.expand_terms:
            rank_question = _thematic_query(question)
            vectors = {name: vector for name, vector in search_vectors(rank_question).items() if vector.indices}

        def retrieve(filter_=None, count=candidate_limit, query_vectors=None):
            selected_vectors = vectors if query_vectors is None else query_vectors
            found = sparse_candidates(self.client, collection, selected_vectors, count, filter_)
            if dense_vector is not None and query_vectors is None:
                return self.dense.fuse(collection, dense_vector, found, filter_, count)
            return found

        sources = []
        version_conditions = []
        if version:
            version_conditions.append(models.FieldCondition(key="norma_version_hasta", match=models.MatchValue(value=version)))
            if version_base:
                version_conditions.append(models.FieldCondition(key="norma_referencia", match=models.MatchValue(value=version_base)))
            sources.append(version_conditions)
            if entities := _entity_labels(question):
                entity_filter = models.FieldCondition(key="entidades", match=models.MatchAny(any=sorted(entities)))
                primary.extend(retrieve(models.Filter(must=[*version_conditions, entity_filter]), min(limit, 3)))
        if len(norms) == 1:
            reference = next(iter(norms))
            if version or not reference.startswith("ley:"):
                sources.append(_norm_conditions(question, reference))
        if clauses:
            condition = models.FieldCondition(key="clausulas", match=models.MatchAny(any=clauses))
            scope = version_conditions
            if not scope and len(norms) == 1:
                scope = _norm_conditions(question, next(iter(norms)))
            primary.extend(retrieve(models.Filter(must=[*scope, condition]), min(limit, 2)))
        if DECISIVE_QUESTION.search(" ".join(_words(question))):
            for reference in sorted(ref for ref in norms if ref.startswith("dictamen:"))[:limit]:
                scope = _norm_conditions(question, reference)
                condition = models.FieldCondition(key="conclusion", match=models.MatchValue(value=True))
                conclusions = retrieve(models.Filter(must=[*scope, condition]), 1)
                if not conclusions:
                    found = retrieve(models.Filter(must=scope))
                    conclusions = [point for point in found if CONCLUSION.search(point.payload["text"])][:1]
                primary.extend(conclusions)
        groups = [retrieve(models.Filter(must=source), candidate_limit // len(sources)) for source in sources]
        groups = [group for group in groups if group]
        scoped = [point for group in groups for point in group]
        results = scoped if len(groups) == len(sources) == 1 and not (version and norms) else [*scoped, *retrieve()]
        preferred = []
        explicit_scope = version_conditions or (_norm_conditions(question, next(iter(norms))) if len(norms) == 1 else [])
        if (1 < len(norms) <= limit and len(years) > 1 and all(ref.startswith("ley:") for ref in norms)
                and BALANCE_COMPARISON.search(" ".join(_words(question)))):
            for reference in sorted(norms):
                scope = models.Filter(must=_norm_conditions(question, reference))
                matching = retrieve(scope, min(candidate_limit, 10))
                aggregate = next((point for point in matching
                                  if PROVINCIAL_BALANCE.search(" ".join(_words(point.payload["text"])))), None)
                if aggregate:
                    preferred.append(aggregate)
        if codes:
            for code in sorted(codes)[:limit]:
                hits = self.client.query_points(
                    collection, query=_sparse([code]), using="lexica",
                    query_filter=models.Filter(must=explicit_scope) if explicit_scope else None,
                    limit=limit, with_payload=True,
                ).points
                matches = [point for point in hits if code in _words(point.payload["text"])]
                if matches:
                    preferred.append(matches[0])
        fiscal_scope = []
        fiscal_documents = set()
        budget_table = explicit_table and bool(re.search(r"\bpresupuesto\b", question, re.I))
        if not refs and len(years) == 1 and (budget_table or budget_amount or personnel_table):
            try:
                catalog = self.documents()
            except IndexUnavailable:
                catalog = []
            fiscal_documents = {
                document["documento"] for document in catalog
                if (fiscal_title := FISCAL_TITLE.search(document["titulo"])) and fiscal_title[1] in years
            }
            if fiscal_documents:
                fiscal_scope = [
                    models.FieldCondition(key="document_id", match=models.MatchAny(any=sorted(fiscal_documents))),
                ]
        if explicit_table or (fiscal_scope and not budget_amount):
            kind = models.FieldCondition(key="kind", match=models.MatchValue(value="tabla"))
            preferred.extend(self.client.query_points(
                collection, query=vectors["lexica"], using="lexica",
                query_filter=models.Filter(must=[*explicit_scope, *fiscal_scope, kind]), limit=1, with_payload=True,
            ).points)
        if AMOUNT_QUERY.search(fiscal_query) and (
            fiscal_scope or (len(norms) == 1 and explicit_scope and (fiscal_phrases or budget_amount))
        ):
            kind = models.FieldCondition(key="kind", match=models.MatchValue(value="tabla"))
            expanded = " ".join([question, *fiscal_phrases])
            filters = [*explicit_scope, *fiscal_scope, kind]
            table_results = retrieve(models.Filter(must=filters), max(candidate_limit, 36),
                                     query_vectors=search_vectors(expanded))
            if fiscal_phrases:
                phrase = models.FieldCondition(key="text", match=models.MatchText(
                    text=max(fiscal_phrases, key=len),
                ))
                exact_matches, _ = self.client.scroll(
                    collection, scroll_filter=models.Filter(must=[*filters, phrase]),
                    limit=candidate_limit, with_vectors=False,
                )
                table_results = list({point.id: point for point in [*table_results, *exact_matches]}.values())
            tables = _rank_fiscal_tables(fiscal_query, fiscal_phrases, table_results)
            represented = set()
            for point in tables:
                page_id = (point.payload["document_id"], point.payload["page"])
                if page_id not in represented:
                    preferred.append(point)
                    represented.add(page_id)
                if len(represented) >= min(2, limit):
                    break
        rerank_limit = candidate_limit * 2 if dense_vector is not None else candidate_limit
        candidates = list({
            point.id: dict(point.payload or {}, id=str(point.id)) for point in [*preferred, *primary, *results]
        }.values())[:rerank_limit]
        if explicit_norm:
            scoped = [row for row in candidates if row.get("norma_referencia") in refs]
            candidates = scoped or candidates
        if budget_amount and fiscal_documents:
            scoped = [row for row in candidates if row["document_id"] in fiscal_documents]
            candidates = scoped or candidates
        ranked = _rerank(rank_question, candidates) if rerank else candidates
        if rerank and dense_vector is not None:
            ranked = self._rank_thematic(question, candidates, ranked)
        required = []
        evidence_groups = [[point] for point in preferred] + article_groups
        if len(groups) > 1:
            evidence_groups.extend(groups)
        if evidence_groups:
            grouped_ids = [{str(point.id) for point in group} for group in evidence_groups]
            chosen = {next((row["id"] for row in ranked if row["id"] in ids), None) for ids in grouped_ids}
            required = [row for row in ranked if row["id"] in chosen]
            ranked = required + [row for row in ranked if row["id"] not in chosen]
        if listed and shared_article:
            represented = set()
            for row in ranked:
                reference = row.get("norma_referencia")
                if reference in listed - represented and row["article"] == shared_article:
                    required.append(row)
                    represented.add(reference)
            required_ids = {row["id"] for row in required}
            ranked = required + [row for row in ranked if row["id"] not in required_ids]
        selected = ranked[:limit]
        if expand and selected and limit > 1:
            anchor = next((
                i for i, row in enumerate(selected[:2])
                if row.get("continuation") and (i == 0 or row.get("norma_referencia") in refs)
            ), None)
            if anchor is None and len(refs) <= 1:
                anchor = 0
            if anchor is not None:
                neighbor = self._article_neighbor(collection, selected[anchor])
                if neighbor and len(required) < limit and all(row["id"] != neighbor["id"] for row in selected):
                    position = min(max(anchor + 1, len(required)), limit - 1)
                    selected.insert(position, neighbor)
        if expand and self.contextual_expansion and dense_vector is not None and limit >= 3 and selected:
            selected = selected[:limit]
            if complement := self._nearby_context(collection, vectors, selected):
                selected = selected[:limit - 1] + [complement]
        return selected[:limit]

    def search_multistage(self, question: str, limit: int = 5, *, decompose: bool = True,
                          relations: bool = True, followup: bool = True,
                          max_searches: int = 4, time_budget: float = 2.0,
                          trace: list[dict] | None = None) -> list[dict]:
        """Retrieve complementary original passages with bounded additional searches."""
        if limit <= 0:
            return []
        started = monotonic()
        collection = published_collection(self.client, self.alias)
        # Pin the physical collection for every branch, even if the public alias changes.
        index = Index(self.client, collection, self.dense, self.semantic_ranker,
                      balance_thematic=self.balance_thematic,
                      contextual_expansion=self.contextual_expansion, expand_terms=self.expand_terms)
        selected = index.search(question, limit)
        remaining = max(0, max_searches - 1)
        protected = set()
        attempted = set()
        refs = norm_references(question)
        version, base = _version_scope(question)
        normal = _plain_text(question)
        comparison = bool(re.search(r"\b(?:compar\w*|contrast\w*|entre|cambi\w*|convirti\w*|modific\w*|"
                                    r"diferenc\w*|ambos|ambas|comun|cada)\b", normal))

        def extra(stage, query, conditions, source=None):
            nonlocal remaining
            seconds = int(time_budget - (monotonic() - started))
            filters = models.Filter(must=conditions) if conditions else None
            filter_json = filters.model_dump(mode="json", exclude_none=True) if filters else None
            key = (query, json.dumps(filter_json, sort_keys=True))
            if remaining <= 0 or seconds < 1 or key in attempted:
                return []
            remaining -= 1
            attempted.add(key)
            points = sparse_candidates(self.client, collection, search_vectors(query), CANDIDATE_LIMIT,
                                       filters, timeout=seconds)
            hits = _rerank(query, [dict(point.payload, id=str(point.id)) for point in points])
            if trace is not None:
                trace.append({"etapa": stage, "consulta": query, "filtro": filter_json,
                              "pasaje_relacion": source, "candidatos": len(hits)})
            return hits

        def include(hit, source_scope=None):
            if hit["id"] in {row["id"] for row in selected}:
                protected.add(hit["id"])
                return
            if len(selected) >= limit:
                replaceable = [i for i in range(len(selected) - 1, 0, -1)
                               if selected[i]["id"] not in protected]
                replace = next((i for i in replaceable if source_scope
                                and not matches_reference(selected[i], *source_scope)),
                               next(iter(replaceable), None))
                if replace is None:
                    return
                selected.pop(replace)
            selected.append(hit)
            protected.add(hit["id"])

        def matches_reference(row, reference, year):
            return (row.get("norma_referencia") == reference
                    and (year is None or row.get("norma_anio") == year
                         or (year < 100 and (row.get("norma_anio") or 0) % 100 == year)))

        branches = {}
        for match in NORM_NUMBER.finditer(question):
            reference = _reference(match)
            year_match = NORM_YEAR.match(question, match.end())
            year = int(year_match[1]) if year_match else None
            source_query = match.group() + (year_match.group() if year_match else "")
            end = year_match.end() if year_match else match.end()
            preceding = re.search(rf"art[ií]culo\s+({ARTICLE_LABEL})\s+de\s+(?:la|el)\s+$", question[:match.start()], re.I)
            following = re.match(rf"\s*,?\s*art[ií]culo\s+({ARTICLE_LABEL})", question[end:], re.I)
            article = preceding or following
            if article:
                source_query += " artículo " + article[1]
            branches[reference, year] = source_query
        for reference in sorted(refs - {key[0] for key in branches}):
            branches[reference, None] = question

        if decompose and comparison and len(branches) > 1:
            # One branch per named act, retaining its own year and any shared article.
            if version:
                protected.update(row["id"] for row in selected if row.get("norma_version_hasta") == version)
            for (reference, year), source_query in branches.items():
                if reference in {version, base}:
                    continue
                scope = _norm_conditions(source_query, reference)
                articles = _article_references(source_query) or _article_references(question)
                if len(articles) == 1:
                    scope.append(models.FieldCondition(key="article", match=models.MatchValue(value=next(iter(articles)))))
                existing = next((row for row in selected if matches_reference(row, reference, year)
                                 and (len(articles) != 1 or row.get("article") in articles)), None)
                if existing:
                    protected.add(existing["id"])
                    if not articles and not version and len(branches) <= 3:
                        # An act may be represented by background text while the
                        # operative fact remains outside the initial shortlist.
                        scoped = extra("descomposicion", question, scope)
                        terms = _rank_terms(_words(question))
                        represented = [row for row in selected if matches_reference(row, reference, year)]
                        best_coverage = max(len(terms & _rank_terms(_words(row["text"])))
                                            for row in represented)
                        candidate = next((row for row in scoped[:3]
                                          if len(terms & _rank_terms(_words(row["text"]))) > best_coverage), None)
                        if candidate:
                            include(candidate, (reference, year))
                elif hits := extra("descomposicion", question, scope):
                    include(hits[0])
                allowed_years = {branch_year for ref, branch_year in branches if ref == reference}
                if None not in allowed_years:
                    selected[:] = [row for row in selected if row.get("norma_referencia") != reference
                                   or any(matches_reference(row, reference, allowed) for allowed in allowed_years)]

        if decompose and not (refs or _article_references(question) or TABLE_QUERY.search(question)
                              or FISCAL_YEAR.search(question) or CLAUSE_QUERY.search(question) or CODE_QUERY.search(question)):
            # Keep the original context with every question fragment. A fragment with
            # already represented terms does not require another search.
            clauses = re.split(r"\?\s*¿|[,;]?\s+y\s+(?=(?:c[oó]mo|qu[eé]|cu[aá]nto|por cu[aá]nto|d[oó]nde|cu[aá]ndo)\b)", question, flags=re.I)
            if len(clauses) > 1:
                common_scope = []
                sources = Counter((row.get("norma_referencia"), row.get("norma_anio"))
                                  for row in selected if row.get("norma_referencia"))
                if sources:
                    (reference, year), count = sources.most_common(1)[0]
                else:
                    reference, year, count = None, None, 0
                if count >= 2 and any(row.get("norma_referencia") == reference
                                      and row.get("norma_anio") == year for row in selected[:2]):
                    common_scope.append(models.FieldCondition(
                        key="norma_referencia", match=models.MatchValue(value=reference)))
                    if year is not None:
                        common_scope.append(models.FieldCondition(
                            key="norma_anio", match=models.MatchValue(value=year)))
                for clause in clauses[:3]:
                    terms = _rank_terms(_words(_thematic_query(clause)))
                    if len(terms) < 3:
                        continue
                    def coverage(row):
                        return len(terms & _rank_terms(_words(row["text"])))
                    existing = max(selected, key=coverage, default=None)
                    if common_scope:
                        hits = extra("descomposicion", _thematic_query(clause), common_scope)
                        candidate = next((row for row in hits if coverage(row) > 0), None)
                        if candidate:
                            include(candidate)
                            continue
                    if existing and coverage(existing) >= max(2, len(terms) // 2):
                        protected.add(existing["id"])
                        continue
                    query = _thematic_query(question + " " + clause)
                    hits = extra("descomposicion", query, [])
                    candidate = max(hits[:5], key=coverage, default=None)
                    if candidate and coverage(candidate) > (coverage(existing) if existing else 0):
                        include(candidate)

        temporal_terms = (
            (r"\b(?:vigencia|vigente|entr\w* en vigor|rige)\b", r"\b(?:vigencia|entr\w* en vigor|regira)\b", "entrada en vigencia"),
            (r"\b(?:publicacion|publicad\w*|publico)\b", r"\b(?:publicacion|publicad\w*|boletin oficial)\b", "publicación Boletín Oficial"),
            (r"\b(?:sancion|sancionad\w*)\b", r"\b(?:sancion|sancionad\w*|sanciona)\b", "fecha de sanción"),
            (r"\b(?:funcionamiento|habilitacion|empezo a funcionar)\b", r"\b(?:funcionamiento|habilitacion|habilit\w*)\b", "puesta en funcionamiento habilitación"),
        )
        temporal = [(evidence_pattern, terms) for pattern, evidence_pattern, terms in temporal_terms
                    if re.search(pattern, normal)]
        if relations and (comparison or temporal or re.search(r"\b(?:reglament\w*|remite|relacion\w*|derog\w*)\b", normal)):
            for source in selected[:2]:
                for sentence in re.split(r"[;\n]|(?<=\.)\s+", source["text"]):
                    if not re.search(r"\b(?:modific\w*|sustitu\w*|derog\w*|reglament\w*|conforme|establecid\w*|previst\w*)\b", _plain_text(sentence)):
                        continue
                    for reference in sorted(norm_references(sentence) - refs - {source.get("norma_referencia")}):
                        if refs and source.get("norma_referencia") not in refs:
                            continue
                        year = _reference_year(sentence, reference)
                        if any(matches_reference(row, reference, year) for row in selected):
                            continue
                        if hits := extra("relaciones", question + " " + sentence, _norm_conditions(sentence, reference), source["id"]):
                            protected.add(source["id"])
                            include(hits[0])
                            break
                    if remaining <= 0:
                        break

        transformation = re.search(r"\b(?:convirti\w*|transform\w*|conversion)\b", normal)
        if followup and transformation and refs:
            # A comparison can retrieve both acts while missing the operative provision.
            # Look for the transformation in the act beyond the consolidated version.
            for (reference, year), source_query in branches.items():
                if reference in {version, base}:
                    continue
                pattern = r"\b(?:transform\w*|conviert\w*|conversion)\b"
                if any(matches_reference(row, reference, year) and re.search(pattern, _plain_text(row["text"]))
                       for row in selected):
                    continue
                scope = _norm_conditions(source_query, reference)
                hits = extra("adicional", question + " transformación transfórmese", scope)
                candidate = next((row for row in hits if re.search(pattern, _plain_text(row["text"]))), None)
                if candidate:
                    include(candidate)

        if followup and temporal and refs and not version:
            # Each requested legal date has its own evidence requirement and source scope.
            for (reference, year), source_query in branches.items():
                scope = _norm_conditions(source_query, reference)
                for pattern, terms in temporal:
                    existing = next((row for row in selected if matches_reference(row, reference, year)
                                     and re.search(pattern, _plain_text(row["text"]))), None)
                    if existing:
                        protected.add(existing["id"])
                    elif hits := extra("adicional", question + " " + terms, scope):
                        candidate = next((row for row in hits if re.search(pattern, _plain_text(row["text"]))), None)
                        if candidate:
                            include(candidate)
        if followup and not refs and DECISIVE_QUESTION.search(normal):
            # A thematic query may identify an act by subject before locating its
            # operative conclusion. Only follow a repeatedly retrieved source.
            sources = Counter((row["document_id"], row["revision"]) for row in selected[:3]
                              if (row.get("norma_referencia") or "").startswith("dictamen:"))
            if sources:
                (document, revision), count = sources.most_common(1)[0]
                if count >= 2 and not any(row.get("conclusion") and row["document_id"] == document
                                          for row in selected):
                    scope = [
                        models.FieldCondition(key="document_id", match=models.MatchValue(value=document)),
                        models.FieldCondition(key="revision", match=models.MatchValue(value=revision)),
                        models.FieldCondition(key="conclusion", match=models.MatchValue(value=True)),
                    ]
                    hits = extra("conclusion", _thematic_query(question), scope)
                    if hits:
                        include(hits[0])
        return selected[:limit]

    def _rank_thematic(self, question, candidates, ranked):
        if self.balance_thematic:
            lexical_ranks = {row["id"]: rank for rank, row in enumerate(ranked, 1)}
            fused_ranks = {row["id"]: rank for rank, row in enumerate(candidates, 1)}
            ranked = sorted(candidates, key=lambda row: (
                0.7 / (4 + fused_ranks[row["id"]]) + 0.3 / (4 + lexical_ranks[row["id"]])
            ), reverse=True)
        if self.semantic_ranker and ranked:
            shortlist = candidates[:SEMANTIC_RERANK_LIMIT]
            documents = [f"{row['title']}\n{row['text']}" for row in shortlist]
            scored = list(zip(shortlist, self.semantic_ranker(question, documents), strict=True))
            semantic = [row for row, _ in sorted(scored, key=lambda item: item[1], reverse=True)]
            semantic_ids = {row["id"] for row in semantic}
            ranked = semantic + [row for row in ranked if row["id"] not in semantic_ids]
        return ranked

    def _nearby_context(self, collection, vectors, selected):
        """Find one additional page in an anchor's document and observed revision."""
        represented = {(row["document_id"], row["page"]) for row in selected}
        for anchor in selected[:2]:
            scope = models.Filter(must=[
                models.FieldCondition(key="document_id", match=models.MatchValue(value=anchor["document_id"])),
                models.FieldCondition(key="revision", match=models.MatchValue(value=anchor["revision"])),
                models.FieldCondition(key="page", range=models.Range(
                    gte=max(1, anchor["page"] - 2), lte=anchor["page"] + 2)),
            ])
            nearby = sparse_candidates(self.client, collection, vectors, 6, scope)
            complement = next((point for point in nearby
                               if (point.payload["document_id"], point.payload["page"]) not in represented), None)
            if complement is None:
                adjacent, _ = self.client.scroll(collection, scroll_filter=scope, limit=16,
                                                 with_payload=True, with_vectors=False)
                eligible = [point for point in adjacent
                            if (point.payload["document_id"], point.payload["page"]) not in represented]
                # When the text has no lexical overlap, prefer the nearest physical page.
                complement = min(eligible, key=lambda point: (
                    abs(point.payload["page"] - anchor["page"]), point.payload["page"], str(point.id)
                ), default=None)
            if complement:
                return dict(complement.payload, id=str(complement.id))
        return None

    def _article_neighbor(self, collection: str, first: dict) -> dict | None:
        if not first["article"] or "continuation" not in first or first.get("kind") != "articulo":
            return None
        previous = first["continuation"]
        page = first.get("article_start_page") if previous else first["page"] + 1
        if page is None:
            page = first["page"] - 1
        if page < 1:
            return None
        same_article = [
            models.FieldCondition(key=key, match=models.MatchValue(value=value))
            for key, value in (("document_id", first["document_id"]), ("revision", first["revision"]),
                               ("article", first["article"]), ("kind", "articulo"), ("page", page))
        ]
        if not previous:
            same_article.append(models.FieldCondition(key="continuation", match=models.MatchValue(value=True)))
        points, _ = self.client.scroll(
            collection, scroll_filter=models.Filter(must=same_article),
            limit=16, with_payload=True, with_vectors=False,
        )
        neighbors = [dict(point.payload or {}, id=str(point.id)) for point in points]
        return min(neighbors, key=lambda row: not bool(ARTICLE.match(row["text"])), default=None)
