"""Pruebas sin base de datos de las cifras del rediseño por estado de los filtros.

Entradas  : ``herramientas.extraer_estados`` con incidentes y tramos hechos a mano.
Salidas   : una prueba por regla: unir esperas, atribuirlas al grupo a cargo, repartirlas por
            duración, recortar semanas al período y cuadrar horas y backlog con gold.
"""

from datetime import date, datetime

import pytest

from herramientas.extraer_estados import (
    Espera,
    armar_espera,
    armar_estados,
    armar_semanas,
    calcular_limites,
    contar_por,
    cuadrar_backlog,
    cuadrar_horas,
    unir_esperas,
)

USUARIO = "Awaiting User Info"


def crear_tramo(
    incidente: str, horas: float, estado: str = USUARIO, grupo: str = "Grupo A"
) -> dict:
    """Arma una fila con la forma de ``prototipo_intervalos.sql``."""
    clases = {USUARIO: "espera", "Awaiting Vendor": "espera", "Active": "trabajo", "New": "cola"}
    return {
        "NumeroIncidente": incidente,
        "HorasDesdeAnterior": horas,
        "NombreEstado": estado,
        "ClaseEstado": clases[estado],
        "GrupoACargo": grupo,
    }


def crear_incidente(
    numero: str,
    resolucion: datetime,
    *,
    cumple_sla: bool = True,
    espera: float = 0.0,
    grupo: str = "Grupo A",
) -> dict:
    """Arma una fila con la forma de ``prototipo_incidentes.sql``, abierta el 1 de marzo."""
    return {
        "NumeroIncidente": numero,
        "FechaApertura": datetime(2016, 3, 1),
        "FechaResolucion": resolucion,
        "FechaCierre": resolucion,
        "AnioMesApertura": "2016-03",
        "AnioMesResolucion": resolucion.strftime("%Y-%m"),
        "NombrePrioridad": "3 - Moderate",
        "NombreGrupo": grupo,
        "CumpleSla": cumple_sla,
        "HorasAResolucion": espera,
        "HorasEnCola": 0.0,
        "HorasEnTrabajo": 0.0,
        "HorasEnEspera": espera,
        "HorasEnResueltoPrevio": 0.0,
        "CantidadReasignaciones": 0,
        "CantidadReaperturas": 0,
    }


def crear_apertura(incidente: str, grupo: str = "Grupo A") -> dict:
    """Arma la fila de ``prototipo_eventos_grupo.sql`` que abre un incidente."""
    return {
        "NumeroIncidente": incidente,
        "OrdenEvento": 1,
        "FechaEvento": datetime(2016, 3, 1),
        "EsTraspasoGrupo": False,
        "GrupoAnterior": None,
        "Grupo": grupo,
    }


def test_una_actualizacion_no_corta_la_espera():
    tramos = [crear_tramo("I1", 100), crear_tramo("I1", 50)]
    assert unir_esperas(tramos) == [Espera("I1", 150)]


def test_otro_estado_o_incidente_abre_una_espera_nueva():
    tramos = [
        crear_tramo("I1", 10),
        crear_tramo("I1", 5, "Active"),
        crear_tramo("I1", 20),
        crear_tramo("I2", 30),
    ]
    assert unir_esperas(tramos) == [Espera("I1", 10), Espera("I1", 20), Espera("I2", 30)]


def test_no_cuenta_otra_espera_ni_una_sin_duracion():
    assert unir_esperas([crear_tramo("I1", 0), crear_tramo("I2", 9, "Awaiting Vendor")]) == []


def test_la_espera_es_del_grupo_que_tenia_el_incidente():
    tramos = [
        crear_tramo("I1", 30, grupo="Grupo A"),
        crear_tramo("I1", 70, grupo="Grupo B"),
        crear_tramo("I1", 30, "Active", grupo="Grupo B"),
    ]
    grupos = armar_espera(tramos, [])["grupos"]
    assert grupos == [
        {"grupo": "Grupo B", "horas": 70, "horasACargo": 100},
        {"grupo": "Grupo A", "horas": 30, "horasACargo": 30},
    ]


@pytest.mark.parametrize(
    ("horas", "tramo"), [(24, 0), (24.1, 1), (72, 1), (72.1, 2), (120, 2), (120.1, 3)]
)
def test_el_tope_exacto_queda_en_el_tramo_menor(horas, tramo):
    duraciones = armar_espera([], [Espera("I1", horas)])["duraciones"]
    assert [fila["esperas"] for fila in duraciones].index(1) == tramo


def test_sobre_el_tope_solo_cuentan_las_horas_despues_del_quinto_dia():
    espera = armar_espera([], [Espera("I1", 150), Espera("I2", 100), Espera("I3", 121)])
    assert espera["horasSobreTope"] == 31


def test_los_limites_cubren_los_meses_completos():
    limites = calcular_limites(("2016-03", "2016-04", "2016-05"))
    assert limites == (date(2016, 3, 1), date(2016, 5, 31))


def test_las_semanas_se_recortan_al_periodo_y_las_vacias_quedan():
    semanas = armar_semanas([crear_incidente("I1", datetime(2016, 4, 2))], ("2016-04",))
    assert (semanas[0]["desde"], semanas[0]["hasta"]) == ("2016-04-01", "2016-04-03")
    assert semanas[-1]["hasta"] == "2016-04-30"
    assert [semana["resueltos"] for semana in semanas] == [1, 0, 0, 0, 0]


def test_un_grupo_sin_incumplimientos_no_aparece():
    incidentes = [
        crear_incidente("I1", datetime(2016, 4, 2), cumple_sla=False),
        crear_incidente("I2", datetime(2016, 4, 2)),
        crear_incidente("I3", datetime(2016, 4, 2), grupo="Grupo B"),
    ]
    filas = contar_por(incidentes, "NombreGrupo", lambda fila: not fila["CumpleSla"])
    assert filas == [{"nombre": "Grupo A", "fuera": 1, "resueltos": 2}]


def test_cada_estado_filtra_por_mes_y_por_grupo():
    incidentes = [
        crear_incidente("I1", datetime(2016, 4, 2), espera=10),
        crear_incidente("I2", datetime(2016, 5, 2), grupo="Grupo B"),
    ]
    eventos = [crear_apertura("I1"), crear_apertura("I2", "Grupo B")]
    documento = armar_estados(incidentes, [crear_tramo("I1", 10)], eventos)
    estados = documento["estados"]
    assert documento["grupos"] == ["Grupo A", "Grupo B"]
    assert estados["|"]["resueltos"] == 2
    assert estados["2016-04|Grupo A"]["resueltos"] == 1
    assert estados["2016-04|Grupo B"]["resueltos"] == 0
    assert cuadrar_horas(estados) == []
    assert cuadrar_backlog(estados) == []


def test_una_espera_que_gold_no_tiene_se_informa():
    incidentes = [crear_incidente("I1", datetime(2016, 4, 2), espera=10)]
    documento = armar_estados(incidentes, [crear_tramo("I1", 12)], [crear_apertura("I1")])
    desvios = cuadrar_horas(documento["estados"])
    assert any(desvio.startswith("2016-04|Grupo A") for desvio in desvios)


def test_un_backlog_por_grupo_que_no_suma_el_del_dia_se_informa():
    estados = {
        "2016-04|": {"backlog": [5, 3], "antiguedad": {"grupos": [{"tramos": [1, 1, 0, 0]}]}}
    }
    assert cuadrar_backlog(estados) == ["2016-04|: día 3, grupos 2"]
