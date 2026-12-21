import pytest

from rag_sin.estadistica import (
    Z_95,
    Proporcion,
    agregar_proporcion,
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
