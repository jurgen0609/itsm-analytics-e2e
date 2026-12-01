"""Lee del entorno la configuración de la API ITSM simulada.

Entradas  : las variables ``API_ITSM_KEY`` (obligatoria), ``API_ITSM_ADMIN``, ``API_ITSM_FUENTE``
            y ``API_ITSM_RELOJ_INICIAL`` (ver ``.env.example``).
Salidas   : un objeto ``Configuracion`` inmutable.
"""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

RUTA_FUENTE_POR_DEFECTO = Path("data/fuente/incident_event_log.csv")
VALOR_ADMIN_ACTIVO = "1"


@dataclass(frozen=True)
class Configuracion:
    """Parámetros de arranque de la API.

    Attributes:
        clave_api: valor que se exige en el header ``X-Api-Key``.
        es_admin: True habilita ``/admin/reloj`` y ``/admin/fallas``.
        ruta_fuente: CSV que se sirve.
        reloj_inicial: hora simulada al arrancar; None la fija en el último evento del CSV.
    """

    clave_api: str
    es_admin: bool
    ruta_fuente: Path
    reloj_inicial: datetime | None = None


def leer_fecha_sin_zona(texto: str, origen: str) -> datetime:
    """Convierte un texto ISO 8601 en fecha sin zona horaria, como las fechas de la fuente.

    Args:
        texto: fecha en ISO 8601.
        origen: nombre del dato, para el mensaje de error.

    Returns:
        La fecha.

    Raises:
        ValueError: si el texto no es ISO 8601 o trae zona horaria.
    """
    fecha = datetime.fromisoformat(texto)
    if fecha.tzinfo is not None:
        raise ValueError(f"{origen} inválido: {texto} trae zona horaria y la fuente no la usa")
    return fecha


def leer_configuracion(entorno: Mapping[str, str] = os.environ) -> Configuracion:
    """Arma la configuración desde las variables de entorno.

    Args:
        entorno: variables a leer; por defecto, las del proceso.

    Returns:
        La configuración.

    Raises:
        ValueError: si falta ``API_ITSM_KEY`` o ``API_ITSM_RELOJ_INICIAL`` es inválido.
    """
    clave_api = entorno.get("API_ITSM_KEY", "")
    if not clave_api:
        raise ValueError("Falta API_ITSM_KEY en el entorno (ver .env.example)")
    reloj_texto = entorno.get("API_ITSM_RELOJ_INICIAL", "")
    return Configuracion(
        clave_api=clave_api,
        es_admin=entorno.get("API_ITSM_ADMIN", "") == VALOR_ADMIN_ACTIVO,
        ruta_fuente=Path(entorno.get("API_ITSM_FUENTE") or RUTA_FUENTE_POR_DEFECTO),
        reloj_inicial=(
            leer_fecha_sin_zona(reloj_texto, "API_ITSM_RELOJ_INICIAL") if reloj_texto else None
        ),
    )
