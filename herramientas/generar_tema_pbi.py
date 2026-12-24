"""Genera el tema de Power BI del reporte desde los tokens del design system.

Entradas  : ``reporte/diseno/tokens.json`` (DTCG), con los colores en ``color.claro``, la sombra en
            ``elevacion`` y los roles de serie en ``$extensions.galeria.series``.
Salidas   : ``reporte/diseno/tema.json``, un tema de informe de Power BI con la paleta, los
            colores semánticos, las clases de texto, los visuales como superficie flotante (fondo
            ``panel``, radio y sombra, sin borde visible) y la página transparente para que se vea
            el chrome. Declara en ``$schema`` el ``reportThemeSchema`` de la versión de Desktop, y
            así la capa ``reporte`` del gate lo valida.
Ejecución : ``.venv/Scripts/python -m herramientas.generar_tema_pbi``; reescribe la salida, así que
            es reejecutable.
"""

import argparse
import json
import logging
import math
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
RUTA_TOKENS = RAIZ / "reporte" / "diseno" / "tokens.json"
CARPETA_SALIDA = RAIZ / "reporte" / "diseno"
NOMBRE_SALIDA = "tema.json"
NOMBRE_TEMA = "Servicio de TI de Andelia"
# Esquema de temas de la versión de Power BI Desktop con la que se construye el reporte (2.160).
ESQUEMA_TEMA = (
    "https://raw.githubusercontent.com/microsoft/powerbi-desktop-samples/main/"
    "Report%20Theme%20JSON%20Schema/reportThemeSchema-2.160.json"
)
# Power BI expresa los tamaños de letra del tema en puntos: 1 px son 0,75 pt a 96 ppp.
PUNTOS_POR_PIXEL = 0.75
TRANSPARENCIA_TOTAL = 100
ALFA_MAXIMO = 255
# Visuales que van sobre el riel o la cabecera: no son una superficie y no llevan sombra.
VISUALES_SIN_SOMBRA = ("slicer", "actionButton")

logger = logging.getLogger(__name__)


def leer_tokens(ruta_tokens: Path) -> dict:
    """Lee el archivo de tokens.

    Args:
        ruta_tokens: archivo DTCG del design system.

    Returns:
        El contenido del archivo.
    """
    return json.loads(ruta_tokens.read_text(encoding="utf-8"))


def leer_pixeles(tokens: dict, *ruta: str) -> float:
    """Lee una dimensión en px por su ruta dentro de los tokens.

    Args:
        tokens: contenido del archivo de tokens.
        *ruta: claves desde la raíz hasta el token, como ``"tipo", "tamano", "cuerpo"``.

    Returns:
        El valor en px.

    Raises:
        ValueError: si la dimensión no está en px.
    """
    nodo = tokens
    for clave in ruta:
        nodo = nodo[clave]
    valor = nodo["$value"]
    if valor.get("unit") != "px":
        raise ValueError(f"Dimensión inválida en {'.'.join(ruta)}: {valor}")
    return valor["value"]


def convertir_a_puntos(pixeles: float) -> float:
    """Convierte un tamaño de letra de px a pt, con medio punto de precisión.

    Args:
        pixeles: tamaño en px.

    Returns:
        El tamaño en pt redondeado a 0,5.
    """
    return round(pixeles * PUNTOS_POR_PIXEL * 2) / 2


def armar_color_solido(color_hex: str) -> dict:
    """Arma el objeto de color sólido que usan los estilos de visual.

    Args:
        color_hex: color como ``#RRGGBB``.

    Returns:
        El objeto ``{"solid": {"color": ...}}``.
    """
    return {"solid": {"color": color_hex}}


def armar_sombra(tokens: dict) -> dict:
    """Arma la sombra de los visuales desde la elevación de la superficie.

    Args:
        tokens: contenido del archivo de tokens; el color de la sombra es ``#RRGGBBAA``.

    Returns:
        La propiedad ``dropShadow`` del tema, que lleva la transparencia aparte del color.
    """
    color = tokens["elevacion"]["color"]["$value"]
    alfa = int(color[7:9], 16) / ALFA_MAXIMO
    derecha = leer_pixeles(tokens, "elevacion", "desplazamientoX")
    abajo = leer_pixeles(tokens, "elevacion", "desplazamientoY")
    return {
        "show": True,
        "position": "Outer",
        "preset": "Custom",
        "color": armar_color_solido(color[:7]),
        "transparency": round((1 - alfa) * TRANSPARENCIA_TOTAL),
        "angle": round(math.degrees(math.atan2(abajo, derecha))) % 360,
        "shadowDistance": round(math.hypot(derecha, abajo)),
        "shadowBlur": leer_pixeles(tokens, "elevacion", "desenfoque"),
        "shadowSpread": leer_pixeles(tokens, "elevacion", "extension"),
    }


def armar_tema(tokens: dict) -> dict:
    """Arma el tema de Power BI.

    Args:
        tokens: contenido del archivo de tokens.

    Returns:
        El tema como diccionario, listo para serializar.

    Raises:
        KeyError: si un rol de color no existe en los tokens.
    """
    colores = {
        rol: nodo["$value"]
        for rol, nodo in tokens["color"]["claro"].items()
        if not rol.startswith("$")
    }
    series = tokens["$extensions"]["galeria"]["series"]
    familia = tokens["tipo"]["familia"]["$value"][0]
    familia_semibold = tokens["tipo"]["familiaSemibold"]["$value"][0]
    tamano_etiqueta = convertir_a_puntos(leer_pixeles(tokens, "tipo", "tamano", "etiqueta"))
    tamano_cuerpo = convertir_a_puntos(leer_pixeles(tokens, "tipo", "tamano", "cuerpo"))
    tamano_kpi = convertir_a_puntos(leer_pixeles(tokens, "tipo", "tamano", "kpi"))
    return {
        "$schema": ESQUEMA_TEMA,
        "name": NOMBRE_TEMA,
        "dataColors": [colores[rol] for rol in series],
        "foreground": colores["tinta"],
        "foregroundNeutralSecondary": colores["tintaSuave"],
        "background": colores["panel"],
        "backgroundLight": colores["lienzo"],
        "backgroundNeutral": colores["borde"],
        "tableAccent": colores["principal"],
        "good": colores["bien"],
        "neutral": colores["aviso"],
        "bad": colores["falla"],
        "maximum": colores["principal"],
        "center": colores["serieSecundaria"],
        "minimum": colores["panel"],
        "hyperlink": colores["principal"],
        "visitedHyperlink": colores["principal"],
        "textClasses": {
            "callout": {"fontSize": tamano_kpi, "fontFace": familia, "color": colores["tinta"]},
            "title": {
                "fontSize": tamano_cuerpo,
                "fontFace": familia_semibold,
                "color": colores["tinta"],
            },
            "header": {
                "fontSize": tamano_cuerpo,
                "fontFace": familia_semibold,
                "color": colores["tinta"],
            },
            "label": {
                "fontSize": tamano_etiqueta,
                "fontFace": familia,
                "color": colores["tintaSuave"],
            },
        },
        "visualStyles": {
            "*": {
                "*": {
                    "background": [
                        {
                            "show": True,
                            "color": armar_color_solido(colores["panel"]),
                            "transparency": 0,
                        }
                    ],
                    # El borde lleva el color del panel: no se ve y conserva el radio.
                    "border": [
                        {
                            "show": True,
                            "color": armar_color_solido(colores["panel"]),
                            "radius": leer_pixeles(tokens, "dimension", "radio"),
                        }
                    ],
                    "dropShadow": [armar_sombra(tokens)],
                    "title": [
                        {
                            "fontFamily": familia_semibold,
                            "fontSize": tamano_cuerpo,
                            "fontColor": armar_color_solido(colores["tinta"]),
                        }
                    ],
                }
            },
            "page": {
                "*": {
                    "background": [{"transparency": TRANSPARENCIA_TOTAL}],
                    "outspace": [{"color": armar_color_solido(colores["lienzo"])}],
                }
            },
            **{visual: {"*": {"dropShadow": [{"show": False}]}} for visual in VISUALES_SIN_SOMBRA},
        },
    }


def main(argumentos: list[str] | None = None) -> int:
    """Genera el tema.

    Args:
        argumentos: argumentos de la línea de comandos; None, los del proceso.

    Returns:
        0 al terminar.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--tokens", type=Path, default=RUTA_TOKENS)
    parser.add_argument("--carpeta", type=Path, default=CARPETA_SALIDA)
    opciones = parser.parse_args(argumentos)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    tema = armar_tema(leer_tokens(opciones.tokens))
    ruta_salida = opciones.carpeta / NOMBRE_SALIDA
    texto = json.dumps(tema, ensure_ascii=False, indent=2) + "\n"
    # newline vacío no traduce los saltos: el tema queda en LF también en Windows.
    ruta_salida.write_text(texto, encoding="utf-8", newline="")
    logger.info("Generado el tema en %s", ruta_salida)
    return 0


if __name__ == "__main__":
    sys.exit(main())
