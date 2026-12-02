"""Pruebas sin base de datos de los cálculos del prototipo del reporte.

Entradas  : ``herramientas.extraer_prototipo`` con incidentes y traspasos sintéticos hechos a mano.
Salidas   : una prueba por definición de KPI que el prototipo calcula y por regla del cuadre.
"""

from datetime import date, datetime

import pytest

from herramientas.extraer_prototipo import (
    ETIQUETA_OTROS_GRUPOS,
    PERIODO_REPRESENTATIVO,
    PERIODO_TODO,
    armar_backlog_a_fecha,
    armar_distribucion_horas,
    armar_histograma_horas,
    armar_por_mes,
    armar_por_semana,
    armar_sla_por_prioridad,
    armar_tarjetas,
    armar_traspasos,
    calcular_backlog_diario,
    calcular_percentil,
    cuadrar,
    cuadrar_series,
    nombrar_tramo_antiguedad,
)


def crear_incidente(
    apertura: datetime,
    resolucion: datetime | None,
    *,
    cumple_sla: bool = True,
    horas: float | None = None,
    representativo: bool = True,
    cierre: datetime | None = None,
    reaperturas: int = 0,
    grupo: str = "Grupo A",
    prioridad: str = "3 - Moderate",
) -> dict:
    """Arma una fila con la forma de ``prototipo_incidentes.sql``."""
    if horas is None and resolucion is not None:
        horas = (resolucion - apertura).total_seconds() / 3600
    return {
        "FechaApertura": apertura,
        "FechaResolucion": resolucion,
        "FechaCierre": cierre or resolucion,
        "AnioMesApertura": apertura.strftime("%Y-%m"),
        "AnioMesResolucion": resolucion.strftime("%Y-%m") if resolucion else None,
        "EsAperturaRepresentativa": representativo,
        "EsResolucionRepresentativa": representativo if resolucion else None,
        "NombrePrioridad": prioridad,
        "NombreGrupo": grupo,
        "CumpleSla": cumple_sla,
        "CantidadReaperturas": reaperturas,
        "CantidadReasignaciones": 1,
        "HorasAResolucion": horas,
        "HorasEnEspera": 0.0,
        "HorasEnTrabajo": 0.0,
    }


# Percentil


@pytest.mark.parametrize(
    ("valores", "fraccion", "esperado"),
    [([1, 2, 3, 4], 0.5, 2.5), ([5, 1, 3], 0.5, 3), ([0, 10], 0.9, 9.0), ([7], 0.9, 7)],
)
def test_percentil_interpola_como_percentile_cont(valores, fraccion, esperado):
    assert calcular_percentil(valores, fraccion) == pytest.approx(esperado)


def test_percentil_sin_valores_es_none():
    assert calcular_percentil([], 0.5) is None


# Tarjetas


def test_k1_excluye_sin_resolucion_y_la_cifra_de_control_no():
    incidentes = [
        crear_incidente(datetime(2016, 3, 1), datetime(2016, 3, 2), cumple_sla=True),
        crear_incidente(datetime(2016, 3, 1), datetime(2016, 3, 3), cumple_sla=False),
        crear_incidente(datetime(2016, 3, 1), None, cumple_sla=True, cierre=datetime(2016, 4, 1)),
    ]
    tarjetas = armar_tarjetas(incidentes, PERIODO_TODO)
    assert (tarjetas["incidentes"], tarjetas["conResolucion"]) == (3, 2)
    assert (tarjetas["enSla"], tarjetas["incidentesEnSla"]) == (1, 2)
    assert tarjetas["pctSla"] == pytest.approx(0.5)


def test_el_periodo_representativo_filtra_por_su_fecha_de_rol():
    incidentes = [
        crear_incidente(datetime(2016, 3, 1), datetime(2016, 3, 2), representativo=True),
        crear_incidente(datetime(2016, 9, 1), datetime(2016, 9, 2), representativo=False),
    ]
    assert armar_tarjetas(incidentes, PERIODO_REPRESENTATIVO)["incidentes"] == 1
    assert armar_tarjetas(incidentes, PERIODO_TODO)["incidentes"] == 2


def test_reapertura_se_mide_sobre_resueltos():
    incidentes = [
        crear_incidente(datetime(2016, 3, 1), datetime(2016, 3, 2), reaperturas=2),
        crear_incidente(datetime(2016, 3, 1), datetime(2016, 3, 2)),
    ]
    tarjetas = armar_tarjetas(incidentes, PERIODO_TODO)
    assert (tarjetas["reabiertos"], tarjetas["tasaReapertura"]) == (1, 0.5)


def test_distribucion_ubica_los_bordes_en_el_tramo_superior():
    incidentes = [
        crear_incidente(datetime(2016, 3, 1), datetime(2016, 3, 2), horas=0.5),
        crear_incidente(datetime(2016, 3, 1), datetime(2016, 3, 2), horas=1),
        crear_incidente(datetime(2016, 3, 1), datetime(2016, 3, 2), horas=800),
    ]
    tramos = {
        fila["tramo"]: fila["incidentes"] for fila in armar_distribucion_horas(incidentes, "todo")
    }
    assert (tramos["Menos de 1 h"], tramos["1 a 4 h"], tramos["Más de 30 días"]) == (1, 1, 1)


# Backlog


def test_backlog_cuenta_desde_la_apertura_hasta_el_dia_antes_del_fin():
    incidentes = [crear_incidente(datetime(2016, 3, 1, 9), datetime(2016, 3, 3, 10))]
    serie = calcular_backlog_diario(incidentes, date(2016, 2, 29), date(2016, 3, 4))
    assert [fila["backlog"] for fila in serie] == [0, 1, 1, 0, 0]


def test_backlog_sin_resolucion_usa_el_cierre_y_sin_fin_sigue_abierto():
    incidentes = [
        crear_incidente(datetime(2016, 3, 1), None, cierre=datetime(2016, 3, 2)),
        {**crear_incidente(datetime(2016, 3, 1), None), "FechaCierre": None},
    ]
    serie = calcular_backlog_diario(incidentes, date(2016, 3, 1), date(2016, 3, 3))
    assert [fila["backlog"] for fila in serie] == [2, 1, 1]


def test_backlog_parte_del_acumulado_previo_al_primer_dia():
    incidentes = [crear_incidente(datetime(2016, 2, 1), datetime(2016, 3, 10))]
    serie = calcular_backlog_diario(incidentes, date(2016, 3, 1), date(2016, 3, 1))
    assert serie == [{"fecha": "2016-03-01", "backlog": 1}]


@pytest.mark.parametrize(
    ("dias", "tramo"),
    [
        (0, "0 a 1 días"),
        (1, "0 a 1 días"),
        (2, "2 a 7 días"),
        (30, "8 a 30 días"),
        (31, "Más de 30 días"),
    ],
)
def test_tramos_de_antiguedad(dias, tramo):
    assert nombrar_tramo_antiguedad(dias) == tramo


def test_backlog_a_fecha_coincide_con_la_serie_diaria():
    incidentes = [
        crear_incidente(datetime(2016, 3, 1), datetime(2016, 3, 20)),
        crear_incidente(datetime(2016, 3, 9), datetime(2016, 3, 10)),
        crear_incidente(datetime(2016, 3, 10), datetime(2016, 3, 11)),
    ]
    corte = armar_backlog_a_fecha(incidentes, date(2016, 3, 10))
    serie = calcular_backlog_diario(incidentes, date(2016, 3, 10), date(2016, 3, 10))
    assert corte["backlog"] == serie[0]["backlog"] == 2
    assert {fila["tramo"]: fila["incidentes"] for fila in corte["antiguedad"]}["8 a 30 días"] == 1


# Traspasos y cuadre


def test_traspasos_suma_los_grupos_menores_en_otros_sin_perder_el_total():
    traspasos = [
        {
            "GrupoOrigen": f"G{i}",
            "GrupoDestino": f"G{i + 1}",
            "EsPeriodoRepresentativo": True,
            "Traspasos": 20 - i,
        }
        for i in range(12)
    ]
    matriz = armar_traspasos(traspasos, PERIODO_TODO)
    assert matriz["grupos"][-1] == ETIQUETA_OTROS_GRUPOS
    assert len(matriz["grupos"]) == 11
    assert matriz["total"] == sum(fila["Traspasos"] for fila in traspasos)


def test_cuadre_compara_a_dos_decimales_y_omite_cifras_que_el_reporte_no_muestra():
    cifras = [
        {
            "CodigoCifra": "mediana_horas_resolucion",
            "NombreCifra": "Mediana",
            "ValorEsperado": 16.08,
        },
        {"CodigoCifra": "eventos_raw", "NombreCifra": "Eventos", "ValorEsperado": 141712},
        {"CodigoCifra": "incidentes", "NombreCifra": "Incidentes", "ValorEsperado": 10},
    ]
    filas = cuadrar(cifras, {"medianaHoras": 16.0833, "incidentes": 9})
    assert [(fila["codigo"], fila["cuadra"]) for fila in filas] == [
        ("mediana_horas_resolucion", True),
        ("incidentes", False),
    ]


# Series del rediseño


def test_semanas_van_de_lunes_a_domingo_recortadas_al_periodo():
    incidentes = [
        crear_incidente(datetime(2016, 3, 1), datetime(2016, 3, 6, 23)),
        crear_incidente(datetime(2016, 3, 2), datetime(2016, 3, 7), cumple_sla=False),
        crear_incidente(datetime(2016, 3, 30), datetime(2016, 3, 31)),
    ]
    semanas = armar_por_semana(incidentes)
    assert [(fila["desde"], fila["dias"], fila["completa"]) for fila in semanas] == [
        ("2016-03-01", 6, False),
        ("2016-03-07", 7, True),
        ("2016-03-14", 7, True),
        ("2016-03-21", 7, True),
        ("2016-03-28", 4, False),
    ]
    assert [fila["resueltos"] for fila in semanas] == [1, 1, 0, 0, 1]
    assert [fila["abiertos"] for fila in semanas] == [2, 0, 0, 0, 1]
    assert semanas[1]["pctSla"] == 0


def test_mes_cuenta_volumen_por_apertura_y_resolucion_por_su_fecha():
    incidentes = [
        crear_incidente(datetime(2016, 3, 31), datetime(2016, 4, 1), reaperturas=1),
        crear_incidente(datetime(2016, 9, 1), datetime(2016, 9, 2), representativo=False),
    ]
    meses = {fila["mes"]: fila for fila in armar_por_mes(incidentes)}
    assert (meses["2016-03"]["abiertos"], meses["2016-03"]["resueltos"]) == (1, 0)
    assert (meses["2016-04"]["abiertos"], meses["2016-04"]["resueltos"]) == (0, 1)
    assert meses["2016-04"]["reabiertos"] == 1
    assert (meses["2016-04"]["esRepresentativo"], meses["2016-09"]["esRepresentativo"]) == (
        True,
        False,
    )


def test_histograma_base_dos_ubica_los_bordes_en_el_tramo_que_empiezan():
    incidentes = [
        crear_incidente(datetime(2016, 3, 1), datetime(2016, 3, 2), horas=horas)
        for horas in (0.1, 0.25, 2048)
    ]
    tramos = armar_histograma_horas(incidentes, PERIODO_TODO)
    assert len(tramos) == 15
    assert [tramos[indice]["incidentes"] for indice in (0, 1, 14)] == [1, 1, 1]
    assert (tramos[1]["desdeHoras"], tramos[1]["hastaHoras"]) == (0.25, 0.5)
    assert tramos[14]["hastaHoras"] is None


def test_prioridad_mide_mediana_y_p90_de_sus_resueltos():
    incidentes = [
        crear_incidente(
            datetime(2016, 3, 1), datetime(2016, 3, 2), horas=horas, prioridad="1 - Critical"
        )
        for horas in (10, 20, 30)
    ] + [crear_incidente(datetime(2016, 3, 1), datetime(2016, 3, 2), horas=1, cumple_sla=False)]
    filas = {fila["prioridad"]: fila for fila in armar_sla_por_prioridad(incidentes, PERIODO_TODO)}
    assert filas["1 - Critical"]["medianaHoras"] == pytest.approx(20)
    assert filas["1 - Critical"]["p90Horas"] == pytest.approx(28)
    assert (filas["3 - Moderate"]["fueraSla"], filas["3 - Moderate"]["pctSla"]) == (1, 0)


def test_reparto_por_antiguedad_suma_el_backlog_de_cada_grupo():
    incidentes = [
        crear_incidente(datetime(2016, 1, 1), datetime(2016, 6, 1), grupo="Grupo A"),
        crear_incidente(datetime(2016, 5, 30), datetime(2016, 6, 1), grupo="Grupo A"),
        crear_incidente(datetime(2016, 5, 20), datetime(2016, 6, 1), grupo="Grupo B"),
    ]
    corte = armar_backlog_a_fecha(incidentes, date(2016, 5, 31))
    for grupo in corte["porGrupo"]:
        assert sum(tramo["incidentes"] for tramo in grupo["antiguedad"]) == grupo["incidentes"]
    grupo_a = corte["porGrupo"][0]["antiguedad"]
    assert [tramo["incidentes"] for tramo in grupo_a] == [1, 0, 0, 1]


def test_cuadre_de_series_cuadra_y_detecta_una_diferencia():
    incidentes = [
        crear_incidente(datetime(2016, 3, 1), datetime(2016, 3, 2), reaperturas=1),
        crear_incidente(datetime(2016, 3, 10), datetime(2016, 3, 20), cumple_sla=False),
        crear_incidente(datetime(2016, 9, 1), datetime(2016, 9, 2), representativo=False),
    ]
    periodos = {
        periodo: {
            "tarjetas": armar_tarjetas(incidentes, periodo),
            "histogramaHoras": armar_histograma_horas(incidentes, periodo),
        }
        for periodo in (PERIODO_REPRESENTATIVO, PERIODO_TODO)
    }
    por_semana = armar_por_semana(incidentes)
    por_mes = armar_por_mes(incidentes)
    corte = armar_backlog_a_fecha(incidentes, date(2016, 3, 15))
    assert all(fila["cuadra"] for fila in cuadrar_series(por_semana, por_mes, periodos, corte))
    por_semana[0]["resueltos"] += 1
    fallas = [
        (fila["serie"], fila["cifra"])
        for fila in cuadrar_series(por_semana, por_mes, periodos, corte)
        if not fila["cuadra"]
    ]
    assert fallas == [("porSemana", "resueltos")]
