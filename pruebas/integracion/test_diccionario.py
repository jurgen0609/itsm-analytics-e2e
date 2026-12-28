"""Prueba el diccionario de datos contra el catálogo de gold desplegado en el contenedor.

Entradas  : las variables ``DWH_*`` del entorno o del ``.env``; ``docs/diccionario-datos.md``.
Salidas   : la base ``itsm_dw_prueba_diccionario``, creada al empezar y borrada al terminar.
Ejecución : ``pytest -m dw``; sin servidor, la prueba se salta con el motivo.
"""

from collections.abc import Iterator
from contextlib import closing

import pyodbc
import pytest

from herramientas.desplegar_dw import BASE_SERVIDOR, desplegar
from herramientas.diccionario import (
    RUTA_DICCIONARIO,
    comparar_con_catalogo,
    leer_columnas_diccionario,
)
from ingesta.conexion_dw import ConfiguracionDw, cargar_entorno, conectar, leer_configuracion_dw

pytestmark = pytest.mark.dw

BASE_PRUEBA = "itsm_dw_prueba_diccionario"
SQL_BORRAR_BASE_PRUEBA = f"""
IF DB_ID(N'{BASE_PRUEBA}') IS NOT NULL
BEGIN
    ALTER DATABASE {BASE_PRUEBA} SET SINGLE_USER WITH ROLLBACK IMMEDIATE;
    DROP DATABASE {BASE_PRUEBA};
END;
"""
SQL_COLUMNAS_GOLD = """
SELECT CONCAT(TABLE_SCHEMA, '.', TABLE_NAME) AS Tabla, COLUMN_NAME AS Columna
FROM INFORMATION_SCHEMA.COLUMNS
WHERE TABLE_SCHEMA = 'gold';
"""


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
        pytest.skip(f"Sin SQL Server para la prueba del diccionario: {error}")
    desplegar(configuracion, BASE_PRUEBA)
    yield configuracion
    borrar_base_prueba(configuracion)


def leer_catalogo_gold(configuracion: ConfiguracionDw) -> dict[str, set[str]]:
    catalogo: dict[str, set[str]] = {}
    with closing(conectar(configuracion, BASE_PRUEBA)) as conexion:
        for fila in conexion.execute(SQL_COLUMNAS_GOLD).fetchall():
            catalogo.setdefault(fila.Tabla, set()).add(fila.Columna)
    return catalogo


def test_el_diccionario_cubre_exacto_las_columnas_de_gold(configuracion):
    diccionario = leer_columnas_diccionario(RUTA_DICCIONARIO.read_text(encoding="utf-8"))
    catalogo = leer_catalogo_gold(configuracion)
    assert catalogo, "El despliegue no creó objetos en gold"
    assert comparar_con_catalogo(diccionario, catalogo) == []
