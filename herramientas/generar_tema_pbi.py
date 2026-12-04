"""Genera el tema de Power BI del reporte desde los tokens del design system.

Entradas  : ``reporte/diseno/tokens.json`` (DTCG) y el modo (``claro`` u ``oscuro``).
Salidas   : ``reporte/diseno/tema-<modo>.json``, un tema de informe de Power BI con la paleta, los
            colores semánticos, las clases de texto, los visuales sobre fondo ``panel`` con borde
            ``bordePanel`` y el radio del design system, y la página transparente para que se vea
            el chrome. Declara en ``$schema`` el ``reportThemeSchema`` de la versión de Desktop,
            y así la capa ``reporte`` del gate lo valida.
Ejecución : ``.venv/Scripts/python -m herramientas.generar_tema_pbi --modo claro``; reescribe la
            salida, así que es reejecutable.
"""

import argparse
import json
import logging
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
RUTA_TOKENS = RAIZ / "reporte" / "diseno" / "tokens.json"
CARPETA_SALIDA = RAIZ / "reporte" / "diseno"
MODOS = ("claro", "oscuro")
NOMBRE_TEMA = "Observatorio de servicio TI"
# Esquema de temas de la versión de Power BI Desktop con la que se construye el reporte (2.160).
ESQUEMA_TEMA = (
    "https://raw.githubusercontent.com/microsoft/powerbi-desktop-samples/main/"
    "Report%20Theme%20JSON%20Schema/reportThemeSchema-2.160.json"
)
# Power BI expresa los tamaños de letra del tema en puntos: 1 px son 0,75 pt a 96 ppp.
PUNTOS_POR_PIXEL = 0.75
# La paleta de series va de la serie que lidera a las de apoyo; no repite los semánticos.
ROLES_SERIES = ("principal", "serieSecundaria", "tintaSuave", "cabeceraSuave")
TRANSPARENCIA_TOTAL = 100
# Un color #RRGGBBAA con alfa 00 es transparente: el tema de Power BI solo recibe #RRGGBB.
LARGO_HEX_CON_ALFA = 9
ALFA_TRANSPARENTE = "00"
ALFA_OPACO = "FF"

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


def resolver_color_borde(colores: dict) -> str:
    """Resuelve el color del borde de los visuales en el formato que acepta el tema.

    Args:
        colores: colores del modo, por rol.

    Returns:
        ``bordePanel`` como ``#RRGGBB``; si es transparente, el color de ``panel``, que lo hace
        invisible y conserva el radio.

    Raises:
        ValueError: si ``bordePanel`` es semitransparente, que el tema no puede expresar.
    """
    borde = colores["bordePanel"]
    if len(borde) != LARGO_HEX_CON_ALFA:
        return borde
    alfa = borde[-2:].upper()
    if alfa == ALFA_TRANSPARENTE:
        return colores["panel"]
    if alfa == ALFA_OPACO:
        return borde[:-2]
    raise ValueError(f"Color de borde inválido para el tema: {borde}")


def armar_tema(tokens: dict, modo: str) -> dict:
    """Arma el tema de Power BI de un modo.

    Args:
        tokens: contenido del archivo de tokens.
        modo: ``claro`` u ``oscuro``.

    Returns:
        El tema como diccionario, listo para serializar.

    Raises:
        KeyError: si el modo o un rol de color no existe en los tokens.
    """
    colores = {
        rol: nodo["$value"]
        for rol, nodo in tokens["color"][modo].items()
        if not rol.startswith("$")
    }
    familia = tokens["tipo"]["familia"]["$value"][0]
    familia_semibold = tokens["tipo"]["familiaSemibold"]["$value"][0]
    tamano_etiqueta = convertir_a_puntos(leer_pixeles(tokens, "tipo", "tamano", "etiqueta"))
    tamano_cuerpo = convertir_a_puntos(leer_pixeles(tokens, "tipo", "tamano", "cuerpo"))
    tamano_kpi = convertir_a_puntos(leer_pixeles(tokens, "tipo", "tamano", "kpi"))
    radio = leer_pixeles(tokens, "dimension", "radio")
    return {
        "$schema": ESQUEMA_TEMA,
        "name": f"{NOMBRE_TEMA} ({modo})",
        "dataColors": [colores[rol] for rol in ROLES_SERIES],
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
                    "border": [
                        {
                            "show": True,
                            "color": armar_color_solido(resolver_color_borde(colores)),
                            "radius": radio,
                        }
                    ],
                    "dropShadow": [{"show": False}],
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
        },
    }


def main(argumentos: list[str] | None = None) -> int:
    """Genera el tema del modo pedido.

    Args:
        argumentos: argumentos de la línea de comandos; None, los del proceso.

    Returns:
        0 al terminar.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--modo", choices=MODOS, required=True)
    parser.add_argument("--tokens", type=Path, default=RUTA_TOKENS)
    parser.add_argument("--carpeta", type=Path, default=CARPETA_SALIDA)
    opciones = parser.parse_args(argumentos)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    tema = armar_tema(leer_tokens(opciones.tokens), opciones.modo)
    ruta_salida = opciones.carpeta / f"tema-{opciones.modo}.json"
    texto = json.dumps(tema, ensure_ascii=False, indent=2) + "\n"
    # newline vacío no traduce los saltos: el tema queda en LF también en Windows.
    ruta_salida.write_text(texto, encoding="utf-8", newline="")
    logger.info("Generado el tema %s en %s", opciones.modo, ruta_salida)
    return 0


if __name__ == "__main__":
    sys.exit(main())
