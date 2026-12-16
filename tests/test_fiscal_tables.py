from contextlib import closing

from qdrant_client import QdrantClient

from rag_sin.corpus import Passage, _table_passages, table_heading
from rag_sin.index import Index


def test_annex_table_repeats_column_headers_without_splitting_rows():
    context = table_heading(
        "CAPÍTULO II\nPlanilla Anexa 3 al artículo 6°\n\n"
        "COMPOSICIÓN DEL GASTO POR ENTIDAD"
    )
    rows = [f"<tr><td>Entidad {i} {'x' * 360}</td><td>{i}.000</td></tr>" for i in range(1, 11)]
    table = "<table><tr><th>Entidad</th><th>Gastos de capital</th></tr>" + "".join(rows) + "</table>"
    chunks = list(_table_passages(table, context))

    assert len(chunks) > 1
    assert all(chunk.startswith(context) and "Entidad  |  Gastos de capital" in chunk for chunk in chunks)
    for i in range(1, 11):
        assert any(f"Entidad {i} {'x' * 360}  |  {i}.000" in chunk for chunk in chunks)


def test_natural_budget_question_prefers_source_for_the_requested_year():
    with closing(QdrantClient(":memory:")) as database:
        index = Index(database)
        index.publish([
            Passage("older", "Ley 100, presupuesto provincial 2026", "old", None, 2,
                    "https://example.org/old#page=2", "Fondos líquidos asignados al Ministerio de Salud.", "tabla"),
            Passage("newer", "Ley 101, presupuesto provincial 2027", "new", None, 1,
                    "https://example.org/new#page=1", "Apruébase el presupuesto del ejercicio fiscal.", "articulo"),
            Passage("newer", "Ley 101, presupuesto provincial 2027", "new", None, 8,
                    "https://example.org/new#page=8",
                    "Aplicaciones financieras\nConcepto | Total\nIncremento de disponibilidades | 123.000", "tabla"),
        ])
        hits = index.search("¿En cuánto pensaba aumentar la provincia sus fondos líquidos en el presupuesto de 2027?")
        assert (hits[0]["document_id"], hits[0]["page"], hits[0]["url"]) == (
            "newer", 8, "https://example.org/new#page=8",
        )
        assert all(hit["document_id"] == "newer" for hit in hits)
