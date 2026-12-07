"""Pruebas del exportador del producto gold que no necesitan el almacén.

Entradas  : columnas y lecturas de CC01 armadas aquí.
Salidas   : ninguna; solo comprueban la traducción de tipos y la validación previa.
"""

from datetime import datetime
from decimal import Decimal
from types import SimpleNamespace

import pyarrow as pa
import pytest

from herramientas.exportar_gold import (
    ColumnaOrigen,
    ProductoInvalidoError,
    convertir_cifra,
    convertir_tipo,
    exigir_cifra_cuadrada,
)

RELOJ_CIFRAS = datetime(2017, 2, 18, 15, 0)


def columna(tipo: str, **atributos: object) -> ColumnaOrigen:
    valores = {"precision": None, "escala": None, "precision_fecha": None, **atributos}
    return ColumnaOrigen("objeto", "Columna", tipo, es_nulable=True, **valores)


def lectura(**cambios: object) -> SimpleNamespace:
    base = {
        "IdLote": 52,
        "RelojApi": datetime(2017, 2, 19),
        "RelojCifras": RELOJ_CIFRAS,
        "Resultado": "OK",
        "Valor": Decimal("0.0000"),
        "Detalle": "12 cuadres sin diferencia",
    }
    return SimpleNamespace(**{**base, **cambios})


@pytest.mark.parametrize(
    ("tipo", "atributos", "esperado"),
    [
        ("int", {}, pa.int32()),
        ("tinyint", {}, pa.uint8()),
        ("bit", {}, pa.bool_()),
        ("nvarchar", {}, pa.string()),
        ("date", {}, pa.date32()),
        ("decimal", {"precision": 12, "escala": 4}, pa.decimal128(12, 4)),
        ("datetime2", {"precision_fecha": 0}, pa.timestamp("ms")),
        ("datetime2", {"precision_fecha": 3}, pa.timestamp("ms")),
        ("datetime2", {"precision_fecha": 7}, pa.timestamp("ns")),
    ],
)
def test_cada_tipo_sql_tiene_su_tipo_arrow(tipo, atributos, esperado):
    assert convertir_tipo(columna(tipo, **atributos)) == esperado


def test_un_tipo_sin_traduccion_declarada_falla():
    with pytest.raises(ProductoInvalidoError, match="objeto.Columna: xml"):
        convertir_tipo(columna("xml"))


def test_cc01_en_0_sobre_el_log_completo_permite_exportar():
    assert exigir_cifra_cuadrada(lectura(), "base") == (
        "Lote 52: CC01 en 0, 12 cuadres sin diferencia"
    )


@pytest.mark.parametrize(
    ("cambios", "mensaje"),
    [
        ({"Resultado": None}, "no registró CC01"),
        ({"RelojApi": datetime(2016, 5, 31)}, "no llegó al final del log"),
        ({"Resultado": "FRENA", "Valor": Decimal("1.0000")}, "CC01 FRENA con 1.0000"),
    ],
)
def test_sin_cc01_en_0_sobre_el_log_completo_no_exporta(cambios, mensaje):
    with pytest.raises(ProductoInvalidoError, match=mensaje):
        exigir_cifra_cuadrada(lectura(**cambios), "base")


def test_una_base_sin_lotes_publicados_no_exporta():
    with pytest.raises(ProductoInvalidoError, match="no tiene lotes publicados"):
        exigir_cifra_cuadrada(None, "base")


def test_las_cifras_enteras_salen_sin_decimales():
    assert (convertir_cifra(Decimal("141712.00")), convertir_cifra(Decimal("16.08"))) == (
        141712,
        16.08,
    )
