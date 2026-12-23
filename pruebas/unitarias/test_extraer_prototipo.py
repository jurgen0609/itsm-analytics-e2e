"""Pruebas sin base de datos de los cálculos que comparten las cifras del prototipo del reporte.

Entradas  : ``herramientas.extraer_prototipo`` con incidentes sintéticos hechos a mano.
Salidas   : una prueba por regla del percentil, de la semana y del backlog diario (K5).
"""

from datetime import date, datetime

import pytest

from herramientas.extraer_prototipo import (
    calcular_backlog_diario,
    calcular_lunes,
    calcular_percentil,
)


def crear_incidente(
    apertura: datetime, resolucion: datetime | None, *, cierre: datetime | None = None
) -> dict:
    """Arma las fechas de una fila con la forma de ``prototipo_incidentes.sql``."""
    return {
        "FechaApertura": apertura,
        "FechaResolucion": resolucion,
        "FechaCierre": cierre or resolucion,
    }


@pytest.mark.parametrize(
    ("valores", "fraccion", "esperado"),
    [([1, 2, 3, 4], 0.5, 2.5), ([5, 1, 3], 0.5, 3), ([0, 10], 0.9, 9.0), ([7], 0.9, 7)],
)
def test_percentil_interpola_como_percentile_cont(valores, fraccion, esperado):
    assert calcular_percentil(valores, fraccion) == pytest.approx(esperado)


def test_percentil_sin_valores_es_none():
    assert calcular_percentil([], 0.5) is None


@pytest.mark.parametrize(
    ("dia", "lunes"),
    [(date(2016, 3, 7), date(2016, 3, 7)), (date(2016, 3, 6), date(2016, 2, 29))],
)
def test_la_semana_empieza_en_lunes(dia, lunes):
    assert calcular_lunes(dia) == lunes


def test_backlog_cuenta_desde_la_apertura_hasta_el_dia_antes_del_fin():
    incidentes = [crear_incidente(datetime(2016, 3, 1, 9), datetime(2016, 3, 3, 10))]
    serie = calcular_backlog_diario(incidentes, date(2016, 2, 29), date(2016, 3, 4))
    assert [fila["backlog"] for fila in serie] == [0, 1, 1, 0, 0]


def test_backlog_sin_resolucion_usa_el_cierre_y_sin_fin_sigue_abierto():
    incidentes = [
        crear_incidente(datetime(2016, 3, 1), None, cierre=datetime(2016, 3, 2)),
        crear_incidente(datetime(2016, 3, 1), None),
    ]
    serie = calcular_backlog_diario(incidentes, date(2016, 3, 1), date(2016, 3, 3))
    assert [fila["backlog"] for fila in serie] == [2, 1, 1]


def test_backlog_parte_del_acumulado_previo_al_primer_dia():
    incidentes = [crear_incidente(datetime(2016, 2, 1), datetime(2016, 3, 10))]
    serie = calcular_backlog_diario(incidentes, date(2016, 3, 1), date(2016, 3, 1))
    assert serie == [{"fecha": "2016-03-01", "backlog": 1}]
