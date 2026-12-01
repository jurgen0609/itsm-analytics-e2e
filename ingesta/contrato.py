"""Declara el contrato de esquema de la fuente y lo compara con lo que entrega la API (regla CS01).

Entradas  : los encabezados de los eventos recibidos de la API.
Salidas   : las 36 columnas del contrato, en el orden de la fuente, y la diferencia frente a lo
            recibido: columnas faltantes y sobrantes.
"""

from collections.abc import Iterable
from dataclasses import dataclass

# Nombre y orden reales del CSV de UCI 498 (H1 de la spec: closed_code, no close_code).
COLUMNAS_FUENTE = (
    "number", "incident_state", "active", "reassignment_count", "reopen_count",
    "sys_mod_count", "made_sla", "caller_id", "opened_by", "opened_at", "sys_created_by",
    "sys_created_at", "sys_updated_by", "sys_updated_at", "contact_type", "location",
    "category", "subcategory", "u_symptom", "cmdb_ci", "impact", "urgency", "priority",
    "assignment_group", "assigned_to", "knowledge", "u_priority_confirmation", "notify",
    "problem_id", "rfc", "vendor", "caused_by", "closed_code", "resolved_by", "resolved_at",
    "closed_at",
)  # fmt: skip


@dataclass(frozen=True)
class DiferenciaEsquema:
    """Columnas recibidas que no cumplen el contrato.

    Attributes:
        faltantes: columnas del contrato que no llegaron, en el orden del contrato.
        sobrantes: columnas que llegaron y el contrato no tiene, ordenadas.
    """

    faltantes: tuple[str, ...]
    sobrantes: tuple[str, ...]

    @property
    def cantidad(self) -> int:
        """Cantidad de columnas que difieren: el valor que registra CS01."""
        return len(self.faltantes) + len(self.sobrantes)

    def describir(self) -> str:
        """Describe la diferencia para el log y la auditoría."""
        faltantes = ", ".join(self.faltantes) or "ninguna"
        sobrantes = ", ".join(self.sobrantes) or "ninguna"
        return f"faltan {faltantes}; sobran {sobrantes}"


def comparar_esquema(encabezados: Iterable[tuple[str, ...]]) -> DiferenciaEsquema:
    """Compara los encabezados recibidos con el contrato.

    Args:
        encabezados: las columnas de cada evento recibido; se aceptan repetidas.

    Returns:
        La diferencia acumulada sobre todos los encabezados; vacía si todos cumplen.
    """
    contrato = set(COLUMNAS_FUENTE)
    faltantes: set[str] = set()
    sobrantes: set[str] = set()
    for columnas in set(encabezados):
        recibidas = set(columnas)
        faltantes |= contrato - recibidas
        sobrantes |= recibidas - contrato
    return DiferenciaEsquema(
        faltantes=tuple(columna for columna in COLUMNAS_FUENTE if columna in faltantes),
        sobrantes=tuple(sorted(sobrantes)),
    )
