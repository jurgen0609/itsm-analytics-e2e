"""Pruebas del cliente de la API: reintentos, Retry-After, paginación y errores, sin red.

Entradas  : respuestas simuladas con ``httpx2.MockTransport``.
Salidas   : ninguna; solo aserciones.
"""

from collections.abc import Callable
from datetime import datetime

import httpx2
import pytest

from ingesta.cliente_api import (
    ApiNoDisponibleError,
    ApiRespuestaError,
    ClienteApi,
    PoliticaReintentos,
)

type Manejador = Callable[[httpx2.Request], httpx2.Response]

RELOJ = {"reloj": "2016-03-05T00:00:00", "ultimo_evento_visible": "2016-03-04T23:00:00"}


def crear_cliente(manejador: Manejador, esperas: list[float], **opciones) -> ClienteApi:
    http = httpx2.Client(base_url="http://api", transport=httpx2.MockTransport(manejador))
    return ClienteApi(http, dormir=esperas.append, **opciones)


def responder_en_secuencia(*respuestas: httpx2.Response) -> tuple[Manejador, list[httpx2.Request]]:
    pedidos: list[httpx2.Request] = []
    pendientes = list(respuestas)

    def manejar(pedido: httpx2.Request) -> httpx2.Response:
        pedidos.append(pedido)
        return pendientes.pop(0)

    return manejar, pedidos


@pytest.mark.parametrize("codigo", [500, 502, 503, 504])
def test_un_5xx_transitorio_se_reintenta_con_espera_exponencial(codigo):
    manejador, pedidos = responder_en_secuencia(
        httpx2.Response(codigo), httpx2.Response(codigo), httpx2.Response(200, json=RELOJ)
    )
    esperas: list[float] = []
    reloj = crear_cliente(manejador, esperas).consultar_reloj()
    assert reloj == datetime(2016, 3, 5)
    assert esperas == [1.0, 2.0]
    assert len(pedidos) == 3


def test_un_429_espera_lo_que_pide_retry_after():
    manejador, _ = responder_en_secuencia(
        httpx2.Response(429, headers={"Retry-After": "7"}), httpx2.Response(200, json=RELOJ)
    )
    esperas: list[float] = []
    crear_cliente(manejador, esperas).consultar_reloj()
    assert esperas == [7.0]


def test_retry_after_tiene_tope_y_uno_invalido_usa_la_espera_exponencial():
    politica = PoliticaReintentos()
    assert politica.calcular_espera(1, "600") == 60.0
    assert politica.calcular_espera(3, "mañana") == 4.0


def test_la_espera_exponencial_tiene_tope():
    politica = PoliticaReintentos(intentos_maximos=10)
    assert [politica.calcular_espera(intento) for intento in range(1, 8)] == [
        1.0, 2.0, 4.0, 8.0, 16.0, 30.0, 30.0,
    ]  # fmt: skip


def test_un_error_de_conexion_se_reintenta():
    llamadas = []

    def manejar(pedido: httpx2.Request) -> httpx2.Response:
        llamadas.append(pedido)
        if len(llamadas) == 1:
            raise httpx2.ConnectError("conexión rechazada", request=pedido)
        return httpx2.Response(200, json=RELOJ)

    esperas: list[float] = []
    crear_cliente(manejar, esperas).consultar_reloj()
    assert esperas == [1.0]


def test_agotados_los_intentos_falla_con_api_no_disponible():
    esperas: list[float] = []
    cliente = crear_cliente(lambda _pedido: httpx2.Response(503), esperas)
    with pytest.raises(ApiNoDisponibleError, match="código 503 tras 5 intentos"):
        cliente.consultar_reloj()
    assert esperas == [1.0, 2.0, 4.0, 8.0]


def test_un_4xx_no_se_reintenta():
    esperas: list[float] = []
    cliente = crear_cliente(lambda _pedido: httpx2.Response(401, text="Clave inválida"), esperas)
    with pytest.raises(ApiRespuestaError) as error:
        cliente.consultar_reloj()
    assert error.value.codigo == 401
    assert esperas == []


def test_mover_el_reloj_sin_modo_administracion_lo_dice():
    cliente = crear_cliente(lambda _pedido: httpx2.Response(404), [])
    with pytest.raises(ApiRespuestaError, match="API_ITSM_ADMIN=1"):
        cliente.mover_reloj(datetime(2016, 3, 1))


def test_listar_eventos_sigue_el_cursor_y_repite_el_limite():
    paginas = [
        {"eventos": [{"number": "INC1"}], "siguiente_cursor": "c2"},
        {"eventos": [{"number": "INC2"}, {"number": "INC3"}], "siguiente_cursor": None},
    ]
    manejador, pedidos = responder_en_secuencia(
        *(httpx2.Response(200, json=pagina) for pagina in paginas)
    )
    cliente = crear_cliente(manejador, [], limite_pagina=2)
    eventos = cliente.listar_eventos(
        actualizado_desde=datetime(2016, 3, 1, 8), numeros=("INC1", "INC2")
    )
    assert [evento["number"] for evento in eventos] == ["INC1", "INC2", "INC3"]
    primera, segunda = (dict(pedido.url.params) for pedido in pedidos)
    assert primera == {
        "limite": "2",
        "actualizado_desde": "2016-03-01T08:00:00",
        "numeros": "INC1,INC2",
    }
    assert segunda == {"limite": "2", "cursor": "c2"}


def test_una_pagina_que_falla_se_reintenta_con_el_mismo_cursor():
    manejador, pedidos = responder_en_secuencia(
        httpx2.Response(200, json={"eventos": [], "siguiente_cursor": "c2"}),
        httpx2.Response(500),
        httpx2.Response(200, json={"eventos": [], "siguiente_cursor": None}),
    )
    crear_cliente(manejador, []).listar_eventos()
    assert pedidos[1].url.params["cursor"] == pedidos[2].url.params["cursor"] == "c2"
