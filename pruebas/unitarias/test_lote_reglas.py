"""Pruebas de las reglas puras del lote y de la simulación: ventana, barrido, grupos y relojes.

Entradas  : ninguna.
Salidas   : ninguna; solo aserciones.
"""

from datetime import datetime, timedelta

import pytest

from herramientas.simular_operacion import generar_relojes, leer_paso
from ingesta.lote import calcular_inicio_ventana, partir_en_grupos, toca_barrido


def test_sin_marca_de_agua_la_ventana_es_completa():
    assert calcular_inicio_ventana(None, 60) is None


def test_la_ventana_empieza_en_la_marca_menos_el_solape():
    marca = datetime(2016, 3, 5, 10, 0)
    assert calcular_inicio_ventana(marca, 60) == datetime(2016, 3, 5, 9, 0)


@pytest.mark.parametrize(("lotes", "esperado"), [(1, False), (6, False), (7, True), (9, True)])
def test_el_barrido_corre_al_completar_el_ciclo(lotes, esperado):
    assert toca_barrido(lotes, 7) is esperado


def test_los_incidentes_se_piden_en_grupos_del_tamano_dado():
    numeros = [f"INC{indice}" for indice in range(5)]
    assert partir_en_grupos(numeros, 2) == [("INC0", "INC1"), ("INC2", "INC3"), ("INC4",)]
    assert partir_en_grupos([], 100) == []


def test_un_grupo_de_tamano_cero_es_invalido():
    with pytest.raises(ValueError, match="Tamaño de grupo inválido"):
        partir_en_grupos(["INC1"], 0)


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [("12h", timedelta(hours=12)), ("1d", timedelta(days=1)), ("7d", timedelta(days=7))],
)
def test_el_paso_se_lee_en_horas_o_dias(texto, esperado):
    assert leer_paso(texto) == esperado


@pytest.mark.parametrize("texto", ["0d", "1w", "d", "1.5d", ""])
def test_un_paso_mal_escrito_es_invalido(texto):
    with pytest.raises(ValueError, match="Paso inválido"):
        leer_paso(texto)


def test_los_relojes_incluyen_siempre_el_final():
    relojes = generar_relojes(datetime(2016, 3, 1), datetime(2016, 3, 3, 12), timedelta(days=1))
    assert relojes == [
        datetime(2016, 3, 1), datetime(2016, 3, 2), datetime(2016, 3, 3),
        datetime(2016, 3, 3, 12),
    ]  # fmt: skip


def test_un_rango_invertido_es_invalido():
    with pytest.raises(ValueError, match="Rango inválido"):
        generar_relojes(datetime(2016, 3, 2), datetime(2016, 3, 1), timedelta(days=1))
