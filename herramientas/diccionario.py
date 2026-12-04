"""Lee las columnas de gold que documenta el diccionario de datos y las compara con el catálogo.

Entradas  : el texto de ``docs/diccionario-datos.md``; el catálogo de gold como tabla y columnas.
Salidas   : las columnas por tabla del diccionario y la lista de diferencias con el catálogo.
Ejecución : lo usa ``pruebas/integracion/test_diccionario.py`` contra un DW recién desplegado.
"""

import re
from collections.abc import Mapping, Set
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
RUTA_DICCIONARIO = RAIZ / "docs" / "diccionario-datos.md"
# Una tabla de gold se documenta bajo un título de nivel 3 con su nombre, con o sin backticks.
PATRON_TITULO_TABLA = re.compile(r"^###\s+`?(?P<tabla>gold\.[A-Za-z0-9_]+)`?\s*$")
PATRON_TITULO = re.compile(r"^#{1,6}\s")
# La columna es la primera celda de la fila, en backticks: la fila de encabezado no los lleva.
PATRON_FILA_COLUMNA = re.compile(r"^\|\s*`(?P<columna>[A-Za-z0-9_]+)`\s*\|")


def leer_columnas_diccionario(texto: str) -> dict[str, set[str]]:
    """Lee las columnas documentadas de cada tabla o vista de gold.

    Args:
        texto: el Markdown del diccionario.

    Returns:
        Las columnas por tabla, con el nombre de la tabla calificado (``gold.dim_canal``).
    """
    columnas: dict[str, set[str]] = {}
    tabla_actual = None
    for linea in texto.splitlines():
        titulo_tabla = PATRON_TITULO_TABLA.match(linea)
        if titulo_tabla:
            tabla_actual = titulo_tabla["tabla"]
            columnas.setdefault(tabla_actual, set())
        elif PATRON_TITULO.match(linea):
            tabla_actual = None
        elif tabla_actual and (fila := PATRON_FILA_COLUMNA.match(linea)):
            columnas[tabla_actual].add(fila["columna"])
    return columnas


def comparar_con_catalogo(
    diccionario: Mapping[str, Set[str]], catalogo: Mapping[str, Set[str]]
) -> list[str]:
    """Compara en los dos sentidos las columnas del diccionario con las del catálogo.

    Args:
        diccionario: columnas por tabla, leídas del diccionario.
        catalogo: columnas por tabla, leídas de ``INFORMATION_SCHEMA.COLUMNS``.

    Returns:
        Una diferencia por tabla o columna, en orden alfabético; vacía si coinciden.
    """
    diferencias = []
    for tabla in sorted(diccionario.keys() | catalogo.keys()):
        if tabla not in catalogo:
            diferencias.append(f"{tabla}: está en el diccionario y no en el catálogo")
        elif tabla not in diccionario:
            diferencias.append(f"{tabla}: falta en el diccionario")
        else:
            documentadas, reales = diccionario[tabla], catalogo[tabla]
            diferencias.extend(
                f"{tabla}.{columna}: falta en el diccionario"
                if columna in reales
                else f"{tabla}.{columna}: está en el diccionario y no en el catálogo"
                for columna in sorted(documentadas ^ reales)
            )
    return diferencias
