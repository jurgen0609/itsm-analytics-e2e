"""Calcula el hash de negocio que versiona cada evento en RAW.

Entradas  : un evento de la API como diccionario de columna a texto, con las 36 columnas del
            contrato.
Salidas   : el sha256 de las 36 columnas, 32 bytes, para ``raw.evento_incidente.HashNegocio``.
"""

import hashlib
import json
from collections.abc import Mapping

from ingesta.contrato import COLUMNAS_FUENTE


def serializar_evento(evento: Mapping[str, str]) -> bytes:
    """Serializa los valores del evento en el orden del contrato.

    Args:
        evento: evento con las 36 columnas del contrato.

    Returns:
        El arreglo JSON de los valores en UTF-8.

    Raises:
        KeyError: si falta una columna del contrato.
    """
    valores = [evento[columna] for columna in COLUMNAS_FUENTE]
    # Un arreglo JSON separa los valores sin ambigüedad: ningún contenido imita el límite.
    return json.dumps(valores, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def calcular_hash(evento: Mapping[str, str]) -> bytes:
    """Calcula el hash de negocio de un evento.

    Solo entran las 36 columnas de la fuente: ningún dato de la extracción (reloj de la API,
    lote, fecha de carga), así la misma versión de un evento da el mismo hash en cada corrida.

    Args:
        evento: evento con las 36 columnas del contrato.

    Returns:
        El sha256, 32 bytes.

    Raises:
        KeyError: si falta una columna del contrato.
    """
    return hashlib.sha256(serializar_evento(evento)).digest()
