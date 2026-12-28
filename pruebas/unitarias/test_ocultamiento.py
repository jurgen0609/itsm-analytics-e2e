"""Pruebas del ocultamiento de campos futuros (H2 y E5 de la spec).

Entradas  : eventos armados en cada prueba.
Salidas   : ninguna; falla si un campo futuro queda visible o uno pasado se oculta.
"""

import pytest

from api_itsm.ocultamiento import ocultar_futuro

COLUMNAS_FUTURAS = ("resolved_at", "closed_at", "resolved_by", "closed_code")


def evento(actualizado: str, resolucion: str = "?", cierre: str = "?") -> dict[str, str]:
    return {
        "number": "INC1",
        "sys_updated_at": actualizado,
        "resolved_at": resolucion,
        "closed_at": cierre,
        "resolved_by": "Resolved by 1",
        "closed_code": "code 1",
        "incident_state": "Active",
    }


def test_antes_de_resolver_oculta_las_cuatro_columnas():
    servido = ocultar_futuro(evento("1/3/2016 08:00", "1/3/2016 12:00", "6/3/2016 12:00"))
    assert all(servido[columna] == "?" for columna in COLUMNAS_FUTURAS)


def test_al_resolver_muestra_la_resolucion_y_oculta_el_cierre():
    servido = ocultar_futuro(evento("1/3/2016 12:00", "1/3/2016 12:00", "6/3/2016 12:00"))
    assert servido["resolved_at"] == "1/3/2016 12:00"
    assert servido["resolved_by"] == "Resolved by 1"
    assert servido["closed_code"] == "code 1"
    assert servido["closed_at"] == "?"


def test_al_cerrar_no_oculta_nada():
    original = evento("6/3/2016 12:00", "1/3/2016 12:00", "6/3/2016 12:00")
    assert ocultar_futuro(original) == original


def test_sin_resolucion_en_la_fuente_el_limite_es_el_cierre():
    antes = ocultar_futuro(evento("5/3/2016 10:00", "?", "10/3/2016 10:00"))
    al_cerrar = ocultar_futuro(evento("10/3/2016 10:00", "?", "10/3/2016 10:00"))
    assert antes["resolved_by"] == "?"
    assert antes["closed_code"] == "?"
    assert al_cerrar["resolved_by"] == "Resolved by 1"
    assert al_cerrar["closed_code"] == "code 1"


def test_incidente_abierto_queda_igual():
    original = evento("5/3/2016 09:00") | {"resolved_by": "?", "closed_code": "?"}
    assert ocultar_futuro(original) == original


def test_no_modifica_el_evento_recibido():
    original = evento("1/3/2016 08:00", "1/3/2016 12:00", "6/3/2016 12:00")
    copia = dict(original)
    ocultar_futuro(original)
    assert original == copia


def test_es_idempotente():
    una_vez = ocultar_futuro(evento("1/3/2016 08:00", "1/3/2016 12:00", "6/3/2016 12:00"))
    assert ocultar_futuro(una_vez) == una_vez


@pytest.mark.parametrize("actualizado", ["?", "", "2016-03-01 08:00"])
def test_fecha_de_actualizacion_invalida_lanza_error(actualizado):
    with pytest.raises(ValueError):
        ocultar_futuro(evento(actualizado))


def test_evento_sin_fecha_de_actualizacion_lanza_error():
    sin_fecha = evento("1/3/2016 08:00")
    del sin_fecha["sys_updated_at"]
    with pytest.raises(ValueError, match="sin sys_updated_at"):
        ocultar_futuro(sin_fecha)


@pytest.mark.parametrize(
    "ausentes", [("number", "sys_updated_at"), ("resolved_at",), ("closed_at",)]
)
def test_evento_sin_una_columna_obligatoria_lanza_error(ausentes):
    completo = evento("1/3/2016 08:00")
    incompleto = {columna: valor for columna, valor in completo.items() if columna not in ausentes}
    with pytest.raises(ValueError, match="Evento inválido"):
        ocultar_futuro(incompleto)
