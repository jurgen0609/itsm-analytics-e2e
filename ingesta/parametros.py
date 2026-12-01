"""Lee de ``cfg.parametro`` los parámetros que gobiernan la ingesta.

Entradas  : la tabla ``cfg.parametro``, cargada por ``dw/090_semilla_cfg.sql``.
Salidas   : un objeto ``ParametrosIngesta`` inmutable, con un atributo por parámetro.
"""

from dataclasses import dataclass, fields

import pyodbc

SQL_PARAMETROS = "SELECT CodigoParametro, Valor FROM cfg.parametro;"


@dataclass(frozen=True)
class ParametrosIngesta:
    """Parámetros de la ingesta; cada atributo se llama como su ``CodigoParametro``.

    Attributes:
        solape_minutos: la ventana relee desde la marca de agua menos este margen.
        refresco_horas_sin_eventos: horas sin eventos para volver a pedir un incidente abierto.
        refresco_tope_incidentes: máximo de incidentes que pide el refresco en una corrida.
        refresco_numeros_por_pedido: incidentes por pedido al refrescar.
        barrido_cada_lotes: el barrido corre una vez cada este número de lotes.
        barrido_dias: días hacia atrás que relee el barrido.
        volumen_corridas_referencia: corridas previas de la mediana de la regla VO01.
    """

    solape_minutos: int
    refresco_horas_sin_eventos: float
    refresco_tope_incidentes: int
    refresco_numeros_por_pedido: int
    barrido_cada_lotes: int
    barrido_dias: int
    volumen_corridas_referencia: int


def leer_parametros(conexion: pyodbc.Connection) -> ParametrosIngesta:
    """Lee los parámetros de la ingesta desde el almacén.

    Args:
        conexion: conexión al almacén.

    Returns:
        Los parámetros, con el tipo de cada atributo.

    Raises:
        RuntimeError: si falta un parámetro en ``cfg.parametro``.
    """
    valores = {fila.CodigoParametro: fila.Valor for fila in conexion.execute(SQL_PARAMETROS)}
    conexion.commit()
    faltantes = [campo.name for campo in fields(ParametrosIngesta) if campo.name not in valores]
    if faltantes:
        raise RuntimeError(
            f"No se pudo leer cfg.parametro: faltan {', '.join(faltantes)} (ver 090_semilla_cfg)"
        )
    # Valor es DECIMAL en la tabla: cada atributo toma el tipo que declara la clase.
    return ParametrosIngesta(
        **{campo.name: campo.type(valores[campo.name]) for campo in fields(ParametrosIngesta)}
    )
