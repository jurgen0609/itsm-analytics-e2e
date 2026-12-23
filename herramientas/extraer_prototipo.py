"""Lee gold y calcula lo que comparten las cifras del prototipo del reporte.

Entradas  : la conexión a ``itsm_dw`` que abre quien lo importa y las consultas de
            ``herramientas/sql/``.
Salidas   : las filas de una consulta como diccionarios, percentiles, semanas y el backlog diario.
Ejecución : no se corre; lo importan ``extraer_estados.py`` y ``bloques_detalle.py``.
"""

from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pyodbc

RAIZ = Path(__file__).resolve().parent.parent
CARPETA_SQL = Path(__file__).resolve().parent / "sql"
# Clases de estado en que se reparten las horas a resolución (K10), con su columna de gold.
CLASES_ESTADO = (
    ("Cola", "HorasEnCola"),
    ("Trabajo", "HorasEnTrabajo"),
    ("Espera", "HorasEnEspera"),
    ("Resuelto antes de la resolución final", "HorasEnResueltoPrevio"),
)


def convertir_valor(valor: object) -> object:
    """Convierte un valor de pyodbc a un tipo que el cálculo y JSON entienden.

    Args:
        valor: valor de una columna.

    Returns:
        ``float`` para un ``Decimal``, ``bool`` para un bit y el resto sin cambios.
    """
    if isinstance(valor, Decimal):
        return float(valor)
    return valor


def leer_filas(conexion: pyodbc.Connection, nombre_consulta: str) -> list[dict]:
    """Corre una consulta de ``herramientas/sql/`` y devuelve sus filas como diccionarios.

    Args:
        conexion: conexión abierta a ``itsm_dw``.
        nombre_consulta: archivo de la consulta, como ``prototipo_incidentes.sql``.

    Returns:
        Una fila por diccionario, con el nombre de columna como clave.
    """
    texto = (CARPETA_SQL / nombre_consulta).read_text(encoding="utf-8")
    cursor = conexion.execute(texto)
    columnas = [descripcion[0] for descripcion in cursor.description]
    return [
        dict(zip(columnas, map(convertir_valor, fila), strict=True)) for fila in cursor.fetchall()
    ]


def calcular_percentil(valores: Sequence[float], fraccion: float) -> float | None:
    """Calcula un percentil con interpolación lineal, igual que ``PERCENTILE_CONT``.

    Args:
        valores: valores sin orden.
        fraccion: percentil entre 0 y 1 (0,5 es la mediana).

    Returns:
        El percentil, o None si no hay valores.
    """
    if not valores:
        return None
    ordenados = sorted(valores)
    posicion = fraccion * (len(ordenados) - 1)
    inferior = int(posicion)
    superior = min(inferior + 1, len(ordenados) - 1)
    return ordenados[inferior] + (posicion - inferior) * (
        ordenados[superior] - ordenados[inferior]
    )


def calcular_lunes(dia: date) -> date:
    """Devuelve el lunes de la semana de un día.

    Args:
        dia: cualquier día.

    Returns:
        El lunes de esa semana, que la identifica.
    """
    return dia - timedelta(days=dia.weekday())


def calcular_fin(incidente: Mapping) -> datetime | None:
    """Devuelve el momento en que el incidente deja el backlog (K5).

    Args:
        incidente: fila de ``prototipo_incidentes.sql``.

    Returns:
        La fecha de resolución; sin ella, la de cierre; sin ninguna, None.
    """
    return incidente["FechaResolucion"] or incidente["FechaCierre"]


def calcular_backlog_diario(incidentes: Sequence[dict], desde: date, hasta: date) -> list[dict]:
    """Calcula el backlog al cierre de cada día con un barrido de altas y bajas (K5).

    Un incidente está en el backlog del día D si abrió hasta el fin de D y su fin es posterior:
    cuenta desde el día de apertura y deja de contar el día de su fin.

    Args:
        incidentes: filas de ``prototipo_incidentes.sql``.
        desde: primer día de la serie.
        hasta: último día de la serie.

    Returns:
        Una fila por día con la fecha ISO y el backlog.
    """
    variaciones = Counter()
    for incidente in incidentes:
        if incidente["FechaApertura"] is None:
            continue
        variaciones[incidente["FechaApertura"].date()] += 1
        fin = calcular_fin(incidente)
        if fin is not None:
            variaciones[fin.date()] -= 1
    acumulado = sum(cantidad for dia, cantidad in variaciones.items() if dia < desde)
    serie = []
    dia = desde
    while dia <= hasta:
        acumulado += variaciones.get(dia, 0)
        serie.append({"fecha": dia.isoformat(), "backlog": acumulado})
        dia += timedelta(days=1)
    return serie
