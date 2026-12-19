import pytest
from fastapi.testclient import TestClient

from rag_sin.api import create_app


class ReplayIndex:
    def __init__(self, passages):
        self.passages = [
            {"id": str(position), "document_id": title, "title": title, "revision": "r",
             "article": None, "page": position, "url": f"https://example.org/norma#page={position}", "text": text}
            for position, (title, text) in enumerate(passages, 1)
        ]

    def search(self, _question):
        return self.passages


def ask(question, passages, claims, missing):
    def answer(_question, _evidence):
        return {
            "estado": "parcial",
            "afirmaciones": [{"texto": text, "evidencias": references} for text, references in claims],
            "evidencia_faltante": missing,
        }

    with TestClient(create_app(ReplayIndex(passages), answer)) as api:
        response = api.post("/consultas", json={"pregunta": question})
    assert response.status_code == 200
    return response.json()


@pytest.mark.parametrize("claim", [
    "El monto global fijado por la Ley 14.385 para el ejercicio 2025 asciende a 10.467.479.052.000 pesos.",
    "La Ley N.º 14.385 previó para 2025 un gasto total de $10.467.479.052.000.",
])
def test_attributed_amount_drops_superfluous_citation(claim):
    result = ask(
        "¿Cuánto se gastó efectivamente según la ejecución de cierre?",
        [
            ("Ley 10.160, texto ordenado", "Artículo 332. Honorarios de titulares de registros notariales."),
            ("Ley 14.385", "Artículo 1. Fíjase para el ejercicio 2025 la suma de $ 10.467.479.052.000."),
        ],
        [(claim, ["P1", "P2"])],
        "Falta la cuenta de inversión del ejercicio 2025.",
    )
    assert [citation["pagina_pdf"] for citation in result["afirmaciones"][0]["citas"]] == [2]
    assert len(result["pasajes_recuperados"]) == 2


@pytest.mark.parametrize(("claim", "other_source"), [
    ("La Ley 14.385 previó $10.467.479.052.000 frente a los $100 de la Ley 12.396.",
     ("Ley 12.396", "En el ejercicio se fijó un gasto de $100.")),
    ("El monto fijado por la Ley 14.385 fue de $10.467.479.052.000, sujeto a la condición del acta.",
     ("Acta", "Refrendo requerido.")),
    ("El monto fijado por la Ley 14.385 fue de $10.467.479.052.000.",
     ("Decreto 233", "El crédito de $10.467.479.052.000 será distribuido a las jurisdicciones.")),
    ("El monto fijado por la Ley 14.385 fue de $10.467.479.052.000.",
     ("Decreto 233", "Ratifica la autorización conforme a la Ley 14.385.")),
    ("El monto fijado por la Ley 14.385 fue de $10.467.479.052.000 y rige desde el 2 de enero.",
     ("Acta", "Publicación el 2 de enero.")),
    ("El monto fijado por la Ley 14.385 fue de $10.467.479.052.000.",
     ("Ley 14.385", "Diez billones cuatrocientos sesenta y siete mil cuatrocientos setenta y nueve millones cincuenta y dos mil.")),
])
def test_attributed_amount_keeps_distinctive_support(claim, other_source):
    result = ask(
        "¿Qué dispone la Ley 14.385 y qué fuentes lo respaldan?",
        [other_source, ("Ley 14.385", "Crédito autorizado: $10.467.479.052.000.")],
        [(claim, ["P1", "P2"])],
        "Falta el informe de ejecución.",
    )
    assert [citation["pagina_pdf"] for citation in result["afirmaciones"][0]["citas"]] == [1, 2]


@pytest.mark.parametrize("question", [
    "¿Qué alícuota de Ingresos Brutos está vigente hoy para toda actividad en Santa Fe?",
    "¿Qué tasa actual de I.I.B.B. corresponde a cualquier rubro?",
    "¿Cuánto se paga hoy de IIBB en Santa Fe?",
])
def test_unspecified_gross_income_rate_asks_for_activity_or_regime(question):
    missing = "Falta la Ley Impositiva Anual vigente y la norma aplicable a todas las actividades."
    result = ask(
        question,
        [("Ley 14.386", "El Código Fiscal prevé exenciones para operaciones específicas.")],
        [("La fuente recuperada trata sobre exenciones.", ["P1"])],
        missing,
    )
    assert result["estado"] == "abstencion"
    assert not result["afirmaciones"]
    assert "Ley Impositiva Anual" in result["evidencia_faltante"]
    assert "indicá la actividad económica o el régimen" in result["evidencia_faltante"].lower()


@pytest.mark.parametrize("question", [
    "¿Cuál es la alícuota básica de IIBB vigente en Santa Fe?",
    "¿Cuál es la alícuota vigente de Ingresos Brutos para servicios veterinarios?",
    "¿Qué alícuota de IIBB corresponde al régimen simplificado?",
    "¿Cuál es la alícuota general del IIBB prevista por la Ley Impositiva Anual?",
    "¿Qué exenciones de Ingresos Brutos están vigentes?",
])
def test_scoped_tax_questions_keep_the_original_missing_evidence(question):
    missing = "Falta la Ley Impositiva Anual vigente."
    result = ask(question, [("Ley 14.386", "El Código Fiscal prevé exenciones.")], [], missing)
    assert result["estado"] == "abstencion"
    assert result["evidencia_faltante"] == missing


@pytest.mark.parametrize("reason", [
    "Se requiere la Ley Impositiva Anual vigente, así como la actividad económica o el régimen específico.",
    "Indicá la actividad económica para determinar la alícuota.",
])
def test_tax_clarification_adds_only_the_missing_inputs(reason):
    result = ask(
        "¿Qué alícuota de Ingresos Brutos está vigente hoy para toda actividad en Santa Fe?",
        [("Ley 14.386", "El Código Fiscal prevé exenciones.")], [], reason,
    )
    missing = result["evidencia_faltante"]
    assert missing.count("actividad económica") == 1
    assert missing.count("Ley Impositiva Anual") == 1


def test_missing_evidence_hides_internal_ids_and_resolves_inline_reference():
    result = ask(
        "¿Cuándo se presentó efectivamente el acta?",
        [("Resolución 2540/2026", "La resolución emplaza a presentar el acta en 60 días."),
         ("Resolución 2540/2026", "El artículo 3 establece el plazo de 60 días.")],
        [],
        "El plazo consta en P2 (P1, P2), pero falta la constancia de presentación de la clase P2-A.",
    )
    assert result["estado"] == "abstencion"
    assert result["evidencia_faltante"] == (
        "El plazo consta en Resolución 2540/2026, p. 2, pero falta la constancia de presentación de la clase P2-A."
    )


def test_missing_evidence_preserves_documentary_codes_with_separators():
    result = ask(
        "¿Cuándo se presentó efectivamente el acta?",
        [("Resolución 2540/2026", "La resolución establece el plazo, pero no acredita su presentación.")],
        [],
        "Falta la planilla P1/2026, el programa P1.3 y la ficha P1–A [p1]. El plazo consta en P1.",
    )
    assert result["evidencia_faltante"] == (
        "Falta la planilla P1/2026, el programa P1.3 y la ficha P1–A. "
        "El plazo consta en Resolución 2540/2026, p. 1."
    )


def test_budget_comparison_cites_each_verified_amount_and_identifies_missing_execution():
    result = ask(
        "Compará el gasto previsto para 2005 y 2025 y el efectivamente ejecutado en 2025.",
        [
            ("Ley 12.396", "Artículo 1. Fíjase para el ejercicio 2005 la suma de $ 4.916.801.560."),
            ("Ley 14.385", "Artículo 1. Fíjase para el ejercicio 2025 la suma de $ 10.467.479.052.000."),
        ],
        [("La Ley 12.396 fijó $4.916.801.560.", ["P1"]),
         ("La Ley 14.385 fijó $10.467.479.052.000.", ["P2"])],
        "Falta la cuenta de inversión del ejercicio 2025.",
    )
    assert result["estado"] == "parcial"
    assert [claim["citas"][0]["norma"] for claim in result["afirmaciones"]] == ["Ley 12.396", "Ley 14.385"]
    assert [claim["citas"][0]["pagina_pdf"] for claim in result["afirmaciones"]] == [1, 2]
    assert result["evidencia_faltante"] == "Falta la cuenta de inversión del ejercicio 2025."
