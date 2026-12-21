"""Codifica y valida el cursor opaco de la paginación de eventos.

Entradas  : la última clave entregada, el reloj de la consulta, sus filtros y la página siguiente.
Salidas   : un texto base64url que el cliente devuelve tal cual para pedir la página siguiente.
            El reloj viaja en el cursor: la recorrida completa ve el log como estaba al empezar.
"""

import base64
import binascii
import json
import re
from dataclasses import dataclass
from datetime import datetime

VERSION_CURSOR = 1
PRIMERA_PAGINA = 1
# Alfabeto base64url sin relleno, que es lo que escribe codificar_cursor.
TEXTO_BASE64URL = re.compile(r"[A-Za-z0-9_-]+")

# Orden total de un evento: fecha de actualización, incidente, modificación y posición en el CSV.
type Clave = tuple[datetime, str, int, int]


class CursorInvalidoError(ValueError):
    """El cursor no se puede decodificar o no corresponde a esta versión de la API."""


@dataclass(frozen=True)
class Cursor:
    """Estado de una recorrida paginada.

    Attributes:
        clave: clave del último evento entregado.
        reloj: reloj de la API al pedir la primera página.
        actualizado_desde: filtro inclusivo por ``sys_updated_at`` de la consulta, si lo hubo.
        numeros: filtro por incidentes de la consulta; vacío si no lo hubo.
        pagina: número de la página que este cursor pide.
    """

    clave: Clave
    reloj: datetime
    actualizado_desde: datetime | None
    numeros: tuple[str, ...]
    pagina: int


def codificar_cursor(cursor: Cursor) -> str:
    """Convierte un cursor en texto opaco, seguro para un parámetro de URL.

    Args:
        cursor: estado de la recorrida.

    Returns:
        El cursor en base64url sin relleno.
    """
    actualizado, numero, modificacion, posicion = cursor.clave
    desde = cursor.actualizado_desde
    contenido = {
        "v": VERSION_CURSOR,
        "clave": [actualizado.isoformat(), numero, modificacion, posicion],
        "reloj": cursor.reloj.isoformat(),
        "desde": desde.isoformat() if desde is not None else None,
        "numeros": list(cursor.numeros),
        "pagina": cursor.pagina,
    }
    texto = json.dumps(contenido, separators=(",", ":"))
    return base64.urlsafe_b64encode(texto.encode()).decode().rstrip("=")


def leer_contenido(texto: str) -> dict:
    """Decodifica el base64url y el JSON de un cursor.

    Args:
        texto: cursor tal como lo devolvió el cliente.

    Returns:
        El contenido del cursor.

    Raises:
        CursorInvalidoError: si el texto no es base64url de un objeto JSON de esta versión.
    """
    # urlsafe_b64decode descarta caracteres ajenos y acepta «+» y «/»: el alfabeto se valida antes.
    if not TEXTO_BASE64URL.fullmatch(texto):
        raise CursorInvalidoError("Cursor inválido")
    relleno = "=" * (-len(texto) % 4)
    try:
        contenido = json.loads(base64.urlsafe_b64decode(texto + relleno))
    # RecursionError: el decodificador de JSON no admite un anidado sin límite.
    except (binascii.Error, UnicodeDecodeError, ValueError, RecursionError) as error:
        raise CursorInvalidoError("Cursor inválido") from error
    if not isinstance(contenido, dict) or contenido.get("v") != VERSION_CURSOR:
        raise CursorInvalidoError("Cursor inválido")
    return contenido


def leer_fecha(texto: str) -> datetime:
    """Convierte una fecha ISO 8601 de un cursor.

    Args:
        texto: fecha tal como viaja en el cursor.

    Returns:
        La fecha, sin zona horaria.

    Raises:
        ValueError: si el texto no es una fecha o trae zona horaria.
    """
    fecha = datetime.fromisoformat(texto)
    # La fuente no tiene zona horaria: Python no compara fechas con zona y sin zona.
    if fecha.tzinfo is not None:
        raise ValueError(f"Fecha inválida en el cursor: {texto}")
    return fecha


def decodificar_cursor(texto: str) -> Cursor:
    """Reconstruye un cursor desde su texto opaco.

    Args:
        texto: cursor tal como lo devolvió el cliente.

    Returns:
        El cursor.

    Raises:
        CursorInvalidoError: si el texto está mal formado o fue alterado.
    """
    contenido = leer_contenido(texto)
    try:
        actualizado, numero, modificacion, posicion = contenido["clave"]
        desde = contenido["desde"]
        cursor = Cursor(
            clave=(
                leer_fecha(actualizado),
                str(numero),
                int(modificacion),
                int(posicion),
            ),
            reloj=leer_fecha(contenido["reloj"]),
            actualizado_desde=leer_fecha(desde) if desde is not None else None,
            numeros=tuple(str(numero_incidente) for numero_incidente in contenido["numeros"]),
            pagina=int(contenido["pagina"]),
        )
    # OverflowError: el JSON admite Infinity y int() no lo convierte.
    except (KeyError, TypeError, ValueError, OverflowError) as error:
        raise CursorInvalidoError("Cursor inválido") from error
    if cursor.pagina <= PRIMERA_PAGINA:
        raise CursorInvalidoError("Cursor inválido")
    return cursor
