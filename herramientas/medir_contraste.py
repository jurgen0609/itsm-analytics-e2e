"""Mide el contraste WCAG de cada par de color del design system en los dos modos.

Entradas  : ``reporte/diseno/tokens.json`` (DTCG), o la ruta que se pase con ``--tokens``; los
            ``.tmdl``, ``.json`` y ``.svg`` de ``reporte/pbip``, sin la caché ``.pbi/``.
Salidas   : ``docs/qa/contraste.md`` con una fila por par y modo, la cobertura de los colores del
            PBIP y los límites de la medición; código de salida 1 si algún par queda bajo su mínimo
            o si el PBIP pinta un color que no es token.
Ejecución : ``.venv/Scripts/python -m herramientas.medir_contraste``; solo lee los tokens y el PBIP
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
RUTA_TOKENS = RAIZ / "reporte" / "diseno" / "tokens.json"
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
    "#FFFFFF00": "transparente: relleno de los botones y formas sin color (`CO Transparente`)",
    "rgba(0,0,0,0.16)": "sombra del panel de ayuda, sin texto encima",
}
# Lo que el reporte declara que la medición no cubre.
LIMITES_MEDICION = [
    "",
    "## Límites de la medición",
    "",
    "- Se miden los pares de `PARES`. Un token pintado sobre un fondo que no está en la",
    "  lista no se mide.",
    "- La lista desplegable de los segmentadores lleva el fondo `filtroCaja` y la tinta del",
    "  modo, los dos por medida, así que entra en el par `tinta` sobre `filtroCaja`. Medido",
    "  por píxel en Desktop: fondo `#11151B` en oscuro y `#FFFFFF` en claro.",
    "- No se mide lo que Power BI pinta solo, sin un color del reporte: el resaltado al pasar",
    "  el mouse y las casillas de la lista desplegable, el contorno de la caja cerrada de los",
    "  segmentadores, los menús contextuales, el encabezado de los visuales, los tooltips por",
    "  defecto y las barras de desplazamiento.",
]
MODOS = ("claro", "oscuro")
# WCAG 2.2: 4,5 para texto normal (1.4.3) y 3 para objetos gráficos y bordes de controles (1.4.11).
MINIMO_TEXTO = 4.5
MINIMO_GRAFICO = 3.0
# Un color es #RRGGBB, o #RRGGBBAA si es un tenue translúcido.
PATRON_COLOR = re.compile(r"#[0-9A-Fa-f]{6}([0-9A-Fa-f]{2})?")
LARGO_OPACO = 7
CANAL_MAXIMO = 255
# Pares que el reporte usa: texto o marca, fondo sobre el que se dibuja, mínimo y dónde aparece. Un
# fondo translúcido va como (tenue, base): se mide compuesto sobre la superficie que tiene debajo.
PARES = (
    ("tinta", "lienzo", MINIMO_TEXTO, "texto sobre el lienzo"),
    ("tinta", "panel", MINIMO_TEXTO, "texto de visuales y tablas"),
    ("tintaSuave", "panel", MINIMO_TEXTO, "etiquetas, ejes y etiqueta de filtros"),
    ("tintaSuave", "lienzo", MINIMO_TEXTO, "pie de página"),
    ("principal", "panel", MINIMO_TEXTO, "cifras destacadas y serie principal"),
    ("cabeceraTexto", "cabecera", MINIMO_TEXTO, "título de la cabecera"),
    ("cabeceraSuave", "cabecera", MINIMO_TEXTO, "subtítulo, titular dinámico e íconos del riel"),
    ("cabeceraTexto", "rielMarca", MINIMO_GRAFICO, "ícono de la página activa en el riel"),
    ("tinta", "filtroCaja", MINIMO_TEXTO, "valor de cada filtro y su lista desplegable"),
    ("tintaSuave", "filtroCaja", MINIMO_TEXTO, "etiqueta de cada chip de filtro"),
    ("serieSecundaria", "panel", MINIMO_GRAFICO, "serie secundaria de un gráfico"),
    ("bien", "panel", MINIMO_GRAFICO, "semáforo: cumple"),
    ("aviso", "panel", MINIMO_GRAFICO, "semáforo: AVISA"),
    ("falla", "panel", MINIMO_GRAFICO, "semáforo: FRENA y fuera de SLA"),
    ("filtroBorde", "panel", MINIMO_GRAFICO, "borde de los chips de filtro y series en gris"),
    ("filtroBorde", "lienzo", MINIMO_GRAFICO, "borde de los chips de filtro sobre el lienzo"),
    ("tintaSuave", "chip", MINIMO_TEXTO, "leyendas en chip y notas del panel de ayuda"),
    ("tinta", "panelAlto", MINIMO_TEXTO, "cifras del tooltip y del panel de ayuda"),
    ("tintaSuave", "panelAlto", MINIMO_TEXTO, "textos del tooltip y del panel de ayuda"),
    ("sobrePrincipal", "principal", MINIMO_TEXTO, "botón de ayuda, contador y marcadores"),
    ("tinta", ("principalTenue", "lienzo"), MINIMO_TEXTO, "valor del chip de filtro activo"),
    ("tintaSuave", ("principalTenue", "lienzo"), MINIMO_TEXTO, "etiqueta del chip activo"),
    ("principal", "lienzo", MINIMO_TEXTO, "botón Limpiar sobre el lienzo"),
    ("principal", ("principalTenue", "panel"), MINIMO_GRAFICO, "ícono de las tarjetas-historia"),
    ("aviso", "panel", MINIMO_TEXTO, "insignias D1 y D4, que son texto"),
    ("bien", "panel", MINIMO_TEXTO, "variación de una tarjeta que mejora"),
    ("falla", "panel", MINIMO_TEXTO, "variación de una tarjeta que empeora"),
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
    """Contraste medido de un par de roles en un modo."""

    modo: str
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


def leer_colores(ruta_tokens: Path) -> dict[str, dict[str, str]]:
    """Lee los colores de cada modo desde el archivo de tokens.

    Args:
        ruta_tokens: archivo DTCG del design system.

    Returns:
        Por modo, el hex de cada rol de color.

    Raises:
        KeyError: si falta un modo en ``color``.
        ValueError: si un color no es un hex de 6 u 8 dígitos.
    """
    tokens = json.loads(ruta_tokens.read_text(encoding="utf-8"))
    colores = {}
    for modo in MODOS:
        roles = {
            rol: nodo["$value"]
            for rol, nodo in tokens["color"][modo].items()
            if not rol.startswith("$")
        }
        for rol, valor in roles.items():
            if not (isinstance(valor, str) and PATRON_COLOR.fullmatch(valor)):
                raise ValueError(f"Color inválido en color.{modo}.{rol}: {valor}")
        colores[modo] = roles
    return colores


def componer_sobre(color_tenue: str, color_base: str) -> str:
    """Compone un color translúcido sobre un fondo opaco, como lo pinta el navegador.

    Args:
        color_tenue: color como ``#RRGGBBAA``.
        color_base: fondo opaco como ``#RRGGBB``.

    Returns:
        El color resultante como ``#RRGGBB``.
    """
    alfa = int(color_tenue[7:9], 16) / CANAL_MAXIMO
    canales = [
        round(
            alfa * int(color_tenue[indice : indice + 2], 16)
            + (1 - alfa) * int(color_base[indice : indice + 2], 16)
        )
        for indice in (1, 3, 5)
    ]
    return "#" + "".join(f"{canal:02X}" for canal in canales)


def resolver_fondo(colores_modo: dict[str, str], fondo: str | tuple[str, str]) -> tuple[str, str]:
    """Devuelve el nombre y el color opaco del fondo de un par.

    Args:
        colores_modo: el hex de cada rol de un modo.
        fondo: un rol opaco, o un par (tenue, base) que se compone antes de medir.

    Returns:
        El nombre para el reporte y el color como ``#RRGGBB``.

    Raises:
        ValueError: si un fondo translúcido no declara su base, o si la base no es opaca.
    """
    if isinstance(fondo, tuple):
        tenue, base = fondo
        if len(colores_modo[base]) != LARGO_OPACO:
            raise ValueError(f"Fondo inválido en el par: la base {base} no es opaca")
        return f"{tenue} sobre {base}", componer_sobre(colores_modo[tenue], colores_modo[base])
    if len(colores_modo[fondo]) != LARGO_OPACO:
        raise ValueError(f"Fondo inválido en el par: {fondo} es translúcido y no declara su base")
    return fondo, colores_modo[fondo]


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


def buscar_colores_sin_token(carpeta: Path, colores: dict[str, dict[str, str]]) -> Cobertura:
    """Busca los colores literales del PBIP que no son token de ningún modo.

    Args:
        carpeta: carpeta del PBIP; se salta la caché ``.pbi/``.
        colores: por modo, el hex de cada rol, de ``leer_colores``.

    Returns:
        La cobertura: cuántos colores hay, cuáles no tienen rol y cuáles no son token.
    """
    tokens = {normalizar_color(color) for roles in colores.values() for color in roles.values()}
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


def evaluar_pares(colores: dict[str, dict[str, str]]) -> list[ResultadoPar]:
    """Mide cada par declarado en cada modo.

    Args:
        colores: por modo, el hex de cada rol, de ``leer_colores``.

    Returns:
        Un resultado por par y modo, en el orden de ``PARES``.

    Raises:
        KeyError: si un par nombra un rol que el modo no declara.
        ValueError: si un fondo translúcido no declara una base opaca.
    """
    resultados = []
    for modo in MODOS:
        for rol_frente, fondo_par, minimo, uso in PARES:
            frente = colores[modo][rol_frente]
            rol_fondo, fondo = resolver_fondo(colores[modo], fondo_par)
            resultados.append(
                ResultadoPar(
                    modo=modo,
                    rol_frente=rol_frente,
                    rol_fondo=rol_fondo,
                    color_frente=frente,
                    color_fondo=fondo,
                    razon=calcular_razon_contraste(frente, fondo),
                    minimo=minimo,
                    uso=uso,
                )
            )
    return resultados


def armar_reporte(resultados: list[ResultadoPar], cobertura: Cobertura) -> str:
    """Arma el reporte de contraste en Markdown.

    Args:
        resultados: los pares medidos.
        cobertura: los colores literales del PBIP comparados con los tokens.

    Returns:
        El reporte: una fila por par y modo, el total que no cumple, la cobertura y los límites.
    """
    fallas = sum(not resultado.cumple for resultado in resultados)
    lineas = [
        "# Contraste del design system",
        "",
        "Generado por `herramientas/medir_contraste.py` desde `reporte/diseno/tokens.json`.",
        f"Mínimos de WCAG 2.2: {MINIMO_TEXTO} para texto (1.4.3) y {MINIMO_GRAFICO} para",
        "gráficos y bordes (1.4.11).",
        "",
        f"Resultado: **{'cumple' if fallas == 0 else f'{fallas} par(es) bajo su mínimo'}**.",
        "",
        "| Modo | Frente | Fondo | Colores | Razón | Mínimo | Resultado | Uso |",
        "|---|---|---|---|---|---|---|---|",
    ]
    lineas += [
        f"| {r.modo} | `{r.rol_frente}` | `{r.rol_fondo}` "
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
    resultados = evaluar_pares(colores)
    cobertura = buscar_colores_sin_token(opciones.pbip, colores)
    opciones.salida.parent.mkdir(parents=True, exist_ok=True)
    # newline vacío no traduce los saltos: el reporte queda en LF también en Windows.
    opciones.salida.write_text(armar_reporte(resultados, cobertura), encoding="utf-8", newline="")
    fallas = [resultado for resultado in resultados if not resultado.cumple]
    for falla in fallas:
        logger.warning(
            "Par %s sobre %s en modo %s: %.2f, mínimo %s",
            falla.rol_frente,
            falla.rol_fondo,
            falla.modo,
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
