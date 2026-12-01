"""Corre un lote de la ingesta: extrae en tres pasadas, carga a RAW lo nuevo y publica.

Entradas  : una conexión al almacén, un ``ClienteApi`` y los parámetros de ``cfg.parametro``.
Salidas   : el lote en ``ctrl.lote`` con sus 6 pasos en ``ctrl.paso``; el resultado de cada
            regla en ``ctrl.resultado_regla`` y la cuarentena; si publica, las filas nuevas de
            ``raw.evento_incidente``, la marca de agua de ``ctrl.marca_agua`` y gold.
Ejecución : lo llaman ``ingesta.ejecutar_lote`` y ``herramientas.simular_operacion``;
            reejecutable: releer una ventana no duplica, porque RAW se versiona por hash.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

import httpx2
import pyodbc

from ingesta.auditoria import (
    abrir_lote,
    actualizar_filas_escritas,
    cerrar_lote,
    contar_lotes_desde_ultimo_barrido,
    leer_marca_agua,
    omitir_paso,
    omitir_pasos_restantes,
    registrar_paso,
    registrar_resultado_regla,
    registrar_ventana,
)
from ingesta.carga_raw import ResultadoCarga, cargar_eventos
from ingesta.cliente_api import ApiNoDisponibleError, ApiRespuestaError, ClienteApi
from ingesta.contrato import comparar_esquema
from ingesta.parametros import ParametrosIngesta, leer_parametros

NOMBRE_FUENTE = "api_itsm"
REGLA_CONTRATO = "CS01"
REGLA_CIFRA_CONTROL = "CC01"
RESULTADO_FRENA = "FRENA"
ESTADO_PUBLICADO = "publicado"
ESTADO_FRENADO = "frenado"
ESTADO_FALLIDO = "fallido"
FORMATO_FECHA_MENSAJE = "%Y-%m-%d %H:%M"
SQL_LISTAR_REFRESCO = (
    "EXEC raw.ListarIncidentesARefrescar @Reloj = ?, @HorasSinEventos = ?, @Tope = ?;"
)
SQL_PUBLICAR_LOTE = "EXEC ctrl.PublicarLote @IdLote = ?, @NombreFuente = ?;"
SQL_EVALUAR_REGLAS = "EXEC ctrl.EvaluarReglas @IdLote = ?;"
SQL_CONTAR_PENDIENTES = (
    "SELECT COUNT(*) FROM raw.evento_incidente WHERE IdLotePublicacion IS NULL;"
)
RESULTADOS_REGLA = ("OK", "AVISA", RESULTADO_FRENA)
# Fallas de la fuente o del almacén: dejan el lote fallido y la corrida sigue su curso.
ERRORES_DE_CORRIDA = (
    ApiNoDisponibleError, ApiRespuestaError, httpx2.HTTPError, pyodbc.Error, ValueError,
)  # fmt: skip

logger = logging.getLogger(__name__)

type EventosPorOrigen = dict[str, list[dict[str, str]]]


class LoteFrenadoError(Exception):
    """Una regla FRENA: el lote no publica y la marca de agua no avanza."""


@dataclass(frozen=True)
class ResultadoLote:
    """Cómo terminó un lote.

    Attributes:
        id_lote: lote corrido.
        estado: ``publicado``, ``frenado`` o ``fallido``.
        filas_nuevas: filas que entraron a RAW.
        marca_agua: marca de agua de la fuente al terminar.
        mensaje: motivo si no publicó.
    """

    id_lote: int
    estado: str
    filas_nuevas: int
    marca_agua: datetime | None
    mensaje: str | None = None


@dataclass(frozen=True)
class ContextoLote:
    """Lo que comparten los pasos de un lote.

    Attributes:
        conexion: conexión al almacén.
        cliente: cliente de la API.
        parametros: parámetros de ``cfg.parametro``.
        id_lote: lote en curso.
        nombre_fuente: fuente de la marca de agua.
    """

    conexion: pyodbc.Connection
    cliente: ClienteApi
    parametros: ParametrosIngesta
    id_lote: int
    nombre_fuente: str


@dataclass(frozen=True)
class Ventana:
    """Ventana incremental del lote.

    Attributes:
        reloj: hora simulada de la API al empezar; es el fin de la ventana.
        desde: inicio inclusivo; None si la ventana es completa (no hay marca de agua).
    """

    reloj: datetime
    desde: datetime | None

    @property
    def es_completa(self) -> bool:
        """True si la ventana relee todo el log visible."""
        return self.desde is None


def calcular_inicio_ventana(marca_agua: datetime | None, solape_minutos: int) -> datetime | None:
    """Calcula el inicio de la ventana: la marca de agua menos el solape.

    Args:
        marca_agua: marca de la fuente; None si todavía no publicó.
        solape_minutos: margen que se relee antes de la marca.

    Returns:
        El inicio, o None para una ventana completa.
    """
    if marca_agua is None:
        return None
    return marca_agua - timedelta(minutes=solape_minutos)


def toca_barrido(lotes_desde_referencia: int, barrido_cada_lotes: int) -> bool:
    """Decide si el lote corre el barrido.

    Args:
        lotes_desde_referencia: lotes, incluido el actual, desde el último barrido o la
            última carga completa.
        barrido_cada_lotes: cada cuántos lotes corre el barrido.

    Returns:
        True si ya pasaron los lotes del ciclo.
    """
    return lotes_desde_referencia >= barrido_cada_lotes


def partir_en_grupos(numeros: Sequence[str], tamano: int) -> list[tuple[str, ...]]:
    """Parte una lista de incidentes en grupos para pedirlos a la API.

    Args:
        numeros: incidentes a pedir.
        tamano: máximo de incidentes por pedido.

    Returns:
        Los grupos, en el orden recibido.

    Raises:
        ValueError: si el tamaño no es positivo.
    """
    if tamano < 1:
        raise ValueError(f"Tamaño de grupo inválido: {tamano}")
    return [tuple(numeros[inicio : inicio + tamano]) for inicio in range(0, len(numeros), tamano)]


# Pasos del lote


def extraer_ventana(contexto: ContextoLote) -> tuple[Ventana, list[dict[str, str]]]:
    """Paso 1: pide los eventos desde la marca de agua menos el solape hasta el reloj de la API.

    Args:
        contexto: lote en curso.

    Returns:
        La ventana y sus eventos.

    Raises:
        ValueError: si el reloj de la API es anterior a la marca de agua.
    """
    with registrar_paso(contexto.conexion, contexto.id_lote, "ventana") as registro:
        reloj = contexto.cliente.consultar_reloj()
        marca = leer_marca_agua(contexto.conexion, contexto.nombre_fuente)
        if marca is not None and reloj < marca:
            raise ValueError(
                f"Reloj de la API inválido: {reloj:{FORMATO_FECHA_MENSAJE}} es anterior a la "
                f"marca de agua {marca:{FORMATO_FECHA_MENSAJE}}"
            )
        ventana = Ventana(
            reloj, calcular_inicio_ventana(marca, contexto.parametros.solape_minutos)
        )
        registrar_ventana(contexto.conexion, contexto.id_lote, reloj, ventana.desde, reloj)
        eventos = contexto.cliente.listar_eventos(actualizado_desde=ventana.desde)
        registro.filas_leidas = len(eventos)
        registro.mensaje = (
            "Ventana completa"
            if ventana.es_completa
            else f"Desde {ventana.desde:{FORMATO_FECHA_MENSAJE}} hasta "
            f"{reloj:{FORMATO_FECHA_MENSAJE}}"
        )
    return ventana, eventos


def extraer_refresco(contexto: ContextoLote, ventana: Ventana) -> list[dict[str, str]] | None:
    """Paso 2: vuelve a pedir los incidentes abiertos que llevan horas sin eventos.

    Args:
        contexto: lote en curso.
        ventana: ventana del lote.

    Returns:
        Los eventos de los incidentes refrescados, o None si el paso no corre.
    """
    if ventana.es_completa:
        omitir_paso(contexto.conexion, contexto.id_lote, "refresco", "Ventana completa")
        return None
    parametros = contexto.parametros
    with registrar_paso(contexto.conexion, contexto.id_lote, "refresco") as registro:
        filas = contexto.conexion.execute(
            SQL_LISTAR_REFRESCO,
            ventana.reloj,
            parametros.refresco_horas_sin_eventos,
            parametros.refresco_tope_incidentes,
        ).fetchall()
        contexto.conexion.commit()
        numeros = [fila.NumeroIncidente for fila in filas]
        calificados = filas[0].IncidentesCalificados if filas else 0
        eventos: list[dict[str, str]] = []
        for grupo in partir_en_grupos(numeros, parametros.refresco_numeros_por_pedido):
            eventos += contexto.cliente.listar_eventos(numeros=grupo)
        registro.filas_leidas = len(eventos)
        registro.mensaje = f"Calificaron {calificados} incidentes, se pidieron {len(numeros)}"
    if calificados > len(numeros):
        logger.warning(
            "Refresco: calificaron %d incidentes y el tope pide %d, el resto queda al barrido",
            calificados,
            len(numeros),
        )
    return eventos


def extraer_barrido(contexto: ContextoLote, ventana: Ventana) -> list[dict[str, str]] | None:
    """Paso 3: cada ciertos lotes, relee los últimos días para recuperar lo que llegó tarde.

    Args:
        contexto: lote en curso.
        ventana: ventana del lote.

    Returns:
        Los eventos del barrido, o None si no le toca.
    """
    if ventana.es_completa:
        omitir_paso(contexto.conexion, contexto.id_lote, "barrido", "Ventana completa")
        return None
    parametros = contexto.parametros
    lotes = contar_lotes_desde_ultimo_barrido(contexto.conexion, contexto.id_lote)
    if not toca_barrido(lotes, parametros.barrido_cada_lotes):
        faltan = parametros.barrido_cada_lotes - lotes
        omitir_paso(
            contexto.conexion, contexto.id_lote, "barrido", f"Próximo barrido en {faltan} lotes"
        )
        return None
    with registrar_paso(contexto.conexion, contexto.id_lote, "barrido") as registro:
        desde = ventana.reloj - timedelta(days=parametros.barrido_dias)
        eventos = contexto.cliente.listar_eventos(actualizado_desde=desde)
        registro.filas_leidas = len(eventos)
        registro.mensaje = f"Desde {desde:{FORMATO_FECHA_MENSAJE}}"
    return eventos


def cargar_raw(contexto: ContextoLote, eventos_por_origen: EventosPorOrigen) -> ResultadoCarga:
    """Paso 4: comprueba el contrato de esquema (CS01) y carga a RAW los hashes nuevos.

    Args:
        contexto: lote en curso.
        eventos_por_origen: eventos de cada pasada que corrió.

    Returns:
        Los eventos distintos y las filas nuevas por pasada.

    Raises:
        LoteFrenadoError: si CS01 frena el lote.
    """
    conexion = contexto.conexion
    with registrar_paso(conexion, contexto.id_lote, "carga_raw") as registro:
        encabezados = (tuple(evento) for lista in eventos_por_origen.values() for evento in lista)
        diferencia = comparar_esquema(encabezados)
        detalle = diferencia.describir() if diferencia.cantidad else "Columnas iguales al contrato"
        resultado = registrar_resultado_regla(
            conexion, contexto.id_lote, REGLA_CONTRATO, diferencia.cantidad, detalle
        )
        if resultado == RESULTADO_FRENA:
            raise LoteFrenadoError(f"{REGLA_CONTRATO} frena el lote: {detalle}")
        carga = cargar_eventos(conexion, contexto.id_lote, eventos_por_origen)
        registro.filas_leidas = carga.filas_distintas
        registro.filas_escritas = carga.filas_nuevas
    for origen in eventos_por_origen:
        actualizar_filas_escritas(
            conexion, contexto.id_lote, origen, carga.nuevas_por_origen[origen]
        )
    return carga


def resumir_resultados(resultados: dict[str, str]) -> str:
    """Resume el resultado de las reglas de un lote para la auditoría.

    Args:
        resultados: resultado de cada regla, por su ``IdRegla``.

    Returns:
        Una línea con la cantidad por resultado y las reglas que no dieron OK.
    """
    partes = []
    for resultado in RESULTADOS_REGLA:
        reglas = sorted(regla for regla, valor in resultados.items() if valor == resultado)
        detalle = f" ({', '.join(reglas)})" if reglas and resultado != "OK" else ""
        partes.append(f"{len(reglas)} {resultado}{detalle}")
    return ", ".join(partes)


def evaluar_calidad(contexto: ContextoLote) -> None:
    """Paso 5: evalúa las reglas de calidad sobre lo pendiente con ``ctrl.EvaluarReglas``.

    Args:
        contexto: lote en curso.

    Raises:
        LoteFrenadoError: si alguna regla FRENA; la cuarentena y los resultados quedan.
    """
    conexion = contexto.conexion
    with registrar_paso(conexion, contexto.id_lote, "calidad") as registro:
        pendientes = conexion.execute(SQL_CONTAR_PENDIENTES).fetchval()
        filas = conexion.execute(SQL_EVALUAR_REGLAS, contexto.id_lote).fetchall()
        conexion.commit()
        resultados = {fila.IdRegla: fila.Resultado for fila in filas}
        registro.filas_leidas = pendientes
        registro.filas_escritas = sum(fila.FilasAfectadas or 0 for fila in filas)
        registro.mensaje = resumir_resultados(resultados)
        frenan = sorted(regla for regla, valor in resultados.items() if valor == RESULTADO_FRENA)
        if frenan:
            raise LoteFrenadoError(f"Calidad frena el lote: {', '.join(frenan)}")


def publicar(contexto: ContextoLote) -> datetime | None:
    """Paso 6: publica lo pendiente, reconstruye gold y mueve la marca con ``ctrl.PublicarLote``.

    Args:
        contexto: lote en curso.

    Returns:
        La marca de agua de la fuente después de publicar.

    Raises:
        LoteFrenadoError: si la cifra de control (CC01) no cuadra; el procedimiento ya revirtió
            la publicación y dejó el resultado de la regla.
    """
    with registrar_paso(contexto.conexion, contexto.id_lote, "publicacion"):
        fila = contexto.conexion.execute(
            SQL_PUBLICAR_LOTE, contexto.id_lote, contexto.nombre_fuente
        ).fetchone()
        contexto.conexion.commit()
        if fila.Estado == ESTADO_FRENADO:
            raise LoteFrenadoError(f"{REGLA_CIFRA_CONTROL} frena el lote: {fila.DetalleCc01}")
    return fila.MarcaAgua


def correr_pasos(contexto: ContextoLote) -> ResultadoLote:
    """Corre los 6 pasos en orden; RAW se escribe solo después de extraer todo.

    Args:
        contexto: lote en curso.

    Returns:
        El lote publicado.
    """
    ventana, eventos_ventana = extraer_ventana(contexto)
    eventos_por_origen: EventosPorOrigen = {"ventana": eventos_ventana}
    # Solo entran las pasadas que corrieron: cada una recibe después las filas nuevas que aportó.
    eventos_refresco = extraer_refresco(contexto, ventana)
    if eventos_refresco is not None:
        eventos_por_origen["refresco"] = eventos_refresco
    eventos_barrido = extraer_barrido(contexto, ventana)
    if eventos_barrido is not None:
        eventos_por_origen["barrido"] = eventos_barrido
    carga = cargar_raw(contexto, eventos_por_origen)
    evaluar_calidad(contexto)
    marca = publicar(contexto)
    return ResultadoLote(contexto.id_lote, ESTADO_PUBLICADO, carga.filas_nuevas, marca)


def terminar_antes(contexto: ContextoLote, estado: str, mensaje: str) -> ResultadoLote:
    """Cierra un lote que no publica: omite los pasos que faltan y deja la marca intacta.

    Args:
        contexto: lote en curso.
        estado: ``frenado`` o ``fallido``.
        mensaje: motivo.

    Returns:
        El resultado del lote.
    """
    conexion = contexto.conexion
    conexion.rollback()
    omitir_pasos_restantes(conexion, contexto.id_lote, f"Lote {estado}")
    cerrar_lote(conexion, contexto.id_lote, estado, mensaje)
    marca = leer_marca_agua(conexion, contexto.nombre_fuente)
    return ResultadoLote(contexto.id_lote, estado, 0, marca, mensaje)


def ejecutar_lote(
    conexion: pyodbc.Connection, cliente: ClienteApi, nombre_fuente: str = NOMBRE_FUENTE
) -> ResultadoLote:
    """Abre un lote, corre sus pasos y lo cierra publicado, frenado o fallido.

    Args:
        conexion: conexión al almacén, sin autocommit.
        cliente: cliente de la API.
        nombre_fuente: fuente de la marca de agua.

    Returns:
        Cómo terminó el lote.

    Raises:
        LoteEnCursoError: si ya hay otro lote en curso.
    """
    parametros = leer_parametros(conexion)
    id_lote = abrir_lote(conexion)
    contexto = ContextoLote(conexion, cliente, parametros, id_lote, nombre_fuente)
    try:
        resultado = correr_pasos(contexto)
    except LoteFrenadoError as frenado:
        logger.warning("Lote %d frenado: %s", id_lote, frenado)
        return terminar_antes(contexto, ESTADO_FRENADO, str(frenado))
    except ERRORES_DE_CORRIDA as error:
        mensaje = f"No se pudo completar el lote: {error}"
        logger.error("Lote %d fallido: %s", id_lote, error)
        return terminar_antes(contexto, ESTADO_FALLIDO, mensaje)
    except Exception as error:
        terminar_antes(contexto, ESTADO_FALLIDO, f"Error inesperado {type(error).__name__}")
        raise
    marca = (
        f"{resultado.marca_agua:{FORMATO_FECHA_MENSAJE}}" if resultado.marca_agua else "sin marca"
    )
    logger.info(
        "Lote %d publicado: %d filas nuevas en RAW, marca %s",
        id_lote,
        resultado.filas_nuevas,
        marca,
    )
    return resultado
