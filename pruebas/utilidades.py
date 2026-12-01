"""Constantes y funciones de apoyo de las pruebas de la API ITSM simulada.

Entradas  : ``pruebas/datos/eventos_sinteticos.csv``, un log de 6 incidentes hecho a mano.
Salidas   : un oráculo que ordena un CSV sin pasar por la API (una fila por evento) y un
            recorredor de páginas que sigue el cursor.
"""

import csv
from datetime import datetime
from pathlib import Path

from fastapi.testclient import TestClient

RUTA_FIXTURE = Path(__file__).parent / "datos" / "eventos_sinteticos.csv"
CLAVE_PRUEBA = "clave-de-prueba"
FORMATO_FECHA = "%d/%m/%Y %H:%M"
CODIGO_OK = 200


def leer_oraculo(ruta: Path = RUTA_FIXTURE) -> list[dict[str, str]]:
    """Lee el CSV con csv y lo ordena por la clave del contrato, sin código de la API.

    Args:
        ruta: CSV a leer.

    Returns:
        Los eventos crudos de la fuente, en orden de clave.
    """
    with ruta.open(encoding="utf-8", newline="") as archivo:
        eventos = list(csv.DictReader(archivo))
    ordenados = sorted(
        enumerate(eventos),
        key=lambda par: (
            datetime.strptime(par[1]["sys_updated_at"], FORMATO_FECHA),
            par[1]["number"],
            int(par[1]["sys_mod_count"]),
            par[0],
        ),
    )
    return [evento for _, evento in ordenados]


def recorrer(cliente: TestClient, **parametros: object) -> list[dict[str, str]]:
    """Pide todas las páginas de una consulta siguiendo el cursor.

    Args:
        cliente: cliente de prueba.
        **parametros: filtros de la primera página; ``limite`` se repite en las siguientes.

    Returns:
        Los eventos de todas las páginas, en el orden recibido.

    Raises:
        AssertionError: si alguna página no responde 200.
    """
    respuesta = cliente.get("/api/v1/eventos", params=parametros)
    if respuesta.status_code != CODIGO_OK:
        raise AssertionError(f"Página 1 inválida: {respuesta.status_code} {respuesta.text}")
    cuerpo = respuesta.json()
    eventos = list(cuerpo["eventos"])
    pagina = 1
    while cuerpo["siguiente_cursor"] is not None:
        pagina += 1
        siguiente: dict[str, object] = {"cursor": cuerpo["siguiente_cursor"]}
        if "limite" in parametros:
            siguiente["limite"] = parametros["limite"]
        respuesta = cliente.get("/api/v1/eventos", params=siguiente)
        if respuesta.status_code != CODIGO_OK:
            raise AssertionError(
                f"Página {pagina} inválida: {respuesta.status_code} {respuesta.text}"
            )
        cuerpo = respuesta.json()
        eventos += cuerpo["eventos"]
    return eventos


def identificar(evento: dict[str, str]) -> tuple[str, str, str, str]:
    """Identifica un evento sin depender de las columnas que la API oculta.

    Args:
        evento: evento de la fuente o de la API.

    Returns:
        Incidente, modificación, autor de la actualización y fecha de actualización.
    """
    return (
        evento["number"],
        evento["sys_mod_count"],
        evento["sys_updated_by"],
        evento["sys_updated_at"],
    )
