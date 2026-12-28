"""Pruebas sin base de datos del design system: contraste de los tokens.

Entradas  : ``herramientas.medir_contraste`` y ``docs/tokens.json``.
Salidas   : una prueba por cálculo, por los pares de contraste, por los tonos derivados y por la
            detección de un color fuera de los tokens.
"""

import json

import pytest

from herramientas.medir_contraste import (
    PARES_PROPIOS,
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
    declarados = json.loads(RUTA_TOKENS.read_text(encoding="utf-8"))["$extensions"]["galeria"][
        "pares"
    ]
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


def test_los_limites_del_reporte_citan_las_razones_medidas():
    colores = leer_colores(RUTA_TOKENS)
    sobre_lienzo = calcular_razon_contraste(colores["contexto"], colores["lienzo"])
    sobre_panel = calcular_razon_contraste(colores["contexto"], colores["panel"])
    reporte = armar_reporte([], Cobertura(0, [], {}))
    assert f"`contexto` sobre `lienzo` da {sobre_lienzo:.2f}." in reporte
    assert f"(`panel`, {sobre_panel:.2f})" in reporte


# Cobertura del PBIP


def test_un_color_fuera_de_los_tokens_se_detecta(tmp_path):
    colores = {"tinta": "#1A1F2B"}
    medidas = tmp_path / "Modelo.SemanticModel" / "definition" / "Medidas.tmdl"
    medidas.parent.mkdir(parents=True)
    medidas.write_text(
        'measure X = "#1a1f2b" & "#123456" & "#FFFFFF00" & "#00000012"',
        encoding="utf-8",
        newline="\n",
    )
    cache = tmp_path / "Modelo.SemanticModel" / ".pbi" / "cache.json"
    cache.parent.mkdir()
    cache.write_text('{"color": "#ABCDEF"}', encoding="utf-8", newline="\n")
    cobertura = buscar_colores_sin_token(tmp_path, colores)
    assert cobertura.sin_token == {"#123456": ["Modelo.SemanticModel/definition/Medidas.tmdl"]}
    assert cobertura.sin_rol == ["#FFFFFF00", "#00000012"]
    assert cobertura.literales == 4
    assert "#123456" in armar_reporte([], cobertura)


# Tema de Power BI
