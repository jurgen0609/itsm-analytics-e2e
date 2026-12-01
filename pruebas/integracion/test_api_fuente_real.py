"""Pruebas de la API sobre el CSV real de UCI 498: volumen, H2, E3 y E5 en el log completo.

Entradas  : ``data/fuente/incident_event_log.csv``, que baja ``herramientas/descargar_fuente.py``;
            sin el archivo, las pruebas se saltan.
Salidas   : ninguna; falla si la API pierde eventos o deja ver un dato futuro.
"""

from collections import Counter
from datetime import datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api_itsm.aplicacion import crear_aplicacion
from api_itsm.configuracion import Configuracion
from api_itsm.fuente import cargar_fuente
from pruebas.utilidades import CLAVE_PRUEBA, FORMATO_FECHA, leer_oraculo, recorrer

RUTA_REAL = Path(__file__).parents[2] / "data" / "fuente" / "incident_event_log.csv"
EVENTOS_REALES = 141_712
INCIDENTES_REALES = 24_918
LIMITE_MAXIMO = 5000
RELOJ_INTERMEDIO = "2016-04-15T00:00:00"

pytestmark = pytest.mark.skipif(not RUTA_REAL.exists(), reason="falta el CSV real de UCI 498")


@pytest.fixture(scope="module")
def fuente_real():
    return cargar_fuente(RUTA_REAL)


@pytest.fixture(scope="module")
def oraculo_real():
    return leer_oraculo(RUTA_REAL)


@pytest.fixture
def cliente_real(fuente_real):
    configuracion = Configuracion(CLAVE_PRUEBA, es_admin=True, ruta_fuente=RUTA_REAL)
    aplicacion = crear_aplicacion(configuracion, fuente=fuente_real)
    return TestClient(aplicacion, headers={"X-Api-Key": CLAVE_PRUEBA})


@pytest.fixture(scope="module")
def eventos_completos(fuente_real):
    configuracion = Configuracion(CLAVE_PRUEBA, es_admin=False, ruta_fuente=RUTA_REAL)
    aplicacion = crear_aplicacion(configuracion, fuente=fuente_real)
    cliente = TestClient(aplicacion, headers={"X-Api-Key": CLAVE_PRUEBA})
    return recorrer(cliente, limite=LIMITE_MAXIMO)


def fecha(texto: str) -> datetime | None:
    return None if texto == "?" else datetime.strptime(texto, FORMATO_FECHA)


def test_con_el_reloj_al_final_entrega_los_141712_eventos(eventos_completos):
    assert len(eventos_completos) == EVENTOS_REALES
    assert len({evento["number"] for evento in eventos_completos}) == INCIDENTES_REALES


def test_orden_y_contenido_coinciden_con_el_oraculo(eventos_completos, oraculo_real):
    columnas_estables = [c for c in oraculo_real[0] if c not in ("resolved_at", "closed_at")]
    columnas_estables.remove("resolved_by")
    columnas_estables.remove("closed_code")
    for servido, original in zip(eventos_completos, oraculo_real, strict=True):
        assert [servido[c] for c in columnas_estables] == [original[c] for c in columnas_estables]


def test_ningun_evento_muestra_una_fecha_posterior_a_su_actualizacion(eventos_completos):
    for evento in eventos_completos:
        actualizado = fecha(evento["sys_updated_at"])
        for columna in ("resolved_at", "closed_at"):
            momento = fecha(evento[columna])
            assert momento is None or momento <= actualizado, (evento["number"], columna)


def test_ningun_evento_previo_a_la_resolucion_muestra_codigo_ni_resolutor(eventos_completos):
    for evento in eventos_completos:
        if evento["resolved_at"] == "?" and evento["closed_at"] == "?":
            assert evento["closed_code"] == evento["resolved_by"] == "?", evento["number"]


def test_el_ultimo_evento_de_cada_incidente_queda_intacto(eventos_completos, oraculo_real):
    def ultimos(eventos):
        por_incidente = {}
        for evento in eventos:
            actual = por_incidente.get(evento["number"])
            if actual is None or int(evento["sys_mod_count"]) >= int(actual["sys_mod_count"]):
                por_incidente[evento["number"]] = evento
        return por_incidente

    servidos = ultimos(eventos_completos)
    originales = ultimos(oraculo_real)
    columnas = ("resolved_at", "closed_at", "resolved_by", "closed_code")
    diferencias = Counter(
        columna
        for numero, original in originales.items()
        for columna in columnas
        if servidos[numero][columna] != original[columna]
    )
    assert diferencias == Counter()


def test_a_mitad_del_rango_entrega_lo_mismo_que_el_oraculo(cliente_real, oraculo_real):
    cliente_real.put("/admin/reloj", json={"reloj": RELOJ_INTERMEDIO})
    eventos = recorrer(cliente_real, limite=LIMITE_MAXIMO)
    limite = datetime.fromisoformat(RELOJ_INTERMEDIO)
    esperados = [e for e in oraculo_real if fecha(e["sys_updated_at"]) <= limite]
    assert len(eventos) == len(esperados)
    assert [(e["number"], e["sys_mod_count"]) for e in eventos] == [
        (e["number"], e["sys_mod_count"]) for e in esperados
    ]
