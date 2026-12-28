"""Carga el log de incidentes en memoria, ordenado e indexado para servirlo por la API.

Entradas  : el CSV de la fuente (``incident_event_log.csv`` o un fixture con sus columnas).
Salidas   : un objeto ``Fuente`` con un evento por fila del CSV, con los campos futuros ya
            ocultos, en orden de clave, más un índice por incidente.
"""

import csv
import logging
from bisect import bisect_left, bisect_right
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from api_itsm.cursor import Clave
from api_itsm.ocultamiento import leer_actualizado, ocultar_futuro

COLUMNAS_REQUERIDAS = (
    "number", "sys_mod_count", "sys_updated_at", "resolved_at", "closed_at", "resolved_by",
    "closed_code",
)  # fmt: skip
# La primera línea del CSV es el encabezado: la fila de datos n está en la línea n + 2.
DESFASE_LINEA = 2

logger = logging.getLogger(__name__)


def fecha_de_clave(clave: Clave) -> datetime:
    """Devuelve la fecha de actualización de una clave; sirve de ``key`` para ``bisect``.

    Args:
        clave: clave de un evento.

    Returns:
        Su ``sys_updated_at``.
    """
    return clave[0]


@dataclass(frozen=True)
class Fuente:
    """Eventos de la fuente listos para servir, en orden de clave.

    Attributes:
        columnas: nombres de columna del CSV, en su orden.
        filas: un evento por fila, con los valores como texto y los campos futuros ocultos.
        claves: la clave de cada fila, en el mismo orden; la lista está ordenada.
        posiciones_por_numero: índices en ``filas`` de cada incidente, en orden ascendente.
    """

    columnas: tuple[str, ...]
    filas: list[tuple[str, ...]]
    claves: list[Clave]
    posiciones_por_numero: dict[str, list[int]]

    def ultimo_actualizado(self) -> datetime:
        """Devuelve el mayor ``sys_updated_at`` de la fuente."""
        return fecha_de_clave(self.claves[-1])

    def indice_fin(self, hasta: datetime) -> int:
        """Devuelve el primer índice cuyo ``sys_updated_at`` es posterior a ``hasta``.

        Args:
            hasta: límite inclusivo de ``sys_updated_at``.

        Returns:
            El índice, o la cantidad de filas si ninguno es posterior.
        """
        return bisect_right(self.claves, hasta, key=fecha_de_clave)

    def candidatos(
        self,
        hasta: datetime,
        despues_de: Clave | None = None,
        actualizado_desde: datetime | None = None,
        numeros: tuple[str, ...] = (),
    ) -> Iterator[int]:
        """Recorre en orden de clave los índices que cumplen los filtros de una consulta.

        Args:
            hasta: límite inclusivo de ``sys_updated_at``; lo posterior nunca es visible.
            despues_de: clave del último evento ya entregado; se empieza después de ella.
            actualizado_desde: límite inclusivo inferior de ``sys_updated_at``.
            numeros: incidentes a los que se limita la consulta; vacío para todos.

        Yields:
            Los índices de ``filas`` que cumplen todos los filtros.
        """
        fin = self.indice_fin(hasta)
        inicio = 0
        if actualizado_desde is not None:
            inicio = bisect_left(self.claves, actualizado_desde, key=fecha_de_clave)
        if despues_de is not None:
            inicio = max(inicio, bisect_right(self.claves, despues_de))
        if not numeros:
            yield from range(inicio, fin)
            return
        indices = {
            indice for numero in numeros for indice in self.posiciones_por_numero.get(numero, [])
        }
        yield from (indice for indice in sorted(indices) if inicio <= indice < fin)


def validar_columnas(columnas: tuple[str, ...], ruta: Path) -> None:
    """Comprueba que el encabezado traiga las columnas que la API necesita.

    Args:
        columnas: encabezado del CSV.
        ruta: archivo leído, para el mensaje de error.

    Raises:
        ValueError: si falta alguna columna requerida.
    """
    faltantes = [columna for columna in COLUMNAS_REQUERIDAS if columna not in columnas]
    if faltantes:
        raise ValueError(f"Encabezado inválido en {ruta}: faltan {', '.join(faltantes)}")


def preparar_evento(
    columnas: tuple[str, ...], valores: list[str], posicion: int, internados: dict[str, str]
) -> tuple[Clave, tuple[str, ...]]:
    """Convierte una fila del CSV en su clave y en la fila que sirve la API.

    Args:
        columnas: encabezado del CSV.
        valores: valores de la fila.
        posicion: índice de la fila en el CSV, desde 0.
        internados: caché de textos repetidos; se comparte entre filas para ahorrar memoria.

    Returns:
        La clave del evento y sus valores con los campos futuros ocultos.

    Raises:
        ValueError: si la fila no tiene el ancho del encabezado o trae fechas o números inválidos.
    """
    evento = ocultar_futuro(dict(zip(columnas, valores, strict=True)))
    fila = tuple(internados.setdefault(valor, valor) for valor in evento.values())
    numero = internados[evento["number"]]
    clave = (leer_actualizado(evento), numero, int(evento["sys_mod_count"]), posicion)
    return clave, fila


def cargar_fuente(ruta: Path) -> Fuente:
    """Lee el CSV completo y lo deja ordenado e indexado.

    Args:
        ruta: CSV de la fuente.

    Returns:
        La fuente en memoria.

    Raises:
        ValueError: si el CSV está vacío, le faltan columnas o alguna fila es inválida.
    """
    internados: dict[str, str] = {}
    eventos: list[tuple[Clave, tuple[str, ...]]] = []
    with ruta.open(encoding="utf-8", newline="") as archivo:
        lector = csv.reader(archivo)
        columnas = tuple(next(lector, ()))
        validar_columnas(columnas, ruta)
        for posicion, valores in enumerate(lector):
            try:
                eventos.append(preparar_evento(columnas, valores, posicion, internados))
            except ValueError as error:
                linea = posicion + DESFASE_LINEA
                raise ValueError(f"Línea {linea} inválida en {ruta}: {error}") from error
    if not eventos:
        raise ValueError(f"Fuente vacía en {ruta}: el CSV no trae eventos")
    eventos.sort(key=lambda evento: evento[0])
    claves = [clave for clave, _ in eventos]
    posiciones_por_numero: dict[str, list[int]] = defaultdict(list)
    for indice, clave in enumerate(claves):
        posiciones_por_numero[clave[1]].append(indice)
    logger.info("Cargados %d eventos desde %s", len(eventos), ruta)
    return Fuente(
        columnas=columnas,
        filas=[fila for _, fila in eventos],
        claves=claves,
        posiciones_por_numero=dict(posiciones_por_numero),
    )
