"""Exporta gold y su cuarentena como un producto de datos versionado, para otros proyectos.

Entradas  : una base del almacén (``DWH_*`` del ``.env``; ``--base`` elige otra) con CC01 en 0
            en su último lote publicado, medida sobre el log completo; las consultas
            ``herramientas/sql/gate_cifra.sql``, ``exportar_columnas.sql`` y
            ``prototipo_cifras.sql``; el commit de git, con el árbol sin cambios.
Salidas   : en ``--destino``, un Parquet por tabla del producto, con una fila por fila de su objeto
            de gold, ordenadas por clave, y ``manifiesto.json`` con versión, commit, fecha, y por
            tabla archivo, sha256, filas y esquema, más las 9 cifras de control. Código de salida
            1 si CC01 no cuadra o el árbol de git tiene cambios.
Ejecución : ``.venv/Scripts/python -m herramientas.exportar_gold --version gold-v1 --destino
            <carpeta>``; solo lee la base y reescribe sus archivos en el destino: es reejecutable.
"""

import argparse
import hashlib
import json
import logging
import subprocess
import sys
from collections.abc import Sequence
from contextlib import closing
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, NamedTuple

import pyarrow as pa
import pyarrow.parquet as pq
import pyodbc

from ingesta.conexion_dw import cargar_entorno, conectar, leer_configuracion_dw

RAIZ = Path(__file__).resolve().parent.parent
CARPETA_SQL = Path(__file__).resolve().parent / "sql"
ESQUEMA_ORIGEN = "gold"
NOMBRE_MANIFIESTO = "manifiesto.json"
NOMBRE_PRODUCTO = "itsm-analytics-e2e/gold"
RESULTADO_OK = "OK"
# zstd comprime mejor que snappy y lo leen pyarrow, DuckDB y Spark sin extensiones.
COMPRESION_PARQUET = "zstd"
TAMANO_BLOQUE_HASH_BYTES = 1024 * 1024
ATRIBUCION_DATOS = {
    "fuente": "Incident management process enriched event log, UCI Machine Learning Repository",
    "autores": "Amaral, C., Fantinato, M., & Peres, S. (2018)",
    "doi": "https://doi.org/10.24432/C57S4H",
    "licencia": "CC BY 4.0",
}
# Unidad de un DATETIME2 en Parquet según sus decimales de segundo; Parquet no tiene segundos y
# guardaría uno sin decimales en milisegundos, distinto del tipo que declara el manifiesto.
UNIDADES_TIEMPO = ((3, "ms"), (6, "us"))

logger = logging.getLogger(__name__)


class TablaProducto(NamedTuple):
    """Tabla del producto y el objeto de gold del que sale.

    Attributes:
        nombre: nombre de la tabla en el producto y de su Parquet.
        objeto: tabla o vista de gold.
        clave: columnas que ordenan las filas; con ellas dos exportaciones dan los mismos bytes.
    """

    nombre: str
    objeto: str
    clave: tuple[str, ...]


class ColumnaOrigen(NamedTuple):
    """Columna de un objeto de gold, como la describe ``exportar_columnas.sql``."""

    nombre_objeto: str
    nombre_columna: str
    tipo_dato: str
    precision: int | None
    escala: int | None
    precision_fecha: int | None
    es_nulable: bool


# Las 7 dimensiones y los 2 hechos de la estrella, más la cuarentena: con ella el consumidor
# comprueba los eventos en RAW, que son las transiciones más los eventos en cuarentena (D2 de P3).
TABLAS_PRODUCTO = (
    TablaProducto("dim_fecha", "dim_fecha", ("IdFecha",)),
    TablaProducto("dim_prioridad", "dim_prioridad", ("IdPrioridad",)),
    TablaProducto("dim_categoria", "dim_categoria", ("IdCategoria",)),
    TablaProducto("dim_grupo", "dim_grupo", ("IdGrupo",)),
    TablaProducto("dim_ubicacion", "dim_ubicacion", ("IdUbicacion",)),
    TablaProducto("dim_canal", "dim_canal", ("IdCanal",)),
    TablaProducto("dim_estado", "dim_estado", ("IdEstado",)),
    TablaProducto("hecho_incidente", "hecho_incidente", ("NumeroIncidente",)),
    TablaProducto("hecho_transicion", "hecho_transicion", ("IdEvento",)),
    TablaProducto("calidad_cuarentena", "vw_calidad_cuarentena", ("IdEvento", "IdRegla")),
)
TIPOS_FIJOS = {
    "bigint": pa.int64(),
    "int": pa.int32(),
    "smallint": pa.int16(),
    "tinyint": pa.uint8(),
    "bit": pa.bool_(),
    "date": pa.date32(),
    "char": pa.string(),
    "varchar": pa.string(),
    "nvarchar": pa.string(),
}


class ProductoInvalidoError(Exception):
    """La base o el repo no están en condiciones de publicar el producto."""


# Validación previa


def exigir_cifra_cuadrada(lectura: pyodbc.Row | None, base: str) -> str:
    """Exige CC01 en 0 en el último lote publicado, medida con el reloj en el final del log.

    Args:
        lectura: la fila de ``gate_cifra.sql``; None si la base no tiene lotes publicados.
        base: base leída, para el mensaje.

    Returns:
        El detalle de CC01 del lote.

    Raises:
        ProductoInvalidoError: si no hay lote, falta CC01, el reloj no llegó a la vigencia de las
            cifras o CC01 no está en 0.
    """
    if lectura is None:
        raise ProductoInvalidoError(f"{base} no tiene lotes publicados")
    if lectura.Resultado is None:
        raise ProductoInvalidoError(f"El lote {lectura.IdLote} de {base} no registró CC01")
    if lectura.RelojApi is None or lectura.RelojApi < lectura.RelojCifras:
        raise ProductoInvalidoError(
            f"El lote {lectura.IdLote} de {base} no llegó al final del log: no midió las 9 cifras"
        )
    if lectura.Resultado != RESULTADO_OK or lectura.Valor != 0:
        raise ProductoInvalidoError(
            f"CC01 {lectura.Resultado} con {lectura.Valor} diferencias en el lote "
            f"{lectura.IdLote} de {base}: {lectura.Detalle}"
        )
    return f"Lote {lectura.IdLote}: CC01 en 0, {lectura.Detalle}"


def leer_commit() -> str:
    """Lee el commit de HEAD y exige el árbol sin cambios, para que el manifiesto lo identifique.

    Returns:
        El hash completo de HEAD.

    Raises:
        ProductoInvalidoError: si el árbol tiene cambios sin commit.
    """
    cambios = subprocess.run(
        ["git", "status", "--porcelain"], cwd=RAIZ, capture_output=True, text=True, check=True
    ).stdout
    if cambios.strip():
        raise ProductoInvalidoError(
            "El árbol de git tiene cambios: el commit no describe el código"
        )
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=RAIZ, capture_output=True, text=True, check=True
    ).stdout.strip()


# Esquema


def convertir_tipo(columna: ColumnaOrigen) -> pa.DataType:
    """Traduce el tipo SQL de una columna al tipo Arrow que la guarda sin perder precisión.

    Args:
        columna: columna de gold.

    Returns:
        El tipo Arrow.

    Raises:
        ProductoInvalidoError: si el tipo SQL no tiene traducción declarada.
    """
    if columna.tipo_dato in TIPOS_FIJOS:
        return TIPOS_FIJOS[columna.tipo_dato]
    if columna.tipo_dato == "decimal":
        return pa.decimal128(columna.precision, columna.escala)
    if columna.tipo_dato == "datetime2":
        for decimales, unidad in UNIDADES_TIEMPO:
            if columna.precision_fecha <= decimales:
                return pa.timestamp(unidad)
        return pa.timestamp("ns")
    raise ProductoInvalidoError(
        f"Tipo inválido en {columna.nombre_objeto}.{columna.nombre_columna}: {columna.tipo_dato}"
    )


def leer_columnas(conexion: pyodbc.Connection) -> dict[str, list[ColumnaOrigen]]:
    """Lee las columnas de gold agrupadas por objeto.

    Args:
        conexion: conexión abierta a la base.

    Returns:
        Por nombre de objeto, sus columnas en orden.
    """
    texto = (CARPETA_SQL / "exportar_columnas.sql").read_text(encoding="utf-8")
    columnas: dict[str, list[ColumnaOrigen]] = {}
    for fila in conexion.execute(texto).fetchall():
        columna = ColumnaOrigen(*fila)
        columnas.setdefault(columna.nombre_objeto, []).append(columna)
    return columnas


def armar_esquema(columnas: Sequence[ColumnaOrigen]) -> pa.Schema:
    """Arma el esquema Arrow de un objeto, con la nulabilidad del almacén.

    Args:
        columnas: columnas del objeto, en orden.

    Returns:
        El esquema.
    """
    return pa.schema(
        [
            pa.field(columna.nombre_columna, convertir_tipo(columna), nullable=columna.es_nulable)
            for columna in columnas
        ]
    )


def describir_esquema(esquema: pa.Schema) -> list[dict[str, Any]]:
    """Describe un esquema para el manifiesto.

    Args:
        esquema: esquema Arrow de una tabla.

    Returns:
        Una entrada por columna con nombre, tipo Arrow y si admite nulos.
    """
    return [
        {"nombre": campo.name, "tipo": str(campo.type), "nulable": campo.nullable}
        for campo in esquema
    ]


# Lectura y escritura


def citar(identificador: str) -> str:
    """Encierra un identificador entre corchetes, duplicando el corchete de cierre.

    Args:
        identificador: nombre de esquema, objeto o columna.

    Returns:
        El identificador listo para T-SQL.
    """
    return "[" + identificador.replace("]", "]]") + "]"


def leer_tabla(
    conexion: pyodbc.Connection, tabla: TablaProducto, columnas: Sequence[ColumnaOrigen]
) -> pa.Table:
    """Lee un objeto de gold completo, ordenado por su clave, con su esquema declarado.

    Args:
        conexion: conexión abierta a la base.
        tabla: tabla del producto.
        columnas: columnas del objeto, en orden.

    Returns:
        La tabla Arrow.
    """
    esquema = armar_esquema(columnas)
    lista_columnas = ", ".join(citar(campo.name) for campo in esquema)
    orden = ", ".join(citar(nombre) for nombre in tabla.clave)
    # Los identificadores salen de TABLAS_PRODUCTO y del catálogo del almacén, nunca de la entrada.
    consulta = (
        f"SELECT {lista_columnas} FROM {citar(ESQUEMA_ORIGEN)}.{citar(tabla.objeto)} "  # noqa: S608
        f"ORDER BY {orden};"
    )
    filas = conexion.execute(consulta).fetchall()
    valores_por_columna = list(zip(*filas, strict=True)) if filas else [()] * len(esquema)
    return pa.Table.from_arrays(
        [
            pa.array(valores, type=campo.type)
            for valores, campo in zip(valores_por_columna, esquema, strict=True)
        ],
        schema=esquema,
    )


def calcular_sha256(ruta: Path) -> str:
    """Calcula el sha256 de un archivo por bloques.

    Args:
        ruta: archivo.

    Returns:
        El hash en hexadecimal.
    """
    resumen = hashlib.sha256()
    with ruta.open("rb") as archivo:
        while bloque := archivo.read(TAMANO_BLOQUE_HASH_BYTES):
            resumen.update(bloque)
    return resumen.hexdigest()


def convertir_cifra(valor: Decimal) -> int | float:
    """Convierte una cifra de control a número JSON: entero si no tiene decimales.

    Args:
        valor: ``ValorEsperado`` de ``cfg.cifra_control``.

    Returns:
        El número.
    """
    return int(valor) if valor == valor.to_integral_value() else float(valor)


def leer_cifras(conexion: pyodbc.Connection) -> list[dict[str, Any]]:
    """Lee las cifras de control que el consumidor debe reproducir.

    Args:
        conexion: conexión abierta a la base.

    Returns:
        Una entrada por cifra con código, nombre y valor.
    """
    texto = (CARPETA_SQL / "prototipo_cifras.sql").read_text(encoding="utf-8")
    return [
        {"codigo": codigo, "nombre": nombre, "valor": convertir_cifra(valor)}
        for codigo, nombre, valor in conexion.execute(texto).fetchall()
    ]


def exportar(
    conexion: pyodbc.Connection, base: str, destino: Path, version: str, commit: str
) -> dict[str, Any]:
    """Valida la base, escribe un Parquet por tabla del producto y su manifiesto.

    Args:
        conexion: conexión abierta a la base.
        base: nombre de la base, para los mensajes.
        destino: carpeta de salida; se crea si no existe.
        version: versión del producto, como ``gold-v1``.
        commit: commit del código que produjo gold.

    Returns:
        El manifiesto escrito.

    Raises:
        ProductoInvalidoError: si CC01 no cuadra o falta un objeto de gold; en ese caso no
            escribe nada.
    """
    consulta_cifra = (CARPETA_SQL / "gate_cifra.sql").read_text(encoding="utf-8")
    logger.info(exigir_cifra_cuadrada(conexion.execute(consulta_cifra).fetchone(), base))
    columnas = leer_columnas(conexion)
    faltantes = [tabla.objeto for tabla in TABLAS_PRODUCTO if tabla.objeto not in columnas]
    if faltantes:
        raise ProductoInvalidoError(f"Faltan en gold de {base}: {', '.join(faltantes)}")

    destino.mkdir(parents=True, exist_ok=True)
    entradas = []
    for tabla in TABLAS_PRODUCTO:
        datos = leer_tabla(conexion, tabla, columnas[tabla.objeto])
        ruta = destino / f"{tabla.nombre}.parquet"
        pq.write_table(datos, ruta, compression=COMPRESION_PARQUET)
        entradas.append(
            {
                "nombre": tabla.nombre,
                "archivo": ruta.name,
                "sha256": calcular_sha256(ruta),
                "filas": datos.num_rows,
                "esquema": describir_esquema(datos.schema),
            }
        )
        logger.info("Exportadas %d filas de %s", datos.num_rows, tabla.nombre)

    manifiesto = {
        "producto": NOMBRE_PRODUCTO,
        "version": version,
        "commit": commit,
        "fecha_exportacion": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "datos": ATRIBUCION_DATOS,
        "tablas": entradas,
        "cifras_control": leer_cifras(conexion),
    }
    texto = json.dumps(manifiesto, ensure_ascii=False, indent=2) + "\n"
    # newline vacío no traduce los saltos: el archivo queda en LF también en Windows.
    (destino / NOMBRE_MANIFIESTO).write_text(texto, encoding="utf-8", newline="")
    return manifiesto


def main(argumentos: list[str] | None = None) -> int:
    """Lee los argumentos, exporta el producto y registra el resultado.

    Args:
        argumentos: argumentos de la línea de comandos; None, los del proceso.

    Returns:
        0 si el producto quedó escrito; 1 si la base o el repo no lo permiten.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--version", required=True, help="versión del producto, como gold-v1")
    parser.add_argument("--destino", type=Path, required=True, help="carpeta de salida")
    parser.add_argument("--base", help="base del almacén; por defecto, DWH_BASE")
    opciones = parser.parse_args(argumentos)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cargar_entorno()

    configuracion = leer_configuracion_dw()
    base = opciones.base or configuracion.base
    try:
        commit = leer_commit()
        with closing(conectar(configuracion, base)) as conexion:
            manifiesto = exportar(conexion, base, opciones.destino, opciones.version, commit)
    except ProductoInvalidoError as error:
        logger.error("No se pudo exportar %s: %s", opciones.version, error)
        return 1
    logger.info(
        "Exportadas %d tablas de %s en %s, commit %s",
        len(manifiesto["tablas"]),
        opciones.version,
        opciones.destino,
        commit[:7],
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
