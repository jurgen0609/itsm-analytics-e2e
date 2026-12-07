"""Pruebas sin base de datos del gate QA: veredicto, resultados del CI y revisiones puras.

Entradas  : ``herramientas.gate_qa`` y documentos armados en una carpeta temporal.
Salidas   : una prueba por regla del veredicto, de la simulación, de la cifra de control, de la
            documentación, de la lista negra y del Best Practice Analyzer.
"""

import json
from datetime import datetime
from pathlib import Path

import pytest

from herramientas.gate_qa import (
    CAPAS,
    CAPAS_ALMACEN,
    DOCUMENTOS_OBLIGATORIOS,
    ESTADO_FALLA,
    ESTADO_NO_APLICA,
    ESTADO_OK,
    MODO_CI,
    NIVEL_COMPLETO,
    NIVEL_RAPIDO,
    REGLA_MEDIDAS_SIN_USO,
    RUTA_INDICE_ADR,
    CapaFallidaError,
    EsquemaNoPublicadoError,
    HallazgoBpa,
    LecturaCifra,
    NoAplica,
    ResultadoCapa,
    armar_argumentos_simulacion,
    armar_reporte,
    buscar_lista_negra,
    capa_bpa,
    capa_propios,
    consolidar,
    es_go,
    escribir_resultado,
    evaluar_cifra,
    evaluar_simulacion,
    filtrar_hallazgos_bpa,
    leer_hallazgos_bpa,
    leer_medidas_reporte,
    leer_resultados,
    leer_tipos_visual,
    listar_documentos_pbir,
    resumir_pytest,
    revisar_documentacion,
    tipar_temas,
    validar_contra_esquemas,
    versiones_anteriores,
)

FINAL_LOG = datetime(2017, 2, 19)
RELOJ_CIFRAS = datetime(2017, 2, 18, 15, 0)
ADR_COMPLETO = (
    "# ADR\n\n## Contexto\n\nx\n\n## Decisión\n\nx\n\n## Alternativas\n\nx\n\n## Consecuencias\n"
)
PUNTO_MEDIO = chr(0xB7)
RAYA_LARGA = chr(0x2014)
URL_PAGINA = "https://esquemas.prueba/page/schema.json"
URL_MEDIDA = "https://esquemas.prueba/medida/schema.json"


def todas_ok() -> dict[str, ResultadoCapa]:
    return {capa: ResultadoCapa(capa, ESTADO_OK, "bien") for capa in CAPAS}


def armar_repo(raiz: Path, archivos: dict[str, str]) -> list[str]:
    for ruta, texto in archivos.items():
        destino = raiz / ruta
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(texto, encoding="utf-8")
    return sorted(archivos)


def repo_completo() -> dict[str, str]:
    return {
        **{documento: "texto\n" for documento in DOCUMENTOS_OBLIGATORIOS},
        "docs/adr/0001-una-decision.md": ADR_COMPLETO,
        RUTA_INDICE_ADR: "- [0001](0001-una-decision.md)\n",
    }


# Veredicto


def test_es_go_con_todas_las_capas_ok():
    assert es_go(consolidar(todas_ok()))


def test_no_aplica_no_bloquea():
    resultados = todas_ok()
    resultados["reporte"] = ResultadoCapa("reporte", ESTADO_NO_APLICA, "llega en T7")
    assert es_go(consolidar(resultados))


def test_una_capa_con_falla_es_no_go():
    resultados = todas_ok()
    resultados["estilo"] = ResultadoCapa("estilo", ESTADO_FALLA, "ruff check: código de salida 1")
    assert not es_go(consolidar(resultados))


def test_una_capa_sin_resultado_es_no_go():
    resultados = todas_ok()
    del resultados["integracion"]
    consolidados = consolidar(resultados)
    faltante = next(r for r in consolidados if r.capa == "integracion")
    assert faltante.estado == ESTADO_FALLA
    assert "Sin resultado" in faltante.detalle
    assert not es_go(consolidados)


def test_sin_resultados_no_es_go():
    assert not es_go([])


def sin_capas_del_almacen() -> dict[str, ResultadoCapa]:
    return {capa: r for capa, r in todas_ok().items() if capa not in CAPAS_ALMACEN}


def test_rapido_sin_pipeline_no_exige_las_capas_del_almacen():
    consolidados = consolidar(sin_capas_del_almacen(), nivel=NIVEL_RAPIDO, sin_pipeline=True)
    omitidas = [r for r in consolidados if r.capa in CAPAS_ALMACEN]
    assert [r.estado for r in omitidas] == [ESTADO_NO_APLICA] * len(CAPAS_ALMACEN)
    assert all("no toca el pipeline" in r.detalle for r in omitidas)
    assert es_go(consolidados)


@pytest.mark.parametrize(
    ("nivel", "sin_pipeline"),
    [(NIVEL_RAPIDO, False), (NIVEL_COMPLETO, True), (NIVEL_COMPLETO, False)],
)
def test_las_capas_del_almacen_ausentes_son_no_go(nivel: str, sin_pipeline: bool):
    consolidados = consolidar(sin_capas_del_almacen(), nivel=nivel, sin_pipeline=sin_pipeline)
    assert not es_go(consolidados)


def test_rapido_sin_pipeline_sigue_exigiendo_las_demas_capas():
    resultados = sin_capas_del_almacen()
    del resultados["documentacion"]
    assert not es_go(consolidar(resultados, nivel=NIVEL_RAPIDO, sin_pipeline=True))


def test_rapido_sin_pipeline_respeta_la_falla_de_una_capa_que_corrio():
    resultados = sin_capas_del_almacen()
    resultados["integracion"] = ResultadoCapa("integracion", ESTADO_FALLA, "pytest: 1")
    assert not es_go(consolidar(resultados, nivel=NIVEL_RAPIDO, sin_pipeline=True))


@pytest.mark.parametrize(("nivel", "paso"), [(NIVEL_RAPIDO, "30d"), (NIVEL_COMPLETO, "7d")])
def test_el_paso_de_la_simulacion_depende_del_nivel(nivel: str, paso: str):
    argumentos = armar_argumentos_simulacion(nivel)
    assert argumentos[argumentos.index("--paso") + 1] == paso
    assert argumentos[argumentos.index("--hasta") + 1] == "2017-02-19"


@pytest.mark.parametrize("nivel", [NIVEL_RAPIDO, NIVEL_COMPLETO])
def test_el_reporte_dice_el_nivel(nivel: str):
    reporte = armar_reporte(consolidar(todas_ok()), MODO_CI, "commit x", nivel)
    assert f"Modo ci, nivel {nivel}, commit x" in reporte


def test_los_resultados_del_ci_van_y_vuelven_por_json(tmp_path: Path):
    original = ResultadoCapa("estilo", ESTADO_FALLA, "ruff: 1 hallazgo", 3.2, "E501 línea larga")
    escribir_resultado(original, tmp_path / "qa-estilo")
    assert leer_resultados(tmp_path) == {"estilo": original}


def test_una_capa_repetida_en_el_ci_es_invalida(tmp_path: Path):
    resultado = ResultadoCapa("estilo", ESTADO_OK, "bien")
    escribir_resultado(resultado, tmp_path / "job-a")
    escribir_resultado(resultado, tmp_path / "job-b")
    with pytest.raises(ValueError, match="repetida"):
        leer_resultados(tmp_path)


def test_el_reporte_lleva_el_veredicto_y_la_salida_de_la_falla():
    resultados = todas_ok()
    resultados["seguridad"] = ResultadoCapa("seguridad", ESTADO_FALLA, "gitleaks: 1", 1.0, "leak")
    reporte = armar_reporte(consolidar(resultados), MODO_CI, "commit abc1234, árbol limpio")
    assert reporte.startswith("# Gate QA: NO-GO")
    assert "| seguridad | FALLA | gitleaks: 1 | 1 |" in reporte
    assert "### seguridad" in reporte


def test_el_reporte_escapa_la_barra_del_detalle():
    reporte = armar_reporte([ResultadoCapa("estilo", ESTADO_OK, "a | b")], MODO_CI, "commit x")
    assert "a \\| b" in reporte


def test_propios_no_aplica_en_el_ci():
    assert isinstance(capa_propios(MODO_CI), NoAplica)


# Best Practice Analyzer

SALIDA_BPA = "\n".join(
    [
        "Tabular Editor 2.28.0",
        "Loading model...",
        "Running Best Practice Analyzer...",
        "=================================",
        'Measure [HTML Tarjeta] violates rule "[Maintenance] Remove unnecessary measures"',
        'Measure [PA Muerta] violates rule "[Maintenance] Remove unnecessary measures"',
        "Column 'Incidente'[Horas] violates rule \"[Performance] Do not use floating point\"",
        "=================================",
    ]
)


def test_bpa_lee_cada_hallazgo():
    hallazgos = leer_hallazgos_bpa(SALIDA_BPA)
    assert len(hallazgos) == 3
    assert hallazgos[0] == HallazgoBpa("Measure [HTML Tarjeta]", REGLA_MEDIDAS_SIN_USO)
    assert hallazgos[2].objeto == "Column 'Incidente'[Horas]"


def test_bpa_sin_hallazgos_da_lista_vacia():
    assert leer_hallazgos_bpa("Loading model...\nRunning Best Practice Analyzer...\n") == []


@pytest.mark.parametrize(
    "salida",
    [
        "Loading model...\nError loading file: TmdlFormatException\n",
        "Running Best Practice Analyzer...\nError loading file\n",
        "",
    ],
)
def test_bpa_sin_cargar_el_modelo_falla(salida: str):
    with pytest.raises(CapaFallidaError, match="no cargó"):
        leer_hallazgos_bpa(salida)


def test_bpa_con_un_hallazgo_que_no_se_puede_leer_falla():
    salida = "Running Best Practice Analyzer...\nMeasure [X] violates the rule Y\n"
    with pytest.raises(CapaFallidaError, match="formato"):
        leer_hallazgos_bpa(salida)


def test_bpa_descarta_solo_las_medidas_sin_uso_que_usa_el_reporte():
    pendientes = filtrar_hallazgos_bpa(leer_hallazgos_bpa(SALIDA_BPA), {"HTML Tarjeta", "Horas"})
    assert [hallazgo.objeto for hallazgo in pendientes] == [
        "Measure [PA Muerta]",
        "Column 'Incidente'[Horas]",
    ]


def test_bpa_lee_las_medidas_del_reporte(tmp_path: Path):
    visual = {
        "visual": {
            "query": {"Values": [{"Measure": {"Expression": {}, "Property": "HTML Tarjeta"}}]},
            "objects": {"color": [{"Column": {"Expression": {}, "Property": "NombreModo"}}]},
        }
    }
    armar_repo(
        tmp_path,
        {
            "pbip/X.Report/definition/pages/p1/visuals/v1/visual.json": json.dumps(visual),
            "pbip/X.Report/.pbi/cache.json": json.dumps({"Measure": {"Property": "Cache"}}),
        },
    )
    assert leer_medidas_reporte(tmp_path) == {"HTML Tarjeta"}


def test_bpa_no_aplica_en_el_ci():
    assert isinstance(capa_bpa(MODO_CI), NoAplica)


# pytest


def test_resumen_de_pytest():
    salida = "....\n========== 12 passed in 3.10s ==========\n"
    assert resumir_pytest(salida) == "12 passed in 3.10s"


def test_pytest_con_pruebas_saltadas_falla():
    with pytest.raises(CapaFallidaError, match="saltó"):
        resumir_pytest("..s\n10 passed, 1 skipped in 2.00s\n")


# Simulación y cifra de control


def test_simulacion_con_todos_los_lotes_publicados():
    detalle = evaluar_simulacion({"publicado": 53}, [("AVISA", "RE01", 40)])
    assert detalle == "53 lotes publicados, 0 FRENA; AVISA por lotes: RE01 40"


def test_simulacion_con_una_regla_frena_falla():
    with pytest.raises(CapaFallidaError, match="GR01"):
        evaluar_simulacion({"publicado": 52, "frenado": 1}, [("FRENA", "GR01", 1)])


def test_simulacion_con_un_lote_fallido_falla():
    with pytest.raises(CapaFallidaError, match="fallido 1"):
        evaluar_simulacion({"publicado": 52, "fallido": 1}, [])


def test_simulacion_sin_lotes_falla():
    with pytest.raises(CapaFallidaError, match="no dejó lotes"):
        evaluar_simulacion({}, [])


def test_cifra_en_cero_al_final_del_log():
    lectura = LecturaCifra(53, FINAL_LOG, RELOJ_CIFRAS, "OK", 0, "12 cuadres sin diferencia")
    assert evaluar_cifra(lectura) == "Lote 53: CC01 en 0, 12 cuadres sin diferencia"


def test_cifra_antes_del_final_del_log_falla():
    lectura = LecturaCifra(10, datetime(2016, 5, 1), RELOJ_CIFRAS, "OK", 0, "3 cuadres")
    with pytest.raises(CapaFallidaError, match="no llegó al final del log"):
        evaluar_cifra(lectura)


def test_cifra_con_diferencias_falla():
    lectura = LecturaCifra(53, FINAL_LOG, RELOJ_CIFRAS, "FRENA", 1, "incidentes: 24917 de 24918")
    with pytest.raises(CapaFallidaError, match="CC01 FRENA"):
        evaluar_cifra(lectura)


def test_cifra_sin_lotes_o_sin_cc01_falla():
    with pytest.raises(CapaFallidaError, match="Sin lotes"):
        evaluar_cifra(None)
    with pytest.raises(CapaFallidaError, match="no registró CC01"):
        evaluar_cifra(LecturaCifra(5, FINAL_LOG, RELOJ_CIFRAS, None, None, None))


# Documentación y lista negra


def test_documentacion_completa(tmp_path: Path):
    archivos = armar_repo(tmp_path, repo_completo())
    assert revisar_documentacion(tmp_path, archivos) == []


def test_documento_obligatorio_faltante(tmp_path: Path):
    contenido = repo_completo()
    del contenido["LICENSE"]
    archivos = armar_repo(tmp_path, contenido)
    assert revisar_documentacion(tmp_path, archivos) == ["Falta LICENSE"]


def test_adr_sin_alternativas(tmp_path: Path):
    contenido = repo_completo()
    contenido["docs/adr/0002-otra.md"] = ADR_COMPLETO.replace("## Alternativas", "## Opciones")
    contenido[RUTA_INDICE_ADR] += "- [0002](0002-otra.md)\n"
    archivos = armar_repo(tmp_path, contenido)
    assert revisar_documentacion(tmp_path, archivos) == [
        "docs/adr/0002-otra.md: faltan las secciones Alternativas"
    ]


def test_punto_medio_y_raya_larga(tmp_path: Path):
    contenido = repo_completo()
    contenido["README.md"] = f"uno\ndos {PUNTO_MEDIO} tres\ncuatro {RAYA_LARGA} cinco\n"
    archivos = armar_repo(tmp_path, contenido)
    assert revisar_documentacion(tmp_path, archivos) == [
        "README.md:2: punto medio",
        "README.md:3: raya larga",
    ]


def test_indice_de_adr_faltante(tmp_path: Path):
    contenido = repo_completo()
    del contenido[RUTA_INDICE_ADR]
    archivos = armar_repo(tmp_path, contenido)
    assert revisar_documentacion(tmp_path, archivos) == [f"Falta {RUTA_INDICE_ADR}"]


def test_indice_de_adr_sin_un_adr(tmp_path: Path):
    contenido = repo_completo()
    contenido["docs/adr/0002-otra.md"] = ADR_COMPLETO
    archivos = armar_repo(tmp_path, contenido)
    assert revisar_documentacion(tmp_path, archivos) == [f"{RUTA_INDICE_ADR}: falta 0002-otra.md"]


def test_enlace_relativo_roto(tmp_path: Path):
    contenido = repo_completo()
    contenido["README.md"] = "uno\nVer [la guía](docs/falta.md#paso-1).\n"
    archivos = armar_repo(tmp_path, contenido)
    assert revisar_documentacion(tmp_path, archivos) == ["README.md:2: enlace roto docs/falta.md"]


def test_enlace_que_sale_del_repo(tmp_path: Path):
    contenido = repo_completo()
    contenido["docs/plan.md"] = "Ver [la lista](../../lista.txt).\n"
    archivos = armar_repo(tmp_path, contenido)
    assert revisar_documentacion(tmp_path, archivos) == [
        "docs/plan.md:1: enlace roto ../../lista.txt"
    ]


def test_enlaces_validos_y_los_que_no_se_revisan(tmp_path: Path):
    contenido = repo_completo()
    contenido["docs/img/captura de prueba.png"] = "png\n"
    contenido["README.md"] = (
        "[spec](docs/spec.md#2-fuente) y [ADR](docs/adr/) y [arriba](#resumen)\n"
        '![captura](docs/img/captura%20de%20prueba.png "título")\n'
        "[sitio](https://example.com/falta.md) y [correo](mailto:a@example.com)\n"
        "```text\n[en un bloque](no/existe.md)\n```\n"
    )
    contenido["docs/plan.md"] = "[readme](../README.md) y [raíz](/LICENSE)\n"
    archivos = armar_repo(tmp_path, contenido)
    assert revisar_documentacion(tmp_path, archivos) == []


def test_un_archivo_binario_no_se_revisa(tmp_path: Path):
    archivos = armar_repo(tmp_path, repo_completo())
    (tmp_path / "logo.png").write_bytes(b"\x89PNG\xff\xfe")
    assert revisar_documentacion(tmp_path, [*archivos, "logo.png"]) == []


def test_lista_negra_da_archivo_y_linea_sin_el_termino(tmp_path: Path):
    archivos = armar_repo(tmp_path, {"README.md": "uno\nNombre De Cliente aquí\n", "a.py": "x\n"})
    coincidencias = buscar_lista_negra(["nombre de cliente", ""], tmp_path, archivos)
    assert coincidencias == ["README.md:2"]
    assert all("cliente" not in coincidencia.casefold() for coincidencia in coincidencias)


def test_lista_negra_sin_coincidencias(tmp_path: Path):
    archivos = armar_repo(tmp_path, {"README.md": "texto público\n"})
    assert buscar_lista_negra(["secreto"], tmp_path, archivos) == []


# PBIP contra sus esquemas


def obtener_esquema_de_prueba(url: str) -> dict:
    esquemas = {
        URL_PAGINA: {
            "$schema": "http://json-schema.org/draft-07/schema#",
            "type": "object",
            "required": ["name"],
            "properties": {"name": {"type": "string"}, "width": {"$ref": URL_MEDIDA}},
        },
        URL_MEDIDA: {"$schema": "http://json-schema.org/draft-07/schema#", "type": "number"},
    }
    return esquemas[url]


def test_pbir_lee_solo_los_archivos_con_esquema_y_salta_la_cache(tmp_path: Path):
    armar_repo(
        tmp_path,
        {
            "r.Report/definition/pages/p1/page.json": (
                f'{{"$schema": "{URL_PAGINA}", "name": "p1"}}'
            ),
            "r.Report/StaticResources/tema.json": '{"name": "tema"}',
            "r.SemanticModel/.pbi/cache.json": f'{{"$schema": "{URL_PAGINA}"}}',
            "r.Report/fondo.svg": "<svg/>",
        },
    )
    assert list(listar_documentos_pbir(tmp_path)) == ["r.Report/definition/pages/p1/page.json"]


def test_pbir_con_json_roto_falla(tmp_path: Path):
    armar_repo(tmp_path, {"r.Report/definition/report.json": "{"})
    with pytest.raises(CapaFallidaError, match="JSON inválido"):
        listar_documentos_pbir(tmp_path)


def test_pbir_valido_contra_su_esquema_y_sus_referencias():
    documentos = {"page.json": {"$schema": URL_PAGINA, "name": "p1", "width": 1920}}
    assert validar_contra_esquemas(documentos, obtener_esquema_de_prueba) == ([], {}, [])


def test_pbir_que_rompe_su_esquema_da_archivo_y_ruta_del_dato():
    documentos = {"page.json": {"$schema": URL_PAGINA, "name": "p1", "width": "ancho"}}
    problemas = validar_contra_esquemas(documentos, obtener_esquema_de_prueba).problemas
    assert len(problemas) == 1
    assert problemas[0].startswith("page.json: /width: ")


URL_REPORTE = "https://esquemas.test/report/{}/schema.json"
ESQUEMA_REPORTE = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "type": "object",
    "properties": {
        "$schema": {"const": URL_REPORTE.format("3.2.0")},
        "layoutOptimization": {"type": "string"},
    },
    "additionalProperties": False,
}


def obtener_esquema_publicado_hasta(version: str):
    """Arma un obtener_esquema donde solo la versión dada de URL_REPORTE está publicada."""

    def obtener(url: str) -> dict:
        if url != URL_REPORTE.format(version):
            raise EsquemaNoPublicadoError(f"El esquema {url} no está publicado")
        return ESQUEMA_REPORTE

    return obtener


def test_versiones_anteriores_bajan_la_menor_hasta_cero():
    assert versiones_anteriores(URL_REPORTE.format("3.2.1")) == [
        URL_REPORTE.format("3.1.0"),
        URL_REPORTE.format("3.0.0"),
    ]
    assert versiones_anteriores("https://esquemas.test/sin-version.json") == []


def test_esquema_no_publicado_se_valida_contra_la_version_publicada_mas_alta():
    declarada = URL_REPORTE.format("3.4.0")
    documentos = {"report.json": {"$schema": declarada, "layoutOptimization": 1}}
    validacion = validar_contra_esquemas(documentos, obtener_esquema_publicado_hasta("3.2.0"))
    assert validacion.sustituciones == {declarada: URL_REPORTE.format("3.2.0")}
    assert validacion.problemas[0].startswith("report.json: /layoutOptimization: ")


def test_con_esquema_sustituido_solo_la_diferencia_de_version_va_a_aviso():
    declarada = URL_REPORTE.format("3.4.0")
    documentos = {"report.json": {"$schema": declarada, "layoutOptimization": "x", "nueva": 2}}
    validacion = validar_contra_esquemas(documentos, obtener_esquema_publicado_hasta("3.2.0"))
    assert validacion.problemas == []
    assert validacion.avisos == [
        f"report.json: /: nueva no existe en {URL_REPORTE.format('3.2.0')}"
    ]


def test_con_su_propio_esquema_una_propiedad_desconocida_frena():
    declarada = URL_REPORTE.format("3.2.0")
    documentos = {"report.json": {"$schema": declarada, "nueva": 2}}
    validacion = validar_contra_esquemas(documentos, obtener_esquema_publicado_hasta("3.2.0"))
    assert validacion.avisos == []
    assert validacion.problemas[0].startswith("report.json: /: Additional properties")


def test_esquema_sin_ninguna_version_publicada_frena():
    documentos = {"report.json": {"$schema": URL_REPORTE.format("3.4.0")}}
    with pytest.raises(EsquemaNoPublicadoError, match=r"3\.4\.0"):
        validar_contra_esquemas(documentos, obtener_esquema_publicado_hasta("4.0.0"))


# Tema de Power BI tipado por tipo de visual

URL_TEMA = "https://esquemas.prueba/reportThemeSchema-1.0.json"
# Reproduce la forma del esquema de Microsoft: slicer tipado y el resto por un comodín sin tipos.
ESQUEMA_TEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "type": "object",
    "properties": {
        "visualStyles": {
            "type": "object",
            "properties": {
                "slicer": {
                    "type": "object",
                    "properties": {
                        "*": {
                            "type": "object",
                            "properties": {
                                "border": {
                                    "type": "array",
                                    "items": {
                                        "type": "object",
                                        "properties": {"radius": {"type": "number"}},
                                    },
                                }
                            },
                        }
                    },
                }
            },
            "additionalProperties": {
                "type": "object",
                "additionalProperties": {
                    "type": "object",
                    "additionalProperties": {"type": "array"},
                },
            },
        }
    },
}


def obtener_esquema_tema(url: str) -> dict:
    if url != URL_TEMA:
        raise EsquemaNoPublicadoError(f"El esquema {url} no está publicado")
    return ESQUEMA_TEMA


def armar_tema_prueba(radio) -> dict:
    return {"$schema": URL_TEMA, "visualStyles": {"*": {"*": {"border": [{"radius": radio}]}}}}


def test_un_radio_de_texto_pasa_el_comodin_y_frena_tipado():
    documentos = {"tema.json": armar_tema_prueba("doce")}
    assert validar_contra_esquemas(documentos, obtener_esquema_tema).problemas == []
    tipados = tipar_temas(documentos, ["slicer"])
    problemas = validar_contra_esquemas(tipados, obtener_esquema_tema).problemas
    assert len(problemas) == 1
    assert problemas[0].startswith(
        "tema.json (bloque * por tipo de visual): /visualStyles/slicer/*/border/0/radius: "
    )


def test_un_radio_numerico_pasa_tipado():
    tipados = tipar_temas({"tema.json": armar_tema_prueba(12)}, ["slicer", "image"])
    assert validar_contra_esquemas(tipados, obtener_esquema_tema).problemas == []


def test_tipar_respeta_el_tipo_que_el_tema_ya_declara_y_salta_lo_que_no_es_tema():
    tema = armar_tema_prueba(12)
    propio = {"*": {"border": [{"radius": 4}]}}
    tema["visualStyles"]["slicer"] = propio
    documentos = {
        "tema.json": tema,
        "page.json": {"$schema": URL_PAGINA, "visualStyles": tema["visualStyles"]},
        "sin-bloque.json": {"$schema": URL_TEMA, "visualStyles": {}},
    }
    copias = tipar_temas(documentos, ["image", "slicer"])
    assert list(copias) == ["tema.json (bloque * por tipo de visual)"]
    estilos = copias["tema.json (bloque * por tipo de visual)"]["visualStyles"]
    assert estilos["slicer"] == propio
    assert estilos["image"] == {"*": tema["visualStyles"]["*"]["*"]}
    assert "image" not in tema["visualStyles"]


def test_leer_tipos_visual_da_cada_tipo_una_vez_sin_grupos_ni_cache(tmp_path: Path):
    visuales = "r.Report/definition/pages/p1/visuals"
    armar_repo(
        tmp_path,
        {
            f"{visuales}/a/visual.json": '{"visual": {"visualType": "slicer"}}',
            f"{visuales}/b/visual.json": '{"visual": {"visualType": "image"}}',
            f"{visuales}/c/visual.json": '{"visual": {"visualType": "slicer"}}',
            f"{visuales}/g/visual.json": '{"visualGroup": {"displayName": "Grupo"}}',
            "r.Report/.pbi/definition/pages/p1/visuals/d/visual.json": (
                '{"visual": {"visualType": "cache"}}'
            ),
        },
    )
    assert leer_tipos_visual(tmp_path) == ["image", "slicer"]
