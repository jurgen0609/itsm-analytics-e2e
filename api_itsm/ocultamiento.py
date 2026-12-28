"""Oculta en un evento los campos que la fuente trae con su valor final (H2 y E5 de la spec).

Entradas  : un evento de la fuente como diccionario de columna a texto.
Salidas   : el mismo evento con ``resolved_at``, ``closed_at``, ``resolved_by`` y ``closed_code``
            en ``?`` mientras el momento al que pertenecen sea posterior al ``sys_updated_at``
            del evento. El resultado depende solo del evento (E3): es estable entre extracciones.
"""

from datetime import datetime

FORMATO_FECHA = "%d/%m/%Y %H:%M"
MARCADOR_FALTANTE = "?"
# Se conocen al resolver el incidente, pero la fuente los repite en todos sus eventos.
COLUMNAS_DE_RESOLUCION = ("resolved_by", "closed_code")


def parsear_fecha(texto: str) -> datetime | None:
    """Convierte una fecha de la fuente; devuelve None si falta.

    Args:
        texto: valor crudo de una columna de fecha, en formato ``d/m/aaaa HH:MM``.

    Returns:
        La fecha, o None si el valor es ``?`` o vacío.

    Raises:
        ValueError: si el valor existe y no cumple el formato.
    """
    if texto in ("", MARCADOR_FALTANTE):
        return None
    return datetime.strptime(texto, FORMATO_FECHA)


def es_posterior(momento: datetime | None, referencia: datetime) -> bool:
    """Indica si un momento conocido ocurre después de la referencia.

    Args:
        momento: fecha a comparar; None significa que la fuente no la trae.
        referencia: fecha del evento.

    Returns:
        True si el momento existe y es posterior a la referencia.
    """
    return momento is not None and momento > referencia


def leer_actualizado(evento: dict[str, str]) -> datetime:
    """Devuelve el ``sys_updated_at`` de un evento, que es obligatorio.

    Args:
        evento: evento de la fuente.

    Returns:
        La fecha de actualización del evento.

    Raises:
        ValueError: si la fecha falta o no cumple el formato.
    """
    actualizado = parsear_fecha(evento.get("sys_updated_at", ""))
    if actualizado is None:
        raise ValueError(f"Evento inválido en {evento.get('number', '?')}: sin sys_updated_at")
    return actualizado


def ocultar_futuro(evento: dict[str, str]) -> dict[str, str]:
    """Devuelve una copia del evento sin los valores que todavía no ocurrieron en su fecha.

    Args:
        evento: evento de la fuente, con las columnas de fecha en su formato original.

    Returns:
        Una copia del evento con los campos futuros en ``?``.

    Raises:
        ValueError: si falta ``sys_updated_at``, ``resolved_at`` o ``closed_at``, o alguna fecha
            no cumple el formato.
    """
    actualizado = leer_actualizado(evento)
    for columna in ("resolved_at", "closed_at"):
        if columna not in evento:
            numero = evento.get("number", "?")
            raise ValueError(f"Evento inválido en {numero}: sin la columna {columna}")
    resolucion = parsear_fecha(evento["resolved_at"])
    cierre = parsear_fecha(evento["closed_at"])
    servido = dict(evento)
    if es_posterior(resolucion, actualizado):
        servido["resolved_at"] = MARCADOR_FALTANTE
    if es_posterior(cierre, actualizado):
        servido["closed_at"] = MARCADOR_FALTANTE
    # Sin resolved_at en la fuente, el cierre es el último momento en que la resolución ya existe.
    limite_resolucion = resolucion if resolucion is not None else cierre
    if es_posterior(limite_resolucion, actualizado):
        for columna in COLUMNAS_DE_RESOLUCION:
            servido[columna] = MARCADOR_FALTANTE
    return servido
