"""Define y aplica las fallas que la API puede inyectar para probar la ingesta.

Entradas  : la configuración de fallas que llega por ``PUT /admin/fallas``.
Salidas   : decisiones por pedido: responder 503, 500 o 429, acortar la página, retrasar la
            visibilidad de un subconjunto de incidentes o renombrar una columna.
"""

import logging
import zlib
from collections import Counter
from threading import Lock

from pydantic import BaseModel, ConfigDict, Field

# Nombre que la ficha de UCI 498 da a la columna que el CSV llama closed_code (H1 de la spec).
COLUMNA_ORIGINAL = "closed_code"
COLUMNA_RENOMBRADA = "close_code"
BASE_PORCENTAJE = 100

logger = logging.getLogger(__name__)


class ErrorServidor(BaseModel):
    """Responde 500 al pedir una página dada de una recorrida, una cantidad de veces."""

    model_config = ConfigDict(extra="forbid")
    pagina: int = Field(ge=1)
    veces: int = Field(ge=1)


class LimiteTasa(BaseModel):
    """Responde 429 con ``Retry-After`` a uno de cada ``cada`` pedidos."""

    model_config = ConfigDict(extra="forbid")
    cada: int = Field(ge=1)
    reintentar_en_segundos: int = Field(ge=0)


class PaginaParcial(BaseModel):
    """Entrega como máximo ``tamano`` eventos por página, aunque el límite pedido sea mayor."""

    model_config = ConfigDict(extra="forbid")
    tamano: int = Field(ge=1)


class RetrasoVisibilidad(BaseModel):
    """Hace visibles los eventos de un porcentaje de incidentes ``horas`` después de su fecha."""

    model_config = ConfigDict(extra="forbid")
    porcentaje: int = Field(ge=0, le=BASE_PORCENTAJE)
    horas: float = Field(gt=0)


class ConfiguracionFallas(BaseModel):
    """Fallas activas. Un campo ausente o en falso significa que esa falla no se inyecta."""

    model_config = ConfigDict(extra="forbid")
    caida: bool = False
    error_servidor: ErrorServidor | None = None
    limite_tasa: LimiteTasa | None = None
    pagina_parcial: PaginaParcial | None = None
    retraso_visibilidad: RetrasoVisibilidad | None = None
    cambio_esquema: bool = False


def esta_retrasado(numero: str, porcentaje: int) -> bool:
    """Indica si un incidente cae en el subconjunto con visibilidad retrasada.

    Args:
        numero: número del incidente.
        porcentaje: porcentaje de incidentes retrasados, de 0 a 100.

    Returns:
        True si el incidente está en el subconjunto.
    """
    # crc32 y no hash(): hash() de Python cambia entre procesos y el subconjunto debe ser estable.
    return zlib.crc32(numero.encode()) % BASE_PORCENTAJE < porcentaje


def renombrar_columnas(columnas: tuple[str, ...]) -> tuple[str, ...]:
    """Aplica el cambio de esquema simulado a un encabezado.

    Args:
        columnas: encabezado de la fuente.

    Returns:
        El encabezado con ``closed_code`` renombrada a ``close_code``.
    """
    return tuple(
        COLUMNA_RENOMBRADA if columna == COLUMNA_ORIGINAL else columna for columna in columnas
    )


class EstadoFallas:
    """Configuración de fallas vigente y sus contadores, seguros entre hilos."""

    def __init__(self) -> None:
        """Arranca sin fallas activas."""
        self._lock = Lock()
        self._configuracion = ConfiguracionFallas()
        self._pedidos = 0
        self._errores_por_pagina: Counter[int] = Counter()

    @property
    def configuracion(self) -> ConfiguracionFallas:
        """Devuelve la configuración vigente."""
        return self._configuracion

    def configurar(self, configuracion: ConfiguracionFallas) -> None:
        """Reemplaza la configuración completa y reinicia los contadores.

        Args:
            configuracion: fallas a inyectar desde ahora.
        """
        with self._lock:
            self._configuracion = configuracion
            self._pedidos = 0
            self._errores_por_pagina.clear()
        logger.warning("Fallas configuradas: %s", configuracion.model_dump(exclude_defaults=True))

    def segundos_de_espera(self) -> int | None:
        """Cuenta un pedido y decide si recibe 429.

        Returns:
            Los segundos para ``Retry-After`` si el pedido recibe 429, o None.
        """
        limite = self._configuracion.limite_tasa
        if limite is None:
            return None
        with self._lock:
            self._pedidos += 1
            es_limitado = self._pedidos % limite.cada == 0
        return limite.reintentar_en_segundos if es_limitado else None

    def falla_pagina(self, pagina: int) -> bool:
        """Decide si el pedido de una página recibe 500 y cuenta el intento.

        Args:
            pagina: número de la página pedida en su recorrida.

        Returns:
            True si la página debe fallar en este intento.
        """
        error = self._configuracion.error_servidor
        if error is None or error.pagina != pagina:
            return False
        with self._lock:
            if self._errores_por_pagina[pagina] >= error.veces:
                return False
            self._errores_por_pagina[pagina] += 1
        return True
