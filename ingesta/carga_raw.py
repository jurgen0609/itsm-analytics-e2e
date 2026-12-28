"""Carga a RAW los eventos de un lote cuyo hash de negocio todavía no existe.

Entradas  : los eventos extraídos, agrupados por la pasada que los trajo (ventana, refresco,
            barrido), y el lote en curso.
Salidas   : filas nuevas en ``raw.evento_incidente``, una por hash nuevo; la cantidad de eventos
            distintos y de filas nuevas por pasada.
Ejecución : todo en una transacción: o entra el lote entero o no entra nada.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import pyodbc

from ingesta.contrato import COLUMNAS_FUENTE
from ingesta.hash_negocio import calcular_hash

# Orden de prioridad: un evento que llega por dos pasadas se atribuye a la primera.
ORIGENES = ("ventana", "refresco", "barrido")
# Un solo envío con la carga completa (141.712 filas) agota los 2 GB del SQL Server del
# contenedor (error 701): se manda por partes, dentro de la misma transacción.
FILAS_POR_ENVIO = 5000
SQL_VACIAR_ENTRADA = "DELETE FROM raw.evento_incidente_entrada;"
# Los nombres de columna salen del contrato del repo, no de una entrada externa.
SQL_INSERTAR_ENTRADA = (
    f"INSERT INTO raw.evento_incidente_entrada ({', '.join(COLUMNAS_FUENTE)},"  # noqa: S608
    f" HashNegocio, Origen, IdLote) VALUES ({', '.join('?' * (len(COLUMNAS_FUENTE) + 3))});"
)
SQL_CARGAR_NUEVOS = "EXEC raw.CargarEventosNuevos @IdLote = ?;"

type Fila = tuple[str | bytes | int, ...]


@dataclass(frozen=True)
class ResultadoCarga:
    """Lo que dejó la carga de un lote.

    Attributes:
        filas_distintas: eventos distintos (por hash) que trajo el lote.
        nuevas_por_origen: filas que entraron a RAW, por pasada.
    """

    filas_distintas: int
    nuevas_por_origen: dict[str, int]

    @property
    def filas_nuevas(self) -> int:
        """Total de filas que entraron a RAW."""
        return sum(self.nuevas_por_origen.values())


def preparar_filas(
    eventos_por_origen: Mapping[str, Sequence[Mapping[str, str]]], id_lote: int
) -> list[Fila]:
    """Calcula el hash de cada evento y deja una fila por hash, con la primera pasada que lo trajo.

    Args:
        eventos_por_origen: eventos de cada pasada; las claves son las de ``ORIGENES``.
        id_lote: lote en curso.

    Returns:
        Las filas para la tabla de entrada: las 36 columnas, el hash, el origen y el lote.

    Raises:
        KeyError: si un evento no trae una columna del contrato.
    """
    filas_por_hash: dict[bytes, Fila] = {}
    for origen in ORIGENES:
        for evento in eventos_por_origen.get(origen, ()):
            hash_negocio = calcular_hash(evento)
            if hash_negocio not in filas_por_hash:
                valores = tuple(evento[columna] for columna in COLUMNAS_FUENTE)
                filas_por_hash[hash_negocio] = (*valores, hash_negocio, origen, id_lote)
    return list(filas_por_hash.values())


def cargar_eventos(
    conexion: pyodbc.Connection,
    id_lote: int,
    eventos_por_origen: Mapping[str, Sequence[Mapping[str, str]]],
) -> ResultadoCarga:
    """Pasa por la tabla de entrada los eventos del lote e inserta en RAW solo los nuevos.

    Args:
        conexion: conexión al almacén, sin autocommit.
        id_lote: lote en curso.
        eventos_por_origen: eventos de cada pasada de la extracción.

    Returns:
        Los eventos distintos y las filas nuevas por pasada.

    Raises:
        pyodbc.Error: si falla la escritura; la transacción se revierte entera.
    """
    filas = preparar_filas(eventos_por_origen, id_lote)
    cursor = conexion.cursor()
    try:
        # La entrada puede traer restos de un proceso que murió a mitad de carga.
        cursor.execute(SQL_VACIAR_ENTRADA)
        cursor.fast_executemany = True
        for inicio in range(0, len(filas), FILAS_POR_ENVIO):
            cursor.executemany(SQL_INSERTAR_ENTRADA, filas[inicio : inicio + FILAS_POR_ENVIO])
        nuevas = {
            fila.Origen: fila.FilasNuevas for fila in cursor.execute(SQL_CARGAR_NUEVOS, id_lote)
        }
    except pyodbc.Error:
        conexion.rollback()
        raise
    conexion.commit()
    return ResultadoCarga(
        filas_distintas=len(filas),
        nuevas_por_origen={origen: nuevas.get(origen, 0) for origen in ORIGENES},
    )
