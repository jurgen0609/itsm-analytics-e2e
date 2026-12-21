"""Pruebas de las fallas inyectables de la API.

Entradas  : el fixture sintético, a través de una aplicación nueva por prueba.
Salidas   : ninguna; falla si una falla no se inyecta como la describe el plan de T1.
"""

import zlib

import pytest

from api_itsm.fallas import esta_retrasado
from pruebas.utilidades import identificar, leer_oraculo, recorrer

NUMEROS_FIXTURE = [f"INC900000{indice}" for indice in range(1, 7)]


def configurar(cliente, fallas: dict) -> None:
    respuesta = cliente.put("/admin/fallas", json=fallas)
    assert respuesta.status_code == 200, respuesta.text


def pedir_pagina(cliente, cursor: str | None = None, limite: int = 5):
    parametros = {"limite": limite} if cursor is None else {"cursor": cursor, "limite": limite}
    return cliente.get("/api/v1/eventos", params=parametros)


def test_caida_responde_503_y_salud_sigue_viva(crear_cliente):
    cliente = crear_cliente()
    configurar(cliente, {"caida": True})
    assert cliente.get("/api/v1/eventos").status_code == 503
    assert cliente.get("/api/v1/reloj").status_code == 503
    assert cliente.get("/salud").status_code == 200


def test_cuerpo_vacio_limpia_las_fallas(crear_cliente):
    cliente = crear_cliente()
    configurar(cliente, {"caida": True})
    configurar(cliente, {})
    assert cliente.get("/api/v1/eventos").status_code == 200


def test_campo_desconocido_responde_422(crear_cliente):
    respuesta = crear_cliente().put("/admin/fallas", json={"apagon": True})
    assert respuesta.status_code == 422


def test_error_en_la_pagina_se_recupera_al_reintentar(crear_cliente):
    cliente = crear_cliente()
    configurar(cliente, {"error_servidor": {"pagina": 2, "veces": 1}})
    primera = pedir_pagina(cliente)
    assert primera.status_code == 200
    cursor = primera.json()["siguiente_cursor"]
    assert pedir_pagina(cliente, cursor).status_code == 500
    assert pedir_pagina(cliente, cursor).status_code == 200


def test_error_persistente_falla_las_veces_configuradas(crear_cliente):
    cliente = crear_cliente()
    configurar(cliente, {"error_servidor": {"pagina": 1, "veces": 3}})
    codigos = [pedir_pagina(cliente).status_code for _ in range(4)]
    assert codigos == [500, 500, 500, 200]


def test_limite_de_tasa_responde_429_con_retry_after(crear_cliente):
    cliente = crear_cliente()
    configurar(cliente, {"limite_tasa": {"cada": 3, "reintentar_en_segundos": 2}})
    respuestas = [cliente.get("/api/v1/reloj") for _ in range(6)]
    assert [respuesta.status_code for respuesta in respuestas] == [200, 200, 429, 200, 200, 429]
    assert respuestas[2].headers["Retry-After"] == "2"


def test_pagina_parcial_entrega_menos_eventos_pero_no_pierde_ninguno(crear_cliente):
    cliente = crear_cliente()
    configurar(cliente, {"pagina_parcial": {"tamano": 2}})
    primera = pedir_pagina(cliente, limite=5).json()
    assert len(primera["eventos"]) == 2
    assert primera["siguiente_cursor"] is not None
    eventos = recorrer(cliente, limite=5)
    assert [identificar(e) for e in eventos] == [identificar(e) for e in leer_oraculo()]


def test_retraso_de_visibilidad_oculta_eventos_recientes_del_subconjunto(crear_cliente):
    cliente = crear_cliente()
    configurar(cliente, {"retraso_visibilidad": {"porcentaje": 100, "horas": 2}})
    cliente.put("/admin/reloj", json={"reloj": "2016-03-01T09:30:00"})
    assert recorrer(cliente) == []
    assert cliente.get("/api/v1/reloj").json()["ultimo_evento_visible"] is None
    cliente.put("/admin/reloj", json={"reloj": "2016-03-01T11:30:00"})
    assert [(e["number"], e["sys_mod_count"]) for e in recorrer(cliente)] == [
        ("INC9000001", "0"),
        ("INC9000002", "0"),
        ("INC9000001", "1"),
    ]


@pytest.mark.parametrize(
    ("reloj", "horas"),
    [("0001-01-01T00:00:00", 2), ("2016-06-02T00:00:00", 1e12)],
)
def test_retraso_que_pasa_el_inicio_del_calendario_no_falla(crear_cliente, reloj, horas):
    cliente = crear_cliente()
    configurar(cliente, {"retraso_visibilidad": {"porcentaje": 100, "horas": horas}})
    cliente.put("/admin/reloj", json={"reloj": reloj})
    assert recorrer(cliente) == []


def test_retraso_de_visibilidad_con_el_reloj_al_final_no_pierde_eventos(crear_cliente):
    cliente = crear_cliente()
    configurar(cliente, {"retraso_visibilidad": {"porcentaje": 50, "horas": 2}})
    cliente.put("/admin/reloj", json={"reloj": "2016-06-02T00:00:00"})
    eventos = recorrer(cliente)
    assert [identificar(e) for e in eventos] == [identificar(e) for e in leer_oraculo()]


@pytest.mark.parametrize("porcentaje", [0, 30, 50, 100])
def test_subconjunto_retrasado_es_estable_y_coincide_con_crc32(porcentaje):
    esperados = {n for n in NUMEROS_FIXTURE if zlib.crc32(n.encode()) % 100 < porcentaje}
    elegidos = {n for n in NUMEROS_FIXTURE if esta_retrasado(n, porcentaje)}
    assert elegidos == esperados
    assert {n for n in NUMEROS_FIXTURE if esta_retrasado(n, porcentaje)} == elegidos


def test_cambio_de_esquema_renombra_closed_code(crear_cliente):
    cliente = crear_cliente()
    configurar(cliente, {"cambio_esquema": True})
    evento = pedir_pagina(cliente, limite=1).json()["eventos"][0]
    assert "close_code" in evento
    assert "closed_code" not in evento
    assert len(evento) == 36
