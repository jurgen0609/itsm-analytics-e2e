"""Pruebas sin base de datos del design system: contraste de los tokens y tema de Power BI.

Entradas  : ``herramientas.medir_contraste``, ``herramientas.generar_tema_pbi``, los tokens y el
            prototipo, de donde salen los tonos derivados.
Salidas   : una prueba por cálculo, por regla del tema, por los pares de contraste, por los tonos
            derivados, por la cobertura de los colores del PBIP y por la frescura de
            ``docs/qa/contraste.md``.
"""

import json
import re

import pytest

from herramientas.generar_tema_pbi import (
    NOMBRE_SALIDA,
    NOMBRE_TEMA,
    armar_tema,
    convertir_a_puntos,
    leer_tokens,
)
from herramientas.medir_contraste import (
    COLORES_SIN_ROL,
    PARES_PROPIOS,
    RUTA_PBIP,
    RUTA_REPORTE,
    RUTA_TOKENS,
    TONOS_DERIVADOS,
    Cobertura,
    armar_reporte,
    buscar_colores_sin_token,
    calcular_razon_contraste,
    componer_sobre,
    evaluar_pares,
    leer_colores,
    leer_pares,
)

CARPETA_DISENO = RUTA_TOKENS.parent
PATRON_MEZCLA_FIJA = re.compile(
    r"color-mix\(in srgb, var\(--(\w+)\) (\d+)%, var\(--(\w+)\)\)",
)
# El PBIP todavía pinta la paleta anterior: cada color que salga de él se quita de esta lista.
COLORES_POR_RETIRAR = frozenset(
    {
        "#0B0E13",
        "#11151B",
        "#1A2028",
        "#1A202800",
        "#1C2128",
        "#23262B",
        "#232A34",
        "#262D37",
        "#2952B8",
        "#2952B81A",
        "#2E3642",
        "#33373E",
        "#43B98E",
        "#59616E",
        "#68737F",
        "#68737F52",
        "#6FA3FF",
        "#6FA3FF24",
        "#7088C8",
        "#848D9A",
        "#848D9A38",
        "#8FB4FF",
        "#9AA3B0",
        "#A9BCEB",
        "#D5D9E0",
        "#E2B04B",
        "#E6E9EE",
        "#E8ECF1",
        "#F3F4F6",
        "#FF7B66",
    }
)


def escribir_tokens(carpeta, cambiar):
    """Escribe una copia de los tokens con un cambio, para probar un caso inválido."""
    tokens = json.loads(RUTA_TOKENS.read_text(encoding="utf-8"))
    cambiar(tokens)
    ruta = carpeta / "tokens.json"
    ruta.write_text(json.dumps(tokens), encoding="utf-8", newline="\n")
    return ruta


# Contraste


def test_blanco_sobre_negro_da_la_razon_maxima():
    assert calcular_razon_contraste("#FFFFFF", "#000000") == pytest.approx(21.0)


def test_la_razon_no_depende_del_orden():
    assert calcular_razon_contraste("#415796", "#FFFFFF") == pytest.approx(
        calcular_razon_contraste("#FFFFFF", "#415796")
    )


def test_un_color_contra_si_mismo_da_uno():
    assert calcular_razon_contraste("#555B69", "#555B69") == pytest.approx(1.0)


def test_gris_de_referencia_coincide_con_wcag():
    # Valor de referencia publicado por las herramientas de WebAIM: #767676 sobre blanco da 4,54.
    assert calcular_razon_contraste("#767676", "#FFFFFF") == pytest.approx(4.54, abs=0.01)


def test_todos_los_pares_del_repo_cumplen():
    pares = leer_pares(RUTA_TOKENS)
    declarados = leer_tokens(RUTA_TOKENS)["$extensions"]["galeria"]["pares"]
    assert len(pares) == len(declarados) + len(PARES_PROPIOS)
    resultados = evaluar_pares(leer_colores(RUTA_TOKENS), pares)
    bajo_minimo = [
        (r.rol_frente, r.rol_fondo, round(r.razon, 2)) for r in resultados if not r.cumple
    ]
    assert bajo_minimo == []


def test_un_par_bajo_su_minimo_aparece_en_el_reporte(tmp_path):
    ruta = escribir_tokens(
        tmp_path, lambda t: t["color"]["claro"]["tintaSuave"].update({"$value": "#B0B0B0"})
    )
    resultados = evaluar_pares(leer_colores(ruta), leer_pares(ruta))
    reporte = armar_reporte(resultados, Cobertura(0, [], {}))
    assert any(not r.cumple and r.rol_frente == "tintaSuave" for r in resultados)
    assert "no cumple" in reporte


@pytest.mark.parametrize("valor", ["415796", "#GGHHII", "#4157961", "#415796XY", "#4157961A"])
def test_un_color_que_no_es_rrggbb_se_rechaza(tmp_path, valor):
    ruta = escribir_tokens(
        tmp_path, lambda t: t["color"]["claro"]["tinta"].update({"$value": valor})
    )
    with pytest.raises(ValueError, match=r"color\.claro\.tinta"):
        leer_colores(ruta)


def test_unos_tokens_sin_pares_se_rechazan(tmp_path):
    ruta = escribir_tokens(tmp_path, lambda t: t["$extensions"]["galeria"].update({"pares": []}))
    with pytest.raises(ValueError, match="ninguno declarado"):
        leer_pares(ruta)


def test_un_par_de_un_tipo_que_no_existe_se_rechaza(tmp_path):
    ruta = escribir_tokens(
        tmp_path, lambda t: t["$extensions"]["galeria"]["pares"][0].update({"tipo": "icono"})
    )
    with pytest.raises(ValueError, match="Tipo inválido"):
        leer_pares(ruta)


# Tonos derivados


@pytest.mark.parametrize(
    ("color", "proporcion", "esperado"),
    [("#000000", 0.2, "#CCCCCC"), ("#415796", 0.0, "#FFFFFF"), ("#415796", 1.0, "#415796")],
)
def test_un_color_se_mezcla_con_su_fondo(color, proporcion, esperado):
    assert componer_sobre(color, "#FFFFFF", proporcion) == esperado


def test_los_tonos_derivados_tienen_los_colores_firmados():
    colores = leer_colores(RUTA_TOKENS)
    assert {tono: colores[tono] for tono in TONOS_DERIVADOS} == {
        "contexto28": "#DDE0E7",
        "contexto45": "#C9CDD9",
        "contexto58": "#B9BFCE",
        "aviso12": "#F2ECE0",
        "accion40": "#B3BCD5",
    }


def test_los_tonos_derivados_son_las_mezclas_del_prototipo():
    prototipo = (CARPETA_DISENO / "prototipo.html").read_text(encoding="utf-8")
    mezclas = PATRON_MEZCLA_FIJA.findall(prototipo)
    assert {base for _, _, base in mezclas} == {"panel"}
    fijos = {(rol, int(porcentaje)) for rol, porcentaje, _ in mezclas}
    # La celda de un mes tiene intensidad variable: su máximo es el tope que calcula sla.js.
    sla = (CARPETA_DISENO / "prototipo" / "sla.js").read_text(encoding="utf-8")
    tope = int(re.search(r"Math\.round\(\((\d+) \* fuera\)", sla).group(1))
    assert set(TONOS_DERIVADOS.values()) == fijos | {("accion", tope)}


def test_los_limites_del_reporte_citan_las_razones_medidas():
    colores = leer_colores(RUTA_TOKENS)
    sobre_lienzo = calcular_razon_contraste(colores["contexto"], colores["lienzo"])
    sobre_panel = calcular_razon_contraste(colores["contexto"], colores["panel"])
    reporte = armar_reporte([], Cobertura(0, [], {}))
    assert f"`contexto` sobre `lienzo` da {sobre_lienzo:.2f}." in reporte
    assert f"(`panel`, {sobre_panel:.2f})" in reporte


# Cobertura del PBIP


def test_el_pbip_solo_pinta_tokens_colores_sin_rol_o_por_retirar():
    cobertura = buscar_colores_sin_token(RUTA_PBIP, leer_colores(RUTA_TOKENS))
    assert set(cobertura.sin_token) == COLORES_POR_RETIRAR
    assert cobertura.literales > len(COLORES_SIN_ROL)


def test_un_color_fuera_de_los_tokens_se_detecta(tmp_path):
    colores = {"tinta": "#1A1F2B"}
    medidas = tmp_path / "Modelo.SemanticModel" / "definition" / "Medidas.tmdl"
    medidas.parent.mkdir(parents=True)
    medidas.write_text(
        'measure X = "#1a1f2b" & "#123456" & "#FFFFFF00" & "rgba(0, 0, 0, 0.16)"',
        encoding="utf-8",
        newline="\n",
    )
    cache = tmp_path / "Modelo.SemanticModel" / ".pbi" / "cache.json"
    cache.parent.mkdir()
    cache.write_text('{"color": "#ABCDEF"}', encoding="utf-8", newline="\n")
    cobertura = buscar_colores_sin_token(tmp_path, colores)
    assert cobertura.sin_token == {"#123456": ["Modelo.SemanticModel/definition/Medidas.tmdl"]}
    assert cobertura.sin_rol == ["#FFFFFF00", "rgba(0,0,0,0.16)"]
    assert cobertura.literales == 4
    assert "#123456" in armar_reporte([], cobertura)


def test_el_reporte_de_contraste_esta_al_dia():
    colores = leer_colores(RUTA_TOKENS)
    esperado = armar_reporte(
        evaluar_pares(colores, leer_pares(RUTA_TOKENS)),
        buscar_colores_sin_token(RUTA_PBIP, colores),
    )
    assert RUTA_REPORTE.read_text(encoding="utf-8") == esperado


# Tema de Power BI


@pytest.mark.parametrize(("pixeles", "puntos"), [(12, 9.0), (13, 10.0), (14, 10.5), (40, 30.0)])
def test_convierte_pixeles_a_puntos_al_medio_punto(pixeles, puntos):
    assert convertir_a_puntos(pixeles) == puntos


def test_el_tema_toma_los_colores_y_las_series_de_los_tokens():
    colores = leer_colores(RUTA_TOKENS)
    tema = armar_tema(leer_tokens(RUTA_TOKENS))
    assert tema["name"] == NOMBRE_TEMA
    assert tema["dataColors"] == [
        colores["principal"],
        colores["serieSecundaria"],
        colores["tintaSuave"],
    ]
    assert (tema["good"], tema["neutral"], tema["bad"]) == (
        colores["bien"],
        colores["aviso"],
        colores["falla"],
    )
    assert tema["textClasses"]["label"]["color"] == colores["tintaSuave"]


def test_la_pagina_deja_ver_el_chrome():
    tema = armar_tema(leer_tokens(RUTA_TOKENS))
    assert tema["visualStyles"]["page"]["*"]["background"][0]["transparency"] == 100


def test_los_visuales_son_una_superficie_flotante():
    tokens = leer_tokens(RUTA_TOKENS)
    panel = leer_colores(RUTA_TOKENS)["panel"]
    estilo = armar_tema(tokens)["visualStyles"]["*"]["*"]
    assert estilo["background"][0]["color"]["solid"]["color"] == panel
    assert estilo["border"][0]["color"]["solid"]["color"] == panel
    assert estilo["border"][0]["radius"] == tokens["dimension"]["radio"]["$value"]["value"]
    assert estilo["dropShadow"] == [
        {
            "show": True,
            "position": "Outer",
            "preset": "Custom",
            "color": {"solid": {"color": "#000000"}},
            "transparency": 93,
            "angle": 90,
            "shadowDistance": 6,
            "shadowBlur": 20,
            "shadowSpread": 0,
        }
    ]


@pytest.mark.parametrize("visual", ["slicer", "actionButton"])
def test_lo_que_va_sobre_el_riel_no_lleva_sombra(visual):
    estilos = armar_tema(leer_tokens(RUTA_TOKENS))["visualStyles"]
    assert estilos[visual]["*"]["dropShadow"] == [{"show": False}]


def test_el_tema_generado_del_repo_esta_al_dia():
    ruta = CARPETA_DISENO / NOMBRE_SALIDA
    assert json.loads(ruta.read_text(encoding="utf-8")) == armar_tema(leer_tokens(RUTA_TOKENS))
