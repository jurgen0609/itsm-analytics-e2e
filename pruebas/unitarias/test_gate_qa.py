"""Pruebas sin base de datos del gate QA: veredicto, resultados del CI y revisiones puras.

Entradas  : ``herramientas.gate_qa`` y documentos armados en una carpeta temporal.
Salidas   : una prueba por regla del veredicto, de la simulación, de la cifra de control, de la
            documentación y de la lista negra.
"""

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
    RUTA_INDICE_ADR,
    CapaFallidaError,
    LecturaCifra,
    ResultadoCapa,
    armar_argumentos_simulacion,
    armar_reporte,
    buscar_lista_negra,
    consolidar,
    es_go,
    escribir_resultado,
    evaluar_cifra,
    evaluar_simulacion,
    leer_resultados,
    resumir_pytest,
    revisar_documentacion,
)

FINAL_LOG = datetime(2017, 2, 19)
RELOJ_CIFRAS = datetime(2017, 2, 18, 15, 0)
ADR_COMPLETO = (
    "# ADR\n\n## Contexto\n\nx\n\n## Decisión\n\nx\n\n## Alternativas\n\nx\n\n## Consecuencias\n"
)
PUNTO_MEDIO = chr(0xB7)
RAYA_LARGA = chr(0x2014)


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
    resultados["cuadre_modelo"] = ResultadoCapa("cuadre_modelo", ESTADO_NO_APLICA, "sin modelo")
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
    contenido["docs/arquitectura.md"] = "Ver [la lista](../../lista.txt).\n"
    archivos = armar_repo(tmp_path, contenido)
    assert revisar_documentacion(tmp_path, archivos) == [
        "docs/arquitectura.md:1: enlace roto ../../lista.txt"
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
    contenido["docs/arquitectura.md"] = "[readme](../README.md) y [raíz](/LICENSE)\n"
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
