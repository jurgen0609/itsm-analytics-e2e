"""Pruebas sin base de datos de las cifras de SLA, Backlog, Traspasos y Confianza del rediseño.

Entradas  : ``herramientas.bloques_detalle`` con incidentes y cambios de grupo hechos a mano.
Salidas   : una prueba por regla: incumplimientos por mes y prioridad, grupo a cargo a una fecha,
            tramos de antigüedad, semanas recortadas, cambios de grupo y traspasos por par.
"""

from datetime import date, datetime

import pytest

from herramientas.bloques_detalle import (
    armar_antiguedad,
    armar_cambios,
    armar_confianza,
    armar_flujo,
    armar_meses_por_grupo,
    armar_prioridades,
    armar_rutas,
    armar_tiempo_por_sla,
    buscar_grupo,
)

CORTE = date(2016, 4, 30)


def crear_resuelto(
    numero: str = "I1",
    *,
    cumple_sla: bool = True,
    grupo: str = "Grupo A",
    prioridad: str = "3 - Moderate",
    horas: float = 1.0,
    cambios: int = 0,
) -> dict:
    """Arma un incidente resuelto con las columnas que usan estos bloques."""
    return {
        "NumeroIncidente": numero,
        "NombreGrupo": grupo,
        "NombrePrioridad": prioridad,
        "CumpleSla": cumple_sla,
        "HorasAResolucion": horas,
        "CantidadReasignaciones": cambios,
    }


def crear_vida(numero: str, apertura: datetime, fin: datetime | None = None) -> dict:
    """Arma un incidente con su apertura y su fin, para medir el backlog y el flujo."""
    return {
        "NumeroIncidente": numero,
        "FechaApertura": apertura,
        "FechaResolucion": fin,
        "FechaCierre": fin,
    }


def crear_evento(fecha: datetime, grupo: str, anterior: str | None = None) -> dict:
    """Arma un cambio de grupo; sin grupo anterior, es el evento que abre el incidente."""
    return {
        "FechaEvento": fecha,
        "Grupo": grupo,
        "GrupoAnterior": anterior,
        "EsTraspasoGrupo": anterior is not None,
    }


def test_los_meses_solo_traen_a_quien_incumplio_en_el_periodo():
    marzo = [crear_resuelto(cumple_sla=False), crear_resuelto(grupo="Grupo B", cumple_sla=False)]
    abril = [crear_resuelto(cumple_sla=False), crear_resuelto(), crear_resuelto(grupo="Grupo B")]
    medidas = armar_meses_por_grupo(abril, {"2016-03": marzo, "2016-04": abril})
    assert medidas == {"Grupo A": [[1, 1], [1, 2]]}


def test_una_prioridad_sin_incumplimientos_si_aparece():
    resueltos = [
        crear_resuelto(prioridad="4 - Low"),
        crear_resuelto(prioridad="1 - Critical", cumple_sla=False),
    ]
    assert armar_prioridades(resueltos) == {"1 - Critical": [1, 1], "4 - Low": [0, 1]}


def test_el_tiempo_de_un_lado_sin_casos_es_nulo():
    tiempo = armar_tiempo_por_sla([crear_resuelto(horas=2), crear_resuelto(horas=4)])
    assert tiempo["cumplieron"]["mediana"] == pytest.approx(3)
    assert tiempo["incumplieron"] is None


@pytest.mark.parametrize(
    ("dia", "grupo"),
    [
        (date(2016, 2, 28), "Grupo A"),
        (date(2016, 3, 9), "Grupo A"),
        (date(2016, 3, 10), "Grupo B"),
    ],
)
def test_el_grupo_a_cargo_es_el_del_ultimo_cambio_hasta_ese_dia(dia, grupo):
    eventos = [
        crear_evento(datetime(2016, 3, 1), "Grupo A"),
        crear_evento(datetime(2016, 3, 10, 23), "Grupo B", "Grupo A"),
    ]
    assert buscar_grupo(eventos, dia) == grupo


@pytest.mark.parametrize(
    ("apertura", "tramo"),
    [
        (datetime(2016, 4, 29), 0),
        (datetime(2016, 4, 28), 1),
        (datetime(2016, 4, 23), 1),
        (datetime(2016, 4, 22), 2),
        (datetime(2016, 3, 31), 2),
        (datetime(2016, 3, 30), 3),
    ],
)
def test_el_tope_exacto_de_dias_queda_en_el_tramo_menor(apertura, tramo):
    eventos = {"I1": [crear_evento(apertura, "Grupo A")]}
    [fila] = armar_antiguedad([crear_vida("I1", apertura)], eventos, CORTE)
    assert fila["tramos"].index(1) == tramo


def test_lo_resuelto_hasta_el_corte_o_abierto_despues_no_es_backlog():
    incidentes = [
        crear_vida("I1", datetime(2016, 4, 1), datetime(2016, 4, 30, 18)),
        crear_vida("I2", datetime(2016, 5, 1)),
    ]
    assert armar_antiguedad(incidentes, {}, CORTE) == []


def test_primero_va_el_grupo_con_mas_incidentes_viejos():
    aperturas = {
        "I1": datetime(2016, 4, 30),
        "I2": datetime(2016, 4, 30),
        "I3": datetime(2016, 3, 1),
    }
    duenos = {"I1": "Grupo A", "I2": "Grupo A", "I3": "Grupo B"}
    incidentes = [crear_vida(numero, apertura) for numero, apertura in aperturas.items()]
    eventos = {
        numero: [crear_evento(apertura, duenos[numero])] for numero, apertura in aperturas.items()
    }
    grupos = [fila["grupo"] for fila in armar_antiguedad(incidentes, eventos, CORTE)]
    assert grupos == ["Grupo B", "Grupo A"]


def test_el_flujo_recorta_las_semanas_y_cuenta_cada_lado():
    abiertos = [crear_vida("I1", datetime(2016, 4, 3)), crear_vida("I2", datetime(2016, 4, 4))]
    resueltos = [crear_vida("I3", datetime(2016, 3, 1), datetime(2016, 4, 10, 23))]
    semanas = armar_flujo(abiertos, resueltos, date(2016, 4, 1), CORTE)
    assert semanas[:2] == [
        {"desde": "2016-04-01", "hasta": "2016-04-03", "abiertos": 1, "resueltos": 0},
        {"desde": "2016-04-04", "hasta": "2016-04-10", "abiertos": 1, "resueltos": 1},
    ]
    assert semanas[-1]["hasta"] == "2016-04-30"


def test_la_ultima_columna_junta_desde_4_cambios():
    resueltos = [
        crear_resuelto(cambios=0),
        crear_resuelto(cambios=4, horas=10),
        crear_resuelto(cambios=9, horas=20, cumple_sla=False),
    ]
    cambios = armar_cambios(resueltos)
    assert cambios["total"] == 13
    assert [columna["resueltos"] for columna in cambios["columnas"]] == [1, 0, 0, 0, 2]
    assert cambios["columnas"][1]["mediana"] is None
    assert cambios["columnas"][4]["enSla"] == 1
    assert cambios["columnas"][4]["mediana"] == pytest.approx(15)


def test_un_par_junta_sus_dos_sentidos_y_empieza_por_el_mayor():
    dia = datetime(2016, 3, 1)
    eventos = {
        "I1": [
            crear_evento(dia, "Grupo A"),
            crear_evento(dia, "Grupo B", "Grupo A"),
            crear_evento(dia, "Grupo A", "Grupo B"),
            crear_evento(dia, "Grupo B", "Grupo A"),
        ],
        "I2": [crear_evento(dia, "Grupo A", "Grupo B")],
    }
    rutas = armar_rutas([crear_resuelto("I1")], eventos)
    assert rutas == {
        "total": 3,
        "pares": [{"origen": "Grupo A", "destino": "Grupo B", "ida": 2, "vuelta": 1}],
    }


def test_un_par_empatado_sale_una_sola_vez():
    dia = datetime(2016, 3, 1)
    eventos = {
        "I1": [
            crear_evento(dia, "Grupo B", "Grupo A"),
            crear_evento(dia, "Grupo A", "Grupo B"),
        ]
    }
    rutas = armar_rutas([crear_resuelto("I1")], eventos)
    assert [(par["ida"], par["vuelta"]) for par in rutas["pares"]] == [(1, 1)]


def test_una_regla_sin_registros_fuera_cuenta_cero():
    faltantes = {
        "Dias": 92,
        "DiasConEventos": 92,
        "EventosValidos": 10,
        "Resueltos": 5,
        "FechasDelHistorial": 4,
        "SinGrupo": 1,
        "ConHuecos": 2,
    }
    confianza = armar_confianza(faltantes, [{"IdRegla": "GR01", "Eventos": 3}])
    assert (confianza["repetidos"], confianza["estadoInexistente"]) == (3, 0)
