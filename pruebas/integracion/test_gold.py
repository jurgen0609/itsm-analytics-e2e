"""Pruebas de gold y de la cifra de control (CC01) contra el SQL Server del contenedor.

Entradas  : las variables ``DWH_*`` del entorno o del ``.env``; el fixture
            ``pruebas/datos/eventos_calidad.csv`` (12 eventos de 3 incidentes) con las horas por
            clase calculadas a mano y, por caso, una mutación declarada aquí; para las cifras
            de la vista de tramos, ``data/fuente/incident_event_log.csv``, sin el cual esa prueba
            se salta.
Salidas   : la base ``itsm_dw_prueba_gold``, creada al empezar y borrada al terminar, y el producto
            ``gold`` exportado en la carpeta temporal de cada prueba.
Ejecución : ``pytest -m dw``; sin servidor, las pruebas se saltan con el motivo.
"""

import copy
import csv
from collections.abc import Iterator
from contextlib import closing
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pyarrow.parquet as pq
import pyodbc
import pytest

from herramientas.desplegar_dw import BASE_SERVIDOR, desplegar
from herramientas.exportar_gold import (
    TABLAS_PRODUCTO,
    ProductoInvalidoError,
    calcular_sha256,
    exportar,
)
from ingesta.auditoria import abrir_lote, registrar_paso, registrar_ventana
from ingesta.carga_raw import cargar_eventos
from ingesta.conexion_dw import ConfiguracionDw, cargar_entorno, conectar, leer_configuracion_dw
from pruebas.utilidades import FORMATO_FECHA

pytestmark = pytest.mark.dw

BASE_PRUEBA = "itsm_dw_prueba_gold"
RUTA_FIXTURE_CALIDAD = Path(__file__).parents[1] / "datos" / "eventos_calidad.csv"
RUTA_REAL = Path(__file__).parents[2] / "data" / "fuente" / "incident_event_log.csv"
EVENTOS_BASE = 12
RELOJ_BASE = datetime(2016, 3, 8, 12, 0)
# Lo que alcanza para comparar horas guardadas con 4 decimales: cada clase redondea por separado.
TOLERANCIA_HORAS = Decimal("0.0005")
# Las 9 cifras de la sección 8 calculadas sobre el fixture: la mediana y el promedio de 4,0833 h y
# 27,1667 h son 15,625 h, que con 2 decimales da 15,63.
CIFRAS_FIXTURE = {
    "eventos_raw": 12,
    "eventos_transicion": 12,
    "incidentes": 3,
    "incidentes_resueltos": 2,
    "incidentes_en_sla": 3,
    "mediana_horas_resolucion": Decimal("15.63"),
    "promedio_horas_resolucion": Decimal("15.63"),
    "incidentes_reabiertos": 1,
    "suma_reasignaciones": 1,
}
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
TRUNCATE TABLE gold.hecho_transicion;
TRUNCATE TABLE gold.hecho_incidente;
"""
SQL_EVALUAR = "EXEC ctrl.EvaluarReglas @IdLote = ?;"
SQL_PUBLICAR = "EXEC ctrl.PublicarLote @IdLote = ?, @NombreFuente = 'api_itsm';"
SQL_INCIDENTES = """
SELECT
    hin.NumeroIncidente
    , hin.OrigenResolucion
    , hin.HorasAResolucion
    , hin.HorasEnCola
    , hin.HorasEnTrabajo
    , hin.HorasEnEspera
    , hin.HorasEnResueltoPrevio
    , hin.CantidadEventos
    , est.NombreEstado
    , gru.NombreGrupo
    , can.NombreCanal
    , pri.NombrePrioridad
    , ubi.NombreUbicacion
FROM gold.hecho_incidente AS hin
INNER JOIN gold.dim_estado AS est ON hin.IdEstado = est.IdEstado
INNER JOIN gold.dim_grupo AS gru ON hin.IdGrupo = gru.IdGrupo
INNER JOIN gold.dim_canal AS can ON hin.IdCanal = can.IdCanal
INNER JOIN gold.dim_prioridad AS pri ON hin.IdPrioridad = pri.IdPrioridad
INNER JOIN gold.dim_ubicacion AS ubi ON hin.IdUbicacion = ubi.IdUbicacion
ORDER BY hin.NumeroIncidente;
"""
SQL_TRANSICIONES = """
SELECT
    tra.OrdenEvento
    , est.NombreEstado
    , esa.NombreEstado AS EstadoAnterior
    , gru.NombreGrupo
    , gra.NombreGrupo AS GrupoAnterior
    , tra.EsCambioEstado
    , tra.EsTraspasoGrupo
    , tra.HorasDesdeAnterior
FROM gold.hecho_transicion AS tra
INNER JOIN gold.dim_estado AS est ON tra.IdEstado = est.IdEstado
LEFT JOIN gold.dim_estado AS esa ON tra.IdEstadoAnterior = esa.IdEstado
INNER JOIN gold.dim_grupo AS gru ON tra.IdGrupo = gru.IdGrupo
LEFT JOIN gold.dim_grupo AS gra ON tra.IdGrupoAnterior = gra.IdGrupo
WHERE tra.NumeroIncidente = ?
ORDER BY tra.OrdenEvento;
"""

SQL_TRAMOS = """
SELECT
    vti.NumeroIncidente
    , vti.NumeroTramo
    , gru.NombreGrupo
    , vti.NombreEstado
    , vti.ClaseEstado
    , vti.Horas
    , vti.HorasDelEstado
    , vti.EsInicioDeEstado
FROM gold.vw_tramo_incidente AS vti
INNER JOIN gold.dim_grupo AS gru ON vti.IdGrupoACargo = gru.IdGrupo
ORDER BY vti.NumeroIncidente, vti.NumeroTramo;
"""
# Las esperas y las horas de los resueltos de marzo a mayo de 2016, el período que abre el reporte.
SQL_DESDE_REPRESENTATIVO = """
FROM gold.vw_tramo_incidente AS vti
INNER JOIN gold.hecho_incidente AS hin ON vti.NumeroIncidente = hin.NumeroIncidente
INNER JOIN gold.dim_fecha AS fec ON hin.IdFechaResolucion = fec.IdFecha
WHERE fec.EsPeriodoRepresentativo = 1
"""

type Evento = dict[str, str]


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


@pytest.fixture(scope="module")
def configuracion() -> Iterator[ConfiguracionDw]:
    cargar_entorno()
    try:
        configuracion = leer_configuracion_dw()
        borrar_base_prueba(configuracion)
    except (RuntimeError, pyodbc.Error) as error:
        pytest.skip(f"Sin SQL Server para las pruebas de gold: {error}")
    desplegar(configuracion, BASE_PRUEBA)
    yield configuracion
    borrar_base_prueba(configuracion)


@pytest.fixture(scope="module")
def cifras_semilla(configuracion) -> dict[str, tuple]:
    with closing(conectar(configuracion, BASE_PRUEBA)) as conexion:
        filas = conexion.execute(
            "SELECT CodigoCifra, ValorEsperado, RelojDesde FROM cfg.cifra_control;"
        ).fetchall()
    return {fila.CodigoCifra: (fila.ValorEsperado, fila.RelojDesde) for fila in filas}


@pytest.fixture
def conexion(configuracion, cifras_semilla) -> Iterator[pyodbc.Connection]:
    """Conexión a una base sin lotes, eventos ni hechos y con la cifra de control de la semilla."""
    with closing(conectar(configuracion, BASE_PRUEBA)) as conexion:
        conexion.execute(SQL_VACIAR)
        for codigo, (valor, reloj) in cifras_semilla.items():
            conexion.execute(
                "UPDATE cfg.cifra_control SET ValorEsperado = ?, RelojDesde = ?"
                " WHERE CodigoCifra = ?;",
                valor,
                reloj,
                codigo,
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


def correr_lote(
    conexion: pyodbc.Connection, eventos: list[Evento], reloj: datetime = RELOJ_BASE
) -> pyodbc.Row:
    """Carga, evalúa y publica un lote; devuelve la fila de ``ctrl.PublicarLote``."""
    id_lote = preparar_lote(conexion, eventos, reloj)
    conexion.execute(SQL_EVALUAR, id_lote).fetchall()
    conexion.commit()
    fila = conexion.execute(SQL_PUBLICAR, id_lote).fetchone()
    conexion.commit()
    return fila


def consultar(conexion: pyodbc.Connection, consulta: str, *parametros: object) -> list[tuple]:
    filas = conexion.execute(consulta, *parametros).fetchall()
    conexion.commit()
    return [tuple(fila) for fila in filas]


def leer_cc01(conexion: pyodbc.Connection) -> tuple[float, str, str]:
    """Resultado de CC01 en el último lote que la registró."""
    fila = conexion.execute(
        "SELECT TOP (1) Valor, Resultado, Detalle FROM ctrl.resultado_regla"
        " WHERE IdRegla = 'CC01' ORDER BY IdLote DESC;"
    ).fetchone()
    conexion.commit()
    return float(fila.Valor), fila.Resultado, fila.Detalle


def fijar_cifras(conexion: pyodbc.Connection, cifras: dict[str, object]) -> None:
    """Pone la cifra de control con los valores dados y vigente desde antes del fixture."""
    for codigo, valor in cifras.items():
        conexion.execute(
            "UPDATE cfg.cifra_control SET ValorEsperado = ?, RelojDesde = '2016-03-01'"
            " WHERE CodigoCifra = ?;",
            valor,
            codigo,
        )
    conexion.commit()


def h(texto: str) -> Decimal:
    """Horas como las guarda gold: decimal con 4 cifras."""
    return Decimal(texto)


# Dimensiones


def test_las_dimensiones_traen_los_estados_de_cfg_y_los_miembros_sin_dato(conexion):
    correr_lote(conexion, leer_base())
    estados = consultar(
        conexion, "SELECT NombreEstado, ClaseEstado, Orden FROM gold.dim_estado ORDER BY Orden;"
    )
    dominio = consultar(
        conexion, "SELECT NombreEstado, ClaseEstado, Orden FROM cfg.estado ORDER BY Orden;"
    )
    sin_dato = consultar(
        conexion,
        "SELECT NombreGrupo FROM gold.dim_grupo WHERE EsSinDato = 1"
        " UNION ALL SELECT NombreUbicacion FROM gold.dim_ubicacion WHERE EsSinDato = 1"
        " UNION ALL SELECT CONCAT(NombreCategoria, ' / ', NombreSubcategoria)"
        " FROM gold.dim_categoria WHERE EsSinDato = 1;",
    )
    prioridades = consultar(
        conexion, "SELECT NombrePrioridad, NivelPrioridad FROM gold.dim_prioridad;"
    )
    assert estados == dominio
    assert len(estados) == 8
    assert sorted(fila[0] for fila in sin_dato) == [
        "Sin categoría / Sin subcategoría",
        "Sin grupo",
        "Sin ubicación",
    ]
    assert dict(prioridades) == {"2 - High": 2, "3 - Moderate": 3, "4 - Low": 4}


def test_dim_fecha_cubre_el_anio_y_marca_el_periodo_representativo(conexion):
    correr_lote(conexion, leer_base())
    resumen = consultar(
        conexion,
        "SELECT COUNT(*), MIN(IdFecha), MAX(IdFecha), SUM(CAST(EsPeriodoRepresentativo AS INT))"
        " FROM gold.dim_fecha;",
    )
    dias = consultar(
        conexion,
        "SELECT IdFecha, NombreMes, AnioMes, DiaSemana, NombreDia, EsFinDeSemana,"
        " EsPeriodoRepresentativo FROM gold.dim_fecha WHERE IdFecha IN (20160229, 20160306)"
        " ORDER BY IdFecha;",
    )
    # 2016 es bisiesto; marzo a mayo son 92 días.
    assert resumen == [(366, 20160101, 20161231, 92)]
    assert dias == [
        (20160229, "Febrero", "2016-02", 1, "Lunes", False, False),
        (20160306, "Marzo", "2016-03", 7, "Domingo", True, True),
    ]


# Hechos


def test_hecho_incidente_lleva_las_horas_por_clase_de_cada_incidente(conexion):
    fila = correr_lote(conexion, leer_base())
    incidentes = consultar(conexion, SQL_INCIDENTES)
    assert (fila.Estado, fila.FilasIncidente, fila.FilasTransicion) == ("publicado", 3, 12)
    # INC8000002: 10 + 120 min en cola, 300 + 120 en trabajo y 18 h en Resolved antes de reabrirse.
    assert incidentes == [
        (
            "INC8000001", "fuente", h("4.0833"), h("1.0833"), h("3.0000"), h("0.0000"),
            h("0.0000"), 4, "Closed", "Group 2", "Phone", "3 - Moderate", "Location 1",
        ),
        (
            "INC8000002", "fuente", h("27.1667"), h("2.1667"), h("7.0000"), h("0.0000"),
            h("18.0000"), 6, "Closed", "Group 3", "Email", "2 - High", "Location 2",
        ),
        (
            "INC8000003", "ninguno", None, None, None, None, None, 2, "Awaiting User Info",
            "Group 4", "Self service", "4 - Low", "Location 3",
        ),
    ]  # fmt: skip


def test_las_horas_por_clase_suman_las_horas_a_resolucion_con_espera_y_apertura_tardia(
    conexion,
):
    eventos = leer_base()
    cambiar(eventos, "INC8000001", "1", incident_state="Awaiting User Info")
    # Apertura posterior al primer evento (H12): el primer intervalo queda en 0 y el resto se
    # recorta desde la apertura.
    cambiar(eventos, "INC8000002", opened_at="2/3/2016 09:00")
    correr_lote(conexion, eventos)
    horas = {fila[0]: fila[2:7] for fila in consultar(conexion, SQL_INCIDENTES)}
    assert horas["INC8000001"] == (h("4.0833"), h("1.0833"), h("0.0000"), h("3.0000"), h("0"))
    assert horas["INC8000002"] == (h("26.0000"), h("1.0000"), h("7.0000"), h("0"), h("18.0000"))
    for resolucion, *clases in (valores for valores in horas.values() if valores[0] is not None):
        assert abs(sum(clases) - resolucion) <= TOLERANCIA_HORAS


def test_hecho_transicion_registra_anterior_cambio_traspaso_y_horas(conexion):
    correr_lote(conexion, leer_base())
    transiciones = consultar(conexion, SQL_TRANSICIONES, "INC8000001")
    claves = consultar(
        conexion,
        "SELECT COUNT(*), COUNT(DISTINCT CONCAT(NumeroIncidente, '|', NumeroModificacion))"
        " FROM gold.hecho_transicion;",
    )
    # De la apertura (07:55) al New de las 08:00 van 5 min; del Resolved del 1/3 12:00 al Closed
    # del 6/3 12:00 pasan 120 h.
    assert transiciones == [
        (1, "New", None, "Group 1", None, False, False, h("0.0833")),
        (2, "Active", "New", "Group 2", "Group 1", True, True, h("1.0000")),
        (3, "Resolved", "Active", "Group 2", "Group 2", True, False, h("3.0000")),
        (4, "Closed", "Resolved", "Group 2", "Group 2", True, False, h("120.0000")),
    ]
    assert claves == [(EVENTOS_BASE, EVENTOS_BASE)]


def test_un_evento_posterior_no_reescribe_las_transiciones_publicadas(conexion):
    """El hecho de transiciones es solo de inserción: base del refresco incremental (ADR 0012)."""
    reloj_siguiente = datetime(2016, 3, 9, 12, 0)
    eventos = leer_base()
    ultimo = next(
        evento
        for evento in eventos
        if evento["number"] == "INC8000003" and evento["sys_mod_count"] == "1"
    )
    consulta_transiciones = (
        "SELECT NumeroIncidente, NumeroModificacion, HorasDesdeAnterior, FechaPublicacion"
        " FROM gold.hecho_transicion ORDER BY NumeroIncidente, NumeroModificacion;"
    )
    consulta_incidentes = (
        "SELECT NumeroIncidente, FechaPublicacion FROM gold.hecho_incidente"
        " ORDER BY NumeroIncidente;"
    )
    correr_lote(conexion, [evento for evento in eventos if evento is not ultimo])
    antes = consultar(conexion, consulta_transiciones)
    correr_lote(conexion, [ultimo], reloj_siguiente)
    despues = consultar(conexion, consulta_transiciones)
    incidentes = consultar(conexion, consulta_incidentes)
    # Del New de las 10:00 al Awaiting User Info de las 12:00 del 4/3 van 2 h.
    assert despues == [*antes, ("INC8000003", 1, h("2.0000"), reloj_siguiente)]
    assert {fila[3] for fila in antes} == {RELOJ_BASE}
    assert incidentes == [
        ("INC8000001", RELOJ_BASE),
        ("INC8000002", RELOJ_BASE),
        ("INC8000003", reloj_siguiente),
    ]


def test_un_lote_sin_reloj_no_se_publica(conexion):
    id_lote = abrir_lote(conexion)
    cargar_eventos(conexion, id_lote, {"ventana": leer_base()})
    conexion.execute(SQL_EVALUAR, id_lote).fetchall()
    conexion.commit()
    with pytest.raises(pyodbc.Error, match="no tiene RelojApi"):
        conexion.execute(SQL_PUBLICAR, id_lote).fetchall()
    conexion.rollback()
    pendientes = consultar(
        conexion, "SELECT COUNT(*) FROM raw.evento_incidente WHERE IdLotePublicacion IS NULL;"
    )
    assert pendientes == [(EVENTOS_BASE,)]


def test_un_evento_sin_grupo_usa_el_miembro_sin_grupo_y_no_es_traspaso(conexion):
    eventos = leer_base()
    cambiar(eventos, "INC8000003", "1", assignment_group="?", location="?")
    correr_lote(conexion, eventos)
    transiciones = consultar(conexion, SQL_TRANSICIONES, "INC8000003")
    incidente = consultar(conexion, SQL_INCIDENTES)[2]
    assert [fila[3:7] for fila in transiciones] == [
        ("Group 4", None, False, False),
        ("Sin grupo", "Group 4", True, False),
    ]
    assert incidente[9] == "Sin grupo"
    assert incidente[12] == "Sin ubicación"


def test_republicar_lo_mismo_no_cambia_gold_ni_sus_claves(conexion):
    tablas = (
        "SELECT * FROM gold.hecho_incidente ORDER BY NumeroIncidente;",
        "SELECT * FROM gold.hecho_transicion ORDER BY IdEvento;",
        "SELECT IdGrupo, NombreGrupo FROM gold.dim_grupo ORDER BY IdGrupo;",
        "SELECT IdCategoria, NombreCategoria, NombreSubcategoria FROM gold.dim_categoria"
        " ORDER BY IdCategoria;",
        "SELECT IdEstado, NombreEstado FROM gold.dim_estado ORDER BY IdEstado;",
    )
    correr_lote(conexion, leer_base())
    antes = [consultar(conexion, consulta) for consulta in tablas]
    fila = correr_lote(conexion, leer_base())
    despues = [consultar(conexion, consulta) for consulta in tablas]
    assert (fila.Estado, fila.FilasPublicadas) == ("publicado", 0)
    assert despues == antes


def test_una_version_posterior_saca_de_gold_el_evento_publicado(conexion):
    correr_lote(conexion, leer_base())
    nueva = copy.deepcopy(
        next(
            evento
            for evento in leer_base()
            if evento["number"] == "INC8000003" and evento["sys_mod_count"] == "1"
        )
    )
    nueva.update(sys_updated_by="Updated by 99", sys_updated_at="4/3/2016 13:00")
    correr_lote(conexion, [nueva])
    fecha = consultar(
        conexion,
        "SELECT FechaEvento FROM gold.hecho_transicion"
        " WHERE NumeroIncidente = 'INC8000003' AND NumeroModificacion = 1;",
    )
    filas = consultar(conexion, "SELECT COUNT(*) FROM gold.hecho_transicion;")
    assert fecha == [(datetime(2016, 3, 4, 13, 0),)]
    assert filas == [(EVENTOS_BASE,)]
    assert leer_cc01(conexion) == (0, "OK", "3 cuadres sin diferencia")


# Cifra de control


def test_cc01_cuadra_las_capas_en_cada_lote(conexion):
    id_lote = preparar_lote(conexion, leer_base())
    conexion.execute(SQL_EVALUAR, id_lote).fetchall()
    conexion.commit()
    # La ingesta abre el paso de publicación y el procedimiento lo cierra con su mensaje.
    with registrar_paso(conexion, id_lote, "publicacion"):
        fila = conexion.execute(SQL_PUBLICAR, id_lote).fetchone()
        conexion.commit()
    paso = consultar(
        conexion, "SELECT Estado, Mensaje FROM ctrl.paso WHERE NombrePaso = 'publicacion';"
    )
    assert (fila.ResultadoCc01, fila.DetalleCc01) == ("OK", "3 cuadres sin diferencia")
    assert leer_cc01(conexion) == (0, "OK", "3 cuadres sin diferencia")
    assert paso == [("ok", "Gold: 3 incidentes y 12 transiciones; CC01 OK")]


def test_cc01_exige_las_cifras_cuando_el_reloj_llega_a_su_vigencia(conexion):
    fijar_cifras(conexion, CIFRAS_FIXTURE)
    fila = correr_lote(conexion, leer_base())
    assert fila.Estado == "publicado"
    assert leer_cc01(conexion) == (0, "OK", "12 cuadres sin diferencia")


def test_cc01_frena_y_revierte_la_publicacion_si_una_cifra_no_cuadra(conexion):
    primeros = [evento for evento in leer_base() if evento["number"] != "INC8000003"]
    correr_lote(conexion, primeros)
    marca = consultar(conexion, "SELECT MarcaAgua FROM ctrl.marca_agua;")
    fijar_cifras(conexion, {**CIFRAS_FIXTURE, "suma_reasignaciones": 99})
    fila = correr_lote(conexion, leer_base())
    gold = consultar(
        conexion,
        "SELECT (SELECT COUNT(*) FROM gold.hecho_incidente),"
        " (SELECT COUNT(*) FROM gold.hecho_transicion),"
        " (SELECT COUNT(*) FROM raw.evento_incidente WHERE IdLotePublicacion IS NULL);",
    )
    estado_lote = consultar(conexion, "SELECT TOP (1) Estado FROM ctrl.lote ORDER BY IdLote DESC;")
    assert (fila.Estado, fila.FilasPublicadas, fila.ResultadoCc01) == ("frenado", 0, "FRENA")
    assert leer_cc01(conexion) == (1, "FRENA", "suma_reasignaciones: 1.00 contra 99.00")
    # Gold, RAW y la marca quedan como en el último lote bueno; la ingesta cierra el lote.
    assert gold == [(2, 10, 2)]
    assert consultar(conexion, "SELECT MarcaAgua FROM ctrl.marca_agua;") == marca
    assert estado_lote == [("en_curso",)]


def test_publicar_gold_fuera_de_una_transaccion_falla(configuracion):
    with (
        closing(conectar(configuracion, BASE_PRUEBA, autocommit=True)) as conexion,
        pytest.raises(pyodbc.Error, match="solo dentro de la transacción"),
    ):
        conexion.execute(
            "DECLARE @Incidentes INT, @Transiciones INT;"
            " EXEC gold.PublicarGold @Incidentes OUTPUT, @Transiciones OUTPUT;"
        )


# Producto gold


COMMIT_PRUEBA = "0" * 40
VERSION_PRUEBA = "gold-prueba"


def cargar_con_cuarentena(conexion: pyodbc.Connection) -> None:
    """Publica el fixture con una versión más antigua de una clave, que GR01 manda a cuarentena."""
    eventos = leer_base()
    original = next(
        evento
        for evento in eventos
        if evento["number"] == "INC8000001" and evento["sys_mod_count"] == "0"
    )
    eventos.append(
        {**original, "sys_updated_by": "Updated by 99", "sys_updated_at": "1/3/2016 07:58"}
    )
    fijar_cifras(conexion, {**CIFRAS_FIXTURE, "eventos_raw": EVENTOS_BASE + 1})
    correr_lote(conexion, eventos)


def test_el_producto_cuadra_con_gold_y_con_la_cifra_de_control(conexion, tmp_path):
    cargar_con_cuarentena(conexion)
    manifiesto = exportar(conexion, BASE_PRUEBA, tmp_path, VERSION_PRUEBA, COMMIT_PRUEBA)
    # Los objetos salen de la lista cerrada del exportador, no de una entrada.
    conteos = {
        tabla.nombre: consultar(conexion, f"SELECT COUNT(*) FROM gold.{tabla.objeto};")[0][0]  # noqa: S608
        for tabla in TABLAS_PRODUCTO
    }
    cifras = {cifra["codigo"]: cifra["valor"] for cifra in manifiesto["cifras_control"]}
    assert leer_cc01(conexion) == (0, "OK", "12 cuadres sin diferencia")
    assert (manifiesto["version"], manifiesto["commit"]) == (VERSION_PRUEBA, COMMIT_PRUEBA)
    assert [entrada["nombre"] for entrada in manifiesto["tablas"]] == list(conteos)
    for entrada in manifiesto["tablas"]:
        ruta = tmp_path / entrada["archivo"]
        assert entrada["filas"] == conteos[entrada["nombre"]] == pq.read_table(ruta).num_rows
        assert entrada["sha256"] == calcular_sha256(ruta)
        assert [campo["tipo"] for campo in entrada["esquema"]] == [
            str(campo.type) for campo in pq.read_schema(ruta)
        ]
    assert (conteos["hecho_transicion"], conteos["calidad_cuarentena"]) == (EVENTOS_BASE, 1)
    assert cifras == {
        codigo: float(valor) if isinstance(valor, Decimal) else valor
        for codigo, valor in {**CIFRAS_FIXTURE, "eventos_raw": EVENTOS_BASE + 1}.items()
    }


def test_el_esquema_del_producto_conserva_decimales_fechas_y_nulos(conexion, tmp_path):
    cargar_con_cuarentena(conexion)
    exportar(conexion, BASE_PRUEBA, tmp_path, VERSION_PRUEBA, COMMIT_PRUEBA)
    incidente = pq.read_schema(tmp_path / "hecho_incidente.parquet")
    cuarentena = pq.read_schema(tmp_path / "calidad_cuarentena.parquet")
    assert str(incidente.field("HorasAResolucion").type) == "decimal128(12, 4)"
    assert str(incidente.field("FechaApertura").type) == "timestamp[ms]"
    assert incidente.field("CumpleSla").nullable
    assert not incidente.field("NumeroIncidente").nullable
    assert str(cuarentena.field("FechaRegistroUtc").type) == "timestamp[ms]"


def test_dos_exportaciones_de_la_misma_base_dan_los_mismos_bytes(conexion, tmp_path):
    cargar_con_cuarentena(conexion)
    primera = exportar(conexion, BASE_PRUEBA, tmp_path / "a", VERSION_PRUEBA, COMMIT_PRUEBA)
    segunda = exportar(conexion, BASE_PRUEBA, tmp_path / "b", VERSION_PRUEBA, COMMIT_PRUEBA)
    assert [entrada["sha256"] for entrada in primera["tablas"]] == [
        entrada["sha256"] for entrada in segunda["tablas"]
    ]


def test_sin_las_cifras_medidas_sobre_el_log_completo_no_exporta_nada(conexion, tmp_path):
    # La semilla vale desde el final del log de 2017: el lote de 2016 no midió las 9 cifras.
    correr_lote(conexion, leer_base())
    destino = tmp_path / "producto"
    with pytest.raises(ProductoInvalidoError, match="no llegó al final del log"):
        exportar(conexion, BASE_PRUEBA, destino, VERSION_PRUEBA, COMMIT_PRUEBA)
    assert not destino.exists()


# Vista de tramos


def test_los_tramos_unen_los_intervalos_seguidos_hasta_la_resolucion(conexion):
    correr_lote(conexion, leer_base())
    # El primer intervalo de cada incidente toma el estado y el grupo del primer evento; el que no
    # tiene resolución no entra.
    assert consultar(conexion, SQL_TRAMOS) == [
        ("INC8000001", 1, "Group 1", "New", "cola", h("1.0833"), h("1.0833"), True),
        ("INC8000001", 2, "Group 2", "Active", "trabajo", h("3.0000"), h("3.0000"), True),
        ("INC8000002", 1, "Group 3", "New", "cola", h("2.1667"), h("2.1667"), True),
        ("INC8000002", 2, "Group 3", "Active", "trabajo", h("5.0000"), h("5.0000"), True),
        ("INC8000002", 3, "Group 3", "Resolved", "resuelto", h("18.0000"), h("18.0000"), True),
        ("INC8000002", 4, "Group 3", "Active", "trabajo", h("2.0000"), h("2.0000"), True),
    ]


def test_un_cambio_de_grupo_corta_el_tramo_y_no_el_estado(conexion):
    eventos = leer_base()
    cambiar(eventos, "INC8000001", "0", incident_state="Awaiting User Info")
    cambiar(eventos, "INC8000001", "1", incident_state="Awaiting User Info")
    correr_lote(conexion, eventos)
    tramos = [fila[1:] for fila in consultar(conexion, SQL_TRAMOS) if fila[0] == "INC8000001"]
    assert tramos == [
        (1, "Group 1", "Awaiting User Info", "espera", h("1.0833"), h("4.0833"), True),
        (2, "Group 2", "Awaiting User Info", "espera", h("3.0000"), h("4.0833"), False),
    ]


def test_el_tramo_se_recorta_a_la_resolucion_y_a_la_apertura(conexion):
    eventos = leer_base()
    # La resolución cae entre dos eventos y la apertura, después del primero (H12).
    cambiar(eventos, "INC8000001", resolved_at="1/3/2016 11:00")
    cambiar(eventos, "INC8000002", opened_at="2/3/2016 09:00")
    correr_lote(conexion, eventos)
    horas = [(fila[0], fila[3], fila[5]) for fila in consultar(conexion, SQL_TRAMOS)]
    assert horas[:3] == [
        ("INC8000001", "New", h("1.0833")),
        ("INC8000001", "Active", h("2.0000")),
        ("INC8000002", "New", h("1.0000")),
    ]


@pytest.mark.skipif(not RUTA_REAL.exists(), reason="falta el CSV real de UCI 498")
def test_la_vista_de_tramos_reproduce_las_cifras_del_log_completo(conexion):
    with RUTA_REAL.open(encoding="utf-8", newline="") as archivo:
        eventos = list(csv.DictReader(archivo))
    reloj = max(datetime.strptime(evento["sys_updated_at"], FORMATO_FECHA) for evento in eventos)
    fila = correr_lote(conexion, eventos, reloj)
    filas = consultar(conexion, "SELECT COUNT(*) FROM gold.vw_tramo_incidente;")
    # Los objetos y los filtros salen de constantes de este módulo, no de una entrada.
    espera = consultar(
        conexion,
        "SELECT SUM(vti.Horas)" + SQL_DESDE_REPRESENTATIVO + "AND vti.ClaseEstado = 'espera';",
    )
    usuario = consultar(
        conexion,
        "SELECT SUM(vti.HorasDelEstado)"
        ", SUM(IIF(vti.HorasDelEstado > 0, 1, 0))"
        ", SUM(IIF(vti.HorasDelEstado > 120, 1, 0))"
        ", SUM(IIF(vti.HorasDelEstado > 120, vti.HorasDelEstado, 0))"
        ", SUM(IIF(vti.HorasDelEstado > 120, vti.HorasDelEstado - 120, 0))"
        + SQL_DESDE_REPRESENTATIVO
        + "AND vti.NombreEstado = 'Awaiting User Info' AND vti.EsInicioDeEstado = 1;",
    )
    sin_cuadre = consultar(
        conexion,
        "SELECT hin.NumeroIncidente FROM gold.hecho_incidente AS hin"
        " INNER JOIN gold.vw_tramo_incidente AS vti ON hin.NumeroIncidente = vti.NumeroIncidente"
        " GROUP BY hin.NumeroIncidente, hin.HorasAResolucion"
        " HAVING ABS(SUM(vti.Horas) - hin.HorasAResolucion) > 0.01;",
    )
    assert fila.Estado == "publicado"
    assert filas == [(61858,)]
    assert espera == [(h("772296.4698"),)]
    assert usuario == [(h("728388.0022"), 5185, 1979, h("607043.0404"), h("369563.0404"))]
    assert sin_cuadre == []
