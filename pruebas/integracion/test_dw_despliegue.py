"""Pruebas del despliegue del almacén contra el SQL Server del contenedor.

Entradas  : las variables ``DWH_*`` del entorno o del ``.env``; el encabezado de
            ``pruebas/datos/eventos_sinteticos.csv`` como contrato de las 36 columnas.
Salidas   : la base ``itsm_dw_prueba``, creada al empezar y borrada al terminar.
Ejecución : ``pytest -m dw``; sin servidor, las pruebas se saltan con el motivo.
"""

import csv
from collections.abc import Iterator
from contextlib import closing

import pyodbc
import pytest

from herramientas.desplegar_dw import BASE_SERVIDOR, desplegar
from ingesta.conexion_dw import ConfiguracionDw, cargar_entorno, conectar, leer_configuracion_dw
from pruebas.utilidades import RUTA_FIXTURE

pytestmark = pytest.mark.dw

BASE_PRUEBA = "itsm_dw_prueba"
REGLAS_SPEC = {
    "CS01", "CS02", "GR01", "ES01", "FE01", "FE02", "RE01", "RE02",
    "PR01", "SL01", "RA01", "CA01", "CI01", "FR01", "VO01", "CC01",
}  # fmt: skip
COLUMNAS_PROPIAS_RAW = [
    "HashNegocio", "IdLote", "IdLotePublicacion", "FechaCargaUtc",
]  # fmt: skip
SQL_BORRAR_BASE_PRUEBA = f"""
IF DB_ID(N'{BASE_PRUEBA}') IS NOT NULL
BEGIN
    ALTER DATABASE {BASE_PRUEBA} SET SINGLE_USER WITH ROLLBACK IMMEDIATE;
    DROP DATABASE {BASE_PRUEBA};
END;
"""
SQL_ABRIR_LOTE = "INSERT INTO ctrl.lote (RelojApi) OUTPUT INSERTED.IdLote VALUES (NULL);"


def leer_columnas_fuente() -> list[str]:
    with RUTA_FIXTURE.open(encoding="utf-8", newline="") as archivo:
        return next(csv.reader(archivo))


def borrar_base_prueba(configuracion: ConfiguracionDw) -> None:
    with closing(conectar(configuracion, BASE_SERVIDOR, autocommit=True)) as conexion:
        conexion.execute(SQL_BORRAR_BASE_PRUEBA)


@pytest.fixture(scope="module")
def configuracion() -> Iterator[ConfiguracionDw]:
    cargar_entorno()
    try:
        configuracion = leer_configuracion_dw()
        borrar_base_prueba(configuracion)
    except (RuntimeError, pyodbc.Error) as error:
        pytest.skip(f"Sin SQL Server para las pruebas del almacén: {error}")
    primera = desplegar(configuracion, BASE_PRUEBA)
    assert primera.nuevos and not primera.cambiados and not primera.eliminados
    yield configuracion
    borrar_base_prueba(configuracion)


@pytest.fixture
def conexion(configuracion) -> Iterator[pyodbc.Connection]:
    with closing(conectar(configuracion, BASE_PRUEBA)) as conexion:
        yield conexion
        conexion.rollback()


def test_segundo_despliegue_no_cambia_nada(configuracion):
    assert not desplegar(configuracion, BASE_PRUEBA).hay_cambios


def test_una_conexion_nueva_no_hereda_la_transaccion_de_la_anterior(configuracion):
    with closing(conectar(configuracion, BASE_PRUEBA)) as conexion:
        conexion.execute("SELECT COUNT(*) FROM cfg.regla;").fetchval()
    with closing(conectar(configuracion, BASE_PRUEBA, autocommit=True)) as conexion:
        assert conexion.execute("SELECT @@TRANCOUNT;").fetchval() == 0


def test_cfg_trae_las_16_reglas_de_la_spec_y_los_8_parametros(conexion):
    reglas = {fila.IdRegla for fila in conexion.execute("SELECT IdRegla FROM cfg.regla;")}
    cantidad_parametros = conexion.execute("SELECT COUNT(*) FROM cfg.parametro;").fetchval()
    assert reglas == REGLAS_SPEC
    assert cantidad_parametros == 8


def test_cfg_trae_los_8_estados_y_las_8_combinaciones_de_prioridad(conexion):
    clases = {
        fila.NombreEstado: fila.ClaseEstado
        for fila in conexion.execute("SELECT NombreEstado, ClaseEstado FROM cfg.estado;")
    }
    combinaciones = conexion.execute("SELECT COUNT(*) FROM cfg.matriz_prioridad;").fetchval()
    assert len(clases) == 8
    assert clases["New"] == "cola"
    assert sum(clase == "espera" for clase in clases.values()) == 4
    assert combinaciones == 8


def test_una_semilla_de_dominio_alterada_se_detecta_y_se_restaura(configuracion):
    with closing(conectar(configuracion, BASE_PRUEBA, autocommit=True)) as conexion:
        conexion.execute("DELETE FROM cfg.estado WHERE NombreEstado = N'Awaiting Vendor';")
    diferencia = desplegar(configuracion, BASE_PRUEBA)
    assert diferencia.nuevos == ("semilla cfg.estado.Awaiting Vendor",)
    assert not desplegar(configuracion, BASE_PRUEBA).hay_cambios


def test_raw_tiene_las_36_columnas_de_la_fuente_en_su_orden(conexion):
    filas = conexion.execute(
        "SELECT name FROM sys.columns"
        " WHERE object_id = OBJECT_ID(N'raw.evento_incidente') ORDER BY column_id;"
    ).fetchall()
    columnas = [fila.name for fila in filas]
    assert columnas == ["IdEvento", *leer_columnas_fuente(), *COLUMNAS_PROPIAS_RAW]


def test_raw_rechaza_un_hash_repetido(conexion):
    columnas = leer_columnas_fuente()
    id_lote = conexion.execute(SQL_ABRIR_LOTE).fetchval()
    # Los nombres salen del encabezado del fixture del repo, no de una entrada externa.
    sql_insertar = (
        f"INSERT INTO raw.evento_incidente ({', '.join(columnas)}, HashNegocio, IdLote)"  # noqa: S608
        f" VALUES ({', '.join('?' * (len(columnas) + 2))});"
    )
    valores = ["x"] * len(columnas) + [bytes(32), id_lote]
    conexion.execute(sql_insertar, valores)
    with pytest.raises(pyodbc.IntegrityError, match="UX_raw_evento_incidente_HashNegocio"):
        conexion.execute(sql_insertar, valores)


def test_cfg_regla_rechaza_frena_sin_umbral_de_freno(conexion):
    with pytest.raises(pyodbc.IntegrityError, match="CK_cfg_regla_Severidad"):
        conexion.execute(
            "INSERT INTO cfg.regla (IdRegla, NombreRegla, Descripcion, Capa, Severidad, Medida,"
            " Unidad, UmbralAviso, UmbralFreno, EnviaACuarentena, EsActiva, OrigenUmbral)"
            " VALUES ('ZZ99', N'x', N'x', 'raw', 'FRENA', N'x', 'eventos', 0, NULL, 0, 1, N'x');"
        )


def test_no_se_pueden_abrir_dos_lotes_en_curso(conexion):
    conexion.execute(SQL_ABRIR_LOTE).fetchval()
    with pytest.raises(pyodbc.IntegrityError, match="UX_ctrl_lote_EnCurso"):
        conexion.execute(SQL_ABRIR_LOTE).fetchval()


def test_una_semilla_alterada_se_detecta_y_se_restaura(configuracion):
    with closing(conectar(configuracion, BASE_PRUEBA, autocommit=True)) as conexion:
        conexion.execute(
            "UPDATE cfg.parametro SET Valor = 99 WHERE CodigoParametro = 'solape_minutos';"
        )
    diferencia = desplegar(configuracion, BASE_PRUEBA)
    assert diferencia.cambiados == ("semilla cfg.parametro.solape_minutos",)
    assert not desplegar(configuracion, BASE_PRUEBA).hay_cambios
