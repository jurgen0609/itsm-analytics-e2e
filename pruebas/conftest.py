"""Fixtures compartidos de las pruebas de la API ITSM simulada.

Entradas  : el fixture sintético y la clave de prueba de ``pruebas.utilidades``.
Salidas   : una fábrica de clientes de prueba, cada uno con su propia aplicación y estado.
"""

from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api_itsm.aplicacion import crear_aplicacion
from api_itsm.configuracion import Configuracion
from pruebas.utilidades import CLAVE_PRUEBA, RUTA_FIXTURE

type CrearCliente = Callable[..., TestClient]


@pytest.fixture
def crear_cliente() -> CrearCliente:
    """Devuelve una fábrica de clientes; ninguna prueba comparte estado con otra."""

    def fabricar(
        es_admin: bool = True,
        reloj_inicial: datetime | None = None,
        con_clave: bool = True,
        ruta_fuente: Path = RUTA_FIXTURE,
    ) -> TestClient:
        configuracion = Configuracion(
            clave_api=CLAVE_PRUEBA,
            es_admin=es_admin,
            ruta_fuente=ruta_fuente,
            reloj_inicial=reloj_inicial,
        )
        encabezados = {"X-Api-Key": CLAVE_PRUEBA} if con_clave else {}
        return TestClient(crear_aplicacion(configuracion), headers=encabezados)

    return fabricar
