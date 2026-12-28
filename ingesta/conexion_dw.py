"""Abre conexiones al almacén SQL Server con la configuración del entorno.

Entradas  : las variables ``DWH_SERVIDOR``, ``DWH_PUERTO``, ``DWH_BASE``, ``DWH_USUARIO``,
            ``DWH_PASSWORD``, ``DWH_DRIVER`` y ``DWH_CONFIAR_CERTIFICADO`` (ver ``.env.example``),
            del proceso o del ``.env`` de la raíz del repo.
Salidas   : un objeto ``ConfiguracionDw`` inmutable y conexiones ``pyodbc`` a la base pedida.
"""

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

import pyodbc
from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parents[1]
CLAVES_OBLIGATORIAS = (
    "DWH_SERVIDOR", "DWH_PUERTO", "DWH_BASE", "DWH_USUARIO", "DWH_PASSWORD", "DWH_DRIVER",
)  # fmt: skip
VALOR_BANDERA_ACTIVA = "1"
TIEMPO_LIMITE_CONEXION_SEGUNDOS = 15

# El pool de unixODBC entrega la conexión con la transacción de su uso anterior abierta
# (@@TRANCOUNT 1 aun en autocommit, con el driver 18 en Linux): cada conexión se abre nueva.
pyodbc.pooling = False


@dataclass(frozen=True)
class ConfiguracionDw:
    """Datos para conectarse al almacén.

    Attributes:
        servidor: nombre o IP del servidor.
        puerto: puerto TCP del servidor.
        base: base del almacén.
        usuario: login de SQL Server.
        contrasena: contraseña del login; no sale en ``repr`` ni en el log.
        driver: nombre del driver ODBC instalado.
        confiar_certificado: True acepta un certificado autofirmado (contenedor y CI).
    """

    servidor: str
    puerto: int
    base: str
    usuario: str
    contrasena: str = field(repr=False)
    driver: str
    confiar_certificado: bool


def cargar_entorno() -> None:
    """Carga el ``.env`` de la raíz sin pisar las variables que el proceso ya tiene."""
    load_dotenv(RAIZ / ".env", override=False)


def leer_configuracion_dw(entorno: Mapping[str, str] = os.environ) -> ConfiguracionDw:
    """Arma la configuración del almacén desde las variables de entorno.

    Args:
        entorno: variables a leer; por defecto, las del proceso.

    Returns:
        La configuración.

    Raises:
        RuntimeError: si falta una clave obligatoria.
        ValueError: si ``DWH_PUERTO`` no es un entero.
    """
    faltantes = [clave for clave in CLAVES_OBLIGATORIAS if not entorno.get(clave)]
    if faltantes:
        raise RuntimeError(
            f"No se pudo leer {', '.join(faltantes)}: falta en el entorno y en .env "
            "(ver .env.example)"
        )
    texto_puerto = entorno["DWH_PUERTO"]
    if not texto_puerto.isdigit():
        raise ValueError(f"DWH_PUERTO inválido: {texto_puerto}")
    return ConfiguracionDw(
        servidor=entorno["DWH_SERVIDOR"],
        puerto=int(texto_puerto),
        base=entorno["DWH_BASE"],
        usuario=entorno["DWH_USUARIO"],
        contrasena=entorno["DWH_PASSWORD"],
        driver=entorno["DWH_DRIVER"],
        confiar_certificado=entorno.get("DWH_CONFIAR_CERTIFICADO", "") == VALOR_BANDERA_ACTIVA,
    )


def escapar_valor_odbc(valor: str) -> str:
    """Encierra un valor entre llaves para la cadena ODBC, duplicando las llaves de cierre.

    Args:
        valor: valor del atributo.

    Returns:
        El valor listo para la cadena; un ``;`` o un ``=`` dentro de él ya no la rompe.
    """
    return "{" + valor.replace("}", "}}") + "}"


def armar_cadena_conexion(configuracion: ConfiguracionDw, base: str) -> str:
    """Arma la cadena de conexión ODBC a una base del servidor.

    Args:
        configuracion: datos del almacén.
        base: base a la que se conecta (``master`` para crear el almacén).

    Returns:
        La cadena, con la contraseña: no se escribe en el log.
    """
    atributos = {
        "DRIVER": escapar_valor_odbc(configuracion.driver),
        "SERVER": escapar_valor_odbc(f"{configuracion.servidor},{configuracion.puerto}"),
        "DATABASE": escapar_valor_odbc(base),
        "UID": escapar_valor_odbc(configuracion.usuario),
        "PWD": escapar_valor_odbc(configuracion.contrasena),
        "Encrypt": "yes",
        "TrustServerCertificate": "yes" if configuracion.confiar_certificado else "no",
    }
    return ";".join(f"{nombre}={valor}" for nombre, valor in atributos.items())


def describir_conexion(configuracion: ConfiguracionDw, base: str) -> str:
    """Describe la conexión para el log, sin la contraseña.

    Args:
        configuracion: datos del almacén.
        base: base de la conexión.

    Returns:
        Texto con servidor, puerto, base y usuario.
    """
    return f"{configuracion.servidor},{configuracion.puerto}/{base} como {configuracion.usuario}"


def conectar(
    configuracion: ConfiguracionDw, base: str, autocommit: bool = False
) -> pyodbc.Connection:
    """Abre una conexión a una base del almacén.

    Args:
        configuracion: datos del almacén.
        base: base a la que se conecta.
        autocommit: True para sentencias que no admiten transacción (``CREATE DATABASE``).

    Returns:
        La conexión abierta.

    Raises:
        pyodbc.Error: si el servidor no responde o rechaza el login.
    """
    return pyodbc.connect(
        armar_cadena_conexion(configuracion, base),
        autocommit=autocommit,
        timeout=TIEMPO_LIMITE_CONEXION_SEGUNDOS,
    )
