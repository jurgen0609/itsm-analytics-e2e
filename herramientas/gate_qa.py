"""Da el veredicto GO o NO-GO del repo, capa por capa, en local y en el CI.

Entradas  : el repo (código, ``dw/``, ``docs/`` y lo versionado en git); las variables ``DWH_*``,
            ``API_ITSM_URL`` y ``API_ITSM_KEY`` para las capas que usan el almacén y la API (que
            tiene que estar en modo administración); en local, las rutas ``GATE_*`` de
            ``.env.example`` (linters propios, lista negra, Tabular Editor 2 y sus reglas);
            ``gitleaks`` en el PATH.
Salidas   : un resultado por capa (ok, falla o no_aplica); con ``--carpeta``, un
            ``resultado-<capa>.json`` por capa; en local con todas las capas, ``docs/qa/gate.md``;
            con ``--consolidar``, el reporte en Markdown (al ``--resumen`` o a la salida estándar).
Ejecución : ``.venv/Scripts/python -m herramientas.gate_qa`` corre todo en local;
            ``--capa estilo --modo ci --carpeta qa`` corre una capa en un job del CI;
            ``--consolidar qa --resumen "$GITHUB_STEP_SUMMARY"`` da el veredicto del CI.
            ``--nivel rapido`` simula con un paso largo, para cada push de un pull request;
            ``completo``, el valor por defecto, es el que habilita el pase a producción. Con
            ``--sin-pipeline``, el consolidado rápido no exige las capas del almacén (ADR 0017).
            Sale con 0 si es GO y con 1 si es NO-GO. Las capas reglas_frena e integracion
            recrean la base ``itsm_dw_gate``; no tocan la de ``DWH_BASE``.
"""

import argparse
import json
import logging
import os
import posixpath
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from contextlib import closing
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from functools import cache, partial
from pathlib import Path, PurePosixPath
from typing import Any, NamedTuple
from urllib.parse import unquote

import httpx2
import pyodbc
from jsonschema.validators import validator_for
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT7

from herramientas.cuadre_modelo import CuadreInvalidoError, evaluar_repo
from ingesta.conexion_dw import cargar_entorno, conectar, leer_configuracion_dw

RAIZ = Path(__file__).resolve().parents[1]
CARPETA_SQL = Path(__file__).resolve().parent / "sql"
RUTA_REPORTE_LOCAL = RAIZ / "docs" / "qa" / "gate.md"
RUTA_REPORTE_RELATIVA = "docs/qa/gate.md"
BASE_SERVIDOR = "master"
BASE_GATE = "itsm_dw_gate"
SQL_BORRAR_BASE_GATE = f"""
IF DB_ID(N'{BASE_GATE}') IS NOT NULL
BEGIN
    ALTER DATABASE {BASE_GATE} SET SINGLE_USER WITH ROLLBACK IMMEDIATE;
    DROP DATABASE {BASE_GATE};
END;
"""
NIVEL_RAPIDO = "rapido"
NIVEL_COMPLETO = "completo"
# Simulación del log completo: el último paso llega al final del log, donde CC01 exige las 9
# cifras de la sección 8 de la spec. El paso cambia con el nivel: semanal (52 lotes) en el
# completo y de 30 días (13 lotes) en el rápido, que alcanza para ejercitar el incremental.
INICIO_SIMULACION = "2016-02-29"
FINAL_SIMULACION = "2017-02-19"
PASOS_SIMULACION = {NIVEL_RAPIDO: "30d", NIVEL_COMPLETO: "7d"}

CAPAS = (
    "estilo", "unitarias", "integracion", "reglas_frena", "cifra_control",
    "cuadre_modelo", "reporte", "seguridad", "documentacion", "propios", "bpa",
)  # fmt: skip
CAPA_SIMULACION = "reglas_frena"
# Capas que levantan SQL Server y la API: el nivel rápido las omite si el cambio no los toca.
CAPAS_ALMACEN = ("integracion", CAPA_SIMULACION, "cifra_control")
MOTIVO_SIN_PIPELINE = "Nivel rápido: el cambio no toca el pipeline"
MODO_LOCAL = "local"
MODO_CI = "ci"
ESTADO_OK = "ok"
ESTADO_FALLA = "falla"
ESTADO_NO_APLICA = "no_aplica"
ETIQUETAS_ESTADO = {ESTADO_OK: "OK", ESTADO_FALLA: "FALLA", ESTADO_NO_APLICA: "no aplica"}
ESTADO_LOTE_PUBLICADO = "publicado"
RESULTADO_FRENA = "FRENA"
RESULTADO_OK = "OK"

DOCUMENTOS_OBLIGATORIOS = (
    "README.md", "LICENSE", "docs/spec.md", "docs/plan.md", "docs/arquitectura.md",
    "docs/diccionario-datos.md",
)  # fmt: skip
PATRON_ADR = re.compile(r"^docs/adr/\d{4}-[a-z0-9-]+\.md$")
SECCIONES_ADR = ("Contexto", "Decisión", "Alternativas", "Consecuencias")
RUTA_INDICE_ADR = "docs/adr/README.md"
EXTENSION_MARKDOWN = ".md"
# Destino de un enlace o imagen de Markdown, con título opcional entre comillas.
PATRON_ENLACE = re.compile(r"\]\((?P<destino>[^)\s]+)(?:\s+\"[^\"]*\")?\)")
PATRON_CODIGO_EN_LINEA = re.compile(r"`[^`]*`")
# Un destino con esquema (https:, mailto:) sale del repo y no se revisa.
PATRON_ESQUEMA_URL = re.compile(r"^[a-z][a-z0-9+.-]*:", re.IGNORECASE)
MARCA_BLOQUE_CODIGO = "```"
# Por su código: el propio archivo tampoco puede contenerlos.
CARACTERES_PROHIBIDOS = {chr(0xB7): "punto medio", chr(0x2014): "raya larga"}
EXTENSIONES_PROPIOS = {".py", ".sql"}
NOMBRES_PROPIOS = {".env.example"}
CLAVE_VERIFICAR = "GATE_VERIFICAR_RUTA"
CLAVE_LISTA_NEGRA = "GATE_LISTA_NEGRA_RUTA"
CLAVE_PBIR_LINT = "GATE_PBIR_LINT_RUTA"
CLAVE_TABULAR_EDITOR = "GATE_TABULAR_EDITOR_RUTA"
CLAVE_BPA_REGLAS = "GATE_BPA_REGLAS_RUTA"
# Tabular Editor 2 sale con 0 aunque no cargue el modelo: la marca prueba que el BPA corrió.
MARCA_BPA_CORRIO = "Running Best Practice Analyzer"
MARCA_BPA_ERROR_CARGA = "Error loading"
MARCA_BPA_HALLAZGO = "violates"
PATRON_HALLAZGO_BPA = re.compile(r'^(?P<objeto>.+?) violates rule "(?P<regla>[^"]+)"$')
PATRON_MEDIDA_BPA = re.compile(r"^Measure \[(?P<nombre>[^\]]+)\]$")
# La regla marca toda medida oculta que ninguna otra medida referencia, aunque la use un visual.
REGLA_MEDIDAS_SIN_USO = "[Maintenance] Remove unnecessary measures"
CARPETA_REPORTE = RAIZ / "reporte"
# Archivos del PBIP que declaran su esquema en $schema; .pbi/ es caché local de Desktop.
EXTENSIONES_PBIR = {".json", ".pbir", ".pbip", ".platform"}
CARPETA_CACHE_PBIP = ".pbi"
TIEMPO_LIMITE_ESQUEMA_SEGUNDOS = 30
HTTP_NO_ENCONTRADO = 404
# Versión de un esquema de Microsoft en su URL: .../<mayor>.<menor>.<parche>/schema*.json.
PATRON_VERSION_ESQUEMA = re.compile(r"/(\d+)\.(\d+)\.\d+/(schema[^/]*\.json)$")
ERRORES_POR_ARCHIVO = 3
# El esquema de temas de Power BI valida visualStyles["*"] con un comodín que acepta cualquier
# objeto y cualquier valor simple: el bloque "*" se valida además copiado en cada tipo de visual.
MARCA_ESQUEMA_TEMA = "reportThemeSchema"
ESTILO_TODOS = "*"
SUFIJO_TEMA_TIPADO = " (bloque * por tipo de visual)"
PATRON_VISUAL_PBIR = "**/*.Report/definition/pages/*/visuals/*/visual.json"
LINEAS_SALIDA = 25
CODIGO_SALIDA_NO_GO = 1

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ResultadoCapa:
    """Resultado de una capa del gate.

    Attributes:
        capa: nombre de la capa, uno de ``CAPAS``.
        estado: ``ok``, ``falla`` o ``no_aplica``.
        detalle: una línea que resume lo medido o la causa de la falla.
        segundos: duración de la capa.
        salida: las últimas líneas de la herramienta que falló; vacío si no falló.
    """

    capa: str
    estado: str
    detalle: str
    segundos: float = 0.0
    salida: str = ""


@dataclass(frozen=True)
class NoAplica:
    """Respuesta de una capa que no corresponde en este modo o en este tramo.

    Attributes:
        motivo: por qué no aplica.
    """

    motivo: str


class CapaFallidaError(Exception):
    """Una capa no pasa: lleva la causa en una línea y la salida que la explica."""

    def __init__(self, detalle: str, salida: str = "") -> None:
        """Guarda la causa y la salida.

        Args:
            detalle: causa en una línea.
            salida: últimas líneas de la herramienta, si hay.
        """
        super().__init__(detalle)
        self.detalle = detalle
        self.salida = salida


class EsquemaNoPublicadoError(CapaFallidaError):
    """La URL de un esquema responde 404: Microsoft todavía no publica esa versión."""


class ValidacionEsquemas(NamedTuple):
    """Resultado de validar los documentos del PBIP contra sus esquemas.

    Attributes:
        problemas: una línea por error, con la ruta del archivo y la del dato.
        sustituciones: por cada esquema no publicado, la versión publicada usada en su lugar.
        avisos: una línea por propiedad que la versión sustituta no conoce.
    """

    problemas: list[str]
    sustituciones: dict[str, str]
    avisos: list[str]


class LecturaCifra(NamedTuple):
    """Fila de ``gate_cifra.sql``: la regla CC01 del último lote publicado."""

    id_lote: int
    reloj_api: datetime | None
    reloj_cifras: datetime | None
    resultado: str | None
    valor: float | None
    detalle: str | None


class HallazgoBpa(NamedTuple):
    """Línea «violates rule» de la salida del Best Practice Analyzer.

    Attributes:
        objeto: tipo y nombre del objeto, como lo escribe Tabular Editor (``Measure [X]``).
        regla: nombre de la regla, con su categoría entre corchetes.
    """

    objeto: str
    regla: str


type Capa = Callable[[str], str | NoAplica]


# Utilidades de proceso y de git


def ultimas_lineas(texto: str, cantidad: int = LINEAS_SALIDA) -> str:
    """Devuelve las últimas líneas no vacías de un texto.

    Args:
        texto: salida de una herramienta.
        cantidad: líneas a conservar.

    Returns:
        Las líneas, unidas por saltos de línea.
    """
    lineas = [linea for linea in texto.splitlines() if linea.strip()]
    return "\n".join(lineas[-cantidad:])


def exigir(comando: Sequence[str], descripcion: str) -> str:
    """Corre un comando desde la raíz del repo y exige que salga con 0.

    Args:
        comando: programa y argumentos.
        descripcion: nombre del paso, para el detalle de la falla.

    Returns:
        La salida estándar y la de errores, juntas.

    Raises:
        CapaFallidaError: si el comando sale con un código distinto de 0.
    """
    # Los procesos hijos de Python escriben en UTF-8 aunque la consola de Windows sea cp1252.
    entorno = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    proceso = subprocess.run(
        list(comando),
        cwd=RAIZ,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=entorno,
        check=False,
    )
    salida = f"{proceso.stdout}\n{proceso.stderr}"
    if proceso.returncode != 0:
        raise CapaFallidaError(
            f"{descripcion}: código de salida {proceso.returncode}", ultimas_lineas(salida)
        )
    return salida


def python_modulo(*argumentos: str) -> list[str]:
    """Arma la línea de comandos que corre un módulo con el mismo intérprete del gate.

    Args:
        *argumentos: módulo y sus argumentos.

    Returns:
        El comando.
    """
    return [sys.executable, "-m", *argumentos]


def listar_versionados() -> list[str]:
    """Lista los archivos que el repo versiona o versionaría: en git y nuevos no ignorados.

    Returns:
        Las rutas relativas a la raíz, con ``/``, de los archivos que existen.
    """
    salida = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=RAIZ,
        capture_output=True,
        check=True,
    ).stdout.decode("utf-8")
    rutas = sorted({ruta for ruta in salida.split("\0") if ruta})
    return [ruta for ruta in rutas if (RAIZ / ruta).is_file()]


def leer_ruta_entorno(clave: str) -> Path:
    """Lee del entorno la ruta de un archivo que el gate local necesita.

    Args:
        clave: variable con la ruta.

    Returns:
        La ruta.

    Raises:
        CapaFallidaError: si la variable falta o no apunta a un archivo; el mensaje no repite
            la ruta, que es de la máquina.
    """
    valor = os.environ.get(clave)
    if not valor:
        raise CapaFallidaError(f"No se pudo leer {clave}: falta en el entorno y en .env")
    ruta = Path(valor).expanduser()
    if not ruta.is_file():
        raise CapaFallidaError(f"{clave} no apunta a un archivo")
    return ruta


def resumir_pytest(salida: str) -> str:
    """Extrae la línea final de pytest y exige que no haya pruebas saltadas.

    Args:
        salida: salida de ``pytest -q``.

    Returns:
        La línea de resumen, como ``218 passed in 89.70s``.

    Raises:
        CapaFallidaError: si alguna prueba se saltó, porque deja una parte sin verificar.
    """
    resumen = next(
        (linea.strip("= ") for linea in reversed(salida.splitlines()) if " passed" in linea),
        "sin resumen de pytest",
    )
    if "skipped" in resumen:
        raise CapaFallidaError(f"pytest saltó pruebas: {resumen}", ultimas_lineas(salida))
    return resumen


def borrar_base_gate() -> None:
    """Borra la base del gate si existe, para que la capa empiece de una base vacía."""
    configuracion = leer_configuracion_dw()
    with closing(conectar(configuracion, BASE_SERVIDOR, autocommit=True)) as conexion:
        conexion.execute(SQL_BORRAR_BASE_GATE)


def consultar(conexion: pyodbc.Connection, nombre_consulta: str) -> list[tuple]:
    """Corre una consulta de ``herramientas/sql/`` y devuelve sus filas.

    Args:
        conexion: conexión abierta a la base del gate.
        nombre_consulta: archivo de la consulta, como ``gate_lotes.sql``.

    Returns:
        Una tupla por fila.
    """
    texto = (CARPETA_SQL / nombre_consulta).read_text(encoding="utf-8")
    return [tuple(fila) for fila in conexion.execute(texto).fetchall()]


# Revisiones puras, sin procesos ni base


def evaluar_simulacion(
    lotes_por_estado: Mapping[str, int], reglas: Sequence[tuple[str, str, int]]
) -> str:
    """Exige que todos los lotes de la simulación publiquen y que ninguna regla frene.

    Args:
        lotes_por_estado: cantidad de lotes por estado.
        reglas: (resultado, regla, lotes) de cada regla que no dio OK.

    Returns:
        El detalle: lotes publicados, FRENA en 0 y las reglas que avisaron.

    Raises:
        CapaFallidaError: si no hay lotes, alguno no publicó o alguna regla frenó.
    """
    total = sum(lotes_por_estado.values())
    publicados = lotes_por_estado.get(ESTADO_LOTE_PUBLICADO, 0)
    frenos = [
        f"{regla} ({lotes})" for resultado, regla, lotes in reglas if resultado == RESULTADO_FRENA
    ]
    avisos = [
        f"{regla} {lotes}" for resultado, regla, lotes in reglas if resultado != RESULTADO_FRENA
    ]
    if total == 0:
        raise CapaFallidaError("La simulación no dejó lotes")
    if frenos:
        raise CapaFallidaError(f"Reglas FRENA en la simulación: {', '.join(frenos)}")
    if publicados != total:
        estados = ", ".join(
            f"{estado} {cantidad}" for estado, cantidad in lotes_por_estado.items()
        )
        raise CapaFallidaError(f"No todos los lotes publicaron: {estados}")
    texto_avisos = ", ".join(avisos) if avisos else "ninguna"
    return f"{total} lotes publicados, 0 FRENA; AVISA por lotes: {texto_avisos}"


def evaluar_cifra(lectura: LecturaCifra | None) -> str:
    """Exige CC01 en 0 en el último lote y que ese lote haya medido las cifras del log completo.

    Args:
        lectura: la fila de ``gate_cifra.sql``; None si no hay lotes publicados.

    Returns:
        El detalle: el lote y lo que cuadró.

    Raises:
        CapaFallidaError: si no hay lote, falta CC01, el lote no llegó al final del log o CC01
            no está en 0.
    """
    if lectura is None:
        raise CapaFallidaError(f"Sin lotes publicados en {BASE_GATE}: falta la capa reglas_frena")
    if lectura.resultado is None:
        raise CapaFallidaError(f"El lote {lectura.id_lote} no registró CC01")
    llego_al_final = (
        lectura.reloj_api is not None
        and lectura.reloj_cifras is not None
        and lectura.reloj_api >= lectura.reloj_cifras
    )
    if not llego_al_final:
        raise CapaFallidaError(
            f"El lote {lectura.id_lote} no llegó al final del log: no midió las 9 cifras"
        )
    if lectura.resultado != RESULTADO_OK or lectura.valor != 0:
        raise CapaFallidaError(
            f"CC01 {lectura.resultado} con {lectura.valor} diferencias en el lote "
            f"{lectura.id_lote}",
            lectura.detalle or "",
        )
    return f"Lote {lectura.id_lote}: CC01 en 0, {lectura.detalle}"


def listar_adr(archivos: Sequence[str]) -> list[str]:
    """Filtra los ADR de una lista de archivos.

    Args:
        archivos: rutas relativas, con ``/``.

    Returns:
        Las rutas de ``docs/adr/NNNN-nombre.md``.
    """
    return [ruta for ruta in archivos if PATRON_ADR.match(ruta)]


def buscar_caracteres_prohibidos(raiz: Path, archivos: Sequence[str]) -> list[str]:
    """Busca el punto medio y la raya larga en los archivos de texto.

    Args:
        raiz: raíz del repo.
        archivos: rutas relativas a la raíz.

    Returns:
        Un problema por línea, como ``README.md:12: raya larga``.
    """
    problemas = []
    for ruta in archivos:
        try:
            texto = (raiz / ruta).read_text(encoding="utf-8")
        except UnicodeDecodeError:
            # Un archivo que no es UTF-8 es binario para esta revisión.
            continue
        for numero, linea in enumerate(texto.splitlines(), start=1):
            nombres = [
                nombre for caracter, nombre in CARACTERES_PROHIBIDOS.items() if caracter in linea
            ]
            problemas.extend(f"{ruta}:{numero}: {nombre}" for nombre in nombres)
    return problemas


def revisar_indice_adr(raiz: Path, archivos: Sequence[str]) -> list[str]:
    """Revisa que el índice de ADR exista y nombre cada ADR versionado.

    Args:
        raiz: raíz del repo.
        archivos: rutas relativas a la raíz, con ``/``.

    Returns:
        Los problemas encontrados; vacío si no hay ADR o si el índice los nombra a todos.
    """
    adrs = listar_adr(archivos)
    if not adrs:
        return []
    if RUTA_INDICE_ADR not in archivos:
        return [f"Falta {RUTA_INDICE_ADR}"]
    indice = (raiz / RUTA_INDICE_ADR).read_text(encoding="utf-8")
    nombres = [PurePosixPath(ruta).name for ruta in adrs]
    return [f"{RUTA_INDICE_ADR}: falta {nombre}" for nombre in nombres if nombre not in indice]


def resolver_enlace(origen: str, destino: str) -> str | None:
    """Resuelve el destino relativo de un enlace a una ruta desde la raíz del repo.

    Args:
        origen: ruta del documento que tiene el enlace, relativa a la raíz.
        destino: destino del enlace, sin ancla ni consulta y ya decodificado.

    Returns:
        La ruta normalizada, o ``None`` si sale del repo.
    """
    if destino.startswith("/"):
        ruta = posixpath.normpath(destino.lstrip("/"))
    else:
        ruta = posixpath.normpath(posixpath.join(posixpath.dirname(origen), destino))
    if ruta == ".." or ruta.startswith("../"):
        return None
    return ruta


def listar_destinos(texto: str) -> list[tuple[int, str]]:
    """Lista los destinos relativos de los enlaces e imágenes de un Markdown.

    Args:
        texto: el Markdown.

    Returns:
        Cada destino con su número de línea, sin ancla ni consulta; fuera quedan los bloques y
        fragmentos de código, las URL con esquema y las anclas de la misma página.
    """
    destinos = []
    en_bloque = False
    for numero, linea in enumerate(texto.splitlines(), start=1):
        if linea.lstrip().startswith(MARCA_BLOQUE_CODIGO):
            en_bloque = not en_bloque
            continue
        if en_bloque:
            continue
        for enlace in PATRON_ENLACE.finditer(PATRON_CODIGO_EN_LINEA.sub("", linea)):
            destino = re.split(r"[#?]", enlace["destino"], maxsplit=1)[0]
            if destino and not PATRON_ESQUEMA_URL.match(destino):
                destinos.append((numero, destino))
    return destinos


def buscar_enlaces_rotos(raiz: Path, archivos: Sequence[str]) -> list[str]:
    """Busca enlaces relativos de los Markdown versionados que no llegan a nada versionado.

    Args:
        raiz: raíz del repo.
        archivos: rutas relativas a la raíz, con ``/``.

    Returns:
        Un problema por enlace roto, como ``README.md:12: enlace roto docs/falta.md``.
    """
    versionados = set(archivos)
    carpetas = {str(carpeta) for ruta in archivos for carpeta in PurePosixPath(ruta).parents}
    problemas = []
    for ruta in archivos:
        if not ruta.endswith(EXTENSION_MARKDOWN):
            continue
        texto = (raiz / ruta).read_text(encoding="utf-8")
        for numero, destino in listar_destinos(texto):
            resuelta = resolver_enlace(ruta, unquote(destino))
            if resuelta is None or (resuelta not in versionados and resuelta not in carpetas):
                problemas.append(f"{ruta}:{numero}: enlace roto {destino}")
    return problemas


def revisar_documentacion(raiz: Path, archivos: Sequence[str]) -> list[str]:
    """Revisa documentos obligatorios, secciones e índice de ADR, enlaces y caracteres prohibidos.

    Args:
        raiz: raíz del repo.
        archivos: rutas relativas a la raíz, con ``/``.

    Returns:
        Los problemas encontrados; vacío si la documentación está completa.
    """
    presentes = set(archivos)
    problemas = [
        f"Falta {documento}" for documento in DOCUMENTOS_OBLIGATORIOS if documento not in presentes
    ]
    for ruta in listar_adr(archivos):
        texto = (raiz / ruta).read_text(encoding="utf-8")
        faltantes = [
            seccion
            for seccion in SECCIONES_ADR
            if not re.search(rf"^## {re.escape(seccion)}\s*$", texto, re.MULTILINE)
        ]
        if faltantes:
            problemas.append(f"{ruta}: faltan las secciones {', '.join(faltantes)}")
    problemas.extend(revisar_indice_adr(raiz, archivos))
    problemas.extend(buscar_enlaces_rotos(raiz, archivos))
    problemas.extend(buscar_caracteres_prohibidos(raiz, archivos))
    return problemas


def buscar_lista_negra(terminos: Sequence[str], raiz: Path, archivos: Sequence[str]) -> list[str]:
    """Busca los términos de la lista negra, sin distinguir mayúsculas, en los archivos de texto.

    Args:
        terminos: términos prohibidos, uno por elemento.
        raiz: raíz del repo.
        archivos: rutas relativas a la raíz.

    Returns:
        Un ``archivo:línea`` por coincidencia; nunca el término, que no puede salir del repo
        privado.
    """
    minusculas = [termino.casefold() for termino in terminos if termino.strip()]
    coincidencias = []
    for ruta in archivos:
        try:
            texto = (raiz / ruta).read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for numero, linea in enumerate(texto.casefold().splitlines(), start=1):
            if any(termino in linea for termino in minusculas):
                coincidencias.append(f"{ruta}:{numero}")
    return coincidencias


# Capas


def capa_estilo(_modo: str) -> str:
    """Corre ruff y sqlfluff con la configuración pública del repo.

    Args:
        _modo: local o ci; la capa es igual en los dos.

    Returns:
        El detalle.

    Raises:
        CapaFallidaError: si un linter tiene hallazgos o sqlfluff se salta un archivo.
    """
    exigir(python_modulo("ruff", "check", "."), "ruff check")
    exigir(python_modulo("ruff", "format", "--check", "."), "ruff format")
    salida = exigir(python_modulo("sqlfluff", "lint", "dw", "herramientas/sql"), "sqlfluff")
    # Un archivo saltado deja «All Finished!» sin haberlo revisado.
    if "skipping" in salida.casefold():
        raise CapaFallidaError("sqlfluff se saltó archivos", ultimas_lineas(salida))
    return "ruff check, ruff format y sqlfluff sin hallazgos"


def capa_unitarias(_modo: str) -> str:
    """Corre las pruebas unitarias, que no usan base de datos.

    Args:
        _modo: local o ci; la capa es igual en los dos.

    Returns:
        El resumen de pytest.
    """
    salida = exigir(
        python_modulo("pytest", "-q", "-p", "no:cacheprovider", "pruebas/unitarias"),
        "pytest de unitarias",
    )
    return resumir_pytest(salida)


def capa_integracion(_modo: str) -> str:
    """Despliega dos veces sobre una base vacía y corre las pruebas de integración.

    Args:
        _modo: local o ci; la capa es igual en los dos.

    Returns:
        El detalle con el resumen de pytest.
    """
    borrar_base_gate()
    exigir(python_modulo("herramientas.desplegar_dw", "--base", BASE_GATE), "primer despliegue")
    exigir(
        python_modulo("herramientas.desplegar_dw", "--base", BASE_GATE, "--exigir-sin-cambios"),
        "segundo despliegue",
    )
    salida = exigir(
        python_modulo("pytest", "-q", "-p", "no:cacheprovider", "pruebas/integracion"),
        "pytest de integración",
    )
    return f"Despliegue reejecutable sin cambios; {resumir_pytest(salida)}"


def armar_argumentos_simulacion(nivel: str) -> list[str]:
    """Arma los argumentos de la simulación del gate según el nivel.

    Args:
        nivel: rapido o completo.

    Returns:
        Los argumentos de ``herramientas.simular_operacion``.
    """
    return [
        "--desde", INICIO_SIMULACION, "--hasta", FINAL_SIMULACION,
        "--paso", PASOS_SIMULACION[nivel], "--base", BASE_GATE,
    ]  # fmt: skip


def capa_reglas_frena(_modo: str, nivel: str = NIVEL_COMPLETO) -> str:
    """Simula el log completo sobre una base vacía y revisa lotes y reglas.

    Args:
        _modo: local o ci; la capa es igual en los dos.
        nivel: define el paso del reloj entre lotes.

    Returns:
        El detalle de la simulación.
    """
    borrar_base_gate()
    exigir(python_modulo("herramientas.desplegar_dw", "--base", BASE_GATE), "despliegue")
    exigir(
        python_modulo("herramientas.simular_operacion", *armar_argumentos_simulacion(nivel)),
        f"simulación con paso {PASOS_SIMULACION[nivel]}",
    )
    with closing(conectar(leer_configuracion_dw(), BASE_GATE)) as conexion:
        lotes = {estado: cantidad for estado, cantidad in consultar(conexion, "gate_lotes.sql")}
        reglas = consultar(conexion, "gate_reglas.sql")
    return evaluar_simulacion(lotes, reglas)


def capa_cifra_control(_modo: str) -> str:
    """Revisa CC01 en el último lote de la simulación del gate.

    Args:
        _modo: local o ci; la capa es igual en los dos.

    Returns:
        El detalle de la cifra de control.
    """
    with closing(conectar(leer_configuracion_dw(), BASE_GATE)) as conexion:
        filas = consultar(conexion, "gate_cifra.sql")
    return evaluar_cifra(LecturaCifra(*filas[0]) if filas else None)


def capa_cuadre_modelo(_modo: str) -> str:
    """Revisa la evidencia del cuadre del modelo contra la sección 8 y el TMDL actual.

    Args:
        _modo: local o ci; la capa es igual en los dos y no necesita Desktop.

    Returns:
        El detalle del cuadre.

    Raises:
        CapaFallidaError: si falta la evidencia, quedó vieja o alguna cifra no cuadra.
    """
    try:
        return evaluar_repo()
    except CuadreInvalidoError as error:
        raise CapaFallidaError(error.detalle, error.salida) from error


def listar_documentos_pbir(carpeta: Path) -> dict[str, dict[str, Any]]:
    """Lee los archivos del PBIP que declaran su esquema.

    Args:
        carpeta: carpeta donde buscar los PBIP.

    Returns:
        Cada documento con ``$schema``, por su ruta relativa a la carpeta, con ``/``.

    Raises:
        CapaFallidaError: si un archivo no es JSON válido.
    """
    documentos = {}
    for ruta in sorted(carpeta.rglob("*")):
        relativa = ruta.relative_to(carpeta)
        if not ruta.is_file() or ruta.suffix not in EXTENSIONES_PBIR:
            continue
        if CARPETA_CACHE_PBIP in relativa.parts:
            continue
        try:
            documento = json.loads(ruta.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError as error:
            raise CapaFallidaError(f"JSON inválido en {relativa.as_posix()}: {error}") from error
        if isinstance(documento, dict) and "$schema" in documento:
            documentos[relativa.as_posix()] = documento
    return documentos


def leer_tipos_visual(carpeta: Path) -> list[str]:
    """Lista los tipos de visual que usa el reporte.

    Args:
        carpeta: carpeta con los ``.Report`` del PBIP.

    Returns:
        Cada ``visualType`` una vez, en orden alfabético; un grupo de visuales no tiene tipo.
    """
    tipos = set()
    for ruta in carpeta.glob(PATRON_VISUAL_PBIR):
        if CARPETA_CACHE_PBIP in ruta.parts:
            continue
        visual = json.loads(ruta.read_text(encoding="utf-8-sig")).get("visual", {})
        if visual.get("visualType"):
            tipos.add(visual["visualType"])
    return sorted(tipos)


def tipar_temas(
    documentos: Mapping[str, Mapping[str, Any]], tipos: Sequence[str]
) -> dict[str, dict[str, Any]]:
    """Arma, por cada tema con bloque ``visualStyles["*"]["*"]``, una copia tipada para validar.

    Power BI aplica ese bloque a todo visual, pero el esquema lo acepta con un comodín sin tipos.
    La copia lo repite en ``visualStyles[<tipo>]["*"]``, donde el esquema sí tipa cada propiedad.
    Un tipo que el tema ya declara queda como está: su propio bloque ya se valida tipado.

    Args:
        documentos: documentos por ruta, cada uno con ``$schema``.
        tipos: tipos de visual del reporte.

    Returns:
        Las copias, por la ruta del tema seguida de ``SUFIJO_TEMA_TIPADO``.
    """
    copias = {}
    for ruta, documento in documentos.items():
        if MARCA_ESQUEMA_TEMA not in documento["$schema"]:
            continue
        estilos = documento.get("visualStyles", {})
        bloque = estilos.get(ESTILO_TODOS, {}).get(ESTILO_TODOS)
        if not bloque:
            continue
        tipados = {tipo: {ESTILO_TODOS: bloque} for tipo in tipos if tipo not in estilos}
        copias[ruta + SUFIJO_TEMA_TIPADO] = {**documento, "visualStyles": {**estilos, **tipados}}
    return copias


def versiones_anteriores(url: str) -> list[str]:
    """Arma las URL del mismo esquema con versión menor más baja, de la más alta a la más baja.

    Args:
        url: dirección del esquema, con su versión en la ruta.

    Returns:
        Las URL de ``<mayor>.<menor - 1>.0`` a ``<mayor>.0.0``; vacía si la URL no trae versión.
    """
    coincidencia = PATRON_VERSION_ESQUEMA.search(url)
    if coincidencia is None:
        return []
    mayor, menor, archivo = int(coincidencia[1]), int(coincidencia[2]), coincidencia[3]
    prefijo = url[: coincidencia.start()]
    return [f"{prefijo}/{mayor}.{anterior}.0/{archivo}" for anterior in range(menor - 1, -1, -1)]


def resolver_esquema(
    url: str, obtener_esquema: Callable[[str], dict[str, Any]]
) -> tuple[str, dict[str, Any]]:
    """Devuelve el esquema de una URL o, si no está publicado, el de la versión publicada más alta.

    Desktop escribe en ``$schema`` versiones que Microsoft publica después; la estructura de una
    versión menor anterior de la misma mayor es la base de la nueva.

    Args:
        url: dirección del esquema que declara el documento.
        obtener_esquema: devuelve el esquema de una URL.

    Returns:
        La URL usada y su esquema.

    Raises:
        EsquemaNoPublicadoError: si no hay ninguna versión publicada de la misma mayor.
    """
    try:
        return url, obtener_esquema(url)
    except EsquemaNoPublicadoError:
        for anterior in versiones_anteriores(url):
            try:
                return anterior, obtener_esquema(anterior)
            except EsquemaNoPublicadoError:
                continue
        raise


def validar_contra_esquemas(
    documentos: Mapping[str, Mapping[str, Any]], obtener_esquema: Callable[[str], dict[str, Any]]
) -> ValidacionEsquemas:
    """Valida cada documento contra el esquema que declara, o el publicado más cercano.

    Con un esquema sustituido se tolera solo la diferencia de versión: el documento se valida como
    si declarara la versión usada, y una propiedad que esa versión no conoce va a aviso. Cualquier
    otro error frena igual.

    Args:
        documentos: documentos por ruta, cada uno con ``$schema``.
        obtener_esquema: devuelve el esquema de una URL; también resuelve sus ``$ref``.

    Returns:
        Los errores, vacíos si todo es válido, los esquemas no publicados con su reemplazo y los
        avisos de propiedades nuevas.
    """
    registro = Registry(
        retrieve=lambda uri: Resource.from_contents(
            obtener_esquema(uri), default_specification=DRAFT7
        )
    )
    problemas = []
    sustituciones = {}
    avisos = []
    for ruta, documento in documentos.items():
        declarada = documento["$schema"]
        usada, esquema = resolver_esquema(declarada, obtener_esquema)
        sustituido = usada != declarada
        if sustituido:
            sustituciones[declarada] = usada
            documento = {**documento, "$schema": usada}
        validador = validator_for(esquema)(esquema, registry=registro)
        errores = sorted(validador.iter_errors(documento), key=lambda error: list(error.path))
        del_archivo = []
        for error in errores:
            ubicacion = f"{ruta}: /{'/'.join(map(str, error.path))}"
            if sustituido and error.validator == "additionalProperties":
                nuevas = sorted(set(error.instance) - set(error.schema.get("properties", {})))
                avisos.append(f"{ubicacion}: {', '.join(nuevas)} no existe en {usada}")
            else:
                del_archivo.append(f"{ubicacion}: {error.message}")
        problemas += del_archivo[:ERRORES_POR_ARCHIVO]
    return ValidacionEsquemas(problemas, sustituciones, avisos)


@cache
def descargar_esquema(url: str) -> dict[str, Any]:
    """Descarga un esquema de Microsoft una sola vez por corrida.

    Args:
        url: dirección del esquema.

    Returns:
        El esquema.

    Raises:
        EsquemaNoPublicadoError: si la URL responde 404.
        CapaFallidaError: si la descarga falla por cualquier otra causa.
    """
    try:
        respuesta = httpx2.get(url, timeout=TIEMPO_LIMITE_ESQUEMA_SEGUNDOS, follow_redirects=True)
        if respuesta.status_code == HTTP_NO_ENCONTRADO:
            raise EsquemaNoPublicadoError(f"El esquema {url} no está publicado")
        respuesta.raise_for_status()
        return respuesta.json()
    except (httpx2.HTTPError, ValueError) as error:
        raise CapaFallidaError(f"No se pudo leer el esquema {url}: {error}") from error


def capa_reporte(_modo: str) -> str | NoAplica:
    """Valida cada archivo del PBIR y del PBIP contra el esquema que declara.

    Un tema de Power BI se valida dos veces: tal cual y con su bloque ``"*"`` tipado por cada
    tipo de visual del reporte (``tipar_temas``).

    Args:
        _modo: local o ci; la capa es igual en los dos.

    Returns:
        El detalle, o no aplica mientras no haya un PBIP en ``reporte/``.

    Raises:
        CapaFallidaError: si un archivo no cumple su esquema o el PBIP no declara ninguno.
    """
    if not any(CARPETA_REPORTE.glob("**/*.pbip")):
        return NoAplica("Sin PBIP en reporte/")
    documentos = listar_documentos_pbir(CARPETA_REPORTE)
    if not documentos:
        raise CapaFallidaError("El PBIP de reporte/ no tiene archivos con $schema")
    temas_tipados = tipar_temas(documentos, leer_tipos_visual(CARPETA_REPORTE))
    validacion = validar_contra_esquemas({**documentos, **temas_tipados}, descargar_esquema)
    if validacion.problemas:
        raise CapaFallidaError(
            f"{len(validacion.problemas)} errores de esquema en el PBIP",
            ultimas_lineas("\n".join(validacion.problemas)),
        )
    esquemas = {documento["$schema"] for documento in documentos.values()}
    detalle = (
        f"{len(documentos)} archivos del PBIP válidos contra {len(esquemas)} esquemas, "
        f"{len(temas_tipados)} temas también tipados por tipo de visual"
    )
    avisos = [
        f"AVISO: {declarada} no está publicado, se validó contra {usada}"
        for declarada, usada in validacion.sustituciones.items()
    ] + [f"AVISO: {aviso}" for aviso in validacion.avisos]
    return "; ".join([detalle, *avisos])


def capa_seguridad(modo: str) -> str:
    """Busca secretos en la historia y, en local, los términos de la lista negra.

    Args:
        modo: local suma la lista negra, que vive fuera del repo.

    Returns:
        El detalle.

    Raises:
        CapaFallidaError: si falta gitleaks, encuentra algo o hay coincidencias de la lista negra.
    """
    ejecutable = shutil.which("gitleaks")
    if ejecutable is None:
        raise CapaFallidaError("Falta gitleaks en el PATH")
    exigir([ejecutable, "git", "--no-banner", "--redact", "--exit-code", "1", "."], "gitleaks")
    detalle = "gitleaks sin hallazgos en la historia"
    if modo == MODO_CI:
        return detalle
    ruta = leer_ruta_entorno(CLAVE_LISTA_NEGRA)
    terminos = ruta.read_text(encoding="utf-8").splitlines()
    coincidencias = buscar_lista_negra(terminos, RAIZ, listar_versionados())
    if coincidencias:
        raise CapaFallidaError(
            f"{len(coincidencias)} coincidencias de la lista negra", "\n".join(coincidencias)
        )
    return f"{detalle}; lista negra sin coincidencias"


def capa_documentacion(_modo: str) -> str:
    """Revisa documentos obligatorios, ADR, enlaces y caracteres prohibidos en lo versionado.

    Args:
        _modo: local o ci; la capa es igual en los dos.

    Returns:
        El detalle.

    Raises:
        CapaFallidaError: si hay problemas, con la lista en la salida.
    """
    archivos = listar_versionados()
    problemas = revisar_documentacion(RAIZ, archivos)
    if problemas:
        raise CapaFallidaError(
            f"{len(problemas)} problemas de documentación", ultimas_lineas("\n".join(problemas))
        )
    return (
        f"{len(listar_adr(archivos))} ADR con sus 4 secciones y en el índice, documentos "
        f"obligatorios presentes, enlaces relativos resueltos, sin punto medio ni raya larga en "
        f"{len(archivos)} archivos"
    )


def capa_propios(modo: str) -> str | NoAplica:
    """Corre los linters propios del autor sobre el código versionado, solo en local.

    Args:
        modo: en ci no aplica (ADR 0007).

    Returns:
        El detalle con los veredictos de ``verificar.py``.
    """
    if modo == MODO_CI:
        return NoAplica("Los linters propios corren solo en el gate local (ADR 0007)")
    ruta = leer_ruta_entorno(CLAVE_VERIFICAR)
    archivos = [
        ruta_archivo
        for ruta_archivo in listar_versionados()
        if Path(ruta_archivo).suffix in EXTENSIONES_PROPIOS
        or Path(ruta_archivo).name in NOMBRES_PROPIOS
    ]
    salida = exigir([sys.executable, str(ruta), *archivos], "verificar.py")
    cantidad_ok = sum(linea.startswith("[OK]") for linea in salida.splitlines())
    cantidad_aviso = sum(linea.startswith("[AVISO]") for linea in salida.splitlines())
    detalle = (
        f"verificar.py: {cantidad_ok} OK y {cantidad_aviso} AVISO en {len(archivos)} archivos"
    )
    proyectos = sorted(CARPETA_REPORTE.glob("**/*.pbip"))
    if not proyectos:
        return detalle
    return f"{detalle}; {correr_pbir_lint(proyectos)}"


def correr_pbir_lint(proyectos: Sequence[Path]) -> str:
    """Corre pbir-lint, el linter propio del PBIP, sobre cada proyecto.

    Args:
        proyectos: rutas de los ``.pbip``.

    Returns:
        El detalle.

    Raises:
        CapaFallidaError: si falta node o la ruta del linter, o si el linter encuentra errores.
    """
    ejecutable = shutil.which("node")
    if ejecutable is None:
        raise CapaFallidaError("Falta node en el PATH")
    ruta = leer_ruta_entorno(CLAVE_PBIR_LINT)
    for proyecto in proyectos:
        exigir([ejecutable, str(ruta), str(proyecto)], f"pbir-lint de {proyecto.name}")
    return f"pbir-lint sin errores en {len(proyectos)} PBIP"


def leer_hallazgos_bpa(salida: str) -> list[HallazgoBpa]:
    """Lee los hallazgos de la salida de Tabular Editor 2 con ``-A``.

    Args:
        salida: salida estándar y de errores, juntas.

    Returns:
        Un hallazgo por línea «violates rule», en el orden de la salida.

    Raises:
        CapaFallidaError: si Tabular Editor no cargó el modelo o no llegó a correr el BPA.
    """
    if MARCA_BPA_ERROR_CARGA in salida or MARCA_BPA_CORRIO not in salida:
        raise CapaFallidaError("Tabular Editor no cargó el modelo o no corrió el BPA", salida)
    hallazgos = []
    for linea in salida.splitlines():
        coincidencia = PATRON_HALLAZGO_BPA.match(linea.strip())
        if coincidencia:
            hallazgos.append(HallazgoBpa(coincidencia["objeto"], coincidencia["regla"]))
        elif MARCA_BPA_HALLAZGO in linea:
            raise CapaFallidaError("Línea del BPA con un formato que la capa no lee", linea)
    return hallazgos


def leer_medidas_reporte(carpeta: Path) -> set[str]:
    """Junta las medidas que usan los visuales y filtros del reporte.

    Args:
        carpeta: carpeta con los ``.Report`` del PBIP.

    Returns:
        Los nombres de medida de cada referencia ``{"Measure": {..., "Property": nombre}}``.
    """
    medidas: set[str] = set()
    for ruta in carpeta.glob("**/*.Report/**/*.json"):
        if CARPETA_CACHE_PBIP in ruta.parts:
            continue
        pendientes: list[Any] = [json.loads(ruta.read_text(encoding="utf-8"))]
        while pendientes:
            nodo = pendientes.pop()
            if isinstance(nodo, dict):
                referencia = nodo.get("Measure")
                if isinstance(referencia, dict) and isinstance(referencia.get("Property"), str):
                    medidas.add(referencia["Property"])
                pendientes.extend(nodo.values())
            elif isinstance(nodo, list):
                pendientes.extend(nodo)
    return medidas


def filtrar_hallazgos_bpa(
    hallazgos: Sequence[HallazgoBpa], medidas_reporte: set[str]
) -> list[HallazgoBpa]:
    """Descarta las medidas «sin uso» que sí usa el reporte; el resto de los hallazgos queda.

    Args:
        hallazgos: lo que encontró el BPA.
        medidas_reporte: medidas referenciadas por el reporte.

    Returns:
        Los hallazgos que dan NO-GO.
    """
    pendientes = []
    for hallazgo in hallazgos:
        medida = PATRON_MEDIDA_BPA.match(hallazgo.objeto)
        usada = medida is not None and medida["nombre"] in medidas_reporte
        if hallazgo.regla == REGLA_MEDIDAS_SIN_USO and usada:
            continue
        pendientes.append(hallazgo)
    return pendientes


def capa_bpa(modo: str) -> str | NoAplica:
    """Corre el Best Practice Analyzer sobre el modelo semántico, solo en local (ADR 0015).

    Las excepciones aceptadas viven en el modelo, en la anotación
    ``BestPracticeAnalyzer_IgnoreRules``, y el BPA ya no las informa. Las medidas sin referencias
    DAX se cruzan con el reporte. Cualquier otro hallazgo da NO-GO.

    Args:
        modo: en ci no aplica, porque Tabular Editor 2 es de Windows.

    Returns:
        El detalle.

    Raises:
        CapaFallidaError: si falta una ruta, Tabular Editor no carga el modelo o queda un hallazgo.
    """
    if modo == MODO_CI:
        return NoAplica("Tabular Editor 2 es de Windows y el CI corre en ubuntu-24.04 (ADR 0015)")
    definiciones = sorted(CARPETA_REPORTE.glob("**/*.SemanticModel/definition"))
    if not definiciones:
        return NoAplica("No hay modelo semántico en reporte/")
    ejecutable = leer_ruta_entorno(CLAVE_TABULAR_EDITOR)
    reglas = leer_ruta_entorno(CLAVE_BPA_REGLAS)
    medidas_reporte = leer_medidas_reporte(CARPETA_REPORTE)
    aceptadas = 0
    for definicion in definiciones:
        salida = exigir([str(ejecutable), str(definicion), "-A", str(reglas)], "Tabular Editor")
        hallazgos = leer_hallazgos_bpa(salida)
        pendientes = filtrar_hallazgos_bpa(hallazgos, medidas_reporte)
        if pendientes:
            lineas = [f'{hallazgo.objeto}: "{hallazgo.regla}"' for hallazgo in pendientes]
            raise CapaFallidaError(
                f"BPA: {len(pendientes)} hallazgos en {definicion.parent.name}",
                ultimas_lineas("\n".join(lineas)),
            )
        aceptadas += len(hallazgos)
    return f"BPA sin hallazgos; {aceptadas} medidas sin referencias DAX que usa el reporte"


FUNCIONES_CAPA: dict[str, Capa] = {
    "estilo": capa_estilo,
    "unitarias": capa_unitarias,
    "integracion": capa_integracion,
    "reglas_frena": capa_reglas_frena,
    "cifra_control": capa_cifra_control,
    "cuadre_modelo": capa_cuadre_modelo,
    "reporte": capa_reporte,
    "seguridad": capa_seguridad,
    "documentacion": capa_documentacion,
    "propios": capa_propios,
    "bpa": capa_bpa,
}


# Ejecución, consolidado y reporte


def ejecutar_capa(capa: str, modo: str, nivel: str = NIVEL_COMPLETO) -> ResultadoCapa:
    """Corre una capa y traduce su respuesta o su falla a un resultado.

    Args:
        capa: nombre de la capa.
        modo: local o ci.
        nivel: rapido o completo; solo cambia la simulación.

    Returns:
        El resultado, con su duración.
    """
    logger.info("Capa %s: inicio", capa)
    inicio = time.monotonic()
    estado, salida = ESTADO_OK, ""
    try:
        funcion = FUNCIONES_CAPA[capa]
        if capa == CAPA_SIMULACION:
            funcion = partial(funcion, nivel=nivel)
        respuesta = funcion(modo)
        if isinstance(respuesta, NoAplica):
            estado, detalle = ESTADO_NO_APLICA, respuesta.motivo
        else:
            detalle = respuesta
    except CapaFallidaError as falla:
        estado, detalle, salida = ESTADO_FALLA, falla.detalle, falla.salida
    except (
        pyodbc.Error,
        OSError,
        RuntimeError,
        ValueError,
        subprocess.CalledProcessError,
    ) as error:
        estado, detalle = ESTADO_FALLA, f"No se pudo correr la capa: {error}"
    resultado = ResultadoCapa(capa, estado, detalle, round(time.monotonic() - inicio, 1), salida)
    logger.info("Capa %s: %s en %.0f s, %s", capa, estado, resultado.segundos, detalle)
    return resultado


def escribir_resultado(resultado: ResultadoCapa, carpeta: Path) -> Path:
    """Escribe el resultado de una capa en ``resultado-<capa>.json``.

    Args:
        resultado: resultado de la capa.
        carpeta: carpeta destino; se crea si falta.

    Returns:
        La ruta escrita.
    """
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / f"resultado-{resultado.capa}.json"
    ruta.write_text(json.dumps(asdict(resultado), ensure_ascii=False, indent=2), encoding="utf-8")
    return ruta


def leer_resultados(carpeta: Path) -> dict[str, ResultadoCapa]:
    """Lee los ``resultado-*.json`` de una carpeta, también en subcarpetas.

    Args:
        carpeta: carpeta con los resultados que dejaron los jobs.

    Returns:
        El resultado de cada capa encontrada.

    Raises:
        ValueError: si un archivo nombra una capa desconocida o se repite una capa.
    """
    resultados: dict[str, ResultadoCapa] = {}
    for ruta in sorted(carpeta.glob("**/resultado-*.json")):
        resultado = ResultadoCapa(**json.loads(ruta.read_text(encoding="utf-8")))
        if resultado.capa not in CAPAS:
            raise ValueError(f"Capa inválida en {ruta.name}: {resultado.capa}")
        if resultado.capa in resultados:
            raise ValueError(f"Capa repetida en {ruta.name}: {resultado.capa}")
        resultados[resultado.capa] = resultado
    return resultados


def consolidar(
    resultados: Mapping[str, ResultadoCapa],
    capas: Sequence[str] = CAPAS,
    nivel: str = NIVEL_COMPLETO,
    sin_pipeline: bool = False,
) -> list[ResultadoCapa]:
    """Ordena los resultados por capa y marca como falla la capa que no dejó resultado.

    En el nivel rápido, si el cambio no toca el pipeline, una capa del almacén sin resultado
    queda como no_aplica. En el completo toda capa ausente es falla.

    Args:
        resultados: resultado de cada capa que corrió.
        capas: capas que el veredicto exige.
        nivel: rapido o completo.
        sin_pipeline: el cambio no toca el pipeline.

    Returns:
        Un resultado por capa exigida, en orden.
    """
    omitidas = CAPAS_ALMACEN if nivel == NIVEL_RAPIDO and sin_pipeline else ()
    consolidados = []
    for capa in capas:
        if capa in resultados:
            consolidados.append(resultados[capa])
        elif capa in omitidas:
            consolidados.append(ResultadoCapa(capa, ESTADO_NO_APLICA, MOTIVO_SIN_PIPELINE))
        else:
            consolidados.append(
                ResultadoCapa(
                    capa, ESTADO_FALLA, "Sin resultado: la capa no corrió o su job no lo dejó"
                )
            )
    return consolidados


def es_go(resultados: Sequence[ResultadoCapa]) -> bool:
    """Decide el veredicto: GO si ninguna capa falla; no_aplica no bloquea.

    Args:
        resultados: resultados consolidados.

    Returns:
        True si es GO.
    """
    return bool(resultados) and all(r.estado != ESTADO_FALLA for r in resultados)


def describir_version() -> str:
    """Describe el commit evaluado y si el árbol tiene cambios fuera del reporte del gate.

    Returns:
        Un texto como ``commit abc1234, árbol limpio``.
    """
    commit = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],
        cwd=RAIZ,
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()
    cambios = subprocess.run(
        ["git", "status", "--porcelain", "--", ".", f":(exclude){RUTA_REPORTE_RELATIVA}"],
        cwd=RAIZ,
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()
    estado_arbol = "con cambios sin commit" if cambios else "árbol limpio"
    return f"commit {commit or 'desconocido'}, {estado_arbol}"


def armar_reporte(
    resultados: Sequence[ResultadoCapa], modo: str, version: str, nivel: str = NIVEL_COMPLETO
) -> str:
    """Arma el reporte del gate en Markdown.

    Args:
        resultados: resultados consolidados.
        modo: local o ci.
        version: commit evaluado, de ``describir_version``.
        nivel: rapido o completo.

    Returns:
        El reporte.
    """
    veredicto = "GO" if es_go(resultados) else "NO-GO"
    momento = datetime.now(UTC).strftime("%Y-%m-%d %H:%M")
    lineas = [
        f"# Gate QA: {veredicto}",
        "",
        f"Modo {modo}, nivel {nivel}, {version}, {momento} UTC.",
        "",
        "| Capa | Estado | Detalle | Segundos |",
        "|---|---|---|---:|",
    ]
    for resultado in resultados:
        detalle = resultado.detalle.replace("|", "\\|")
        etiqueta = ETIQUETAS_ESTADO[resultado.estado]
        lineas.append(f"| {resultado.capa} | {etiqueta} | {detalle} | {resultado.segundos:.0f} |")
    con_salida = [r for r in resultados if r.estado == ESTADO_FALLA and r.salida]
    if con_salida:
        lineas += ["", "## Salida de las capas con falla"]
    for resultado in con_salida:
        lineas += ["", f"### {resultado.capa}", "", "```text", resultado.salida, "```"]
    return "\n".join(lineas) + "\n"


def leer_argumentos(argumentos: list[str] | None) -> argparse.Namespace:
    """Interpreta la línea de comandos.

    Args:
        argumentos: argumentos a interpretar; None, los del proceso.

    Returns:
        Las opciones.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capa", action="append", choices=CAPAS, help="capa a correr; repetible")
    parser.add_argument("--modo", choices=(MODO_LOCAL, MODO_CI), default=MODO_LOCAL)
    parser.add_argument("--nivel", choices=(NIVEL_RAPIDO, NIVEL_COMPLETO), default=NIVEL_COMPLETO)
    parser.add_argument(
        "--sin-pipeline", action="store_true", help="el cambio no toca el pipeline"
    )
    parser.add_argument("--carpeta", type=Path, help="carpeta donde dejar resultado-<capa>.json")
    parser.add_argument("--consolidar", type=Path, help="carpeta con los resultados del CI")
    parser.add_argument("--resumen", type=Path, help="archivo al que se agrega el reporte")
    return parser.parse_args(argumentos)


def publicar_reporte(reporte: str, ruta: Path | None) -> None:
    """Agrega el reporte a un archivo o, si no hay, lo escribe en la salida estándar.

    Args:
        reporte: reporte en Markdown.
        ruta: archivo destino, como el resumen del job; None, la salida estándar.
    """
    if ruta is None:
        sys.stdout.write(reporte)
        return
    # newline vacío no traduce los saltos: el reporte queda en LF también en Windows.
    with ruta.open("a", encoding="utf-8", newline="") as archivo:
        archivo.write(reporte)


def main(argumentos: list[str] | None = None) -> int:
    """Punto de entrada: corre o consolida las capas y devuelve el código del veredicto.

    Args:
        argumentos: argumentos de la línea de comandos; por defecto, los del proceso.

    Returns:
        0 si es GO, 1 si es NO-GO.
    """
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    opciones = leer_argumentos(argumentos)
    cargar_entorno()
    if opciones.consolidar is not None:
        resultados = consolidar(
            leer_resultados(opciones.consolidar),
            nivel=opciones.nivel,
            sin_pipeline=opciones.sin_pipeline,
        )
        reporte = armar_reporte(resultados, MODO_CI, describir_version(), opciones.nivel)
        publicar_reporte(reporte, opciones.resumen)
    else:
        capas = opciones.capa or list(CAPAS)
        resultados = [ejecutar_capa(capa, opciones.modo, opciones.nivel) for capa in capas]
        if opciones.carpeta is not None:
            for resultado in resultados:
                escribir_resultado(resultado, opciones.carpeta)
        reporte = armar_reporte(resultados, opciones.modo, describir_version(), opciones.nivel)
        if opciones.modo == MODO_LOCAL and opciones.capa is None:
            RUTA_REPORTE_LOCAL.parent.mkdir(parents=True, exist_ok=True)
            RUTA_REPORTE_LOCAL.write_text(reporte, encoding="utf-8", newline="")
            logger.info("Reporte en %s", RUTA_REPORTE_RELATIVA)
        elif opciones.resumen is not None:
            publicar_reporte(reporte, opciones.resumen)
    veredicto_go = es_go(resultados)
    logger.info("Veredicto: %s", "GO" if veredicto_go else "NO-GO")
    return 0 if veredicto_go else CODIGO_SALIDA_NO_GO


if __name__ == "__main__":
    raise SystemExit(main())
