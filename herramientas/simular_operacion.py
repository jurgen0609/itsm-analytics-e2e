"""Simula la operación diaria: mueve el reloj de la API y corre un lote por cada paso.

Entradas  : las variables ``DWH_*``, ``API_ITSM_URL`` y ``API_ITSM_KEY`` (ver ``.env.example``);
            la API tiene que estar en modo administración (``API_ITSM_ADMIN=1``).
Salidas   : un lote en ``ctrl.lote`` por paso del reloj, con sus filas en RAW; en el log, el
            resultado de cada lote y el total.
Ejecución : ``.venv/Scripts/python -m herramientas.simular_operacion --desde 2016-02-29
            --hasta 2017-02-19 --paso 1d [--base itsm_dw]``. Sale con 0 si todos los lotes
            publican y con 1 en el primero que no; reejecutable sobre la misma base.
"""

import argparse
import logging
import re
from collections.abc import Sequence
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta

import pyodbc

from ingesta.auditoria import LoteEnCursoError
from ingesta.cliente_api import (
    ApiNoDisponibleError,
    ApiRespuestaError,
    ClienteApi,
    crear_http,
    leer_configuracion_api,
)
from ingesta.conexion_dw import cargar_entorno, conectar, leer_configuracion_dw
from ingesta.lote import ESTADO_PUBLICADO, ResultadoLote, ejecutar_lote

PATRON_PASO = re.compile(r"^(?P<cantidad>[1-9]\d*)(?P<unidad>[hd])$")
HORAS_POR_UNIDAD = {"h": 1, "d": 24}
CODIGO_SALIDA_LOTE_NO_PUBLICADO = 1
CODIGO_SALIDA_ERROR = 2

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ResultadoSimulacion:
    """Lo que dejó una simulación.

    Attributes:
        lotes: resultado de cada lote corrido, en orden.
    """

    lotes: tuple[ResultadoLote, ...]

    @property
    def todos_publicados(self) -> bool:
        """True si todos los lotes publicaron."""
        return all(lote.estado == ESTADO_PUBLICADO for lote in self.lotes)

    @property
    def filas_nuevas(self) -> int:
        """Total de filas que entraron a RAW en la simulación."""
        return sum(lote.filas_nuevas for lote in self.lotes)


def leer_paso(texto: str) -> timedelta:
    """Convierte un paso como ``12h`` o ``1d`` en un intervalo.

    Args:
        texto: cantidad entera positiva seguida de ``h`` (horas) o ``d`` (días).

    Returns:
        El intervalo.

    Raises:
        ValueError: si el texto no cumple el formato.
    """
    coincidencia = PATRON_PASO.fullmatch(texto)
    if coincidencia is None:
        raise ValueError(f"Paso inválido: {texto}, se espera por ejemplo 12h o 1d")
    horas = int(coincidencia["cantidad"]) * HORAS_POR_UNIDAD[coincidencia["unidad"]]
    return timedelta(hours=horas)


def generar_relojes(desde: datetime, hasta: datetime, paso: timedelta) -> list[datetime]:
    """Lista las horas a las que se mueve el reloj: desde, cada paso y, al final, hasta.

    Args:
        desde: primera hora simulada.
        hasta: última hora simulada; siempre se incluye.
        paso: intervalo entre lotes.

    Returns:
        Las horas, en orden creciente.

    Raises:
        ValueError: si ``hasta`` es anterior a ``desde``.
    """
    if hasta < desde:
        raise ValueError(f"Rango inválido: {hasta.isoformat()} es anterior a {desde.isoformat()}")
    relojes = []
    reloj = desde
    while reloj < hasta:
        relojes.append(reloj)
        reloj += paso
    relojes.append(hasta)
    return relojes


def simular(
    conexion: pyodbc.Connection, cliente: ClienteApi, relojes: Sequence[datetime]
) -> ResultadoSimulacion:
    """Corre un lote por cada hora; se detiene en el primer lote que no publica.

    Args:
        conexion: conexión al almacén, sin autocommit.
        cliente: cliente de la API en modo administración.
        relojes: horas a las que se mueve el reloj, en orden.

    Returns:
        El resultado de cada lote corrido.

    Raises:
        ApiRespuestaError: si la API no tiene el modo administración.
    """
    lotes: list[ResultadoLote] = []
    for reloj in relojes:
        cliente.mover_reloj(reloj)
        resultado = ejecutar_lote(conexion, cliente)
        lotes.append(resultado)
        logger.info(
            "Reloj %s: lote %d %s, %d filas nuevas",
            f"{reloj:%Y-%m-%d %H:%M}",
            resultado.id_lote,
            resultado.estado,
            resultado.filas_nuevas,
        )
        if resultado.estado != ESTADO_PUBLICADO:
            break
    return ResultadoSimulacion(tuple(lotes))


def leer_argumentos(argumentos: list[str] | None) -> argparse.Namespace:
    """Interpreta la línea de comandos.

    Args:
        argumentos: argumentos a interpretar; None, los del proceso.

    Returns:
        Las opciones.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--desde", type=datetime.fromisoformat, required=True, help="primera hora, ISO 8601"
    )
    parser.add_argument(
        "--hasta", type=datetime.fromisoformat, required=True, help="última hora, ISO 8601"
    )
    parser.add_argument("--paso", type=leer_paso, default="1d", help="intervalo: 12h, 1d, 7d")
    parser.add_argument("--base", help="base del almacén; por defecto, DWH_BASE")
    return parser.parse_args(argumentos)


def main(argumentos: list[str] | None = None) -> int:
    """Punto de entrada: simula y devuelve el código de salida.

    Args:
        argumentos: argumentos de la línea de comandos; por defecto, los del proceso.

    Returns:
        0 si todos los lotes publican, 1 si alguno no, 2 si la simulación no puede correr.
    """
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    opciones = leer_argumentos(argumentos)
    cargar_entorno()
    try:
        relojes = generar_relojes(opciones.desde, opciones.hasta, opciones.paso)
        configuracion_dw = leer_configuracion_dw()
        base = opciones.base or configuracion_dw.base
        with (
            closing(conectar(configuracion_dw, base)) as conexion,
            ClienteApi(crear_http(leer_configuracion_api())) as cliente,
        ):
            resultado = simular(conexion, cliente, relojes)
    except (
        ApiNoDisponibleError,
        ApiRespuestaError,
        LoteEnCursoError,
        RuntimeError,
        ValueError,
        pyodbc.Error,
    ) as error:
        logger.error("No se pudo simular la operación: %s", error)
        return CODIGO_SALIDA_ERROR
    logger.info(
        "Simulados %d lotes de %d, %d filas nuevas en RAW",
        len(resultado.lotes),
        len(relojes),
        resultado.filas_nuevas,
    )
    return 0 if resultado.todos_publicados else CODIGO_SALIDA_LOTE_NO_PUBLICADO


if __name__ == "__main__":
    raise SystemExit(main())
