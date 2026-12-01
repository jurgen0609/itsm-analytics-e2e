"""Habla con la API ITSM: reloj, eventos paginados por cursor y reloj de simulación.

Entradas  : las variables ``API_ITSM_URL`` y ``API_ITSM_KEY`` (ver ``.env.example``), o un
            ``httpx2.Client`` ya armado (en pruebas, el ``TestClient`` de la API).
Salidas   : la hora simulada de la API y sus eventos como diccionarios de columna a texto, una
            entrada por evento entregado.
Ejecución : lo usan ``ingesta.lote`` y ``herramientas.simular_operacion``; cada pedido se reintenta
            con espera exponencial ante 5xx, 429 y errores de conexión.
"""

import logging
import os
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from types import TracebackType
from typing import Any, Self

import httpx2

CODIGOS_REINTENTABLES = frozenset({429, 500, 502, 503, 504})
CODIGO_LIMITE_TASA = 429
CODIGO_NO_ENCONTRADO = 404
LIMITE_PAGINA = 5000
TIEMPO_LIMITE_SEGUNDOS = 30.0
TIEMPO_LIMITE_CONEXION_SEGUNDOS = 5.0
SEPARADOR_NUMEROS = ","
RUTA_RELOJ = "/api/v1/reloj"
RUTA_EVENTOS = "/api/v1/eventos"
RUTA_ADMIN_RELOJ = "/admin/reloj"

logger = logging.getLogger(__name__)


class ApiNoDisponibleError(RuntimeError):
    """La API no respondió bien después de agotar los reintentos."""


class ApiRespuestaError(RuntimeError):
    """La API rechazó el pedido con un código que no se reintenta (4xx)."""

    def __init__(self, mensaje: str, codigo: int) -> None:
        """Guarda el mensaje y el código HTTP de la respuesta.

        Args:
            mensaje: descripción del rechazo.
            codigo: código HTTP que respondió la API.
        """
        super().__init__(mensaje)
        self.codigo = codigo


@dataclass(frozen=True)
class PoliticaReintentos:
    """Cuántas veces y con qué espera se repite un pedido que falla de forma transitoria.

    Attributes:
        intentos_maximos: intentos en total, contando el primero.
        espera_base_segundos: espera antes del segundo intento; se duplica en cada uno.
        espera_tope_segundos: máximo de la espera exponencial.
        retry_after_tope_segundos: máximo que se acepta esperar por un ``Retry-After``.
    """

    intentos_maximos: int = 5
    espera_base_segundos: float = 1.0
    espera_tope_segundos: float = 30.0
    retry_after_tope_segundos: float = 60.0

    def calcular_espera(self, intento: int, retry_after: str | None = None) -> float:
        """Devuelve los segundos a esperar después de un intento fallido.

        Args:
            intento: número del intento que falló, desde 1.
            retry_after: valor del header ``Retry-After``, si la respuesta lo trajo.

        Returns:
            Lo que pide ``Retry-After`` en segundos, con tope, o la espera exponencial.
        """
        if retry_after is not None and retry_after.strip().isdigit():
            return min(float(retry_after.strip()), self.retry_after_tope_segundos)
        espera = self.espera_base_segundos * 2 ** (intento - 1)
        return min(espera, self.espera_tope_segundos)


@dataclass(frozen=True)
class ConfiguracionApi:
    """Datos para conectarse a la API.

    Attributes:
        url: URL base, sin la ruta ``/api/v1``.
        clave: valor del header ``X-Api-Key``; no sale en ``repr`` ni en el log.
    """

    url: str
    clave: str


def leer_configuracion_api(entorno: Mapping[str, str] = os.environ) -> ConfiguracionApi:
    """Arma la configuración de la API desde las variables de entorno.

    Args:
        entorno: variables a leer; por defecto, las del proceso.

    Returns:
        La configuración.

    Raises:
        RuntimeError: si falta ``API_ITSM_URL`` o ``API_ITSM_KEY``.
    """
    faltantes = [clave for clave in ("API_ITSM_URL", "API_ITSM_KEY") if not entorno.get(clave)]
    if faltantes:
        raise RuntimeError(
            f"No se pudo leer {', '.join(faltantes)}: falta en el entorno y en .env "
            "(ver .env.example)"
        )
    return ConfiguracionApi(url=entorno["API_ITSM_URL"], clave=entorno["API_ITSM_KEY"])


def crear_http(configuracion: ConfiguracionApi) -> httpx2.Client:
    """Abre el cliente HTTP con la clave y los tiempos límite de la API.

    Args:
        configuracion: URL y clave de la API.

    Returns:
        El cliente; lo cierra quien lo creó.
    """
    return httpx2.Client(
        base_url=configuracion.url,
        headers={"X-Api-Key": configuracion.clave},
        timeout=httpx2.Timeout(TIEMPO_LIMITE_SEGUNDOS, connect=TIEMPO_LIMITE_CONEXION_SEGUNDOS),
    )


class ClienteApi:
    """Cliente de la API ITSM con reintentos; se usa como administrador de contexto."""

    def __init__(
        self,
        http: httpx2.Client,
        politica: PoliticaReintentos | None = None,
        dormir: Callable[[float], None] = time.sleep,
        limite_pagina: int = LIMITE_PAGINA,
    ) -> None:
        """Prepara el cliente.

        Args:
            http: cliente HTTP con la URL base y la clave ya puestas.
            politica: reintentos; por defecto, 5 intentos con espera de 1 a 30 s.
            dormir: función que espera; las pruebas la reemplazan para no dormir.
            limite_pagina: eventos por página que se piden.
        """
        self._http = http
        self._politica = politica or PoliticaReintentos()
        self._dormir = dormir
        self._limite_pagina = limite_pagina

    def __enter__(self) -> Self:
        """Devuelve el cliente para el bloque ``with``."""
        return self

    def __exit__(
        self,
        tipo: type[BaseException] | None,
        error: BaseException | None,
        traza: TracebackType | None,
    ) -> None:
        """Cierra el cliente HTTP al salir del bloque ``with``."""
        self._http.close()

    def pedir(self, metodo: str, ruta: str, descripcion: str, **opciones: Any) -> httpx2.Response:
        """Hace un pedido y lo reintenta ante 5xx, 429 o errores de conexión.

        Args:
            metodo: verbo HTTP.
            ruta: ruta relativa a la URL base.
            descripcion: qué se pide, para el log (``Página 3``).
            **opciones: ``params`` o ``json`` de ``httpx2``.

        Returns:
            La respuesta con código 2xx.

        Raises:
            ApiNoDisponibleError: si se agotan los intentos.
            ApiRespuestaError: si la API responde un 4xx distinto de 429.
        """
        politica = self._politica
        causa = ""
        for intento in range(1, politica.intentos_maximos + 1):
            retry_after = None
            try:
                respuesta = self._http.request(metodo, ruta, **opciones)
            except httpx2.TransportError as error:
                causa = f"error de conexión {type(error).__name__}"
            else:
                if respuesta.is_success:
                    return respuesta
                if respuesta.status_code not in CODIGOS_REINTENTABLES:
                    raise ApiRespuestaError(
                        f"No se pudo pedir {descripcion}: código {respuesta.status_code}, "
                        f"{respuesta.text[:200]}",
                        respuesta.status_code,
                    )
                causa = f"código {respuesta.status_code}"
                if respuesta.status_code == CODIGO_LIMITE_TASA:
                    retry_after = respuesta.headers.get("Retry-After")
            if intento == politica.intentos_maximos:
                break
            espera = politica.calcular_espera(intento, retry_after)
            logger.warning("%s: %s, se reintenta en %g s", descripcion, causa, espera)
            self._dormir(espera)
        raise ApiNoDisponibleError(
            f"No se pudo pedir {descripcion}: {causa} tras {politica.intentos_maximos} intentos"
        )

    def consultar_reloj(self) -> datetime:
        """Devuelve la hora simulada de la API.

        Raises:
            ApiNoDisponibleError: si la API no responde tras los reintentos.
        """
        respuesta = self.pedir("GET", RUTA_RELOJ, "Reloj")
        return datetime.fromisoformat(respuesta.json()["reloj"])

    def listar_eventos(
        self, actualizado_desde: datetime | None = None, numeros: tuple[str, ...] = ()
    ) -> list[dict[str, str]]:
        """Recorre todas las páginas de una consulta de eventos siguiendo el cursor.

        El cursor guarda el reloj de la primera página: la recorrida ve el log como estaba al
        empezar, aunque el reloj se mueva en medio.

        Args:
            actualizado_desde: límite inclusivo inferior de ``sys_updated_at``; None, sin límite.
            numeros: incidentes a los que se limita la consulta; vacío para todos.

        Returns:
            Los eventos de todas las páginas, en el orden de la API.

        Raises:
            ApiNoDisponibleError: si una página falla tras los reintentos.
            ApiRespuestaError: si la API rechaza el pedido.
        """
        parametros: dict[str, object] = {"limite": self._limite_pagina}
        if actualizado_desde is not None:
            parametros["actualizado_desde"] = actualizado_desde.isoformat()
        if numeros:
            parametros["numeros"] = SEPARADOR_NUMEROS.join(numeros)
        eventos: list[dict[str, str]] = []
        pagina = 1
        while True:
            respuesta = self.pedir("GET", RUTA_EVENTOS, f"Página {pagina}", params=parametros)
            cuerpo = respuesta.json()
            eventos += cuerpo["eventos"]
            if cuerpo["siguiente_cursor"] is None:
                return eventos
            pagina += 1
            parametros = {"limite": self._limite_pagina, "cursor": cuerpo["siguiente_cursor"]}

    def mover_reloj(self, reloj: datetime) -> datetime:
        """Mueve la hora simulada de la API; solo existe con ``API_ITSM_ADMIN=1``.

        Args:
            reloj: nueva hora simulada, sin zona horaria.

        Returns:
            La hora que confirma la API.

        Raises:
            ApiRespuestaError: si la API no tiene el modo administración activo (404).
            ApiNoDisponibleError: si la API no responde tras los reintentos.
        """
        try:
            respuesta = self.pedir(
                "PUT", RUTA_ADMIN_RELOJ, "Reloj de simulación", json={"reloj": reloj.isoformat()}
            )
        except ApiRespuestaError as error:
            if error.codigo == CODIGO_NO_ENCONTRADO:
                raise ApiRespuestaError(
                    "No se pudo mover el reloj: la API no tiene el modo administración, "
                    "levantarla con API_ITSM_ADMIN=1",
                    error.codigo,
                ) from error
            raise
        return datetime.fromisoformat(respuesta.json()["reloj"])
