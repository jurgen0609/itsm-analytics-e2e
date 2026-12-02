"""Mide el contraste WCAG de cada par de color del design system en los dos modos.

Entradas  : ``reporte/diseno/tokens.json`` (DTCG), o la ruta que se pase con ``--tokens``.
Salidas   : ``docs/qa/contraste.md`` con una fila por par y modo, y código de salida 1 si algún par
            queda bajo su mínimo.
Ejecución : ``.venv/Scripts/python -m herramientas.medir_contraste``; solo lee los tokens y
            reescribe el reporte, así que es reejecutable.
"""

import argparse
import json
import logging
import sys
from dataclasses import dataclass
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
RUTA_TOKENS = RAIZ / "reporte" / "diseno" / "tokens.json"
RUTA_REPORTE = RAIZ / "docs" / "qa" / "contraste.md"
MODOS = ("claro", "oscuro")
# WCAG 2.2: 4,5 para texto normal (1.4.3) y 3 para objetos gráficos y bordes de controles (1.4.11).
MINIMO_TEXTO = 4.5
MINIMO_GRAFICO = 3.0
# Pares que el reporte usa: texto o marca, fondo sobre el que se dibuja, mínimo y dónde aparece.
PARES = (
    ("tinta", "lienzo", MINIMO_TEXTO, "texto sobre el lienzo"),
    ("tinta", "panel", MINIMO_TEXTO, "texto de visuales y tablas"),
    ("tintaSuave", "panel", MINIMO_TEXTO, "etiquetas, ejes y etiqueta de filtros"),
    ("tintaSuave", "lienzo", MINIMO_TEXTO, "pie de página"),
    ("principal", "panel", MINIMO_TEXTO, "cifras destacadas y serie principal"),
    ("cabeceraTexto", "cabecera", MINIMO_TEXTO, "título de la cabecera"),
    ("cabeceraSuave", "cabecera", MINIMO_TEXTO, "subtítulo, titular dinámico e íconos del riel"),
    ("cabeceraTexto", "rielMarca", MINIMO_GRAFICO, "ícono de la página activa en el riel"),
    ("tinta", "filtroCaja", MINIMO_TEXTO, "valor de cada filtro"),
    ("tintaSuave", "filtroCaja", MINIMO_TEXTO, "etiqueta de cada chip de filtro"),
    ("serieSecundaria", "panel", MINIMO_GRAFICO, "serie secundaria de un gráfico"),
    ("bien", "panel", MINIMO_GRAFICO, "semáforo: cumple"),
    ("aviso", "panel", MINIMO_GRAFICO, "semáforo: AVISA"),
    ("falla", "panel", MINIMO_GRAFICO, "semáforo: FRENA y fuera de SLA"),
    ("filtroBorde", "panel", MINIMO_GRAFICO, "borde de los chips de filtro y series en gris"),
    ("filtroBorde", "lienzo", MINIMO_GRAFICO, "borde de los chips de filtro sobre el lienzo"),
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


def leer_colores(ruta_tokens: Path) -> dict[str, dict[str, str]]:
    """Lee los colores de cada modo desde el archivo de tokens.

    Args:
        ruta_tokens: archivo DTCG del design system.

    Returns:
        Por modo, el hex de cada rol de color.

    Raises:
        KeyError: si falta un modo en ``color``.
        ValueError: si un color no es un hex de 6 dígitos.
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
            if not (isinstance(valor, str) and len(valor) == 7 and valor.startswith("#")):
                raise ValueError(f"Color inválido en color.{modo}.{rol}: {valor}")
        colores[modo] = roles
    return colores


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
    """
    resultados = []
    for modo in MODOS:
        for rol_frente, rol_fondo, minimo, uso in PARES:
            frente = colores[modo][rol_frente]
            fondo = colores[modo][rol_fondo]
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


def armar_reporte(resultados: list[ResultadoPar]) -> str:
    """Arma el reporte de contraste en Markdown.

    Args:
        resultados: los pares medidos.

    Returns:
        El reporte, con una fila por par y modo y el total que no cumple.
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
    return "\n".join(lineas) + "\n"


def main(argumentos: list[str] | None = None) -> int:
    """Mide el contraste, escribe el reporte y devuelve el código de salida.

    Args:
        argumentos: argumentos de la línea de comandos; None, los del proceso.

    Returns:
        0 si todos los pares cumplen; 1 si alguno queda bajo su mínimo.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--tokens", type=Path, default=RUTA_TOKENS)
    parser.add_argument("--salida", type=Path, default=RUTA_REPORTE)
    opciones = parser.parse_args(argumentos)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    resultados = evaluar_pares(leer_colores(opciones.tokens))
    opciones.salida.parent.mkdir(parents=True, exist_ok=True)
    # newline vacío no traduce los saltos: el reporte queda en LF también en Windows.
    opciones.salida.write_text(armar_reporte(resultados), encoding="utf-8", newline="")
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
    logger.info("Medidos %d pares, %d bajo su mínimo", len(resultados), len(fallas))
    return 1 if fallas else 0


if __name__ == "__main__":
    sys.exit(main())
