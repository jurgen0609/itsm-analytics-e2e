"""Pruebas sin Desktop del cuadre del modelo contra la sección 8 de la spec.

Entradas  : ``herramientas.cuadre_modelo``, una sección 8 de ejemplo y ``docs/spec.md`` del repo.
Salidas   : una prueba por regla de lectura de la spec, de la huella y de la evaluación.
"""

from decimal import Decimal
from pathlib import Path

import pytest

from herramientas.cuadre_modelo import (
    CODIGO_PORCENTAJE,
    RUTA_SPEC,
    CifraEsperada,
    CuadreInvalidoError,
    armar_evidencia,
    calcular_huella,
    comparar,
    evaluar_cuadre,
    leer_numero,
    leer_seccion8,
)

SECCION8 = """# Spec

## 8. Cifra de control

| Cifra | Valor | Dónde cuadra | Origen |
|---|---|---|---|
| Eventos en RAW | 141.712 | RAW | §15 |
| Eventos en `hecho_transicion` | 141.702 | gold | resta |
| Incidentes en `hecho_incidente` | 24.918 | gold, reporte | §15 |
| Incidentes con fecha de resolución | 24.905 | gold | §13 |
| Incidentes con `made_sla=true` | 15.803 (63,4 %) | gold, reporte | §15 |
| Mediana de horas a resolución | 16,08 | reporte | §15 |
| Promedio de horas a resolución | 167,28 | reporte | §15 |
| Incidentes con `reopen_count` > 0 | 275 | gold, reporte | §15 |
| Suma de `reassignment_count` | 23.414 | gold, reporte | §15 |

## 9. Criterio de hecho

| Cifra | 1 | x | x |
"""
HUELLA = "abc123"
MEDICION_CUADRA = {
    "medido": "2026-12-03 10:00",
    "desktop": "2.160",
    "cifras": [
        {"codigo": "eventos_raw", "obtenido": None, "esperadoCfg": 141712.0},
        {"codigo": "eventos_transicion", "obtenido": 141702, "esperadoCfg": 141702.0},
        {"codigo": "incidentes", "obtenido": 24918, "esperadoCfg": 24918.0},
        {"codigo": "incidentes_resueltos", "obtenido": 24905, "esperadoCfg": 24905.0},
        {"codigo": "incidentes_en_sla", "obtenido": 15803, "esperadoCfg": 15803.0},
        {"codigo": "pct_en_sla", "obtenido": 63.40092350933547, "esperadoCfg": None},
        {"codigo": "mediana_horas_resolucion", "obtenido": 16.0833, "esperadoCfg": 16.08},
        {"codigo": "promedio_horas_resolucion", "obtenido": 167.28006919, "esperadoCfg": 167.28},
        {"codigo": "incidentes_reabiertos", "obtenido": 275, "esperadoCfg": 275.0},
        {"codigo": "suma_reasignaciones", "obtenido": 23414, "esperadoCfg": 23414.0},
    ],
}
MEDIANA = CifraEsperada("mediana_horas_resolucion", "Mediana", Decimal("16.08"), 2)
INCIDENTES = CifraEsperada("incidentes", "Incidentes", Decimal(24918), 0)


def medicion_con(codigo: str, **cambios: float | None) -> dict:
    cifras = [
        {**fila, **cambios} if fila["codigo"] == codigo else fila
        for fila in MEDICION_CUADRA["cifras"]
    ]
    return {**MEDICION_CUADRA, "cifras": cifras}


def evidencia_de(medicion: dict) -> dict:
    return armar_evidencia(leer_seccion8(SECCION8), medicion, HUELLA)


# Lectura de la spec


def test_numero_en_espanol():
    assert leer_numero("141.712") == (Decimal(141712), 0)
    assert leer_numero(" 16,08 ") == (Decimal("16.08"), 2)


def test_numero_invalido_falla():
    with pytest.raises(CuadreInvalidoError, match="Valor inválido"):
        leer_numero("s/d")


def test_seccion8_trae_las_nueve_filas_y_el_porcentaje():
    cifras = leer_seccion8(SECCION8)
    assert len(cifras) == 10
    assert cifras["incidentes_en_sla"].valor == Decimal(15803)
    assert cifras[CODIGO_PORCENTAJE] == CifraEsperada(
        CODIGO_PORCENTAJE, "% en SLA (K1)", Decimal("63.4"), 1
    )
    assert cifras["promedio_horas_resolucion"].decimales == 2


def test_la_spec_del_repo_se_lee_entera():
    cifras = leer_seccion8(RUTA_SPEC.read_text(encoding="utf-8"))
    assert len(cifras) == 10


def test_fila_renombrada_falla():
    texto = SECCION8.replace("Suma de `reassignment_count`", "Suma de reasignaciones")
    with pytest.raises(CuadreInvalidoError, match="sin código: Suma de reasignaciones"):
        leer_seccion8(texto)


def test_fila_faltante_falla():
    texto = SECCION8.replace("| Eventos en RAW | 141.712 | RAW | §15 |\n", "")
    with pytest.raises(CuadreInvalidoError, match="no trae: eventos_raw"):
        leer_seccion8(texto)


def test_spec_sin_seccion8_falla():
    with pytest.raises(CuadreInvalidoError, match="no tiene la sección"):
        leer_seccion8("# Spec\n")


# Huella


def test_huella_ignora_crlf_y_cambia_con_el_contenido(tmp_path: Path):
    tablas = tmp_path / "tables"
    tablas.mkdir()
    (tablas / "Medidas.tmdl").write_bytes(b"measure A = 1\n")
    huella_lf = calcular_huella(tmp_path)
    (tablas / "Medidas.tmdl").write_bytes(b"measure A = 1\r\n")
    assert calcular_huella(tmp_path) == huella_lf
    (tablas / "Medidas.tmdl").write_bytes(b"measure A = 2\n")
    assert calcular_huella(tmp_path) != huella_lf


# Comparación


def test_mediana_redondea_a_los_decimales_de_la_spec():
    assert comparar(MEDIANA, 16.0833, 16.08) is None
    assert "el modelo da 16.085" in comparar(MEDIANA, 16.085, 16.08)


def test_un_conteo_exige_igualdad_exacta():
    assert comparar(INCIDENTES, 24918.0, 24918.0) is None
    assert comparar(INCIDENTES, 24917.6, 24918.0) is not None


def test_cfg_distinta_de_la_spec_falla():
    assert "cfg trae 24917" in comparar(INCIDENTES, 24918, 24917.0)
    assert "no la trae" in comparar(INCIDENTES, 24918, None)


def test_cifra_en_blanco_falla():
    assert "no la calcula" in comparar(INCIDENTES, None, 24918.0)


# Evaluación de la evidencia


def test_todo_cuadra():
    detalle = evaluar_cuadre(leer_seccion8(SECCION8), evidencia_de(MEDICION_CUADRA), HUELLA)
    assert detalle.startswith("9 cifras de la sección 8 cuadran con el modelo medido el 2026")
    assert "no aplica: eventos_raw" in detalle


def test_la_evidencia_marca_cada_cifra_y_lo_que_no_aplica():
    evidencia = evidencia_de(MEDICION_CUADRA)
    assert [fila["codigo"] for fila in evidencia["noAplica"]] == ["eventos_raw"]
    assert len(evidencia["cifras"]) == 9
    assert all(fila["cuadra"] for fila in evidencia["cifras"])
    porcentaje = next(f for f in evidencia["cifras"] if f["codigo"] == CODIGO_PORCENTAJE)
    assert porcentaje["nota"].startswith("K1")


def test_una_cifra_fuera_falla_con_su_motivo():
    evidencia = evidencia_de(medicion_con("suma_reasignaciones", obtenido=23413))
    assert not next(f for f in evidencia["cifras"] if f["codigo"] == "suma_reasignaciones")[
        "cuadra"
    ]
    with pytest.raises(CuadreInvalidoError, match="no cuadran con el modelo: 1") as error:
        evaluar_cuadre(leer_seccion8(SECCION8), evidencia, HUELLA)
    assert "suma_reasignaciones: el modelo da 23413" in error.value.salida


def test_la_spec_cambiada_despues_de_medir_falla():
    evidencia = evidencia_de(MEDICION_CUADRA)
    spec_nueva = SECCION8.replace("| 275 |", "| 276 |")
    with pytest.raises(CuadreInvalidoError, match="no cuadran"):
        evaluar_cuadre(leer_seccion8(spec_nueva), evidencia, HUELLA)


def test_huella_vieja_falla():
    with pytest.raises(CuadreInvalidoError, match="El TMDL cambió"):
        evaluar_cuadre(leer_seccion8(SECCION8), evidencia_de(MEDICION_CUADRA), "otra")


def test_evidencia_ausente_falla():
    with pytest.raises(CuadreInvalidoError, match="Falta docs/qa/cuadre-modelo.json"):
        evaluar_cuadre(leer_seccion8(SECCION8), None, HUELLA)


def test_cifra_ausente_en_la_evidencia_falla():
    evidencia = evidencia_de(MEDICION_CUADRA)
    evidencia["cifras"] = [f for f in evidencia["cifras"] if f["codigo"] != CODIGO_PORCENTAJE]
    with pytest.raises(CuadreInvalidoError) as error:
        evaluar_cuadre(leer_seccion8(SECCION8), evidencia, HUELLA)
    assert "pct_en_sla: falta en la evidencia" in error.value.salida
