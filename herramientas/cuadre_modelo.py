"""Cuadra las cifras de la sección 8 de la spec con las que calcula el modelo semántico.

Entradas  : ``docs/spec.md`` (sección 8), el TMDL del modelo en ``reporte/pbip`` y, para escribir
            la evidencia, el JSON de la medición que deja ``herramientas/cuadrar_modelo.ps1``.
Salidas   : ``docs/qa/cuadre-modelo.json``: una entrada por cifra, con su esperado en la spec y en
            cfg, su obtenido en el modelo y si cuadra, más la huella del TMDL medido. La capa
            ``cuadre_modelo`` del gate vuelve a evaluarla contra la spec y, donde está el modelo,
            contra el TMDL del momento.
Ejecución : ``.venv/Scripts/python -m herramientas.cuadre_modelo --medicion <ruta>``, llamado por
            ``cuadrar_modelo.ps1``; sale con 0 si todo cuadra y con 1 si no. Reejecutable.
"""

import argparse
import hashlib
import json
import logging
from collections.abc import Mapping, Sequence
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any, NamedTuple

RAIZ = Path(__file__).resolve().parents[1]
RUTA_SPEC = RAIZ / "docs" / "spec.md"
RUTA_EVIDENCIA = RAIZ / "docs" / "qa" / "cuadre-modelo.json"
RUTA_EVIDENCIA_RELATIVA = "docs/qa/cuadre-modelo.json"
CARPETA_PBIP = RAIZ / "reporte" / "pbip"
PATRON_DEFINICION = "*.SemanticModel/definition"
TITULO_SECCION = "## 8. Cifra de control"
# Cada fila de la sección 8 por su etiqueta exacta: una fila renombrada se nota en vez de perderse.
CODIGOS_POR_ETIQUETA = {
    "Eventos en RAW": "eventos_raw",
    "Eventos en `hecho_transicion`": "eventos_transicion",
    "Incidentes en `hecho_incidente`": "incidentes",
    "Incidentes con fecha de resolución": "incidentes_resueltos",
    "Incidentes con `made_sla=true`": "incidentes_en_sla",
    "Mediana de horas a resolución": "mediana_horas_resolucion",
    "Promedio de horas a resolución": "promedio_horas_resolucion",
    "Incidentes con `reopen_count` > 0": "incidentes_reabiertos",
    "Suma de `reassignment_count`": "suma_reasignaciones",
}
# El porcentaje entre paréntesis de una fila es una cifra propia, en puntos porcentuales.
CODIGO_PORCENTAJE = "pct_en_sla"
ETIQUETA_PORCENTAJE = "% en SLA (K1)"
CODIGOS_SIN_CFG = {CODIGO_PORCENTAJE}
NOTAS = {
    CODIGO_PORCENTAJE: (
        "K1: en SLA sobre los incidentes con fecha de resolución. La spec lo imprime junto a "
        "incidentes_en_sla, que cuenta sobre todos los incidentes; los dos redondean al mismo "
        "valor"
    )
}
NO_APLICA = {"eventos_raw": "RAW no entra al modelo; la cuadra CC01 en la capa cifra_control"}
SEPARADOR_PORCENTAJE = "("
CODIGO_SALIDA_NO_CUADRA = 1

logger = logging.getLogger(__name__)


class CifraEsperada(NamedTuple):
    """Cifra de la sección 8 con la precisión con que la imprime la spec.

    Attributes:
        codigo: código de la cifra, el mismo de ``cfg.cifra_control``.
        etiqueta: texto de la fila en la spec.
        valor: valor acordado.
        decimales: decimales impresos; 0 exige igualdad exacta.
    """

    codigo: str
    etiqueta: str
    valor: Decimal
    decimales: int


class CuadreInvalidoError(Exception):
    """El cuadre no se puede dar por bueno: lleva la causa en una línea y el detalle por cifra."""

    def __init__(self, detalle: str, salida: str = "") -> None:
        """Guarda la causa y el detalle.

        Args:
            detalle: causa en una línea.
            salida: una línea por cifra que no cuadra, si hay.
        """
        super().__init__(detalle)
        self.detalle = detalle
        self.salida = salida


# Lectura de la spec y del modelo


def leer_numero(texto: str) -> tuple[Decimal, int]:
    """Convierte un número escrito en español (``141.712``, ``16,08``) a decimal.

    Args:
        texto: el número, con punto de miles y coma decimal.

    Returns:
        El valor y la cantidad de decimales impresos.

    Raises:
        CuadreInvalidoError: si el texto no es un número.
    """
    limpio = texto.strip().replace(".", "")
    entero, _, fraccion = limpio.partition(",")
    if not entero.isdigit() or (fraccion and not fraccion.isdigit()):
        raise CuadreInvalidoError(f"Valor inválido en la sección 8: {texto.strip()}")
    return Decimal(f"{entero}.{fraccion}" if fraccion else entero), len(fraccion)


def leer_filas_seccion8(texto_spec: str) -> list[tuple[str, str]]:
    """Extrae la etiqueta y el valor de cada fila de la tabla de la sección 8.

    Args:
        texto_spec: el texto completo de ``docs/spec.md``.

    Returns:
        (etiqueta, valor) por fila, en el orden de la spec.

    Raises:
        CuadreInvalidoError: si la spec no tiene la sección.
    """
    lineas = texto_spec.splitlines()
    if TITULO_SECCION not in lineas:
        raise CuadreInvalidoError(f"La spec no tiene la sección «{TITULO_SECCION[3:]}»")
    filas = []
    for linea in lineas[lineas.index(TITULO_SECCION) + 1 :]:
        if linea.startswith("## "):
            break
        if not linea.startswith("|"):
            continue
        celdas = [celda.strip() for celda in linea.strip("|").split("|")]
        # La primera fila con barras es el encabezado y la segunda, la línea de guiones.
        if celdas[0] in {"Cifra", ""} or set(celdas[0]) <= {"-", ":"}:
            continue
        filas.append((celdas[0], celdas[1]))
    return filas


def leer_seccion8(texto_spec: str) -> dict[str, CifraEsperada]:
    """Lee las cifras de control de la sección 8 de la spec.

    Args:
        texto_spec: el texto completo de ``docs/spec.md``.

    Returns:
        Cada cifra por su código, en el orden de la spec, con el porcentaje como cifra aparte.

    Raises:
        CuadreInvalidoError: si una fila no tiene código, falta una fila conocida o un valor no
            es un número.
    """
    cifras = {}
    for etiqueta, valor in leer_filas_seccion8(texto_spec):
        codigo = CODIGOS_POR_ETIQUETA.get(etiqueta)
        if codigo is None:
            raise CuadreInvalidoError(f"Fila de la sección 8 sin código: {etiqueta}")
        principal, _, porcentaje = valor.partition(SEPARADOR_PORCENTAJE)
        cifras[codigo] = CifraEsperada(codigo, etiqueta, *leer_numero(principal))
        if porcentaje:
            numero_porcentaje = porcentaje.rstrip(")").replace("%", "")
            cifras[CODIGO_PORCENTAJE] = CifraEsperada(
                CODIGO_PORCENTAJE, ETIQUETA_PORCENTAJE, *leer_numero(numero_porcentaje)
            )
    faltantes = sorted(set(CODIGOS_POR_ETIQUETA.values()) - set(cifras))
    if faltantes:
        raise CuadreInvalidoError(f"La sección 8 no trae: {', '.join(faltantes)}")
    return cifras


def buscar_definicion(carpeta_pbip: Path) -> Path:
    """Ubica la carpeta ``definition`` del único modelo semántico del PBIP.

    Args:
        carpeta_pbip: carpeta que contiene el ``.pbip``.

    Returns:
        La carpeta con el TMDL.

    Raises:
        CuadreInvalidoError: si no hay exactamente un modelo.
    """
    definiciones = sorted(carpeta_pbip.glob(PATRON_DEFINICION))
    if len(definiciones) != 1:
        raise CuadreInvalidoError(
            f"Se esperaba un modelo semántico en {carpeta_pbip.name}; hay {len(definiciones)}"
        )
    return definiciones[0]


def calcular_huella(carpeta_definicion: Path) -> str:
    """Calcula la huella sha256 del TMDL: rutas relativas y contenido de cada archivo.

    Args:
        carpeta_definicion: carpeta ``definition`` del modelo.

    Returns:
        La huella en hexadecimal.
    """
    huella = hashlib.sha256()
    # Orden por la ruta en texto: Path ordena sin mayúsculas en Windows y con ellas en Linux.
    archivos = sorted(
        (ruta.relative_to(carpeta_definicion).as_posix(), ruta)
        for ruta in carpeta_definicion.rglob("*")
        if ruta.is_file()
    )
    for relativa, ruta in archivos:
        # Desktop escribe CRLF y git guarda LF: sin normalizar, la huella del CI no sería la local.
        contenido = ruta.read_bytes().replace(b"\r\n", b"\n")
        huella.update(relativa.encode("utf-8") + b"\0")
        huella.update(contenido + b"\0")
    return huella.hexdigest()


# Comparación


def a_decimal(valor: float | None) -> Decimal | None:
    """Convierte un número leído de JSON a decimal sin el ruido binario del float.

    Args:
        valor: el número; None si el modelo lo dejó en blanco.

    Returns:
        El decimal, o None.
    """
    return None if valor is None else Decimal(str(valor))


def comparar(
    esperada: CifraEsperada, obtenido: float | None, esperado_cfg: float | None
) -> str | None:
    """Compara una cifra del modelo y la de cfg con la de la spec, a la precisión impresa.

    Args:
        esperada: la cifra de la spec.
        obtenido: el valor que calcula el modelo.
        esperado_cfg: el valor de ``cfg.cifra_control`` que importa el modelo.

    Returns:
        None si cuadra; si no, el motivo en una línea.
    """
    valor_obtenido = a_decimal(obtenido)
    valor_cfg = a_decimal(esperado_cfg)
    if valor_obtenido is None:
        return f"{esperada.codigo}: el modelo no la calcula"
    # Sin decimales impresos es un conteo: se exige igualdad exacta, sin redondeo.
    redondeado = (
        valor_obtenido
        if esperada.decimales == 0
        else valor_obtenido.quantize(Decimal(1).scaleb(-esperada.decimales), ROUND_HALF_UP)
    )
    if redondeado != esperada.valor:
        return f"{esperada.codigo}: el modelo da {valor_obtenido} y la spec {esperada.valor}"
    if esperada.codigo in CODIGOS_SIN_CFG:
        return None
    if valor_cfg is None:
        return f"{esperada.codigo}: cfg.cifra_control no la trae"
    if valor_cfg != esperada.valor:
        return f"{esperada.codigo}: cfg trae {valor_cfg} y la spec {esperada.valor}"
    return None


def armar_evidencia(
    esperadas: Mapping[str, CifraEsperada],
    medicion: Mapping[str, Any],
    huella: str,
) -> dict[str, Any]:
    """Arma la evidencia del cuadre a partir de la medición del modelo.

    Args:
        esperadas: las cifras de la sección 8, por código.
        medicion: el JSON de ``cuadrar_modelo.ps1``: ``medido``, ``desktop`` y ``cifras``, con
            ``codigo``, ``obtenido`` y ``esperadoCfg`` por fila.
        huella: la huella del TMDL que Desktop tenía abierto.

    Returns:
        La evidencia, lista para guardar como JSON.
    """
    medidas = {fila["codigo"]: fila for fila in medicion["cifras"]}
    cifras = []
    for codigo, esperada in esperadas.items():
        if codigo in NO_APLICA:
            continue
        fila = medidas.get(codigo, {})
        obtenido = fila.get("obtenido")
        esperado_cfg = fila.get("esperadoCfg")
        cifras.append(
            {
                "codigo": codigo,
                "cifra": esperada.etiqueta,
                "esperadoSpec": float(esperada.valor),
                "decimales": esperada.decimales,
                "esperadoCfg": esperado_cfg,
                "obtenido": obtenido,
                "cuadra": comparar(esperada, obtenido, esperado_cfg) is None,
                "nota": NOTAS.get(codigo),
            }
        )
    return {
        "medido": medicion["medido"],
        "desktop": medicion["desktop"],
        "huella": huella,
        "cifras": cifras,
        "noAplica": [
            {"codigo": codigo, "motivo": motivo}
            for codigo, motivo in NO_APLICA.items()
            if codigo in esperadas
        ],
    }


def evaluar_cuadre(
    esperadas: Mapping[str, CifraEsperada],
    evidencia: Mapping[str, Any] | None,
    huella: str | None = None,
) -> str:
    """Vuelve a evaluar la evidencia contra la spec y, con su huella, contra el TMDL del momento.

    Args:
        esperadas: las cifras de la sección 8 de la spec actual, por código.
        evidencia: el contenido de ``docs/qa/cuadre-modelo.json``; None si no existe.
        huella: la huella del TMDL actual; None donde el modelo no está para compararla.

    Returns:
        El detalle: cuántas cifras cuadran, cuáles no aplican y cuándo se midió.

    Raises:
        CuadreInvalidoError: si falta la evidencia, el TMDL cambió después de medir, falta una
            cifra o alguna no cuadra.
    """
    if evidencia is None:
        raise CuadreInvalidoError(
            f"Falta {RUTA_EVIDENCIA_RELATIVA}: correr herramientas/cuadrar_modelo.ps1"
        )
    if huella is not None and evidencia["huella"] != huella:
        raise CuadreInvalidoError(
            "El TMDL cambió después de la medición: correr herramientas/cuadrar_modelo.ps1"
        )
    medidas = {fila["codigo"]: fila for fila in evidencia["cifras"]}
    motivos = []
    for codigo, esperada in esperadas.items():
        if codigo in NO_APLICA:
            continue
        fila = medidas.get(codigo)
        if fila is None:
            motivos.append(f"{codigo}: falta en la evidencia")
            continue
        motivo = comparar(esperada, fila["obtenido"], fila["esperadoCfg"])
        if motivo is not None:
            motivos.append(motivo)
    if motivos:
        raise CuadreInvalidoError(
            f"Cifras de la sección 8 que no cuadran con el modelo: {len(motivos)}",
            "\n".join(motivos),
        )
    no_aplica = [codigo for codigo in esperadas if codigo in NO_APLICA]
    cuadradas = len(esperadas) - len(no_aplica)
    texto_no_aplica = ", ".join(f"{codigo} ({NO_APLICA[codigo]})" for codigo in no_aplica)
    return (
        f"{cuadradas} cifras de la sección 8 cuadran con el modelo medido el "
        f"{evidencia['medido']}; no aplica: {texto_no_aplica or 'ninguna'}"
    )


def leer_evidencia(ruta: Path) -> dict[str, Any] | None:
    """Lee la evidencia del cuadre.

    Args:
        ruta: archivo de la evidencia.

    Returns:
        Su contenido, o None si no existe.
    """
    if not ruta.is_file():
        return None
    return json.loads(ruta.read_text(encoding="utf-8"))


def evaluar_repo(huella: str | None = None) -> str:
    """Evalúa la evidencia versionada contra la spec del repo.

    Args:
        huella: la huella del TMDL actual, para exigir que la evidencia sea de ese modelo.

    Returns:
        El detalle del cuadre.
    """
    esperadas = leer_seccion8(RUTA_SPEC.read_text(encoding="utf-8"))
    return evaluar_cuadre(esperadas, leer_evidencia(RUTA_EVIDENCIA), huella)


# Escritura de la evidencia


def leer_argumentos(argumentos: Sequence[str] | None) -> argparse.Namespace:
    """Interpreta la línea de comandos.

    Args:
        argumentos: argumentos a interpretar; None, los del proceso.

    Returns:
        Las opciones.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--medicion", type=Path, required=True, help="JSON de cuadrar_modelo.ps1")
    return parser.parse_args(argumentos)


def main(argumentos: Sequence[str] | None = None) -> int:
    """Punto de entrada: escribe la evidencia de una medición y dice si cuadra.

    Args:
        argumentos: argumentos de la línea de comandos; por defecto, los del proceso.

    Returns:
        0 si todas las cifras cuadran, 1 si no.
    """
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    opciones = leer_argumentos(argumentos)
    medicion = json.loads(opciones.medicion.read_text(encoding="utf-8-sig"))
    esperadas = leer_seccion8(RUTA_SPEC.read_text(encoding="utf-8"))
    huella = calcular_huella(buscar_definicion(CARPETA_PBIP))
    evidencia = armar_evidencia(esperadas, medicion, huella)
    # newline vacío no traduce los saltos: la evidencia queda en LF también en Windows.
    RUTA_EVIDENCIA.write_text(
        json.dumps(evidencia, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline=""
    )
    logger.info("Evidencia en %s", RUTA_EVIDENCIA_RELATIVA)
    try:
        logger.info(evaluar_cuadre(esperadas, evidencia, huella))
    except CuadreInvalidoError as error:
        logger.error("%s\n%s", error.detalle, error.salida)
        return CODIGO_SALIDA_NO_CUADRA
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
