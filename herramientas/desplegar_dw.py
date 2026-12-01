"""Despliega el almacén aplicando en orden el DDL numerado de ``dw/``.

Entradas  : los archivos ``dw/NNN_nombre.sql``, las consultas de huella de ``herramientas/sql/`` y
            las variables ``DWH_*`` (ver ``.env.example``); ``--base`` reemplaza a ``DWH_BASE``.
Salidas   : la base creada o actualizada; en el log, cada archivo aplicado y lo que cambió en la
            huella del catálogo y de las semillas.
Ejecución : ``.venv/Scripts/python -m herramientas.desplegar_dw [--base itsm_dw]
            [--exigir-sin-cambios]``; reejecutable: el DDL lleva guardas y las semillas son MERGE.
            Sale con 0 si despliega, 1 si ``--exigir-sin-cambios`` encuentra cambios y 2 si falla.
"""

import argparse
import logging
import re
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

import pyodbc

from ingesta.conexion_dw import (
    ConfiguracionDw,
    cargar_entorno,
    conectar,
    describir_conexion,
    leer_configuracion_dw,
)

RAIZ = Path(__file__).resolve().parents[1]
CARPETA_DDL = RAIZ / "dw"
CARPETA_SQL = Path(__file__).resolve().parent / "sql"
RUTA_HUELLA_CATALOGO = CARPETA_SQL / "huella_catalogo.sql"
RUTA_HUELLA_SEMILLAS = CARPETA_SQL / "huella_semillas.sql"
BASE_SERVIDOR = "master"
COLLATION_ALMACEN = "SQL_Latin1_General_CP1_CI_AS"
PATRON_ARCHIVO_DDL = re.compile(r"^(?P<numero>\d{3})_[a-z0-9_]+\.sql$")
# El nombre de la base llega a un CREATE DATABASE: se limita a un identificador simple.
PATRON_NOMBRE_BASE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")
PATRON_SEPARADOR_LOTE = re.compile(r"^[ \t]*GO[ \t]*$", re.IGNORECASE | re.MULTILINE)
CODIGO_SALIDA_CAMBIOS = 1
CODIGO_SALIDA_ERROR = 2

SQL_COLLATION_BASE = "SELECT CONVERT(NVARCHAR(128), DATABASEPROPERTYEX(?, 'Collation'));"
# QUOTENAME arma el identificador en el servidor. La recuperación es simple: el almacén se
# reconstruye desde la fuente y no necesita respaldo del log de transacciones.
SQL_CREAR_BASE = """
DECLARE @Base SYSNAME = ?;
DECLARE @Collation SYSNAME = ?;
DECLARE @Sentencia NVARCHAR(600) =
    N'CREATE DATABASE ' + QUOTENAME(@Base) + N' COLLATE ' + @Collation + N';';
EXEC sys.sp_executesql @Sentencia;
SET @Sentencia = N'ALTER DATABASE ' + QUOTENAME(@Base) + N' SET RECOVERY SIMPLE;';
EXEC sys.sp_executesql @Sentencia;
"""
SQL_EXISTEN_SEMILLAS = (
    "SELECT IIF(OBJECT_ID(N'cfg.regla', N'U') IS NOT NULL"
    " AND OBJECT_ID(N'cfg.estado', N'U') IS NOT NULL"
    " AND OBJECT_ID(N'cfg.matriz_prioridad', N'U') IS NOT NULL"
    " AND OBJECT_ID(N'cfg.parametro', N'U') IS NOT NULL"
    " AND OBJECT_ID(N'cfg.cifra_control', N'U') IS NOT NULL"
    " AND OBJECT_ID(N'cfg.periodo', N'U') IS NOT NULL, 1, 0);"
)

type Huella = dict[tuple[str, str], str]

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DiferenciaHuella:
    """Objetos que cambiaron entre dos huellas, cada uno como ``tipo objeto``.

    Attributes:
        nuevos: objetos que antes no estaban.
        cambiados: objetos cuyo detalle cambió.
        eliminados: objetos que ya no están.
    """

    nuevos: tuple[str, ...]
    cambiados: tuple[str, ...]
    eliminados: tuple[str, ...]

    @property
    def hay_cambios(self) -> bool:
        """True si alguna de las tres listas tiene objetos."""
        return bool(self.nuevos or self.cambiados or self.eliminados)


def validar_nombre_base(base: str) -> None:
    """Comprueba que el nombre de la base sea un identificador simple.

    Args:
        base: nombre de la base.

    Raises:
        ValueError: si el nombre tiene caracteres fuera de letras, dígitos y guion bajo.
    """
    if not PATRON_NOMBRE_BASE.fullmatch(base):
        raise ValueError(f"Nombre de base inválido: {base!r}")


def listar_archivos_ddl(carpeta: Path) -> list[Path]:
    """Devuelve los archivos ``.sql`` de la carpeta en el orden de su número.

    Args:
        carpeta: carpeta del DDL.

    Returns:
        Las rutas, ordenadas por número.

    Raises:
        ValueError: si un archivo no sigue ``NNN_nombre.sql``, si dos comparten número o si la
            carpeta no tiene archivos.
    """
    archivos_por_numero: dict[str, Path] = {}
    for ruta in carpeta.glob("*.sql"):
        coincidencia = PATRON_ARCHIVO_DDL.fullmatch(ruta.name)
        if coincidencia is None:
            raise ValueError(f"Nombre de archivo DDL inválido en {carpeta}: {ruta.name}")
        numero = coincidencia["numero"]
        if numero in archivos_por_numero:
            raise ValueError(
                f"Número de DDL repetido en {carpeta}: {archivos_por_numero[numero].name} "
                f"y {ruta.name}"
            )
        archivos_por_numero[numero] = ruta
    if not archivos_por_numero:
        raise ValueError(f"Carpeta DDL sin archivos .sql: {carpeta}")
    return [archivos_por_numero[numero] for numero in sorted(archivos_por_numero)]


def partir_en_lotes(texto: str) -> list[str]:
    """Parte un script en lotes por las líneas ``GO``, como sqlcmd y SSMS.

    Args:
        texto: contenido del script.

    Returns:
        Los lotes no vacíos, en orden.
    """
    return [lote.strip() for lote in PATRON_SEPARADOR_LOTE.split(texto) if lote.strip()]


def ejecutar_lote(cursor: pyodbc.Cursor, lote: str, *parametros: object) -> None:
    """Ejecuta un lote y recorre todos sus resultados.

    Args:
        cursor: cursor de la conexión.
        lote: texto del lote.
        *parametros: valores de los ``?`` del lote, en orden.

    Raises:
        pyodbc.Error: si alguna sentencia del lote falla.
    """
    cursor.execute(lote, *parametros)
    # pyodbc levanta el error de una sentencia posterior a la primera recién al avanzar a su
    # resultado: sin este recorrido, la falla pasa en silencio.
    while cursor.nextset():
        pass


def asegurar_base(configuracion: ConfiguracionDw, base: str) -> bool:
    """Crea la base si falta y comprueba su collation si ya existe.

    Args:
        configuracion: datos del almacén.
        base: nombre de la base, ya validado.

    Returns:
        True si la base se creó en esta corrida.

    Raises:
        RuntimeError: si la base existe con otra collation.
        pyodbc.Error: si el servidor rechaza la operación.
    """
    with closing(conectar(configuracion, BASE_SERVIDOR, autocommit=True)) as conexion:
        cursor = conexion.cursor()
        collation_actual = cursor.execute(SQL_COLLATION_BASE, base).fetchval()
        if collation_actual is None:
            ejecutar_lote(cursor, SQL_CREAR_BASE, base, COLLATION_ALMACEN)
            return True
    if collation_actual != COLLATION_ALMACEN:
        raise RuntimeError(
            f"La base {base} existe con collation {collation_actual} y el almacén usa "
            f"{COLLATION_ALMACEN}: se detiene el despliegue"
        )
    return False


def consultar_huella(cursor: pyodbc.Cursor, ruta_consulta: Path) -> Huella:
    """Corre una consulta de huella y la devuelve como diccionario.

    Args:
        cursor: cursor de la conexión a la base.
        ruta_consulta: archivo con la consulta; devuelve Tipo, Objeto y Detalle.

    Returns:
        El detalle de cada objeto, por (tipo, objeto).
    """
    filas = cursor.execute(ruta_consulta.read_text(encoding="utf-8")).fetchall()
    return {(fila.Tipo, fila.Objeto): fila.Detalle for fila in filas}


def leer_huella(conexion: pyodbc.Connection) -> Huella:
    """Lee la huella del catálogo y, si ya existen las tablas de cfg, la de las semillas.

    Args:
        conexion: conexión a la base del almacén.

    Returns:
        La huella completa.
    """
    cursor = conexion.cursor()
    huella = consultar_huella(cursor, RUTA_HUELLA_CATALOGO)
    if cursor.execute(SQL_EXISTEN_SEMILLAS).fetchval() == 1:
        huella |= consultar_huella(cursor, RUTA_HUELLA_SEMILLAS)
    # La lectura abre una transacción implícita: se cierra para que el DDL empiece limpio.
    conexion.commit()
    return huella


def comparar_huellas(antes: Huella, despues: Huella) -> DiferenciaHuella:
    """Compara dos huellas objeto por objeto.

    Args:
        antes: huella previa al despliegue.
        despues: huella posterior.

    Returns:
        Los objetos nuevos, cambiados y eliminados, ordenados.
    """

    def describir(claves: set[tuple[str, str]]) -> tuple[str, ...]:
        return tuple(f"{tipo} {objeto}" for tipo, objeto in sorted(claves))

    comunes = antes.keys() & despues.keys()
    return DiferenciaHuella(
        nuevos=describir(despues.keys() - antes.keys()),
        cambiados=describir({clave for clave in comunes if antes[clave] != despues[clave]}),
        eliminados=describir(antes.keys() - despues.keys()),
    )


def aplicar_archivo(conexion: pyodbc.Connection, ruta: Path) -> int:
    """Aplica un archivo DDL en una sola transacción.

    Args:
        conexion: conexión a la base, sin autocommit.
        ruta: archivo DDL.

    Returns:
        La cantidad de lotes aplicados.

    Raises:
        RuntimeError: si un lote falla; el archivo entero se revierte.
    """
    lotes = partir_en_lotes(ruta.read_text(encoding="utf-8"))
    cursor = conexion.cursor()
    for numero_lote, lote in enumerate(lotes, start=1):
        try:
            ejecutar_lote(cursor, lote)
        except pyodbc.Error as error:
            conexion.rollback()
            raise RuntimeError(
                f"No se pudo aplicar {ruta.name}, lote {numero_lote}: {error}"
            ) from error
    conexion.commit()
    return len(lotes)


def desplegar(
    configuracion: ConfiguracionDw, base: str, carpeta_ddl: Path = CARPETA_DDL
) -> DiferenciaHuella:
    """Crea la base si falta, aplica el DDL en orden y compara la huella de antes y después.

    Args:
        configuracion: datos del almacén.
        base: base destino.
        carpeta_ddl: carpeta con los archivos ``NNN_nombre.sql``.

    Returns:
        Lo que cambió en la huella.

    Raises:
        ValueError: si el nombre de la base o de un archivo es inválido.
        RuntimeError: si la collation no coincide o un archivo falla.
        pyodbc.Error: si el servidor no responde.
    """
    validar_nombre_base(base)
    archivos = listar_archivos_ddl(carpeta_ddl)
    if asegurar_base(configuracion, base):
        logger.info(
            "Creada la base %s con collation %s",
            describir_conexion(configuracion, base),
            COLLATION_ALMACEN,
        )
    with closing(conectar(configuracion, base)) as conexion:
        antes = leer_huella(conexion)
        for ruta in archivos:
            cantidad_lotes = aplicar_archivo(conexion, ruta)
            logger.info("Aplicado %s, lotes: %d", ruta.name, cantidad_lotes)
        despues = leer_huella(conexion)
    return comparar_huellas(antes, despues)


def registrar_diferencia(diferencia: DiferenciaHuella) -> None:
    """Escribe en el log el resumen de la huella y cada objeto cambiado o eliminado.

    Args:
        diferencia: resultado de comparar las huellas.
    """
    if not diferencia.hay_cambios:
        logger.info("Sin cambios en la huella del almacén")
        return
    logger.info(
        "Huella: %d nuevos, %d cambiados, %d eliminados",
        len(diferencia.nuevos),
        len(diferencia.cambiados),
        len(diferencia.eliminados),
    )
    for objeto in diferencia.nuevos:
        logger.debug("Nuevo %s", objeto)
    for objeto in diferencia.cambiados:
        logger.info("Cambiado %s", objeto)
    for objeto in diferencia.eliminados:
        logger.info("Eliminado %s", objeto)


def main(argumentos: list[str] | None = None) -> int:
    """Punto de entrada: despliega y devuelve el código de salida.

    Args:
        argumentos: argumentos de la línea de comandos; por defecto, los del proceso.

    Returns:
        0 si despliega, 1 si se exigió no tener cambios y los hubo, 2 si el despliegue falla.
    """
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", help="base destino; por defecto, DWH_BASE")
    parser.add_argument(
        "--exigir-sin-cambios",
        action="store_true",
        help="sale con 1 si la huella cambió (comprueba que el despliegue sea reejecutable)",
    )
    opciones = parser.parse_args(argumentos)

    cargar_entorno()
    try:
        configuracion = leer_configuracion_dw()
        base = opciones.base or configuracion.base
        diferencia = desplegar(configuracion, base)
    except (pyodbc.Error, RuntimeError, ValueError) as error:
        logger.error("No se pudo desplegar el almacén: %s", error)
        return CODIGO_SALIDA_ERROR

    registrar_diferencia(diferencia)
    if opciones.exigir_sin_cambios and diferencia.hay_cambios:
        logger.error("La huella cambió y se pidió --exigir-sin-cambios")
        return CODIGO_SALIDA_CAMBIOS
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
