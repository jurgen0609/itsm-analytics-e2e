"""Corre un lote de la ingesta desde la línea de comandos.

Entradas  : las variables ``DWH_*``, ``API_ITSM_URL`` y ``API_ITSM_KEY`` (ver ``.env.example``);
            ``--base`` reemplaza a ``DWH_BASE``.
Salidas   : un lote en ``ctrl.lote``; si publica, las filas nuevas en RAW y la marca de agua.
Ejecución : ``.venv/Scripts/python -m ingesta.ejecutar_lote [--base itsm_dw]
            [--cerrar-lote-abandonado]``. Sale con 0 si el lote publica, 1 si una regla lo
            frena y 2 si falla.
"""

import argparse
import logging
from contextlib import closing

import pyodbc

from ingesta.auditoria import LoteEnCursoError, cerrar_lote_abandonado
from ingesta.cliente_api import ClienteApi, crear_http, leer_configuracion_api
from ingesta.conexion_dw import cargar_entorno, conectar, leer_configuracion_dw
from ingesta.lote import ESTADO_FRENADO, ESTADO_PUBLICADO, ejecutar_lote

CODIGO_SALIDA_FRENADO = 1
CODIGO_SALIDA_ERROR = 2

logger = logging.getLogger(__name__)


def leer_argumentos(argumentos: list[str] | None) -> argparse.Namespace:
    """Interpreta la línea de comandos.

    Args:
        argumentos: argumentos a interpretar; None, los del proceso.

    Returns:
        Las opciones.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", help="base del almacén; por defecto, DWH_BASE")
    parser.add_argument(
        "--cerrar-lote-abandonado",
        action="store_true",
        help="cierra como fallido un lote que quedó en curso porque su proceso murió",
    )
    return parser.parse_args(argumentos)


def main(argumentos: list[str] | None = None) -> int:
    """Punto de entrada: corre un lote y devuelve el código de salida.

    Args:
        argumentos: argumentos de la línea de comandos; por defecto, los del proceso.

    Returns:
        0 si el lote publica, 1 si queda frenado y 2 si falla.
    """
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    opciones = leer_argumentos(argumentos)
    cargar_entorno()
    try:
        configuracion_dw = leer_configuracion_dw()
        configuracion_api = leer_configuracion_api()
        base = opciones.base or configuracion_dw.base
        with (
            closing(conectar(configuracion_dw, base)) as conexion,
            ClienteApi(crear_http(configuracion_api)) as cliente,
        ):
            if opciones.cerrar_lote_abandonado and cerrar_lote_abandonado(conexion) is None:
                logger.info("Sin lote abandonado que cerrar")
            resultado = ejecutar_lote(conexion, cliente)
    except (LoteEnCursoError, RuntimeError, pyodbc.Error) as error:
        logger.error("No se pudo correr el lote: %s", error)
        return CODIGO_SALIDA_ERROR
    if resultado.estado == ESTADO_PUBLICADO:
        return 0
    return CODIGO_SALIDA_FRENADO if resultado.estado == ESTADO_FRENADO else CODIGO_SALIDA_ERROR


if __name__ == "__main__":
    raise SystemExit(main())
