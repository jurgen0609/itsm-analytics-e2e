"""Pruebas sin base de datos del design system: contraste de los tokens y tema de Power BI.

Entradas  : ``herramientas.medir_contraste``, ``herramientas.generar_tema_pbi`` y los tokens.
Salidas   : una prueba por cálculo, por regla del tema, por par de contraste de los dos modos, por
            la cobertura de los colores del PBIP y por la frescura de ``docs/qa/contraste.md``.
"""

import json

import pytest

from herramientas.generar_tema_pbi import (
    RUTA_TOKENS,
    armar_tema,
    convertir_a_puntos,
    leer_tokens,
    resolver_color_borde,
)
from herramientas.medir_contraste import (
    COLORES_SIN_ROL,
    MODOS,
    PARES,
    RUTA_PBIP,
    RUTA_REPORTE,
    Cobertura,
    armar_reporte,
    buscar_colores_sin_token,
    calcular_razon_contraste,
    componer_sobre,
    evaluar_pares,
    leer_colores,
    resolver_fondo,
)

# Contraste


def test_blanco_sobre_negro_da_la_razon_maxima():
    assert calcular_razon_contraste("#FFFFFF", "#000000") == pytest.approx(21.0)


def test_la_razon_no_depende_del_orden():
    assert calcular_razon_contraste("#2952B8", "#FFFFFF") == pytest.approx(
        calcular_razon_contraste("#FFFFFF", "#2952B8")
    )


def test_un_color_contra_si_mismo_da_uno():
    assert calcular_razon_contraste("#59616E", "#59616E") == pytest.approx(1.0)


def test_gris_de_referencia_coincide_con_wcag():
    # Valor de referencia publicado por las herramientas de WebAIM: #767676 sobre blanco da 4,54.
    assert calcular_razon_contraste("#767676", "#FFFFFF") == pytest.approx(4.54, abs=0.01)


def test_todos_los_pares_del_repo_cumplen_en_los_dos_modos():
    resultados = evaluar_pares(leer_colores(RUTA_TOKENS))
    assert len(resultados) == len(PARES) * len(MODOS)
    bajo_minimo = [
        (r.modo, r.rol_frente, r.rol_fondo, round(r.razon, 2)) for r in resultados if not r.cumple
    ]
    assert bajo_minimo == []


def test_un_par_bajo_su_minimo_aparece_en_el_reporte(tmp_path):
    tokens = json.loads(RUTA_TOKENS.read_text(encoding="utf-8"))
    tokens["color"]["claro"]["tintaSuave"]["$value"] = "#B0B0B0"
    ruta = tmp_path / "tokens.json"
    ruta.write_text(json.dumps(tokens), encoding="utf-8")
    resultados = evaluar_pares(leer_colores(ruta))
    reporte = armar_reporte(resultados, Cobertura(0, [], {}))
    assert any(not r.cumple and r.rol_frente == "tintaSuave" for r in resultados)
    assert "no cumple" in reporte


def test_un_color_mal_escrito_se_rechaza(tmp_path):
    tokens = json.loads(RUTA_TOKENS.read_text(encoding="utf-8"))
    tokens["color"]["oscuro"]["tinta"]["$value"] = "E8ECF1"
    ruta = tmp_path / "tokens.json"
    ruta.write_text(json.dumps(tokens), encoding="utf-8")
    with pytest.raises(ValueError, match=r"color\.oscuro\.tinta"):
        leer_colores(ruta)


@pytest.mark.parametrize("valor", ["#GGHHII", "#2952B81", "#2952B8XY"])
def test_un_hex_con_digitos_invalidos_se_rechaza(tmp_path, valor):
    tokens = json.loads(RUTA_TOKENS.read_text(encoding="utf-8"))
    tokens["color"]["claro"]["chip"]["$value"] = valor
    ruta = tmp_path / "tokens.json"
    ruta.write_text(json.dumps(tokens), encoding="utf-8")
    with pytest.raises(ValueError, match=r"color\.claro\.chip"):
        leer_colores(ruta)


@pytest.mark.parametrize(
    ("tenue", "base", "esperado"),
    [
        ("#00000080", "#FFFFFF", "#7F7F7F"),
        ("#2952B800", "#F3F4F6", "#F3F4F6"),
        ("#2952B8FF", "#FFFFFF", "#2952B8"),
    ],
)
def test_un_tenue_se_compone_sobre_su_base(tenue, base, esperado):
    assert componer_sobre(tenue, base) == esperado


def test_un_fondo_tenue_se_mide_compuesto_y_sin_base_se_rechaza():
    colores = {"lienzo": "#F3F4F6", "principalTenue": "#2952B81A"}
    nombre, color = resolver_fondo(colores, ("principalTenue", "lienzo"))
    assert (nombre, color) == (
        "principalTenue sobre lienzo",
        componer_sobre("#2952B81A", "#F3F4F6"),
    )
    with pytest.raises(ValueError, match="no declara su base"):
        resolver_fondo(colores, "principalTenue")


def test_el_pbip_solo_pinta_tokens_o_colores_sin_rol():
    cobertura = buscar_colores_sin_token(RUTA_PBIP, leer_colores(RUTA_TOKENS))
    assert cobertura.sin_token == {}
    assert cobertura.literales > len(COLORES_SIN_ROL)


def test_un_color_fuera_de_los_tokens_se_detecta(tmp_path):
    colores = {"claro": {"tinta": "#1F2430"}, "oscuro": {"tinta": "#E8ECF1"}}
    medidas = tmp_path / "Modelo.SemanticModel" / "definition" / "Medidas.tmdl"
    medidas.parent.mkdir(parents=True)
    medidas.write_text(
        'measure X = "#1f2430" & "#123456" & "#FFFFFF00" & "rgba(0, 0, 0, 0.16)"', encoding="utf-8"
    )
    cache = tmp_path / "Modelo.SemanticModel" / ".pbi" / "cache.json"
    cache.parent.mkdir()
    cache.write_text('{"color": "#ABCDEF"}', encoding="utf-8")
    cobertura = buscar_colores_sin_token(tmp_path, colores)
    assert cobertura.sin_token == {"#123456": ["Modelo.SemanticModel/definition/Medidas.tmdl"]}
    assert cobertura.sin_rol == ["#FFFFFF00", "rgba(0,0,0,0.16)"]
    assert cobertura.literales == 4
    assert "#123456" in armar_reporte([], cobertura)


def test_el_reporte_de_contraste_esta_al_dia():
    colores = leer_colores(RUTA_TOKENS)
    esperado = armar_reporte(evaluar_pares(colores), buscar_colores_sin_token(RUTA_PBIP, colores))
    assert RUTA_REPORTE.read_text(encoding="utf-8") == esperado


# Tema de Power BI


@pytest.mark.parametrize(("pixeles", "puntos"), [(12, 9.0), (13, 10.0), (14, 10.5), (40, 30.0)])
def test_convierte_pixeles_a_puntos_al_medio_punto(pixeles, puntos):
    assert convertir_a_puntos(pixeles) == puntos


@pytest.mark.parametrize("modo", MODOS)
def test_el_tema_toma_los_colores_del_modo(modo):
    tokens = leer_tokens(RUTA_TOKENS)
    colores = {rol: nodo["$value"] for rol, nodo in tokens["color"][modo].items()}
    tema = armar_tema(tokens, modo)
    assert tema["dataColors"][0] == colores["principal"]
    assert (tema["good"], tema["neutral"], tema["bad"]) == (
        colores["bien"],
        colores["aviso"],
        colores["falla"],
    )
    assert tema["textClasses"]["label"]["color"] == colores["tintaSuave"]


@pytest.mark.parametrize("modo", MODOS)
def test_la_pagina_deja_ver_el_chrome(modo):
    tema = armar_tema(leer_tokens(RUTA_TOKENS), modo)
    assert tema["visualStyles"]["page"]["*"]["background"][0]["transparency"] == 100


@pytest.mark.parametrize("modo", MODOS)
def test_los_visuales_van_en_panel_con_borde_y_radio(modo):
    tokens = leer_tokens(RUTA_TOKENS)
    colores = {rol: nodo["$value"] for rol, nodo in tokens["color"][modo].items()}
    estilo = armar_tema(tokens, modo)["visualStyles"]["*"]["*"]
    assert estilo["background"][0]["show"] is True
    assert estilo["background"][0]["color"]["solid"]["color"] == colores["panel"]
    assert estilo["border"][0]["radius"] == tokens["dimension"]["radio"]["$value"]["value"]
    assert len(estilo["border"][0]["color"]["solid"]["color"]) == len("#RRGGBB")


@pytest.mark.parametrize(
    ("borde", "esperado"),
    [("#D5D9E0", "#D5D9E0"), ("#D5D9E0ff", "#D5D9E0"), ("#2E364200", "#1A2028")],
)
def test_el_borde_sale_como_rrggbb_y_transparente_toma_el_panel(borde, esperado):
    assert resolver_color_borde({"bordePanel": borde, "panel": "#1A2028"}) == esperado


def test_un_borde_semitransparente_se_rechaza():
    with pytest.raises(ValueError, match="borde inválido"):
        resolver_color_borde({"bordePanel": "#D5D9E080", "panel": "#FFFFFF"})


@pytest.mark.parametrize("modo", MODOS)
def test_el_tema_generado_del_repo_esta_al_dia(modo):
    ruta = RUTA_TOKENS.parent / f"tema-{modo}.json"
    assert json.loads(ruta.read_text(encoding="utf-8")) == armar_tema(
        leer_tokens(RUTA_TOKENS), modo
    )
