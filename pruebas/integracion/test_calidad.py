"""Pruebas de silver y de las reglas de calidad contra el SQL Server del contenedor.

Entradas  : las variables ``DWH_*`` del entorno o del ``.env``; el fixture
            ``pruebas/datos/eventos_calidad.csv`` (12 eventos de 3 incidentes, todas las reglas en
            OK) y, por regla, una mutación declarada aquí que la dispara.
Salidas   : la base ``itsm_dw_prueba_calidad``, creada al empezar y borrada al terminar.
Ejecución : ``pytest -m dw``; sin servidor, las pruebas se saltan con el motivo.
"""

import copy
import csv
from collections.abc import Callable, Iterator
from contextlib import closing
from datetime import datetime
from pathlib import Path

import pyodbc
import pytest

from herramientas.desplegar_dw import BASE_SERVIDOR, desplegar
from ingesta.auditoria import abrir_lote, cerrar_lote, registrar_paso, registrar_ventana
from ingesta.carga_raw import cargar_eventos
from ingesta.conexion_dw import ConfiguracionDw, cargar_entorno, conectar, leer_configuracion_dw

pytestmark = pytest.mark.dw

BASE_PRUEBA = "itsm_dw_prueba_calidad"
RUTA_FIXTURE_CALIDAD = Path(__file__).parents[1] / "datos" / "eventos_calidad.csv"
EVENTOS_BASE = 12
RELOJ_BASE = datetime(2016, 3, 8, 12, 0)
REGLAS_EVALUADAS = {
    "CS02", "GR01", "ES01", "FE01", "FE02", "RE01", "RE02",
    "PR01", "SL01", "RA01", "CA01", "CI01", "FR01", "VO01",
}  # fmt: skip
SQL_BORRAR_BASE_PRUEBA = f"""
IF DB_ID(N'{BASE_PRUEBA}') IS NOT NULL
BEGIN
    ALTER DATABASE {BASE_PRUEBA} SET SINGLE_USER WITH ROLLBACK IMMEDIATE;
    DROP DATABASE {BASE_PRUEBA};
END;
"""
SQL_VACIAR = """
DELETE FROM ctrl.cuarentena;
DELETE FROM ctrl.resultado_regla;
DELETE FROM raw.evento_incidente_entrada;
DELETE FROM raw.evento_incidente;
DELETE FROM ctrl.marca_agua;
DELETE FROM ctrl.paso;
DELETE FROM ctrl.lote;
"""
SQL_EVALUAR = "EXEC ctrl.EvaluarReglas @IdLote = ?;"
SQL_PUBLICAR = "EXEC ctrl.PublicarLote @IdLote = ?, @NombreFuente = 'api_itsm';"

type Evento = dict[str, str]
type Mutacion = Callable[[list[Evento]], None]


def borrar_base_prueba(configuracion: ConfiguracionDw) -> None:
    with closing(conectar(configuracion, BASE_SERVIDOR, autocommit=True)) as conexion:
        conexion.execute(SQL_BORRAR_BASE_PRUEBA)


def leer_base() -> list[Evento]:
    with RUTA_FIXTURE_CALIDAD.open(encoding="utf-8", newline="") as archivo:
        return list(csv.DictReader(archivo))


def cambiar(
    eventos: list[Evento], numero: str, modificacion: str | None = None, **valores: str
) -> None:
    """Cambia columnas de los eventos de un incidente; sin modificación, de todos sus eventos."""
    for evento in eventos:
        if evento["number"] == numero and modificacion in (None, evento["sys_mod_count"]):
            evento.update(valores)


def duplicar_clave(eventos: list[Evento], numero: str, modificacion: str, fecha: str) -> None:
    """Agrega otra versión de una clave de evento, con contenido distinto y otra fecha."""
    original = next(
        evento
        for evento in eventos
        if evento["number"] == numero and evento["sys_mod_count"] == modificacion
    )
    eventos.append({**original, "sys_updated_by": "Updated by 99", "sys_updated_at": fecha})


@pytest.fixture(scope="module")
def configuracion() -> Iterator[ConfiguracionDw]:
    cargar_entorno()
    try:
        configuracion = leer_configuracion_dw()
        borrar_base_prueba(configuracion)
    except (RuntimeError, pyodbc.Error) as error:
        pytest.skip(f"Sin SQL Server para las pruebas de calidad: {error}")
    desplegar(configuracion, BASE_PRUEBA)
    yield configuracion
    borrar_base_prueba(configuracion)


@pytest.fixture(scope="module")
def umbrales_semilla(configuracion) -> dict[str, tuple]:
    with closing(conectar(configuracion, BASE_PRUEBA)) as conexion:
        filas = conexion.execute("SELECT IdRegla, UmbralAviso, UmbralFreno FROM cfg.regla;")
        return {fila.IdRegla: (fila.UmbralAviso, fila.UmbralFreno) for fila in filas}


@pytest.fixture
def conexion(configuracion, umbrales_semilla) -> Iterator[pyodbc.Connection]:
    """Conexión a una base sin lotes ni eventos y con los umbrales de la semilla."""
    with closing(conectar(configuracion, BASE_PRUEBA)) as conexion:
        conexion.execute(SQL_VACIAR)
        for regla, (aviso, freno) in umbrales_semilla.items():
            conexion.execute(
                "UPDATE cfg.regla SET UmbralAviso = ?, UmbralFreno = ? WHERE IdRegla = ?;",
                aviso,
                freno,
                regla,
            )
        conexion.commit()
        yield conexion
        conexion.rollback()


def preparar_lote(
    conexion: pyodbc.Connection, eventos: list[Evento], reloj: datetime = RELOJ_BASE
) -> int:
    """Abre un lote con su reloj y deja sus eventos pendientes en RAW."""
    id_lote = abrir_lote(conexion)
    registrar_ventana(conexion, id_lote, reloj, None, reloj)
    cargar_eventos(conexion, id_lote, {"ventana": eventos})
    return id_lote


def evaluar(conexion: pyodbc.Connection, id_lote: int) -> dict[str, tuple[float, str]]:
    filas = conexion.execute(SQL_EVALUAR, id_lote).fetchall()
    conexion.commit()
    return {fila.IdRegla: (float(fila.Valor), fila.Resultado) for fila in filas}


def publicar(conexion: pyodbc.Connection, id_lote: int) -> None:
    conexion.execute(SQL_PUBLICAR, id_lote).fetchall()
    conexion.commit()


def contar(conexion: pyodbc.Connection, consulta: str, *parametros: object) -> int:
    cantidad = conexion.execute(consulta, *parametros).fetchval()
    conexion.commit()
    return cantidad


# Base limpia y silver


def test_la_base_limpia_da_ok_en_las_14_reglas(conexion):
    resultados = evaluar(conexion, preparar_lote(conexion, leer_base()))
    assert set(resultados) == REGLAS_EVALUADAS
    assert {regla for regla, (_, resultado) in resultados.items() if resultado != "OK"} == set()


def test_silver_muestra_solo_lo_publicado_y_deriva_la_resolucion(conexion):
    id_lote = preparar_lote(conexion, leer_base())
    evaluar(conexion, id_lote)
    candidatos = contar(conexion, "SELECT COUNT(*) FROM silver.LeerEventos(1);")
    antes = contar(conexion, "SELECT COUNT(*) FROM silver.evento;")
    publicar(conexion, id_lote)
    filas = conexion.execute(
        "SELECT NumeroIncidente, NombreEstado, OrigenResolucion, FechaResolucion, CantidadEventos"
        " FROM silver.incidente ORDER BY NumeroIncidente;"
    ).fetchall()
    conexion.commit()
    assert (candidatos, antes) == (EVENTOS_BASE, 0)
    assert contar(conexion, "SELECT COUNT(*) FROM silver.evento;") == EVENTOS_BASE
    assert [tuple(fila) for fila in filas] == [
        ("INC8000001", "Closed", "fuente", datetime(2016, 3, 1, 12, 0), 4),
        ("INC8000002", "Closed", "fuente", datetime(2016, 3, 3, 11, 0), 6),
        ("INC8000003", "Awaiting User Info", "ninguno", None, 2),
    ]


def test_la_resolucion_del_log_vale_solo_si_el_ultimo_estado_la_confirma(conexion):
    eventos = leer_base()
    cambiar(eventos, "INC8000002", resolved_at="?")
    # Sin los dos últimos eventos, INC8000002 queda reabierto: su Resolved del 2/3 no vale (E2).
    reabierto = [
        evento
        for evento in eventos
        if not (evento["number"] == "INC8000002" and evento["sys_mod_count"] in ("4", "5"))
    ]
    publicar(conexion, preparar_lote(conexion, reabierto))
    origen = conexion.execute(
        "SELECT OrigenResolucion FROM silver.incidente WHERE NumeroIncidente = 'INC8000002';"
    ).fetchval()
    conexion.commit()
    assert origen == "ninguno"


# Una regla, un caso que la dispara


CASOS: dict[str, tuple[Mutacion, float, str]] = {
    "CS02": (
        lambda eventos: cambiar(eventos, "INC8000001", "3", closed_at="2016-03-06 12:00"),
        1,
        "FRENA",
    ),
    "GR01": (
        lambda eventos: duplicar_clave(eventos, "INC8000003", "1", "4/3/2016 13:00"),
        1,
        "AVISA",
    ),
    "ES01": (
        lambda eventos: cambiar(eventos, "INC8000003", "1", incident_state="-100"),
        1,
        "AVISA",
    ),
    "FE01": (
        lambda eventos: cambiar(eventos, "INC8000001", closed_at="1/3/2016 11:00"),
        1,
        "FRENA",
    ),
    "FE02": (
        lambda eventos: cambiar(eventos, "INC8000001", opened_at="1/3/2016 08:30"),
        1,
        "AVISA",
    ),
    "RE01": (
        lambda eventos: (
            cambiar(eventos, "INC8000001", resolved_at="?"),
            cambiar(eventos, "INC8000001", "2", incident_state="Active"),
        ),
        1,
        "AVISA",
    ),
    "RE02": (lambda eventos: cambiar(eventos, "INC8000001", resolved_at="?"), 1, "AVISA"),
    "PR01": (
        lambda eventos: cambiar(eventos, "INC8000003", "0", priority="1 - Critical"),
        1,
        "FRENA",
    ),
    "SL01": (lambda eventos: cambiar(eventos, "INC8000003", "0", made_sla="false"), 1, "AVISA"),
    "RA01": (lambda eventos: cambiar(eventos, "INC8000001", "3", reopen_count="1"), 50, "AVISA"),
    "CA01": (
        lambda eventos: cambiar(eventos, "INC8000003", "1", subcategory="Subcategory 1"),
        1,
        "AVISA",
    ),
}


@pytest.mark.parametrize("regla", sorted(CASOS))
def test_cada_regla_se_dispara_con_su_caso(conexion, regla):
    mutacion, valor, resultado = CASOS[regla]
    eventos = copy.deepcopy(leer_base())
    mutacion(eventos)
    resultados = evaluar(conexion, preparar_lote(conexion, eventos))
    assert resultados[regla] == (valor, resultado)
    otras = {otra for otra, (_, estado) in resultados.items() if estado != "OK"} - {regla}
    # RE01 cambia un Resolved por Active: la vuelta desde Resolved del log baja y RA01 lo ve.
    assert otras <= {"RA01"}


def test_ci01_avisa_un_cierre_masivo_sobre_el_umbral(conexion):
    conexion.execute("UPDATE cfg.regla SET UmbralAviso = 1 WHERE IdRegla = 'CI01';")
    conexion.commit()
    eventos = leer_base()
    cambiar(eventos, "INC8000002", closed_at="6/3/2016 12:00")
    resultados = evaluar(conexion, preparar_lote(conexion, eventos))
    assert resultados["CI01"] == (2, "AVISA")


@pytest.mark.parametrize(
    ("reloj", "horas", "resultado"),
    [(datetime(2016, 3, 9, 12, 0), 25, "AVISA"), (datetime(2016, 3, 11, 12, 0), 73, "FRENA")],
)
def test_fr01_mide_el_ultimo_evento_contra_el_reloj(conexion, reloj, horas, resultado):
    resultados = evaluar(conexion, preparar_lote(conexion, leer_base(), reloj))
    assert resultados["FR01"] == (horas, resultado)


@pytest.mark.parametrize(
    ("filas_previas", "valor", "resultado"), [(200, 90, "AVISA"), (50, 0, "OK")]
)
def test_vo01_mide_la_caida_solo_sobre_el_piso(conexion, filas_previas, valor, resultado):
    for _ in range(7):
        previo = abrir_lote(conexion)
        with registrar_paso(conexion, previo, "carga_raw") as registro:
            registro.filas_escritas = filas_previas
        cerrar_lote(conexion, previo, "publicado")
    id_lote = preparar_lote(conexion, leer_base())
    with registrar_paso(conexion, id_lote, "carga_raw") as registro:
        registro.filas_escritas = 20
    assert evaluar(conexion, id_lote)["VO01"] == (valor, resultado)


# Cuarentena entre lotes y reevaluación


def test_gr01_frena_sobre_10_eventos_sobrantes_en_un_lote(conexion):
    eventos = leer_base()
    for minuto in range(11):
        duplicar_clave(eventos, "INC8000003", "1", f"4/3/2016 13:{minuto:02d}")
    resultados = evaluar(conexion, preparar_lote(conexion, eventos))
    assert resultados["GR01"] == (11, "FRENA")


def test_una_version_posterior_manda_a_cuarentena_la_publicada(conexion):
    primero = preparar_lote(conexion, leer_base())
    evaluar(conexion, primero)
    publicar(conexion, primero)
    base = leer_base()
    duplicar_clave(base, "INC8000003", "1", "4/3/2016 13:00")
    segundo = preparar_lote(conexion, base[-1:])
    resultados = evaluar(conexion, segundo)
    publicar(conexion, segundo)
    cuarentena = conexion.execute(
        "SELECT cua.IdLote, evi.IdLote AS IdLoteLlegada, evi.sys_updated_at"
        " FROM ctrl.cuarentena AS cua"
        " INNER JOIN raw.evento_incidente AS evi ON cua.IdEvento = evi.IdEvento;"
    ).fetchall()
    conexion.commit()
    assert resultados["GR01"] == (1, "AVISA")
    assert [tuple(fila) for fila in cuarentena] == [(segundo, primero, "4/3/2016 12:00")]
    assert contar(conexion, "SELECT COUNT(*) FROM silver.evento;") == EVENTOS_BASE


def test_reevaluar_un_lote_reemplaza_sus_resultados_sin_duplicar_cuarentena(conexion):
    eventos = leer_base()
    cambiar(eventos, "INC8000003", "1", incident_state="-100")
    id_lote = preparar_lote(conexion, eventos)
    primera = evaluar(conexion, id_lote)
    segunda = evaluar(conexion, id_lote)
    assert primera == segunda
    assert contar(conexion, "SELECT COUNT(*) FROM ctrl.cuarentena;") == 1
    assert contar(
        conexion, "SELECT COUNT(*) FROM ctrl.resultado_regla WHERE IdLote = ?;", id_lote
    ) == len(REGLAS_EVALUADAS)


def test_evaluar_un_lote_que_no_esta_en_curso_falla(conexion):
    id_lote = preparar_lote(conexion, leer_base())
    cerrar_lote(conexion, id_lote, "fallido", "prueba")
    with pytest.raises(pyodbc.Error, match="no está en curso"):
        conexion.execute(SQL_EVALUAR, id_lote).fetchall()
    conexion.rollback()
