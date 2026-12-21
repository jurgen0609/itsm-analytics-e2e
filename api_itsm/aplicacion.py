"""Arma la aplicación FastAPI de la API ITSM simulada: salud, reloj, eventos y administración.

Entradas  : una ``Configuracion`` (o el entorno, con ``crear_aplicacion_desde_entorno``) y el CSV
            que ella indica; la clave sale de ``API_ITSM_KEY``.
Salidas   : la aplicación. ``GET /api/v1/eventos`` entrega una fila por evento visible al reloj.
Ejecución : ``uvicorn api_itsm.aplicacion:crear_aplicacion_desde_entorno --factory``.
"""

import logging
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from threading import Lock
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Query, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, NaiveDatetime

from api_itsm.configuracion import Configuracion, leer_configuracion
from api_itsm.cursor import (
    PRIMERA_PAGINA,
    Clave,
    Cursor,
    CursorInvalidoError,
    codificar_cursor,
    decodificar_cursor,
)
from api_itsm.fallas import (
    ConfiguracionFallas,
    EstadoFallas,
    RetrasoVisibilidad,
    esta_retrasado,
    renombrar_columnas,
)
from api_itsm.fuente import Fuente, cargar_fuente, fecha_de_clave

LIMITE_POR_DEFECTO = 1000
LIMITE_MAXIMO = 5000
MAXIMO_NUMEROS = 100
SEPARADOR_NUMEROS = ","

logger = logging.getLogger(__name__)


# Estado de la aplicación


class Reloj:
    """Hora simulada de la API; solo la mueve ``PUT /admin/reloj``."""

    def __init__(self, inicial: datetime) -> None:
        """Fija la hora inicial.

        Args:
            inicial: hora simulada al arrancar.
        """
        self._lock = Lock()
        self._valor = inicial

    @property
    def valor(self) -> datetime:
        """Devuelve la hora simulada vigente."""
        return self._valor

    def mover(self, nuevo: datetime) -> None:
        """Cambia la hora simulada.

        Args:
            nuevo: hora simulada desde ahora.
        """
        with self._lock:
            self._valor = nuevo
        logger.info("Reloj movido a %s", nuevo.isoformat())


@dataclass(frozen=True)
class EstadoApi:
    """Todo lo que comparten los pedidos de una instancia de la aplicación."""

    configuracion: Configuracion
    fuente: Fuente
    reloj: Reloj
    fallas: EstadoFallas


@dataclass(frozen=True)
class Consulta:
    """Pedido de eventos ya normalizado, venga o no de un cursor."""

    reloj: datetime
    actualizado_desde: datetime | None
    numeros: tuple[str, ...]
    despues_de: Clave | None
    pagina: int


# Modelos de entrada y salida


class RespuestaSalud(BaseModel):
    """Estado del proceso, sin datos de la fuente."""

    estado: str
    eventos_cargados: int


class RespuestaReloj(BaseModel):
    """Hora simulada y fecha del último evento que ya es visible."""

    reloj: datetime
    ultimo_evento_visible: datetime | None


class RespuestaEventos(BaseModel):
    """Una página de eventos con las columnas de la fuente como texto."""

    eventos: list[dict[str, str]]
    siguiente_cursor: str | None


class PedidoReloj(BaseModel):
    """Nueva hora simulada, en ISO 8601 sin zona horaria."""

    model_config = ConfigDict(extra="forbid")
    reloj: NaiveDatetime


# Dependencias


def obtener_estado(request: Request) -> EstadoApi:
    """Devuelve el estado de la aplicación que atiende el pedido."""
    return request.app.state.api


Estado = Annotated[EstadoApi, Depends(obtener_estado)]


def exigir_clave(estado: Estado, x_api_key: Annotated[str | None, Header()] = None) -> None:
    """Rechaza el pedido si ``X-Api-Key`` falta o no coincide.

    Args:
        estado: estado de la aplicación.
        x_api_key: valor del header ``X-Api-Key``.

    Raises:
        HTTPException: 401 si la clave falta o es inválida.
    """
    clave_esperada = estado.configuracion.clave_api.encode()
    # compare_digest tarda lo mismo con cualquier clave: el tiempo de respuesta no la revela.
    if x_api_key is None or not secrets.compare_digest(x_api_key.encode(), clave_esperada):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Clave inválida o ausente en X-Api-Key")


def aplicar_fallas_de_servicio(estado: Estado) -> None:
    """Inyecta la caída (503) y el límite de tasa (429) si están activos.

    Args:
        estado: estado de la aplicación.

    Raises:
        HTTPException: 503 si la caída está activa, 429 si el pedido cae en el límite de tasa.
    """
    if estado.fallas.configuracion.caida:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Servicio no disponible")
    espera = estado.fallas.segundos_de_espera()
    if espera is not None:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Límite de pedidos superado",
            headers={"Retry-After": str(espera)},
        )


# Lógica de consulta


def crear_filtro_visibilidad(
    fuente: Fuente, retraso: RetrasoVisibilidad | None, reloj: datetime
) -> Callable[[int], bool]:
    """Arma la función que decide si un evento candidato ya es visible.

    Los candidatos ya cumplen ``sys_updated_at <= reloj``; el filtro solo aplica el retraso.

    Args:
        fuente: eventos en memoria.
        retraso: falla de visibilidad retrasada, si está activa.
        reloj: hora de la consulta.

    Returns:
        Una función que recibe un índice de la fuente y devuelve si es visible.
    """
    if retraso is None:
        return lambda _indice: True
    # Antes del año 1 no hay fechas: el límite se queda en el mínimo del calendario.
    try:
        limite_retrasado = reloj - timedelta(hours=retraso.horas)
    except OverflowError:
        limite_retrasado = datetime.min

    def es_visible(indice: int) -> bool:
        actualizado, numero, _, _ = fuente.claves[indice]
        return actualizado <= limite_retrasado or not esta_retrasado(numero, retraso.porcentaje)

    return es_visible


def normalizar_numeros(texto: str | None) -> tuple[str, ...]:
    """Convierte la lista de incidentes del parámetro en una tupla ordenada y sin repetidos.

    Args:
        texto: números separados por coma, o None.

    Returns:
        Los números, ordenados.

    Raises:
        HTTPException: 400 si se piden más de ``MAXIMO_NUMEROS`` incidentes.
    """
    if not texto:
        return ()
    numeros = {numero.strip() for numero in texto.split(SEPARADOR_NUMEROS) if numero.strip()}
    if len(numeros) > MAXIMO_NUMEROS:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Parámetro numeros inválido: {len(numeros)} incidentes, máximo {MAXIMO_NUMEROS}",
        )
    return tuple(sorted(numeros))


def leer_consulta(
    estado: EstadoApi,
    actualizado_desde: datetime | None,
    numeros: tuple[str, ...],
    cursor_texto: str | None,
) -> Consulta:
    """Normaliza el pedido: una primera página usa el reloj vigente; las demás, el del cursor.

    Args:
        estado: estado de la aplicación.
        actualizado_desde: filtro inclusivo por ``sys_updated_at``.
        numeros: incidentes pedidos, normalizados.
        cursor_texto: cursor recibido, o None en la primera página.

    Returns:
        La consulta.

    Raises:
        HTTPException: 400 si el cursor es inválido o sus filtros no coinciden con los recibidos.
    """
    if cursor_texto is None:
        return Consulta(estado.reloj.valor, actualizado_desde, numeros, None, PRIMERA_PAGINA)
    try:
        cursor = decodificar_cursor(cursor_texto)
    except CursorInvalidoError as error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Cursor inválido") from error
    filtro_desde_distinto = (
        actualizado_desde is not None and actualizado_desde != cursor.actualizado_desde
    )
    if filtro_desde_distinto or (numeros and numeros != cursor.numeros):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Filtros inválidos: no coinciden con los del cursor"
        )
    return Consulta(
        cursor.reloj, cursor.actualizado_desde, cursor.numeros, cursor.clave, cursor.pagina
    )


def seleccionar_pagina(
    estado: EstadoApi, consulta: Consulta, limite: int
) -> tuple[list[int], bool]:
    """Elige los eventos visibles de una página, en orden de clave.

    Args:
        estado: estado de la aplicación.
        consulta: pedido normalizado.
        limite: tamaño de página pedido por el cliente.

    Returns:
        Los índices de la página y si quedan más eventos después de ella.
    """
    fallas = estado.fallas.configuracion
    tope = min(limite, fallas.pagina_parcial.tamano) if fallas.pagina_parcial else limite
    es_visible = crear_filtro_visibilidad(
        estado.fuente, fallas.retraso_visibilidad, consulta.reloj
    )
    candidatos = estado.fuente.candidatos(
        hasta=consulta.reloj,
        despues_de=consulta.despues_de,
        actualizado_desde=consulta.actualizado_desde,
        numeros=consulta.numeros,
    )
    indices: list[int] = []
    for indice in candidatos:
        if not es_visible(indice):
            continue
        if len(indices) == tope:
            return indices, True
        indices.append(indice)
    return indices, False


# Rutas


rutas_salud = APIRouter(tags=["salud"])
rutas_api = APIRouter(
    prefix="/api/v1",
    tags=["eventos"],
    dependencies=[Depends(exigir_clave), Depends(aplicar_fallas_de_servicio)],
)
rutas_admin = APIRouter(
    prefix="/admin", tags=["administración"], dependencies=[Depends(exigir_clave)]
)


@rutas_salud.get("/salud", response_model=RespuestaSalud)
def consultar_salud(estado: Estado) -> RespuestaSalud:
    """Confirma que el proceso responde; no pide clave."""
    return RespuestaSalud(estado="ok", eventos_cargados=len(estado.fuente.filas))


@rutas_api.get("/reloj", response_model=RespuestaReloj)
def consultar_reloj(estado: Estado) -> RespuestaReloj:
    """Devuelve la hora simulada y la fecha del último evento visible."""
    reloj = estado.reloj.valor
    es_visible = crear_filtro_visibilidad(
        estado.fuente, estado.fallas.configuracion.retraso_visibilidad, reloj
    )
    indices_hacia_atras = range(estado.fuente.indice_fin(reloj) - 1, -1, -1)
    ultimo = next(
        (fecha_de_clave(estado.fuente.claves[i]) for i in indices_hacia_atras if es_visible(i)),
        None,
    )
    return RespuestaReloj(reloj=reloj, ultimo_evento_visible=ultimo)


@rutas_api.get("/eventos", response_model=RespuestaEventos)
def listar_eventos(
    estado: Estado,
    actualizado_desde: Annotated[NaiveDatetime | None, Query()] = None,
    numeros: Annotated[str | None, Query(description="incidentes separados por coma")] = None,
    limite: Annotated[int, Query(ge=1, le=LIMITE_MAXIMO)] = LIMITE_POR_DEFECTO,
    cursor: Annotated[str | None, Query()] = None,
) -> JSONResponse:
    """Entrega una página de eventos visibles al reloj, en orden de clave.

    Raises:
        HTTPException: 400 por cursor o filtros inválidos; 500 si la falla de página está activa.
    """
    consulta = leer_consulta(estado, actualizado_desde, normalizar_numeros(numeros), cursor)
    if estado.fallas.falla_pagina(consulta.pagina):
        logger.warning("Página %d: código 500 inyectado", consulta.pagina)
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Error interno del servidor")
    indices, hay_mas = seleccionar_pagina(estado, consulta, limite)
    fuente = estado.fuente
    columnas = fuente.columnas
    if estado.fallas.configuracion.cambio_esquema:
        columnas = renombrar_columnas(columnas)
    eventos = [dict(zip(columnas, fuente.filas[indice], strict=True)) for indice in indices]
    siguiente = None
    if hay_mas:
        siguiente = codificar_cursor(
            Cursor(
                clave=fuente.claves[indices[-1]],
                reloj=consulta.reloj,
                actualizado_desde=consulta.actualizado_desde,
                numeros=consulta.numeros,
                pagina=consulta.pagina + 1,
            )
        )
    # JSONResponse directo: la página ya es JSON válido y validarla de nuevo cuesta en 5.000 filas.
    return JSONResponse({"eventos": eventos, "siguiente_cursor": siguiente})


@rutas_admin.put("/reloj", response_model=RespuestaReloj)
def mover_reloj(estado: Estado, pedido: PedidoReloj) -> RespuestaReloj:
    """Mueve la hora simulada; puede avanzar o retroceder."""
    estado.reloj.mover(pedido.reloj)
    return consultar_reloj(estado)


@rutas_admin.put("/fallas", response_model=ConfiguracionFallas)
def configurar_fallas(estado: Estado, configuracion: ConfiguracionFallas) -> ConfiguracionFallas:
    """Reemplaza las fallas activas; un cuerpo ``{}`` las desactiva todas."""
    estado.fallas.configurar(configuracion)
    return configuracion


# Fábricas


def crear_aplicacion(configuracion: Configuracion, fuente: Fuente | None = None) -> FastAPI:
    """Arma una instancia de la API con su propio estado.

    Args:
        configuracion: parámetros de arranque.
        fuente: eventos ya cargados; si es None, se leen de ``configuracion.ruta_fuente``.

    Returns:
        La aplicación lista para servir.
    """
    fuente = fuente if fuente is not None else cargar_fuente(configuracion.ruta_fuente)
    reloj_inicial = configuracion.reloj_inicial or fuente.ultimo_actualizado()
    aplicacion = FastAPI(
        title="API ITSM simulada",
        version="1.0.0",
        description="Sirve el log UCI 498 como una herramienta ITSM con reloj propio.",
    )
    aplicacion.state.api = EstadoApi(configuracion, fuente, Reloj(reloj_inicial), EstadoFallas())
    aplicacion.include_router(rutas_salud)
    aplicacion.include_router(rutas_api)
    # Sin modo administración las rutas no existen: responden 404 y no figuran en /docs.
    if configuracion.es_admin:
        aplicacion.include_router(rutas_admin)
    logger.info(
        "API lista: reloj %s, administración %s",
        reloj_inicial.isoformat(),
        "activa" if configuracion.es_admin else "inactiva",
    )
    return aplicacion


def crear_aplicacion_desde_entorno() -> FastAPI:
    """Fábrica para uvicorn: lee la configuración del entorno y arma la aplicación."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    return crear_aplicacion(leer_configuracion())
