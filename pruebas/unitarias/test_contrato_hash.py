"""Pruebas del contrato de esquema (CS01) y del hash de negocio, sin base de datos.

Entradas  : ``pruebas/datos/eventos_sinteticos.csv``.
Salidas   : ninguna; solo aserciones.
"""

import csv
import hashlib

import pytest

from ingesta.carga_raw import preparar_filas
from ingesta.contrato import COLUMNAS_FUENTE, comparar_esquema
from ingesta.hash_negocio import calcular_hash, serializar_evento
from pruebas.utilidades import RUTA_FIXTURE

# sha256 de la primera fila del fixture: cambia solo si cambia la serialización del hash.
HASH_REFERENCIA = "edbca29886f1135241a83916577b4f25d79e96f7ce22fe91e6d62f3c338abe85"


def leer_fixture() -> list[dict[str, str]]:
    with RUTA_FIXTURE.open(encoding="utf-8", newline="") as archivo:
        return list(csv.DictReader(archivo))


def test_el_contrato_son_las_36_columnas_del_fixture_en_su_orden():
    with RUTA_FIXTURE.open(encoding="utf-8", newline="") as archivo:
        encabezado = tuple(next(csv.reader(archivo)))
    assert encabezado == COLUMNAS_FUENTE
    assert len(COLUMNAS_FUENTE) == 36


def test_el_esquema_igual_al_contrato_no_tiene_diferencias():
    diferencia = comparar_esquema([COLUMNAS_FUENTE, tuple(reversed(COLUMNAS_FUENTE))])
    assert diferencia.cantidad == 0


def test_una_columna_renombrada_cuenta_como_faltante_y_sobrante():
    renombradas = tuple("close_code" if c == "closed_code" else c for c in COLUMNAS_FUENTE)
    diferencia = comparar_esquema([renombradas])
    assert diferencia.faltantes == ("closed_code",)
    assert diferencia.sobrantes == ("close_code",)
    assert diferencia.cantidad == 2
    assert diferencia.describir() == "faltan closed_code; sobran close_code"


def test_la_diferencia_se_acumula_entre_encabezados_distintos():
    sin_rfc = tuple(c for c in COLUMNAS_FUENTE if c != "rfc")
    con_extra = (*COLUMNAS_FUENTE, "extra")
    diferencia = comparar_esquema([COLUMNAS_FUENTE, sin_rfc, con_extra])
    assert diferencia.faltantes == ("rfc",)
    assert diferencia.sobrantes == ("extra",)


def test_sin_eventos_no_hay_diferencia():
    assert comparar_esquema([]).cantidad == 0


def test_el_hash_de_referencia_no_cambia():
    assert calcular_hash(leer_fixture()[0]).hex() == HASH_REFERENCIA


def test_el_hash_es_el_sha256_de_la_serializacion():
    evento = leer_fixture()[0]
    assert calcular_hash(evento) == hashlib.sha256(serializar_evento(evento)).digest()
    assert len(calcular_hash(evento)) == 32


def test_el_hash_no_depende_del_orden_de_las_claves_ni_de_columnas_ajenas():
    evento = leer_fixture()[0]
    desordenado = dict(reversed(list(evento.items())))
    desordenado["reloj_api"] = "2016-03-01T00:00:00"
    assert calcular_hash(desordenado) == calcular_hash(evento)


def test_un_valor_distinto_cambia_el_hash():
    evento = leer_fixture()[0]
    cambiado = {**evento, "incident_state": "Active"}
    assert calcular_hash(cambiado) != calcular_hash(evento)


def test_mover_texto_entre_columnas_vecinas_cambia_el_hash():
    evento = leer_fixture()[0]
    uno = {**evento, "caller_id": "Caller 1", "opened_by": "2"}
    otro = {**evento, "caller_id": "Caller 12", "opened_by": ""}
    assert calcular_hash(uno) != calcular_hash(otro)


def test_el_hash_exige_las_36_columnas():
    evento = leer_fixture()[0]
    del evento["closed_code"]
    with pytest.raises(KeyError):
        calcular_hash(evento)


def test_los_23_eventos_del_fixture_tienen_hash_distinto():
    assert len({calcular_hash(evento) for evento in leer_fixture()}) == 23


def test_preparar_filas_deja_un_hash_y_atribuye_a_la_primera_pasada():
    eventos = leer_fixture()
    filas = preparar_filas(
        {"barrido": eventos, "refresco": eventos[:3], "ventana": eventos[:1]}, id_lote=7
    )
    origenes = [fila[-2] for fila in filas]
    assert len(filas) == 23
    assert origenes.count("ventana") == 1
    assert origenes.count("refresco") == 2
    assert origenes.count("barrido") == 20
    assert all(fila[-1] == 7 for fila in filas)
    assert len(filas[0]) == len(COLUMNAS_FUENTE) + 3
