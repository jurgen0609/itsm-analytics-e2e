"""Pruebas del cursor opaco de paginación.

Entradas  : cursores armados en cada prueba.
Salidas   : ninguna; falla si un cursor no sobrevive la ida y vuelta o si uno alterado pasa.
"""

import base64
import json
from datetime import datetime

import pytest

from api_itsm.cursor import Cursor, CursorInvalidoError, codificar_cursor, decodificar_cursor

CURSOR = Cursor(
    clave=(datetime(2016, 3, 1, 8, 0), "INC9000002", 0, 0),
    reloj=datetime(2016, 3, 1, 9, 30),
    actualizado_desde=datetime(2016, 3, 1, 7, 0),
    numeros=("INC9000001", "INC9000002"),
    pagina=2,
)


def codificar_json(contenido: object) -> str:
    return base64.urlsafe_b64encode(json.dumps(contenido).encode()).decode().rstrip("=")


def test_ida_y_vuelta_conserva_el_cursor():
    assert decodificar_cursor(codificar_cursor(CURSOR)) == CURSOR


def test_ida_y_vuelta_sin_filtros():
    sin_filtros = Cursor(CURSOR.clave, CURSOR.reloj, None, (), 3)
    assert decodificar_cursor(codificar_cursor(sin_filtros)) == sin_filtros


def test_es_seguro_para_url():
    texto = codificar_cursor(CURSOR)
    assert all(caracter.isalnum() or caracter in "-_" for caracter in texto)


@pytest.mark.parametrize(
    "texto",
    [
        "no-es-base64!!",
        codificar_json([1, 2, 3]),
        codificar_json({"v": 99}),
        codificar_json({"v": 1, "clave": ["fecha", "INC1", 0, 0]}),
        codificar_json(
            {
                "v": 1,
                "clave": ["2016-03-01T08:00:00", "INC1", 0, 0],
                "reloj": "2016-03-01T09:30:00",
                "desde": None,
                "numeros": [],
                "pagina": 1,
            }
        ),
    ],
)
def test_cursor_alterado_lanza_error(texto):
    with pytest.raises(CursorInvalidoError):
        decodificar_cursor(texto)


def test_pagina_infinita_lanza_error():
    texto = codificar_json(
        {
            "v": 1,
            "clave": ["2016-03-01T08:00:00", "INC1", 0, 0],
            "reloj": "2016-03-01T09:30:00",
            "desde": None,
            "numeros": [],
            "pagina": float("inf"),
        }
    )
    with pytest.raises(CursorInvalidoError):
        decodificar_cursor(texto)


@pytest.mark.parametrize(
    "cambio",
    [
        {"reloj": "2016-03-01T09:30:00+00:00"},
        {"clave": ["2016-03-01T08:00:00Z", "INC1", 0, 0]},
        {"desde": "2016-03-01T07:00:00-05:00"},
    ],
)
def test_fecha_con_zona_horaria_lanza_error(cambio):
    contenido = {
        "v": 1,
        "clave": ["2016-03-01T08:00:00", "INC1", 0, 0],
        "reloj": "2016-03-01T09:30:00",
        "desde": None,
        "numeros": [],
        "pagina": 2,
    }
    with pytest.raises(CursorInvalidoError):
        decodificar_cursor(codificar_json(contenido | cambio))


def test_json_demasiado_anidado_lanza_error():
    texto = base64.urlsafe_b64encode(b"[" * 100_000).decode().rstrip("=")
    with pytest.raises(CursorInvalidoError):
        decodificar_cursor(texto)


# De a cuatro caracteres: el relleno no cambia y el decodificador de la librería los tolera.
@pytest.mark.parametrize("sobrante", ["!!!!", "....", "    ", "\n\n\n\n", "===="])
def test_caracter_ajeno_a_base64url_lanza_error(sobrante):
    with pytest.raises(CursorInvalidoError):
        decodificar_cursor(codificar_cursor(CURSOR) + sobrante)


def test_alfabeto_base64_estandar_lanza_error():
    # Los signos de interrogación y las virgulillas producen «-» y «_» al codificar.
    texto = codificar_cursor(Cursor(CURSOR.clave, CURSOR.reloj, None, ("???~~~",), 2))
    estandar = texto.replace("-", "+").replace("_", "/")
    assert estandar != texto
    with pytest.raises(CursorInvalidoError):
        decodificar_cursor(estandar)
