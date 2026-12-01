"""Pruebas sin base de datos del desplegador del almacén y de la conexión.

Entradas  : ``herramientas.desplegar_dw``, ``ingesta.conexion_dw`` y la carpeta ``dw/`` del repo.
Salidas   : una prueba por regla de partición, orden, validación y comparación de huellas.
"""

from pathlib import Path

import pyodbc
import pytest

from herramientas.desplegar_dw import (
    CARPETA_DDL,
    comparar_huellas,
    listar_archivos_ddl,
    partir_en_lotes,
    validar_nombre_base,
)
from ingesta.conexion_dw import (
    armar_cadena_conexion,
    describir_conexion,
    leer_configuracion_dw,
)

CONTRASENA_PRUEBA = "Contrasena;De}Prueba1"
ENTORNO_COMPLETO = {
    "DWH_SERVIDOR": "localhost",
    "DWH_PUERTO": "14330",
    "DWH_BASE": "itsm_dw",
    "DWH_USUARIO": "sa",
    "DWH_PASSWORD": CONTRASENA_PRUEBA,
    "DWH_DRIVER": "ODBC Driver 18 for SQL Server",
    "DWH_CONFIAR_CERTIFICADO": "1",
}


def crear_archivos(carpeta: Path, nombres: list[str]) -> None:
    for nombre in nombres:
        (carpeta / nombre).write_text("SELECT 1 AS Uno;\n", encoding="utf-8")


def test_partir_en_lotes_separa_por_go_en_su_propia_linea():
    texto = "SELECT 1 AS Uno;\nGO\nSELECT 2 AS Dos;\n  go  \n\nGO\nSELECT 3 AS Tres;\n"
    assert partir_en_lotes(texto) == [
        "SELECT 1 AS Uno;",
        "SELECT 2 AS Dos;",
        "SELECT 3 AS Tres;",
    ]


def test_partir_en_lotes_no_corta_palabras_que_empiezan_con_go():
    texto = "SELECT 1 AS GOAL;\nGOTO Fin;\n"
    assert partir_en_lotes(texto) == [texto.strip()]


def test_listar_archivos_ddl_ordena_por_numero(tmp_path):
    crear_archivos(tmp_path, ["020_b.sql", "010_a.sql", "100_c.sql"])
    assert [ruta.name for ruta in listar_archivos_ddl(tmp_path)] == [
        "010_a.sql",
        "020_b.sql",
        "100_c.sql",
    ]


@pytest.mark.parametrize("nombre", ["10_b.sql", "020-b.sql", "020_B.sql", "b_020.sql"])
def test_listar_archivos_ddl_rechaza_nombre_invalido(tmp_path, nombre):
    crear_archivos(tmp_path, ["010_a.sql", nombre])
    with pytest.raises(ValueError, match="inválido"):
        listar_archivos_ddl(tmp_path)


def test_listar_archivos_ddl_rechaza_numero_repetido(tmp_path):
    crear_archivos(tmp_path, ["010_a.sql", "010_b.sql"])
    with pytest.raises(ValueError, match="repetido"):
        listar_archivos_ddl(tmp_path)


def test_listar_archivos_ddl_rechaza_carpeta_vacia(tmp_path):
    with pytest.raises(ValueError, match="sin archivos"):
        listar_archivos_ddl(tmp_path)


def test_el_ddl_del_repo_cumple_la_convencion_y_empieza_por_los_esquemas():
    archivos = listar_archivos_ddl(CARPETA_DDL)
    assert archivos[0].name == "010_esquemas.sql"
    assert archivos[-1].name == "090_semilla_cfg.sql"


@pytest.mark.parametrize("base", ["itsm_dw", "itsm_dw_prueba", "_base1"])
def test_validar_nombre_base_acepta_identificadores_simples(base):
    validar_nombre_base(base)


@pytest.mark.parametrize("base", ["", "itsm-dw", "1base", "a];DROP DATABASE master;--", "a b"])
def test_validar_nombre_base_rechaza_lo_demas(base):
    with pytest.raises(ValueError, match="Nombre de base inválido"):
        validar_nombre_base(base)


def test_comparar_huellas_clasifica_nuevos_cambiados_y_eliminados():
    antes = {("columna", "raw.a.x"): "int", ("check", "cfg.b.c"): "x > 0"}
    despues = {("columna", "raw.a.x"): "bigint", ("indice", "raw.a.ix"): "unico"}
    diferencia = comparar_huellas(antes, despues)
    assert diferencia.nuevos == ("indice raw.a.ix",)
    assert diferencia.cambiados == ("columna raw.a.x",)
    assert diferencia.eliminados == ("check cfg.b.c",)
    assert diferencia.hay_cambios


def test_comparar_huellas_iguales_no_tiene_cambios():
    huella = {("esquema", "raw"): "", ("semilla", "cfg.regla.CS01"): "abc"}
    assert not comparar_huellas(huella, dict(huella)).hay_cambios


def test_leer_configuracion_nombra_las_claves_que_faltan():
    entorno = dict(ENTORNO_COMPLETO)
    del entorno["DWH_PASSWORD"]
    del entorno["DWH_DRIVER"]
    with pytest.raises(RuntimeError, match=r"DWH_PASSWORD, DWH_DRIVER.*\.env\.example"):
        leer_configuracion_dw(entorno)


def test_leer_configuracion_rechaza_puerto_no_numerico():
    with pytest.raises(ValueError, match="DWH_PUERTO"):
        leer_configuracion_dw(ENTORNO_COMPLETO | {"DWH_PUERTO": "14330a"})


def test_bandera_de_certificado_solo_se_activa_con_1():
    assert leer_configuracion_dw(ENTORNO_COMPLETO).confiar_certificado
    sin_bandera = {k: v for k, v in ENTORNO_COMPLETO.items() if k != "DWH_CONFIAR_CERTIFICADO"}
    assert not leer_configuracion_dw(sin_bandera).confiar_certificado
    con_otro_valor = ENTORNO_COMPLETO | {"DWH_CONFIAR_CERTIFICADO": "si"}
    assert not leer_configuracion_dw(con_otro_valor).confiar_certificado


def test_la_contrasena_no_sale_en_repr_ni_en_la_descripcion():
    configuracion = leer_configuracion_dw(ENTORNO_COMPLETO)
    assert CONTRASENA_PRUEBA not in repr(configuracion)
    assert CONTRASENA_PRUEBA not in describir_conexion(configuracion, "itsm_dw")


def test_cadena_de_conexion_escapa_punto_y_coma_y_llaves():
    configuracion = leer_configuracion_dw(ENTORNO_COMPLETO)
    cadena = armar_cadena_conexion(configuracion, "itsm_dw")
    assert "PWD={Contrasena;De}}Prueba1}" in cadena
    assert "SERVER={localhost,14330}" in cadena
    assert cadena.endswith("Encrypt=yes;TrustServerCertificate=yes")


def test_las_conexiones_no_usan_el_pool_de_odbc():
    assert pyodbc.pooling is False
