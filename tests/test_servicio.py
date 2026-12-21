import pytest
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient

from rag_sin.api import create_app
from rag_sin.corpus import Passage
from rag_sin.index import Index
from rag_sin.servicio import (
    EXTRACTO_MAX,
    TOP_K_DEFAULT,
    TOP_K_MAX,
    FiltrosBusqueda,
    PasajeNoEncontrado,
    ServicioConsulta,
)

PASAJES = [
    Passage("14500", "Ley 14.500", "rev-ley", "1", 1, "https://example.org/14500#page=1",
            "Artículo 1. Créase el juzgado de Gobernador Crespo en el distrito judicial."),
    Passage("14500", "Ley 14.500", "rev-ley", "2", 2, "https://example.org/14500#page=2",
            "Artículo 2. El juzgado funcionará en la sede de Gobernador Crespo."),
    Passage("233-2024", "Decreto 233/2024", "rev-dec", "1", 1, "https://example.org/233#page=1",
            "Artículo 1. Reglaméntase la habilitación del juzgado de Gobernador Crespo."),
    Passage("25-2020", "Resolución 25/2020", "rev-res", "3", 4, "https://example.org/25#page=4",
            "Planilla anexa. Juzgado de paz | Total | 1.200.000", kind="tabla"),
    Passage("10160", "Ley 10.160, texto ordenado actualizado hasta la Ley 14.418", "rev-160", "7", 9,
            "https://example.org/10160#page=9",
            "Artículo 7. Régimen de acceso documental a los expedientes administrativos."),
]


@pytest.fixture
def qdrant():
    client = QdrantClient(":memory:")
    yield client
    client.close()


@pytest.fixture
def indice(qdrant):
    index = Index(qdrant)
    index.publish(PASAJES)
    return index


def answer_falso(_question, evidence):
    return {
        "estado": "completa",
        "afirmaciones": [{
            "texto": "El juzgado funciona en Gobernador Crespo.",
            "evidencias": [evidence[0]["id"]],
        }],
        "evidencia_faltante": None,
    }


def test_buscar_normativa_devuelve_pasajes_compactos(indice):
    servicio = ServicioConsulta(indice, answer=answer_falso)

    pasajes = servicio.buscar_normativa("juzgado de Gobernador Crespo")

    assert 1 <= len(pasajes) <= TOP_K_DEFAULT
    primero = pasajes[0]
    assert set(primero.model_dump()) == {
        "id", "norma", "documento", "articulo", "pagina_pdf", "extracto", "url", "score",
    }
    assert primero.norma
    assert primero.documento
    assert primero.pagina_pdf >= 1
    assert primero.extracto
    assert primero.url.startswith("https://example.org/")
    assert primero.score is None


@pytest.mark.parametrize("top_k", [0, 11, -1, True])
def test_buscar_normativa_rechaza_top_k_fuera_de_rango(indice, top_k):
    servicio = ServicioConsulta(indice, answer=answer_falso)
    with pytest.raises(ValueError, match=f"top_k debe ser un entero entre 1 y {TOP_K_MAX}"):
        servicio.buscar_normativa("juzgado", top_k=top_k)


def test_buscar_normativa_rechaza_consulta_vacia(indice):
    servicio = ServicioConsulta(indice, answer=answer_falso)
    with pytest.raises(ValueError, match="La consulta está vacía"):
        servicio.buscar_normativa("   ")


def test_servicio_y_api_comparten_el_contrato_de_respuesta(indice):
    servicio = ServicioConsulta(indice, answer=answer_falso)
    pregunta = "¿Dónde funciona el juzgado de Gobernador Crespo?"

    directo = servicio.responder_con_citas(pregunta).model_dump()
    with TestClient(create_app(indice, answer_falso)) as api:
        respuesta = api.post("/consultas", json={"pregunta": pregunta})

    assert respuesta.status_code == 200
    assert respuesta.json() == directo
    assert directo["estado"] == "completa"
    assert directo["afirmaciones"][0]["citas"][0]["norma"]


def test_buscar_normativa_respeta_top_k(indice):
    servicio = ServicioConsulta(indice, answer=answer_falso)

    assert len(servicio.buscar_normativa("juzgado Gobernador Crespo", top_k=1)) == 1
    assert 1 <= len(servicio.buscar_normativa("juzgado Gobernador Crespo", top_k=10)) <= TOP_K_MAX


@pytest.mark.parametrize(("filtros", "esperado"), [
    ({"tipo": "decreto"}, {"Decreto 233/2024"}),
    ({"tipo": "resolucion"}, {"Resolución 25/2020"}),
    ({"anio": 2024}, {"Decreto 233/2024"}),
    ({"articulo": "2"}, {"Ley 14.500"}),
    ({"norma": "Ley 14.500"}, {"Ley 14.500"}),
    ({"norma": "ley:14500"}, {"Ley 14.500"}),
    ({"norma": "texto ordenado"}, {"Ley 10.160, texto ordenado actualizado hasta la Ley 14.418"}),
    ({"tipo": "ley", "articulo": "artículo 1"}, {"Ley 14.500"}),
])
def test_buscar_normativa_filtra_por_metadatos(indice, filtros, esperado):
    servicio = ServicioConsulta(indice, answer=answer_falso)

    pasajes = servicio.buscar_normativa("juzgado Gobernador Crespo expedientes administrativos", filtros=filtros, top_k=10)

    assert {pasaje.norma for pasaje in pasajes} == esperado


def test_buscar_normativa_devuelve_lista_vacia_si_el_filtro_no_tiene_coincidencias(indice):
    servicio = ServicioConsulta(indice, answer=answer_falso)
    assert servicio.buscar_normativa("juzgado", filtros={"tipo": "dictamen"}) == []


@pytest.mark.parametrize("filtros", [
    {"tipo": "ordenanza"},
    {"anio": 1800},
    {"anio": "dos mil"},
    {"articulo": "   "},
    {"desconocido": 1},
])
def test_buscar_normativa_rechaza_filtros_invalidos(indice, filtros):
    servicio = ServicioConsulta(indice, answer=answer_falso)
    with pytest.raises(ValueError):
        servicio.buscar_normativa("juzgado", filtros=filtros)


def test_buscar_normativa_acepta_tipo_con_acentos_y_mayusculas():
    filtros = FiltrosBusqueda(tipo="Resolución", anio="2020", articulo=3)  # type: ignore[arg-type]
    assert filtros.tipo == "resolucion"
    assert filtros.anio == 2020
    assert filtros.articulo == "3"


def test_filtros_se_empujan_a_qdrant_para_recuperar_mas_alla_del_limite(qdrant):
    ruido = [
        Passage(f"ruido-{i}", "Decreto 1/2001", "ruido", "1", 1,
                f"https://example.org/ruido-{i}#page=1",
                "juzgado gobernador crespo")
        for i in range(25)
    ]
    objetivo = Passage("objetivo", "Resolución 9/2024", "objetivo", "9", 3,
                       "https://example.org/objetivo#page=3", "juzgado")
    index = Index(qdrant)
    index.publish([*ruido, objetivo])
    servicio = ServicioConsulta(index, answer=answer_falso)

    sin_filtro = servicio.buscar_normativa("juzgado gobernador crespo", top_k=1)
    assert sin_filtro[0].id != servicio.buscar_normativa(
        "juzgado gobernador crespo", filtros={"articulo": "9"}, top_k=1,
    )[0].id
    for filtros in ({"articulo": "9"}, {"anio": 2024}, {"norma": "Resolución 9/2024"},
                    {"norma": "resolucion:9"}, {"tipo": "resolucion"}):
        pasajes = servicio.buscar_normativa("juzgado gobernador crespo", filtros=filtros, top_k=1)
        assert [pasaje.norma for pasaje in pasajes] == ["Resolución 9/2024"]


def test_index_filtra_la_recuperacion_con_un_filtro_de_qdrant(qdrant):
    from qdrant_client import models

    index = Index(qdrant)
    index.publish([
        Passage("1", "Ley 1", "a", "1", 1, "https://example.org/1#page=1", "juzgado uno"),
        Passage("2", "Ley 2", "b", "2", 1, "https://example.org/2#page=1", "juzgado dos"),
        Passage("3", "Ley 3", "c", "3", 2, "https://example.org/3#page=2", "juzgado tres"),
    ])
    filtro = models.Filter(must=[models.FieldCondition(key="article", match=models.MatchValue(value="2"))])

    hits = index.search("juzgado", limit=5, filtro=filtro)

    assert [hit["document_id"] for hit in hits] == ["2"]


def test_buscar_normativa_trunca_el_extracto(qdrant):
    largo = "juzgado " + "texto de prueba " * 100
    index = Index(qdrant)
    index.publish([
        Passage("largo", "Ley 1", "a", "1", 1, "https://example.org/1#page=1", largo),
    ])
    servicio = ServicioConsulta(index, answer=answer_falso)

    pasaje = servicio.buscar_normativa("juzgado", top_k=1)[0]

    assert len(pasaje.extracto) == EXTRACTO_MAX
    assert pasaje.extracto.endswith("…")


def test_buscar_normativa_incluye_score_si_el_indice_lo_informa():
    class IndiceConScore:
        def search(self, _question):
            return [{
                "id": "p1", "title": "Ley 14.500", "document_id": "14500", "article": "1",
                "page": 3, "url": "https://example.org/14500#page=3",
                "text": "El juzgado funciona en Gobernador Crespo.", "score": 0.75,
            }]

    servicio = ServicioConsulta(IndiceConScore(), answer=answer_falso)
    pasajes = servicio.buscar_normativa("juzgado", top_k=1)
    assert pasajes[0].score == 0.75
    assert pasajes[0].pagina_pdf == 3
    assert pasajes[0].articulo == "1"


def test_obtener_pasaje_devuelve_el_registro_fisico_completo(indice, qdrant):
    from rag_sin.index import published_collection

    coleccion = published_collection(qdrant, indice.alias)
    puntos, _ = qdrant.scroll(coleccion, limit=100, with_payload=True, with_vectors=False)
    tabla = next(punto for punto in puntos if punto.payload.get("kind") == "tabla")
    qdrant.set_payload(
        coleccion, payload={"tabla": "Anexo I", "fila": "Total", "columna": "Importe", "valor": "1.200.000"},
        points=[tabla.id],
    )
    servicio = ServicioConsulta(indice, answer=answer_falso)
    id_pasaje = servicio.buscar_normativa("planilla juzgado", filtros={"tipo": "resolucion"}, top_k=1)[0].id

    pasaje = servicio.obtener_pasaje(id_pasaje)

    assert pasaje.id == id_pasaje == str(tabla.id)
    assert pasaje.documento == "25-2020"
    assert pasaje.norma == "Resolución 25/2020"
    assert pasaje.revision == "rev-res"
    assert pasaje.articulo == "3"
    assert pasaje.pagina_pdf == 4
    assert pasaje.url == "https://example.org/25#page=4"
    assert pasaje.fragmento == "Planilla anexa. Juzgado de paz | Total | 1.200.000"
    assert pasaje.tipo == "tabla"
    assert pasaje.es_tabla is True
    for clave, valor in {"tabla": "Anexo I", "fila": "Total", "columna": "Importe", "valor": "1.200.000"}.items():
        assert pasaje.metadatos[clave] == valor


def test_obtener_pasaje_inexistente_falla_explicitamente(indice, qdrant):
    from rag_sin.index import published_collection

    servicio = ServicioConsulta(indice, answer=answer_falso)
    with pytest.raises(PasajeNoEncontrado, match="No existe un pasaje con id"):
        servicio.obtener_pasaje("00000000-0000-0000-0000-000000000000")
    with pytest.raises(ValueError, match="El id del pasaje no puede estar vacío"):
        servicio.obtener_pasaje("   ")

    coleccion = published_collection(qdrant, indice.alias)
    from qdrant_client import models

    documento, _ = qdrant.scroll(
        coleccion, scroll_filter=models.Filter(must=[
            models.FieldCondition(key="tipo_registro", match=models.MatchValue(value="documento")),
        ]), limit=1, with_payload=True, with_vectors=False,
    )
    with pytest.raises(PasajeNoEncontrado):
        servicio.obtener_pasaje(str(documento[0].id))


def test_obtener_pasaje_sin_indice_publicado_falla_con_indice_vacio(qdrant):
    servicio = ServicioConsulta(Index(qdrant), answer=answer_falso)
    from rag_sin.index import IndexEmpty

    with pytest.raises(IndexEmpty):
        servicio.obtener_pasaje("00000000-0000-0000-0000-000000000000")


def test_responder_con_citas_valida_citas_contra_el_registro_fisico(indice):
    servicio = ServicioConsulta(indice, answer=answer_falso)

    resultado = servicio.responder_con_citas("¿Dónde funciona el juzgado de Gobernador Crespo?")

    assert resultado.estado == "completa"
    cita = resultado.afirmaciones[0].citas[0]
    assert cita.norma == "Ley 14.500"
    assert cita.articulo in {"1", "2"}
    assert cita.pagina_pdf >= 1
    assert cita.url.startswith("https://example.org/14500#page=")
    assert resultado.pasajes_recuperados
    assert resultado.evidencia_faltante is None


def test_responder_con_citas_convierte_cita_invalida_en_abstencion(indice):
    def answer_invalida(_question, _evidence):
        return {"estado": "completa", "afirmaciones": [
            {"texto": "Afirmación sin respaldo.", "evidencias": ["P99"]},
        ]}

    resultado = ServicioConsulta(indice, answer=answer_invalida).responder_con_citas(
        "¿Dónde funciona el juzgado de Gobernador Crespo?"
    )
    assert resultado.estado == "abstencion"
    assert resultado.afirmaciones == []
    assert "Falta evidencia verificable" in (resultado.evidencia_faltante or "")


def test_responder_con_citas_usa_proveedor_falso_sin_clave(indice, monkeypatch):
    monkeypatch.setenv("SIN_PROVIDER", "fake")
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    servicio = ServicioConsulta(indice)

    resultado = servicio.responder_con_citas("¿Dónde funciona el juzgado de Gobernador Crespo?")

    assert resultado.estado == "completa"
    assert resultado.afirmaciones[0].texto == "Respuesta simulada por el proveedor falso."
    assert resultado.afirmaciones[0].citas[0].id


def test_responder_con_citas_proveedor_falso_se_abstiene_sin_evidencia(indice, monkeypatch):
    monkeypatch.setenv("SIN_PROVIDER", "fake")
    servicio = ServicioConsulta(indice)

    resultado = servicio.responder_con_citas("xyzzy qwerty")

    assert resultado.estado == "abstencion"
    assert resultado.afirmaciones == []
    assert "proveedor falso" in (resultado.evidencia_faltante or "")


def test_responder_con_citas_sin_clave_deepseek_reporta_proveedor_no_configurado(indice, monkeypatch):
    from rag_sin.providers import ProviderError

    monkeypatch.setenv("SIN_PROVIDER", "deepseek")
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    servicio = ServicioConsulta(indice)

    with pytest.raises(ProviderError, match="DEEPSEEK_API_KEY"):
        servicio.responder_con_citas("¿Dónde funciona el juzgado de Gobernador Crespo?")


def test_responder_con_citas_sin_claves_usa_proveedor_falso_por_defecto(indice, monkeypatch):
    for nombre in ("SIN_PROVIDER", "OPENCODE_API_KEY", "DEEPSEEK_API_KEY"):
        monkeypatch.delenv(nombre, raising=False)
    servicio = ServicioConsulta(indice)

    resultado = servicio.responder_con_citas("¿Dónde funciona el juzgado de Gobernador Crespo?")

    assert resultado.estado == "completa"
    assert resultado.afirmaciones[0].citas[0].id


def test_responder_con_citas_reporta_opencode_go_sin_clave(indice, monkeypatch):
    from rag_sin.providers import ProviderError

    monkeypatch.setenv("SIN_PROVIDER", "opencode_go")
    monkeypatch.delenv("OPENCODE_API_KEY", raising=False)
    servicio = ServicioConsulta(indice)
    with pytest.raises(ProviderError, match="OPENCODE_API_KEY"):
        servicio.responder_con_citas("¿Dónde funciona el juzgado de Gobernador Crespo?")


def test_responder_con_citas_rechaza_sin_provider_invalido(indice, monkeypatch):
    monkeypatch.setenv("SIN_PROVIDER", "otro")
    servicio = ServicioConsulta(indice)
    with pytest.raises(ValueError, match="SIN_PROVIDER debe ser opencode_go, deepseek o fake"):
        servicio.responder_con_citas("¿Dónde funciona el juzgado de Gobernador Crespo?")


def test_responder_con_citas_rechaza_pregunta_vacia(indice):
    servicio = ServicioConsulta(indice, answer=answer_falso)
    with pytest.raises(ValueError, match="La consulta está vacía"):
        servicio.responder_con_citas("  ")
