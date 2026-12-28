"""Mide el contraste WCAG de cada par de color del design system.

Entradas  : ``docs/tokens.json`` (DTCG), o la ruta que se pase con ``--tokens``, con los
            colores en ``color.claro`` y los pares en ``$extensions.galeria.pares``; los
            ``.tmdl``, ``.json`` y ``.svg`` de ``reporte/pbip``, sin la caché ``.pbi/``.
Salidas   : ``docs/qa/contraste.md`` con una fila por par, la cobertura de los colores del PBIP y
            los límites de la medición; código de salida 1 si algún par queda bajo su mínimo o si
            el PBIP pinta un color que no es token ni tono derivado.
Ejecución : ``.venv/Scripts/python -m herramientas.medir_contraste``, donde está el PBIP: sin él la
            cobertura queda vacía. Solo lee los tokens y el PBIP
            y reescribe el reporte, así que es reejecutable.
"""

import argparse
import json
import logging
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

RAIZ = Path(__file__).resolve().parent.parent
RUTA_TOKENS = RAIZ / "docs" / "tokens.json"
RUTA_REPORTE = RAIZ / "docs" / "qa" / "contraste.md"
RUTA_PBIP = RAIZ / "reporte" / "pbip"
EXTENSIONES_PBIP = {".tmdl", ".json", ".svg"}
CARPETA_CACHE_PBIP = ".pbi"
# Color literal en DAX, CSS, JSON o SVG: hex de 3, 4, 6 u 8 dígitos, o una función rgb y hsl.
PATRON_COLOR_LITERAL = re.compile(
    r"#(?:[0-9A-Fa-f]{8}|[0-9A-Fa-f]{6}|[0-9A-Fa-f]{3,4})\b|(?:rgba?|hsla?)\([^)]*\)",
    re.IGNORECASE,
)
# Colores que el PBIP pinta sin ser token, porque no llevan texto ni marcan un dato.
COLORES_SIN_ROL = {
    "#FFFFFF00": "transparente: relleno de los botones y formas sin color",
    "#00000012": "sombra de la superficie flotante (`elevacion.color`), sin texto encima",
    "#000000": "la misma sombra en el tema y en los paneles, con su transparencia aparte",
}
# Lo que el reporte declara que la medición no cubre.
LIMITES_MEDICION = [
    "",
    "## Límites de la medición",
    "",
    "- Se miden los pares que declaran los tokens y los de `PARES_PROPIOS`. Un color pintado",
    "  sobre un fondo que no está en esas listas no se mide.",
    "- `contexto` sobre `lienzo` da 2.95. Es el borde de los filtros y la barra de contexto sobre",
    "  su riel. No se mide como par: el borde se distingue de su relleno (`panel`, 3.19) y cada",
    "  barra lleva su cifra al lado.",
    "- No se mide lo que Power BI pinta solo, sin un color del reporte: el resaltado al pasar",
    "  el mouse y las casillas de la lista desplegable, el contorno de la caja cerrada de los",
    "  segmentadores, los menús contextuales, el encabezado de los visuales, los tooltips por",
    "  defecto y las barras de desplazamiento.",
]
# WCAG 2.2: 4,5 para texto normal (1.4.3) y 3 para objetos gráficos y bordes de controles (1.4.11).
MINIMO_TEXTO = 4.5
MINIMO_GRAFICO = 3.0
MINIMOS = {"texto": MINIMO_TEXTO, "grafico": MINIMO_GRAFICO}
PATRON_COLOR = re.compile(r"#[0-9A-Fa-f]{6}")
# Tonos que el prototipo mezcla con color-mix y no son tokens: rol y porcentaje sobre panel.
TONOS_DERIVADOS = {
    "contexto28": ("contexto", 28),
    "contexto45": ("contexto", 45),
    "contexto58": ("contexto", 58),
    "aviso12": ("aviso", 12),
    "accion40": ("accion", 40),
}


class Par(NamedTuple):
    """Par de color que el reporte pinta.

    Attributes:
        frente: rol del texto o la marca.
        fondo: rol o tono derivado sobre el que se dibuja.
        tipo: ``texto`` o ``grafico``, que fija el mínimo.
        uso: dónde aparece.
    """

    frente: str
    fondo: str
    tipo: str
    uso: str


# Lo que el reporte pinta y los pares de los tokens no declaran.
PARES_PROPIOS = (
    Par("tinta", "accionSuave", "texto", "fila elegida de un ranking"),
    Par("tinta", "accion40", "texto", "celda de un mes, en su intensidad máxima"),
    Par("aviso", "aviso12", "texto", "chip de aviso de Confianza de la información"),
    Par("accion", "lienzo", "grafico", "barra en foco sobre su riel y página activa"),
)
# Luminancia relativa de sRGB: umbral y divisores de la conversión a lineal (WCAG 2.2).
UMBRAL_LINEAL = 0.04045
DIVISOR_LINEAL = 12.92
DESPLAZAMIENTO_GAMMA = 0.055
EXPONENTE_GAMMA = 2.4
PESOS_RGB = (0.2126, 0.7152, 0.0722)
DESPLAZAMIENTO_CONTRASTE = 0.05

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ResultadoPar:
    """Contraste medido de un par de roles."""

    rol_frente: str
    rol_fondo: str
    color_frente: str
    color_fondo: str
    razon: float
    minimo: float
    uso: str

    @property
    def cumple(self) -> bool:
        """Indica si el par alcanza su mínimo."""
        return self.razon >= self.minimo


class Cobertura(NamedTuple):
    """Colores literales del PBIP comparados con los tokens.

    Attributes:
        literales: cantidad de colores distintos que aparecen en el PBIP.
        sin_rol: los de ``COLORES_SIN_ROL`` que aparecen.
        sin_token: por color que no es token ni está en ``COLORES_SIN_ROL``, los archivos donde
            aparece.
    """

    literales: int
    sin_rol: list[str]
    sin_token: dict[str, list[str]]


def leer_colores(ruta_tokens: Path) -> dict[str, str]:
    """Lee los colores del archivo de tokens y les suma los tonos derivados.

    Args:
        ruta_tokens: archivo DTCG del design system.

    Returns:
        El hex de cada rol de ``color.claro`` y de cada tono de ``TONOS_DERIVADOS``.

    Raises:
        KeyError: si falta ``color.claro`` o el rol base de un tono.
        ValueError: si un color no es un hex de 6 dígitos.
    """
    tokens = json.loads(ruta_tokens.read_text(encoding="utf-8"))
    colores = {
        rol: nodo["$value"]
        for rol, nodo in tokens["color"]["claro"].items()
        if not rol.startswith("$")
    }
    for rol, valor in colores.items():
        if not (isinstance(valor, str) and PATRON_COLOR.fullmatch(valor)):
            raise ValueError(f"Color inválido en color.claro.{rol}: {valor}")
    tonos = {
        tono: componer_sobre(colores[rol], colores["panel"], porcentaje / 100)
        for tono, (rol, porcentaje) in TONOS_DERIVADOS.items()
    }
    return colores | tonos


def leer_pares(ruta_tokens: Path) -> list[Par]:
    """Lee los pares de los tokens y les suma los propios del reporte.

    Args:
        ruta_tokens: archivo DTCG del design system.

    Returns:
        Un par por elemento de ``$extensions.galeria.pares``, seguido de ``PARES_PROPIOS``.

    Raises:
        ValueError: si los tokens no declaran pares o uno declara un tipo que no existe.
    """
    tokens = json.loads(ruta_tokens.read_text(encoding="utf-8"))
    declarados = tokens.get("$extensions", {}).get("galeria", {}).get("pares", [])
    if not declarados:
        raise ValueError(f"Pares inválidos en {ruta_tokens.name}: no hay ninguno declarado")
    for par in declarados:
        if par["tipo"] not in MINIMOS:
            raise ValueError(f"Tipo inválido en el par {par['frente']}: {par['tipo']}")
    pares = [Par(par["frente"], par["fondo"], par["tipo"], par["uso"]) for par in declarados]
    return [*pares, *PARES_PROPIOS]


def componer_sobre(color: str, color_base: str, proporcion: float) -> str:
    """Mezcla un color con su fondo, como ``color-mix`` en sRGB.

    Args:
        color: color como ``#RRGGBB``.
        color_base: fondo como ``#RRGGBB``.
        proporcion: parte de ``color`` en la mezcla, de 0 a 1.

    Returns:
        El color resultante como ``#RRGGBB``.
    """
    canales = [
        round(
            proporcion * int(color[indice : indice + 2], 16)
            + (1 - proporcion) * int(color_base[indice : indice + 2], 16)
        )
        for indice in (1, 3, 5)
    ]
    return "#" + "".join(f"{canal:02X}" for canal in canales)


def normalizar_color(literal: str) -> str:
    """Escribe un color literal de una sola forma: hex en mayúsculas y funciones sin espacios.

    Args:
        literal: el color como aparece en el archivo.

    Returns:
        El color normalizado.
    """
    if literal.startswith("#"):
        return literal.upper()
    return re.sub(r"\s+", "", literal).lower()


def buscar_colores_sin_token(carpeta: Path, colores: dict[str, str]) -> Cobertura:
    """Busca los colores literales del PBIP que no son token ni tono derivado.

    Args:
        carpeta: carpeta del PBIP; se salta la caché ``.pbi/``.
        colores: el hex de cada rol y tono, de ``leer_colores``.

    Returns:
        La cobertura: cuántos colores hay, cuáles no tienen rol y cuáles no son token.
    """
    tokens = {normalizar_color(color) for color in colores.values()}
    archivos_por_color: dict[str, set[str]] = {}
    for ruta in sorted(carpeta.rglob("*")):
        if ruta.suffix not in EXTENSIONES_PBIP or CARPETA_CACHE_PBIP in ruta.parts:
            continue
        texto = ruta.read_text(encoding="utf-8")
        for literal in PATRON_COLOR_LITERAL.findall(texto):
            color = normalizar_color(literal)
            archivos_por_color.setdefault(color, set()).add(ruta.relative_to(carpeta).as_posix())
    sin_token = {
        color: sorted(archivos)
        for color, archivos in sorted(archivos_por_color.items())
        if color not in tokens and color not in COLORES_SIN_ROL
    }
    sin_rol = [color for color in COLORES_SIN_ROL if color in archivos_por_color]
    return Cobertura(len(archivos_por_color), sin_rol, sin_token)


def calcular_luminancia(color_hex: str) -> float:
    """Calcula la luminancia relativa de un color sRGB.

    Args:
        color_hex: color como ``#RRGGBB``.

    Returns:
        La luminancia entre 0 (negro) y 1 (blanco).
    """
    canales = [int(color_hex[indice : indice + 2], 16) / 255 for indice in (1, 3, 5)]
    lineales = [
        canal / DIVISOR_LINEAL
        if canal <= UMBRAL_LINEAL
        else ((canal + DESPLAZAMIENTO_GAMMA) / (1 + DESPLAZAMIENTO_GAMMA)) ** EXPONENTE_GAMMA
        for canal in canales
    ]
    return sum(peso * canal for peso, canal in zip(PESOS_RGB, lineales, strict=True))


def calcular_razon_contraste(color_a: str, color_b: str) -> float:
    """Calcula la razón de contraste WCAG entre dos colores, en cualquier orden.

    Args:
        color_a: primer color como ``#RRGGBB``.
        color_b: segundo color como ``#RRGGBB``.

    Returns:
        La razón, entre 1 y 21.
    """
    claro, oscuro = sorted(
        (calcular_luminancia(color_a), calcular_luminancia(color_b)), reverse=True
    )
    return (claro + DESPLAZAMIENTO_CONTRASTE) / (oscuro + DESPLAZAMIENTO_CONTRASTE)


def evaluar_pares(colores: dict[str, str], pares: list[Par]) -> list[ResultadoPar]:
    """Mide cada par.

    Args:
        colores: el hex de cada rol y tono, de ``leer_colores``.
        pares: los pares que se miden, de ``leer_pares``.

    Returns:
        Un resultado por par, en el mismo orden.

    Raises:
        KeyError: si un par nombra un rol que los colores no declaran.
    """
    return [
        ResultadoPar(
            rol_frente=par.frente,
            rol_fondo=par.fondo,
            color_frente=colores[par.frente],
            color_fondo=colores[par.fondo],
            razon=calcular_razon_contraste(colores[par.frente], colores[par.fondo]),
            minimo=MINIMOS[par.tipo],
            uso=par.uso,
        )
        for par in pares
    ]


def armar_reporte(resultados: list[ResultadoPar], cobertura: Cobertura) -> str:
    """Arma el reporte de contraste en Markdown.

    Args:
        resultados: los pares medidos.
        cobertura: los colores literales del PBIP comparados con los tokens.

    Returns:
        El reporte: una fila por par, el total que no cumple, la cobertura y los límites.
    """
    fallas = sum(not resultado.cumple for resultado in resultados)
    lineas = [
        "# Contraste del design system",
        "",
        "Generado por `herramientas/medir_contraste.py` desde `docs/tokens.json`.",
        f"Mínimos de WCAG 2.2: {MINIMO_TEXTO} para texto (1.4.3) y {MINIMO_GRAFICO} para",
        "gráficos y bordes (1.4.11).",
        "",
        f"Resultado: **{'cumple' if fallas == 0 else f'{fallas} par(es) bajo su mínimo'}**.",
        "",
        "| Frente | Fondo | Colores | Razón | Mínimo | Resultado | Uso |",
        "|---|---|---|---|---|---|---|",
    ]
    lineas += [
        f"| `{r.rol_frente}` | `{r.rol_fondo}` "
        f"| {r.color_frente} sobre {r.color_fondo} | {r.razon:.2f} | {r.minimo} "
        f"| {'AA' if r.cumple else 'no cumple'} | {r.uso} |"
        for r in resultados
    ]
    return "\n".join(lineas + armar_cobertura(cobertura) + LIMITES_MEDICION) + "\n"


def armar_cobertura(cobertura: Cobertura) -> list[str]:
    """Arma la sección del reporte que compara los colores del PBIP con los tokens.

    Args:
        cobertura: el resultado de ``buscar_colores_sin_token``.

    Returns:
        Las líneas de la sección.
    """
    lineas = [
        "",
        "## Cobertura",
        "",
        f"El PBIP (`.tmdl`, `.json` y `.svg`, sin `.pbi/`) usa {cobertura.literales} colores",
        "distintos. Todo color que no es token tiene que estar en la lista de colores sin rol:",
        "",
        "| Color | Por qué no es token |",
        "|---|---|",
    ]
    lineas += [f"| `{color}` | {COLORES_SIN_ROL[color]} |" for color in cobertura.sin_rol]
    if cobertura.sin_token:
        lineas += ["", f"**{len(cobertura.sin_token)} color(es) sin token ni rol:**", ""]
        lineas += [
            f"- `{color}`: {', '.join(archivos)}"
            for color, archivos in cobertura.sin_token.items()
        ]
    else:
        lineas += ["", "Ningún otro color: los pares medidos son los colores que se pintan."]
    return lineas


def main(argumentos: list[str] | None = None) -> int:
    """Mide el contraste, escribe el reporte y devuelve el código de salida.

    Args:
        argumentos: argumentos de la línea de comandos; None, los del proceso.

    Returns:
        0 si todos los pares cumplen y el PBIP solo pinta tokens o colores sin rol; si no, 1.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--tokens", type=Path, default=RUTA_TOKENS)
    parser.add_argument("--salida", type=Path, default=RUTA_REPORTE)
    parser.add_argument("--pbip", type=Path, default=RUTA_PBIP)
    opciones = parser.parse_args(argumentos)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    colores = leer_colores(opciones.tokens)
    resultados = evaluar_pares(colores, leer_pares(opciones.tokens))
    cobertura = buscar_colores_sin_token(opciones.pbip, colores)
    opciones.salida.parent.mkdir(parents=True, exist_ok=True)
    # newline vacío no traduce los saltos: el reporte queda en LF también en Windows.
    opciones.salida.write_text(armar_reporte(resultados, cobertura), encoding="utf-8", newline="")
    fallas = [resultado for resultado in resultados if not resultado.cumple]
    for falla in fallas:
        logger.warning(
            "Par %s sobre %s: %.2f, mínimo %s",
            falla.rol_frente,
            falla.rol_fondo,
            falla.razon,
            falla.minimo,
        )
    for color, archivos in cobertura.sin_token.items():
        logger.warning("Color %s sin token ni rol en %s", color, ", ".join(archivos))
    logger.info(
        "Medidos %d pares, %d bajo su mínimo; %d colores del PBIP, %d sin token",
        len(resultados),
        len(fallas),
        cobertura.literales,
        len(cobertura.sin_token),
    )
    return 1 if fallas or cobertura.sin_token else 0


if __name__ == "__main__":
    sys.exit(main())
