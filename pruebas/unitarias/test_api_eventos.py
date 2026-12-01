"""Pruebas del contrato de la API: clave, reloj, eventos, filtros, paginación y administración.

Entradas  : el fixture sintético, a través de una aplicación nueva por prueba.
Salidas   : ninguna; falla si la API se aparta del contrato del plan de T1.
"""

from datetime import datetime

import pytest

from pruebas.utilidades import CLAVE_PRUEBA, identificar, leer_oraculo, recorrer

TOTAL_EVENTOS = 23
INCIDENTE_NORMAL = "INC9000001"
INCIDENTE_REABIERTO = "INC9000002"
INCIDENTE_DUPLICADO = "INC9000005"


def mover_reloj(cliente, fecha: str) -> None:
    respuesta = cliente.put("/admin/reloj", json={"reloj": fecha})
    assert respuesta.status_code == 200, respuesta.text


# Clave y administración


@pytest.mark.parametrize("ruta", ["/api/v1/reloj", "/api/v1/eventos", "/admin/fallas"])
def test_sin_clave_responde_401(crear_cliente, ruta):
    cliente = crear_cliente(con_clave=False)
    respuesta = cliente.request("PUT" if ruta.startswith("/admin") else "GET", ruta, json={})
    assert respuesta.status_code == 401


def test_clave_incorrecta_responde_401(crear_cliente):
    cliente = crear_cliente(con_clave=False)
    respuesta = cliente.get("/api/v1/eventos", headers={"X-Api-Key": CLAVE_PRUEBA + "x"})
    assert respuesta.status_code == 401


def test_salud_no_pide_clave(crear_cliente):
    respuesta = crear_cliente(con_clave=False).get("/salud")
    assert respuesta.status_code == 200
    assert respuesta.json() == {"estado": "ok", "eventos_cargados": TOTAL_EVENTOS}


@pytest.mark.parametrize("ruta", ["/admin/reloj", "/admin/fallas"])
def test_sin_modo_administracion_las_rutas_no_existen(crear_cliente, ruta):
    respuesta = crear_cliente(es_admin=False).put(ruta, json={})
    assert respuesta.status_code == 404


# Reloj


def test_reloj_por_defecto_es_el_ultimo_evento(crear_cliente):
    cuerpo = crear_cliente().get("/api/v1/reloj").json()
    assert cuerpo == {
        "reloj": "2016-06-01T10:00:00",
        "ultimo_evento_visible": "2016-06-01T10:00:00",
    }


def test_reloj_inicial_desde_la_configuracion(crear_cliente):
    cliente = crear_cliente(reloj_inicial=datetime(2016, 3, 1, 9, 45))
    cuerpo = cliente.get("/api/v1/reloj").json()
    assert cuerpo == {
        "reloj": "2016-03-01T09:45:00",
        "ultimo_evento_visible": "2016-03-01T09:30:00",
    }


def test_reloj_antes_del_primer_evento_no_muestra_nada(crear_cliente):
    cliente = crear_cliente(reloj_inicial=datetime(2016, 2, 1))
    assert cliente.get("/api/v1/reloj").json()["ultimo_evento_visible"] is None
    assert cliente.get("/api/v1/eventos").json() == {"eventos": [], "siguiente_cursor": None}


def test_reloj_con_zona_horaria_se_rechaza(crear_cliente):
    respuesta = crear_cliente().put("/admin/reloj", json={"reloj": "2016-03-01T08:00:00Z"})
    assert respuesta.status_code == 422


# Eventos


def test_solo_entrega_lo_ocurrido_hasta_el_reloj(crear_cliente):
    cliente = crear_cliente()
    mover_reloj(cliente, "2016-03-01T09:30:00")
    eventos = recorrer(cliente)
    assert [(e["number"], e["sys_mod_count"]) for e in eventos] == [
        (INCIDENTE_NORMAL, "0"),
        (INCIDENTE_REABIERTO, "0"),
        (INCIDENTE_NORMAL, "1"),
    ]


def test_con_el_reloj_al_final_entrega_todo_en_orden_de_clave(crear_cliente):
    eventos = recorrer(crear_cliente())
    assert [identificar(e) for e in eventos] == [identificar(e) for e in leer_oraculo()]


def test_conserva_columnas_y_formato_de_la_fuente(crear_cliente):
    primero = crear_cliente().get("/api/v1/eventos", params={"limite": 1}).json()["eventos"][0]
    assert list(primero) == list(leer_oraculo()[0])
    assert primero["sys_updated_at"] == "1/3/2016 08:00"
    assert primero["opened_at"] == "1/3/2016 07:58"


def test_la_api_oculta_el_futuro_de_cada_evento(crear_cliente):
    eventos = recorrer(crear_cliente(), numeros=INCIDENTE_NORMAL)
    nuevo, activo, resuelto, cerrado = eventos
    for evento in (nuevo, activo):
        assert evento["resolved_at"] == evento["closed_at"] == "?"
        assert evento["resolved_by"] == evento["closed_code"] == "?"
    assert resuelto["resolved_at"] == "1/3/2016 12:00"
    assert resuelto["closed_code"] == "code 1"
    assert resuelto["closed_at"] == "?"
    assert cerrado["closed_at"] == "6/3/2016 12:00"


def test_la_resolucion_previa_a_una_reapertura_queda_oculta(crear_cliente):
    eventos = recorrer(crear_cliente(), numeros=INCIDENTE_REABIERTO)
    primera_resolucion = eventos[3]
    assert primera_resolucion["incident_state"] == "Resolved"
    assert primera_resolucion["resolved_at"] == "?"


def test_la_clave_duplicada_se_entrega_tal_cual(crear_cliente):
    eventos = recorrer(crear_cliente(), numeros=INCIDENTE_DUPLICADO)
    assert [(e["sys_mod_count"], e["sys_updated_by"]) for e in eventos] == [
        ("0", "Updated by 7"),
        ("0", "Updated by 8"),
        ("1", "Updated by 7"),
    ]


# Filtros


def test_actualizado_desde_es_inclusivo(crear_cliente):
    eventos = recorrer(crear_cliente(), actualizado_desde="2016-03-04T10:30:00")
    assert identificar(eventos[0])[:2] == ("INC9000004", "0")
    assert len(eventos) == 13


def test_numeros_y_actualizado_desde_se_combinan(crear_cliente):
    eventos = recorrer(
        crear_cliente(),
        numeros=f"{INCIDENTE_REABIERTO}, {INCIDENTE_NORMAL}",
        actualizado_desde="2016-03-02T00:00:00",
    )
    assert [(e["number"], e["sys_mod_count"]) for e in eventos] == [
        (INCIDENTE_REABIERTO, "2"),
        (INCIDENTE_REABIERTO, "3"),
        (INCIDENTE_REABIERTO, "4"),
        (INCIDENTE_REABIERTO, "5"),
        (INCIDENTE_NORMAL, "3"),
        (INCIDENTE_REABIERTO, "6"),
    ]


def test_incidente_inexistente_devuelve_pagina_vacia(crear_cliente):
    cuerpo = crear_cliente().get("/api/v1/eventos", params={"numeros": "INC0"}).json()
    assert cuerpo == {"eventos": [], "siguiente_cursor": None}


def test_mas_de_100_numeros_responde_400(crear_cliente):
    numeros = ",".join(f"INC{indice}" for indice in range(101))
    respuesta = crear_cliente().get("/api/v1/eventos", params={"numeros": numeros})
    assert respuesta.status_code == 400


def test_fecha_con_zona_horaria_responde_422(crear_cliente):
    parametros = {"actualizado_desde": "2016-03-01T08:00:00+00:00"}
    respuesta = crear_cliente().get("/api/v1/eventos", params=parametros)
    assert respuesta.status_code == 422


@pytest.mark.parametrize("limite", [0, 5001])
def test_limite_fuera_de_rango_responde_422(crear_cliente, limite):
    respuesta = crear_cliente().get("/api/v1/eventos", params={"limite": limite})
    assert respuesta.status_code == 422


# Paginación


@pytest.mark.parametrize("limite", range(1, TOTAL_EVENTOS + 2))
def test_paginacion_sin_huecos_ni_repetidos(crear_cliente, limite):
    eventos = recorrer(crear_cliente(), limite=limite)
    assert [identificar(e) for e in eventos] == [identificar(e) for e in leer_oraculo()]


def test_ultima_pagina_no_trae_cursor(crear_cliente):
    cuerpo = crear_cliente().get("/api/v1/eventos", params={"limite": TOTAL_EVENTOS}).json()
    assert len(cuerpo["eventos"]) == TOTAL_EVENTOS
    assert cuerpo["siguiente_cursor"] is None


def test_el_cursor_fija_el_reloj_de_la_recorrida(crear_cliente):
    cliente = crear_cliente()
    mover_reloj(cliente, "2016-03-01T09:30:00")
    primera = cliente.get("/api/v1/eventos", params={"limite": 2}).json()
    mover_reloj(cliente, "2016-06-01T10:00:00")
    segunda = cliente.get("/api/v1/eventos", params={"cursor": primera["siguiente_cursor"]}).json()
    assert [(e["number"], e["sys_mod_count"]) for e in segunda["eventos"]] == [
        (INCIDENTE_NORMAL, "1")
    ]
    assert segunda["siguiente_cursor"] is None


def test_cursor_invalido_responde_400(crear_cliente):
    respuesta = crear_cliente().get("/api/v1/eventos", params={"cursor": "no-es-un-cursor"})
    assert respuesta.status_code == 400


def test_cursor_con_filtros_distintos_responde_400(crear_cliente):
    cliente = crear_cliente()
    primera = cliente.get("/api/v1/eventos", params={"limite": 2}).json()
    parametros = {"cursor": primera["siguiente_cursor"], "numeros": INCIDENTE_NORMAL}
    assert cliente.get("/api/v1/eventos", params=parametros).status_code == 400


def test_cursor_acepta_los_mismos_filtros(crear_cliente):
    cliente = crear_cliente()
    filtros = {"numeros": INCIDENTE_REABIERTO, "limite": 2}
    primera = cliente.get("/api/v1/eventos", params=filtros).json()
    parametros = filtros | {"cursor": primera["siguiente_cursor"]}
    assert cliente.get("/api/v1/eventos", params=parametros).status_code == 200
