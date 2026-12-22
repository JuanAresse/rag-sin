import pytest

from rag_sin.estadistica import (
    Z_95,
    Proporcion,
    acuerdo_simple,
    agregar_proporcion,
    cohen_kappa,
    wilson_interval,
    wilson_interval_bools,
)


def test_z_95_es_el_cuantil_normal_estandar_documentado():
    assert Z_95 == 1.959964


def test_wilson_interval_coincide_con_valores_esperados_independientes():
    esperados = {
        (0, 10): (0.0000, 0.2775),
        (5, 10): (0.2366, 0.7634),
        (34, 40): (0.7093, 0.9294),
        (40, 40): (0.9124, 1.0000),
        (137, 140): (0.9389, 0.9927),
        (79, 80): (0.9325, 0.9978),
        (38, 40): (0.8350, 0.9862),
        (20, 20): (0.8389, 1.0000),
        (117, 120): (0.9291, 0.9915),
        (24, 25): (0.8046, 0.9929),
        (0, 1): (0.0000, 0.7935),
        (10, 12): (0.5520, 0.9530),
    }
    for (k, n), (inferior, superior) in esperados.items():
        intervalo = wilson_interval(k, n)
        assert intervalo is not None
        assert round(intervalo.inferior, 4) == inferior
        assert round(intervalo.superior, 4) == superior


def test_wilson_interval_admite_otra_confianza():
    # z(0.95) = 1.6448536269514722 para una confianza del 90 %.
    intervalo = wilson_interval(5, 10, confianza=0.90)
    assert intervalo is not None
    assert round(intervalo.inferior, 4) == 0.2693
    assert round(intervalo.superior, 4) == 0.7307
    # El intervalo al 90 % es más angosto que el del 95 %.
    intervalo_95 = wilson_interval(5, 10)
    assert intervalo_95 is not None
    assert intervalo.inferior > intervalo_95.inferior
    assert intervalo.superior < intervalo_95.superior


def test_wilson_interval_con_n_cero_no_reporta_intervalo():
    assert wilson_interval(0, 0) is None


@pytest.mark.parametrize(
    ("k", "n", "confianza"),
    [
        (-1, 10, 0.95),
        (11, 10, 0.95),
        (1, 0, 0.95),
        (1, 2, 0.0),
        (1, 2, 1.0),
        (1, 2, -0.1),
        (1, 2, 1.1),
        (1, 2, float("nan")),
        (1.5, 2, 0.95),
        (1, 2.5, 0.95),
        (True, 2, 0.95),
    ],
)
def test_wilson_interval_rechaza_entradas_invalidas(k, n, confianza):
    with pytest.raises(ValueError):
        wilson_interval(k, n, confianza)


def test_wilson_interval_bools_calcula_sobre_lista_de_booleanos():
    resultados = [True] * 34 + [False] * 6
    intervalo = wilson_interval_bools(resultados)
    assert intervalo is not None
    assert round(intervalo.inferior, 4) == 0.7093
    assert round(intervalo.superior, 4) == 0.9294
    assert wilson_interval_bools([]) is None


def test_agregar_proporcion_devuelve_n_aciertos_proporcion_e_intervalo():
    resumen = agregar_proporcion([True] * 34 + [False] * 6)
    assert resumen.n == 40
    assert resumen.aciertos == 34
    assert resumen.proporcion == pytest.approx(34 / 40)
    assert resumen.intervalo is not None
    assert round(resumen.intervalo.inferior, 4) == 0.7093
    assert round(resumen.intervalo.superior, 4) == 0.9294


def test_agregar_proporcion_vacia_no_inventa_proporcion_ni_intervalo():
    assert agregar_proporcion([]) == Proporcion(n=0, aciertos=0, proporcion=None, intervalo=None)


# ---------------------------------------------------------------------------
# κ de Cohen no ponderado y acuerdo simple por dimensión
# ---------------------------------------------------------------------------


def test_cohen_kappa_acuerdo_perfecto():
    etiquetas = ["correcta"] * 5 + ["parcial"] * 3 + ["incorrecta"] * 2
    resultado = cohen_kappa(etiquetas, etiquetas)
    assert resultado["n"] == 10
    assert resultado["acuerdo"] == 1.0
    assert resultado["observado"] == 1.0
    # pe = (5^2 + 3^2 + 2^2) / 10^2 = 38/100 = 0,38
    assert resultado["esperado_por_azar"] == pytest.approx(0.38)
    assert resultado["kappa"] == pytest.approx(1.0)
    assert resultado["matriz"] == {
        "correcta": {"correcta": 5, "parcial": 0, "incorrecta": 0},
        "parcial": {"correcta": 0, "parcial": 3, "incorrecta": 0},
        "incorrecta": {"correcta": 0, "parcial": 0, "incorrecta": 2},
    }


def test_cohen_kappa_matriz_3x3_calculada_de_forma_independiente():
    # Matriz observada (filas = juez A, columnas = juez B):
    #   [[10, 2, 0],
    #    [ 2, 3, 1],
    #    [ 0, 1, 1]]
    # n = 20; po = (10 + 3 + 1) / 20 = 0,70
    # marginales: 12, 6, 2 en ambos;
    # pe = (12*12 + 6*6 + 2*2) / 20^2 = 184 / 400 = 0,46
    # kappa = (0,70 - 0,46) / (1 - 0,46) = 0,24 / 0,54 = 0,444444...
    a = ["correcta"] * 12 + ["parcial"] * 6 + ["incorrecta"] * 2
    b = (
        ["correcta"] * 10 + ["parcial"] * 2
        + ["correcta"] * 2 + ["parcial"] * 3 + ["incorrecta"] * 1
        + ["parcial"] * 1 + ["incorrecta"] * 1
    )
    resultado = cohen_kappa(a, b)
    assert resultado["n"] == 20
    assert resultado["observado"] == pytest.approx(0.70)
    assert resultado["acuerdo"] == pytest.approx(0.70)
    assert resultado["esperado_por_azar"] == pytest.approx(0.46)
    assert resultado["kappa"] == pytest.approx(0.24 / 0.54)
    assert resultado["matriz"]["correcta"] == {"correcta": 10, "parcial": 2, "incorrecta": 0}
    assert resultado["matriz"]["parcial"] == {"correcta": 2, "parcial": 3, "incorrecta": 1}
    assert resultado["matriz"]["incorrecta"] == {"correcta": 0, "parcial": 1, "incorrecta": 1}


def test_cohen_kappa_matriz_asimetrica_calculada_de_forma_independiente():
    # Matriz observada:
    #   [[8, 1, 1],
    #    [2, 5, 0],
    #    [0, 1, 2]]
    # n = 20; po = 15/20 = 0,75; marginales 10, 7, 3;
    # pe = (10*13? no: columnas 8+2+0=10, 1+5+1=7, 1+0+2=3) -> (100+49+9)/400 = 0,395
    # kappa = (0,75 - 0,395) / (1 - 0,395) = 0,355 / 0,605 = 0,5867768595...
    a = ["correcta"] * 10 + ["parcial"] * 7 + ["incorrecta"] * 3
    b = (
        ["correcta"] * 8 + ["parcial"] * 1 + ["incorrecta"] * 1
        + ["correcta"] * 2 + ["parcial"] * 5
        + ["parcial"] * 1 + ["incorrecta"] * 2
    )
    resultado = cohen_kappa(a, b)
    assert resultado["observado"] == pytest.approx(0.75)
    assert resultado["esperado_por_azar"] == pytest.approx(0.395)
    assert resultado["kappa"] == pytest.approx(0.355 / 0.605)


def test_cohen_kappa_esperado_por_azar_cero():
    # Sin ninguna clase compartida: po = 0 y pe = 0, por lo que kappa = 0.
    resultado = cohen_kappa(["correcta"] * 4, ["incorrecta"] * 4)
    assert resultado["acuerdo"] == 0.0
    assert resultado["esperado_por_azar"] == 0.0
    assert resultado["kappa"] == 0.0
    assert sum(resultado["matriz"]["correcta"].values()) == 4
    assert resultado["matriz"]["correcta"]["incorrecta"] == 4


def test_cohen_kappa_indefinido_con_una_sola_clase_en_ambos():
    resultado = cohen_kappa(["correcta"] * 6, ["correcta"] * 6)
    assert resultado["n"] == 6
    assert resultado["acuerdo"] == 1.0
    assert resultado["observado"] == 1.0
    assert resultado["esperado_por_azar"] == 1.0
    assert resultado["kappa"] is None
    assert resultado["matriz"]["correcta"]["correcta"] == 6


def test_cohen_kappa_vacio_no_inventa_valores():
    resultado = cohen_kappa([], [])
    assert resultado["n"] == 0
    assert resultado["acuerdo"] is None
    assert resultado["observado"] is None
    assert resultado["esperado_por_azar"] is None
    assert resultado["kappa"] is None
    assert resultado["matriz"] == {
        "correcta": {"correcta": 0, "parcial": 0, "incorrecta": 0},
        "parcial": {"correcta": 0, "parcial": 0, "incorrecta": 0},
        "incorrecta": {"correcta": 0, "parcial": 0, "incorrecta": 0},
    }


def test_cohen_kappa_acepta_etiquetas_personalizadas():
    resultado = cohen_kappa(["si", "no", "si", "no"], ["si", "no", "no", "no"], etiquetas=("si", "no"))
    # po = 3/4 = 0,75; fila si=2, no=2; col si=1, no=3; pe = (2*1 + 2*3)/16 = 0,5
    # kappa = (0,75 - 0,5) / 0,5 = 0,5
    assert resultado["acuerdo"] == pytest.approx(0.75)
    assert resultado["esperado_por_azar"] == pytest.approx(0.5)
    assert resultado["kappa"] == pytest.approx(0.5)


@pytest.mark.parametrize(
    "a, b, etiquetas",
    [
        (["correcta"], ["correcta", "parcial"], ("correcta", "parcial", "incorrecta")),
        (["correcta"], ["dudosa"], ("correcta", "parcial", "incorrecta")),
        (["correcta"], ["correcta"], ()),
        (["correcta"], ["correcta"], ("correcta", "correcta")),
        (["correcta"], ["correcta"], ("correcta", "")),
        (["correcta"], ["correcta"], ("correcta", " correcta")),
    ],
)
def test_cohen_kappa_rechaza_entradas_invalidas(a, b, etiquetas):
    with pytest.raises(ValueError):
        cohen_kappa(a, b, etiquetas=etiquetas)


def test_acuerdo_simple_excluye_pares_no_aplica_y_calcula_porcentaje():
    resultado = acuerdo_simple(
        ["exacto", "parcial", "no_aplica", "sin_respaldo", "no_aplica"],
        ["exacto", "sin_respaldo", "no_aplica", "sin_respaldo", "exacto"],
    )
    # aplicables: (exacto, exacto) coincide, (parcial, sin_respaldo) no,
    # (sin_respaldo, sin_respaldo) coincide; el par (no_aplica, exacto) cuenta como
    # desacuerdo porque solo un lado lo declara no aplicable.
    assert resultado["n_total"] == 5
    assert resultado["excluidos_no_aplica"] == 1
    assert resultado["n"] == 4
    assert resultado["coincidencias"] == 2
    assert resultado["acuerdo"] == pytest.approx(0.5)
    assert resultado["porcentaje"] == pytest.approx(50.0)
    assert resultado["matriz"]["exacto"]["exacto"] == 1
    assert resultado["matriz"]["parcial"]["sin_respaldo"] == 1
    assert resultado["matriz"]["sin_respaldo"]["sin_respaldo"] == 1
    assert resultado["matriz"]["no_aplica"]["exacto"] == 1
    assert resultado["matriz"]["no_aplica"]["no_aplica"] == 1


def test_acuerdo_simple_vacio_o_todo_no_aplica():
    assert acuerdo_simple([], []) == {
        "n": 0, "n_total": 0, "excluidos_no_aplica": 0, "coincidencias": 0,
        "acuerdo": None, "porcentaje": None, "matriz": {},
    }
    resultado = acuerdo_simple(["no_aplica", "no_aplica"], ["no_aplica", "no_aplica"])
    assert resultado["n"] == 0
    assert resultado["n_total"] == 2
    assert resultado["excluidos_no_aplica"] == 2
    assert resultado["acuerdo"] is None
    assert resultado["porcentaje"] is None
    assert resultado["matriz"] == {"no_aplica": {"no_aplica": 2}}


def test_acuerdo_simple_rechaza_longitudes_distintas():
    with pytest.raises(ValueError):
        acuerdo_simple(["si"], ["si", "no"])
