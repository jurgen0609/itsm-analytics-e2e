"""Registra cada corrida de la ingesta en ``ctrl``: el lote, sus pasos, la marca de agua y CS01.

Entradas  : una conexión al almacén y los datos de cada paso que entrega ``ingesta.lote``.
Salidas   : filas en ``ctrl.lote`` (una por corrida), ``ctrl.paso`` (una por lote y paso) y
            ``ctrl.resultado_regla``. Cada escritura se confirma al momento: la auditoría queda
            aunque el lote falle después.
"""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime

import pyodbc

LARGO_MAXIMO_MENSAJE = 4000
INDICE_LOTE_EN_CURSO = "UX_ctrl_lote_EnCurso"
ESTADO_EN_CURSO = "en_curso"

SQL_ABRIR_LOTE = "INSERT INTO ctrl.lote (Estado) OUTPUT INSERTED.IdLote VALUES ('en_curso');"
SQL_LOTE_EN_CURSO = (
    "SELECT TOP (1) IdLote, FechaInicioUtc FROM ctrl.lote WHERE Estado = 'en_curso';"
)
SQL_REGISTRAR_VENTANA = (
    "UPDATE ctrl.lote SET RelojApi = ?, VentanaDesde = ?, VentanaHasta = ? WHERE IdLote = ?;"
)
SQL_CERRAR_LOTE = (
    "UPDATE ctrl.lote SET Estado = ?, FechaFinUtc = SYSUTCDATETIME(), Mensaje = ?"
    " WHERE IdLote = ? AND Estado = 'en_curso';"
)
SQL_ABRIR_PASO = "INSERT INTO ctrl.paso (IdLote, NombrePaso) OUTPUT INSERTED.IdPaso VALUES (?, ?);"
SQL_CERRAR_PASO = (
    "UPDATE ctrl.paso SET Estado = ?, FechaFinUtc = SYSUTCDATETIME(), FilasLeidas = ?,"
    " FilasEscritas = ?, Mensaje = ? WHERE IdPaso = ? AND Estado = 'en_curso';"
)
SQL_ACTUALIZAR_FILAS_ESCRITAS = (
    "UPDATE ctrl.paso SET FilasEscritas = ? WHERE IdLote = ? AND NombrePaso = ?;"
)
# Los pasos que el lote no llegó a correr quedan registrados como omitidos, en su orden.
SQL_OMITIR_PASOS_RESTANTES = """
INSERT INTO ctrl.paso (IdLote, NombrePaso, Estado, FechaFinUtc, Mensaje)
SELECT ?, pas.NombrePaso, 'omitido', SYSUTCDATETIME(), ?
FROM (
    VALUES (1, 'ventana'), (2, 'refresco'), (3, 'barrido'), (4, 'carga_raw'), (5, 'calidad'),
    (6, 'publicacion')
) AS pas (Orden, NombrePaso)
WHERE NOT EXISTS (
    SELECT 1 FROM ctrl.paso AS reg WHERE reg.IdLote = ? AND reg.NombrePaso = pas.NombrePaso
)
ORDER BY pas.Orden;
"""
SQL_MARCA_AGUA = "SELECT MarcaAgua FROM ctrl.marca_agua WHERE NombreFuente = ?;"
# Referencia del barrido: el último lote publicado con ventana completa o con barrido ok.
SQL_LOTES_DESDE_ULTIMO_BARRIDO = """
SELECT COUNT(*)
FROM ctrl.lote AS lot
WHERE lot.IdLote <= ?
    AND lot.IdLote > COALESCE((
        SELECT MAX(ref.IdLote)
        FROM ctrl.lote AS ref
        WHERE ref.IdLote < ?
            AND ref.Estado = 'publicado'
            AND (
                ref.VentanaDesde IS NULL
                OR EXISTS (
                    SELECT 1
                    FROM ctrl.paso AS pas
                    WHERE pas.IdLote = ref.IdLote
                        AND pas.NombrePaso = 'barrido'
                        AND pas.Estado = 'ok'
                )
            )
    ), 0);
"""
# El resultado sale de los umbrales de cfg.regla, que se copian para que la auditoría no cambie
# si la regla se recalibra después.
SQL_REGISTRAR_RESULTADO_REGLA = """
INSERT INTO ctrl.resultado_regla (
    IdLote, IdRegla, Valor, Resultado, UmbralAviso, UmbralFreno, Detalle
)
OUTPUT INSERTED.Resultado
SELECT
    ?, reg.IdRegla, val.Valor,
    CASE
        WHEN reg.UmbralFreno IS NOT NULL AND val.Valor > reg.UmbralFreno THEN 'FRENA'
        WHEN reg.UmbralAviso IS NOT NULL AND val.Valor > reg.UmbralAviso THEN 'AVISA'
        ELSE 'OK'
    END,
    reg.UmbralAviso, reg.UmbralFreno, ?
FROM cfg.regla AS reg
CROSS JOIN (SELECT CAST(? AS DECIMAL(18, 4)) AS Valor) AS val
WHERE reg.IdRegla = ?;
"""

logger = logging.getLogger(__name__)


class LoteEnCursoError(RuntimeError):
    """Ya hay un lote en curso: otra corrida está viva o un proceso murió sin cerrarlo."""


@dataclass
class RegistroPaso:
    """Lo que un paso informa al cerrarse; el paso lo completa mientras corre.

    Attributes:
        filas_leidas: filas que el paso leyó.
        filas_escritas: filas que el paso escribió o aportó.
        mensaje: detalle para la auditoría.
    """

    filas_leidas: int | None = None
    filas_escritas: int | None = None
    mensaje: str | None = None


def recortar(mensaje: str | None) -> str | None:
    """Recorta un mensaje al largo de las columnas ``Mensaje`` de ``ctrl``.

    Args:
        mensaje: texto a guardar, o None.

    Returns:
        El texto recortado, o None.
    """
    return mensaje[:LARGO_MAXIMO_MENSAJE] if mensaje is not None else None


def abrir_lote(conexion: pyodbc.Connection) -> int:
    """Abre un lote en curso.

    Args:
        conexion: conexión al almacén.

    Returns:
        El ``IdLote`` nuevo.

    Raises:
        LoteEnCursoError: si ya hay un lote en curso.
    """
    try:
        id_lote = conexion.execute(SQL_ABRIR_LOTE).fetchval()
    except pyodbc.IntegrityError as error:
        conexion.rollback()
        if INDICE_LOTE_EN_CURSO not in str(error):
            raise
        fila = conexion.execute(SQL_LOTE_EN_CURSO).fetchone()
        conexion.commit()
        descripcion = f"{fila.IdLote}, abierto el {fila.FechaInicioUtc:%Y-%m-%d %H:%M} UTC"
        raise LoteEnCursoError(
            f"No se pudo abrir el lote: el lote {descripcion} sigue en curso; si su proceso "
            "murió, cerrarlo con --cerrar-lote-abandonado"
        ) from error
    conexion.commit()
    return id_lote


def registrar_ventana(
    conexion: pyodbc.Connection,
    id_lote: int,
    reloj: datetime,
    desde: datetime | None,
    hasta: datetime,
) -> None:
    """Anota en el lote el reloj de la API y la ventana que se pidió.

    Args:
        conexion: conexión al almacén.
        id_lote: lote en curso.
        reloj: hora simulada de la API al empezar.
        desde: inicio de la ventana; None si es completa.
        hasta: fin de la ventana.
    """
    conexion.execute(SQL_REGISTRAR_VENTANA, reloj, desde, hasta, id_lote)
    conexion.commit()


def cerrar_lote(
    conexion: pyodbc.Connection, id_lote: int, estado: str, mensaje: str | None = None
) -> None:
    """Cierra un lote en curso con su estado final.

    Args:
        conexion: conexión al almacén.
        id_lote: lote a cerrar.
        estado: ``frenado`` o ``fallido`` (la publicación la cierra ``ctrl.PublicarLote``).
        mensaje: motivo, para la auditoría.
    """
    conexion.execute(SQL_CERRAR_LOTE, estado, recortar(mensaje), id_lote)
    conexion.commit()


def cerrar_lote_abandonado(conexion: pyodbc.Connection) -> int | None:
    """Cierra como fallido el lote que quedó en curso porque su proceso murió.

    Args:
        conexion: conexión al almacén.

    Returns:
        El ``IdLote`` cerrado, o None si no había ninguno en curso.
    """
    fila = conexion.execute(SQL_LOTE_EN_CURSO).fetchone()
    conexion.commit()
    if fila is None:
        return None
    mensaje = "Lote abandonado: su proceso terminó sin cerrarlo"
    omitir_pasos_restantes(conexion, fila.IdLote, mensaje)
    conexion.execute(
        "UPDATE ctrl.paso SET Estado = 'fallido', FechaFinUtc = SYSUTCDATETIME(), Mensaje = ?"
        " WHERE IdLote = ? AND Estado = 'en_curso';",
        mensaje,
        fila.IdLote,
    )
    cerrar_lote(conexion, fila.IdLote, "fallido", mensaje)
    logger.warning("Lote %d: cerrado como fallido por abandono", fila.IdLote)
    return fila.IdLote


@contextmanager
def registrar_paso(
    conexion: pyodbc.Connection, id_lote: int, nombre_paso: str
) -> Iterator[RegistroPaso]:
    """Abre un paso, lo deja correr y lo cierra ``ok``, o ``fallido`` si el bloque lanza.

    Args:
        conexion: conexión al almacén.
        id_lote: lote en curso.
        nombre_paso: uno de los 6 pasos de ``ctrl.paso``.

    Yields:
        El registro que el paso completa con sus filas y su mensaje.

    Raises:
        Exception: la misma que lanzó el bloque, después de marcar el paso como fallido.
    """
    id_paso = conexion.execute(SQL_ABRIR_PASO, id_lote, nombre_paso).fetchval()
    conexion.commit()
    registro = RegistroPaso()
    try:
        yield registro
    except Exception as error:
        # Lo que el paso dejó sin confirmar se descarta antes de escribir la falla.
        conexion.rollback()
        mensaje = recortar(f"{type(error).__name__}: {error}")
        conexion.execute(SQL_CERRAR_PASO, "fallido", None, None, mensaje, id_paso)
        conexion.commit()
        raise
    conexion.execute(
        SQL_CERRAR_PASO,
        "ok",
        registro.filas_leidas,
        registro.filas_escritas,
        recortar(registro.mensaje),
        id_paso,
    )
    conexion.commit()


def omitir_paso(conexion: pyodbc.Connection, id_lote: int, nombre_paso: str, motivo: str) -> None:
    """Registra un paso que no corre en este lote.

    Args:
        conexion: conexión al almacén.
        id_lote: lote en curso.
        nombre_paso: paso omitido.
        motivo: por qué no corre.
    """
    id_paso = conexion.execute(SQL_ABRIR_PASO, id_lote, nombre_paso).fetchval()
    conexion.execute(SQL_CERRAR_PASO, "omitido", None, None, recortar(motivo), id_paso)
    conexion.commit()


def omitir_pasos_restantes(conexion: pyodbc.Connection, id_lote: int, motivo: str) -> None:
    """Registra como omitidos los pasos que el lote no llegó a abrir.

    Args:
        conexion: conexión al almacén.
        id_lote: lote que termina antes de tiempo.
        motivo: por qué no corren.
    """
    conexion.execute(SQL_OMITIR_PASOS_RESTANTES, id_lote, recortar(motivo), id_lote)
    conexion.commit()


def actualizar_filas_escritas(
    conexion: pyodbc.Connection, id_lote: int, nombre_paso: str, filas: int
) -> None:
    """Anota en una pasada de extracción cuántas filas nuevas aportó a RAW.

    Args:
        conexion: conexión al almacén.
        id_lote: lote en curso.
        nombre_paso: ``ventana``, ``refresco`` o ``barrido``.
        filas: filas nuevas que entraron a RAW por esa pasada.
    """
    conexion.execute(SQL_ACTUALIZAR_FILAS_ESCRITAS, filas, id_lote, nombre_paso)
    conexion.commit()


def leer_marca_agua(conexion: pyodbc.Connection, nombre_fuente: str) -> datetime | None:
    """Devuelve la marca de agua de una fuente.

    Args:
        conexion: conexión al almacén.
        nombre_fuente: fuente cuya marca se lee.

    Returns:
        La marca, o None si la fuente todavía no publicó nada.
    """
    marca = conexion.execute(SQL_MARCA_AGUA, nombre_fuente).fetchval()
    conexion.commit()
    return marca


def contar_lotes_desde_ultimo_barrido(conexion: pyodbc.Connection, id_lote: int) -> int:
    """Cuenta los lotes, incluido el actual, desde la última referencia del barrido.

    La referencia es el último lote publicado con ventana completa o con barrido ok: los dos
    releen todo lo reciente.

    Args:
        conexion: conexión al almacén.
        id_lote: lote en curso.

    Returns:
        La cantidad de lotes; el barrido corre cuando llega a ``barrido_cada_lotes``.
    """
    cantidad = conexion.execute(SQL_LOTES_DESDE_ULTIMO_BARRIDO, id_lote, id_lote).fetchval()
    conexion.commit()
    return cantidad


def registrar_resultado_regla(
    conexion: pyodbc.Connection, id_lote: int, id_regla: str, valor: float, detalle: str
) -> str:
    """Evalúa un valor contra los umbrales de una regla y deja el resultado en ``ctrl``.

    Args:
        conexion: conexión al almacén.
        id_lote: lote evaluado.
        id_regla: regla de ``cfg.regla``.
        valor: medida de la regla en el lote.
        detalle: explicación del valor.

    Returns:
        ``OK``, ``AVISA`` o ``FRENA``.

    Raises:
        RuntimeError: si la regla no existe en ``cfg.regla``.
    """
    resultado = conexion.execute(
        SQL_REGISTRAR_RESULTADO_REGLA, id_lote, recortar(detalle), valor, id_regla
    ).fetchval()
    if resultado is None:
        conexion.rollback()
        raise RuntimeError(f"No se pudo evaluar {id_regla}: no existe en cfg.regla")
    conexion.commit()
    return resultado
