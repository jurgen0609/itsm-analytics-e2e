"""Pruebas de la ingesta de punta a punta: API en proceso, SQL Server del contenedor.

Entradas  : las variables ``DWH_*`` del entorno o del ``.env``; el fixture
            ``pruebas/datos/eventos_sinteticos.csv`` (23 eventos de 6 incidentes) y, si existe,
            el CSV real de UCI 498.
Salidas   : la base ``itsm_dw_prueba_ingesta``, creada al empezar y borrada al terminar.
Ejecución : ``pytest -m dw``; sin servidor, las pruebas se saltan con el motivo.
"""

from collections.abc import Callable, Iterator
from contextlib import closing
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pyodbc
import pytest
from fastapi.testclient import TestClient

from api_itsm.aplicacion import crear_aplicacion
from api_itsm.configuracion import Configuracion
from herramientas.desplegar_dw import BASE_SERVIDOR, desplegar
from herramientas.simular_operacion import simular
from ingesta.auditoria import (
    LoteEnCursoError,
    abrir_lote,
    cerrar_lote,
    cerrar_lote_abandonado,
    registrar_paso,
    registrar_ventana,
)
from ingesta.carga_raw import cargar_eventos
from ingesta.cliente_api import ClienteApi
from ingesta.conexion_dw import ConfiguracionDw, cargar_entorno, conectar, leer_configuracion_dw
from ingesta.lote import NOMBRE_FUENTE, ejecutar_lote
from pruebas.utilidades import CLAVE_PRUEBA, RUTA_FIXTURE, leer_oraculo

pytestmark = pytest.mark.dw

BASE_PRUEBA = "itsm_dw_prueba_ingesta"
RUTA_REAL = Path(__file__).parents[2] / "data" / "fuente" / "incident_event_log.csv"
EVENTOS_FIXTURE = 23
EVENTOS_REALES = 141_712
MARCA_FIXTURE = datetime(2016, 6, 1, 10, 0)
PASOS = ["ventana", "refresco", "barrido", "carga_raw", "calidad", "publicacion"]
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
SQL_CONTAR_RAW = """
SELECT
    COUNT(*) AS Filas,
    COUNT(DISTINCT HashNegocio) AS Hashes,
    SUM(IIF(IdLotePublicacion IS NULL, 1, 0)) AS Pendientes
FROM raw.evento_incidente;
"""

# Cifras de incidentes de la sección 8 de la spec, en silver y en gold.
SQL_RESUMEN_INCIDENTES = """
SELECT
    COUNT(*) AS Incidentes,
    SUM(IIF(FechaResolucion IS NOT NULL, 1, 0)) AS ConResolucion,
    SUM(IIF(CumpleSla = 1, 1, 0)) AS EnSla,
    SUM(IIF(CantidadReaperturas > 0, 1, 0)) AS Reabiertos,
    SUM(CantidadReasignaciones) AS Reasignaciones
FROM {tabla};
"""
# Las horas a resolución de la sección 8, con la mediana como promedio de las posiciones centrales.
SQL_HORAS_GOLD = """
WITH HorasOrdenadas AS (
    SELECT
        HorasAResolucion,
        ROW_NUMBER() OVER (ORDER BY HorasAResolucion) AS Posicion,
        COUNT(*) OVER () AS Cantidad
    FROM gold.hecho_incidente
    WHERE HorasAResolucion IS NOT NULL
)
SELECT
    ROUND(
        AVG(IIF(Posicion IN ((Cantidad + 1) / 2, (Cantidad + 2) / 2), HorasAResolucion, NULL)), 2
    ),
    ROUND(AVG(HorasAResolucion), 2)
FROM HorasOrdenadas;
"""

type CrearCliente = Callable[..., ClienteApi]


def borrar_base_prueba(configuracion: ConfiguracionDw) -> None:
    with closing(conectar(configuracion, BASE_SERVIDOR, autocommit=True)) as conexion:
        conexion.execute(SQL_BORRAR_BASE_PRUEBA)


@pytest.fixture(scope="module")
def configuracion() -> Iterator[ConfiguracionDw]:
    cargar_entorno()
    try:
        configuracion = leer_configuracion_dw()
        borrar_base_prueba(configuracion)
    except (RuntimeError, pyodbc.Error) as error:
        pytest.skip(f"Sin SQL Server para las pruebas de la ingesta: {error}")
    desplegar(configuracion, BASE_PRUEBA)
    yield configuracion
    borrar_base_prueba(configuracion)


@pytest.fixture(scope="module")
def parametros_semilla(configuracion) -> dict[str, object]:
    with closing(conectar(configuracion, BASE_PRUEBA)) as conexion:
        filas = conexion.execute("SELECT CodigoParametro, Valor FROM cfg.parametro;").fetchall()
    return {fila.CodigoParametro: fila.Valor for fila in filas}


@pytest.fixture(scope="module")
def umbrales_semilla(configuracion) -> dict[str, tuple]:
    with closing(conectar(configuracion, BASE_PRUEBA)) as conexion:
        filas = conexion.execute("SELECT IdRegla, UmbralAviso, UmbralFreno FROM cfg.regla;")
        return {fila.IdRegla: (fila.UmbralAviso, fila.UmbralFreno) for fila in filas}


@pytest.fixture
def conexion(
    configuracion, parametros_semilla, umbrales_semilla, relojes_cifra_semilla
) -> Iterator[pyodbc.Connection]:
    """Conexión a una base sin lotes, eventos ni hechos y con la configuración de la semilla."""
    with closing(conectar(configuracion, BASE_PRUEBA)) as conexion:
        conexion.execute(SQL_VACIAR)
        for codigo, reloj in relojes_cifra_semilla.items():
            conexion.execute(
                "UPDATE cfg.cifra_control SET RelojDesde = ? WHERE CodigoCifra = ?;", reloj, codigo
            )
        for codigo, valor in parametros_semilla.items():
            conexion.execute(
                "UPDATE cfg.parametro SET Valor = ? WHERE CodigoParametro = ?;", valor, codigo
            )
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


@pytest.fixture(scope="module")
def relojes_cifra_semilla(configuracion) -> dict[str, datetime]:
    with closing(conectar(configuracion, BASE_PRUEBA)) as conexion:
        filas = conexion.execute("SELECT CodigoCifra, RelojDesde FROM cfg.cifra_control;")
        return {fila.CodigoCifra: fila.RelojDesde for fila in filas}


@pytest.fixture
def api() -> TestClient:
    """API en proceso sobre el fixture, con el reloj en su último evento y administración."""
    configuracion = Configuracion(CLAVE_PRUEBA, es_admin=True, ruta_fuente=RUTA_FIXTURE)
    return TestClient(crear_aplicacion(configuracion), headers={"X-Api-Key": CLAVE_PRUEBA})


@pytest.fixture
def esperas() -> list[float]:
    return []


@pytest.fixture
def cliente(api, esperas) -> ClienteApi:
    return ClienteApi(api, dormir=esperas.append)


def configurar_fallas(api: TestClient, fallas: dict) -> None:
    respuesta = api.put("/admin/fallas", json=fallas)
    assert respuesta.status_code == 200, respuesta.text


def contar_raw(conexion: pyodbc.Connection) -> tuple[int, int, int]:
    fila = conexion.execute(SQL_CONTAR_RAW).fetchone()
    conexion.commit()
    return fila.Filas, fila.Hashes, fila.Pendientes or 0


def leer_pasos(conexion: pyodbc.Connection, id_lote: int) -> dict[str, tuple]:
    filas = conexion.execute(
        "SELECT NombrePaso, Estado, FilasLeidas, FilasEscritas FROM ctrl.paso"
        " WHERE IdLote = ? ORDER BY IdPaso;",
        id_lote,
    ).fetchall()
    conexion.commit()
    return {fila.NombrePaso: (fila.Estado, fila.FilasLeidas, fila.FilasEscritas) for fila in filas}


def leer_marca(conexion: pyodbc.Connection) -> datetime | None:
    marca = conexion.execute(
        "SELECT MarcaAgua FROM ctrl.marca_agua WHERE NombreFuente = ?;", NOMBRE_FUENTE
    ).fetchval()
    conexion.commit()
    return marca


def leer_resultados(conexion: pyodbc.Connection, id_lote: int) -> dict[str, tuple[float, str]]:
    filas = conexion.execute(
        "SELECT IdRegla, Valor, Resultado FROM ctrl.resultado_regla WHERE IdLote = ?;", id_lote
    ).fetchall()
    conexion.commit()
    return {fila.IdRegla: (fila.Valor, fila.Resultado) for fila in filas}


def sumar_filas_escritas(conexion: pyodbc.Connection, nombre_paso: str) -> int:
    total = conexion.execute(
        "SELECT COALESCE(SUM(FilasEscritas), 0) FROM ctrl.paso WHERE NombrePaso = ?;",
        nombre_paso,
    ).fetchval()
    conexion.commit()
    return total


# Carga y reproceso


def test_la_carga_completa_publica_los_23_eventos_con_sus_6_pasos(conexion, cliente):
    resultado = ejecutar_lote(conexion, cliente)
    pasos = leer_pasos(conexion, resultado.id_lote)
    assert resultado.estado == "publicado"
    assert resultado.filas_nuevas == EVENTOS_FIXTURE
    assert contar_raw(conexion) == (EVENTOS_FIXTURE, EVENTOS_FIXTURE, 0)
    assert list(pasos) == PASOS
    assert pasos["ventana"] == ("ok", EVENTOS_FIXTURE, EVENTOS_FIXTURE)
    assert pasos["refresco"][0] == pasos["barrido"][0] == "omitido"
    assert pasos["carga_raw"] == ("ok", EVENTOS_FIXTURE, EVENTOS_FIXTURE)
    # El fixture repite la clave de INC9000005: GR01 manda 1 evento a cuarentena y solo avisa.
    assert pasos["calidad"] == ("ok", EVENTOS_FIXTURE, 1)
    assert pasos["publicacion"] == ("ok", EVENTOS_FIXTURE, EVENTOS_FIXTURE)
    assert leer_marca(conexion) == resultado.marca_agua == MARCA_FIXTURE


def test_el_reproceso_de_una_ventana_publicada_no_duplica(conexion, cliente):
    ejecutar_lote(conexion, cliente)
    segundo = ejecutar_lote(conexion, cliente)
    conexion.execute(
        "UPDATE ctrl.marca_agua SET MarcaAgua = '20160301' WHERE NombreFuente = ?;", NOMBRE_FUENTE
    )
    conexion.commit()
    tercero = ejecutar_lote(conexion, cliente)
    assert segundo.estado == tercero.estado == "publicado"
    assert segundo.filas_nuevas == tercero.filas_nuevas == 0
    assert segundo.marca_agua == MARCA_FIXTURE
    assert leer_pasos(conexion, tercero.id_lote)["ventana"][1] == EVENTOS_FIXTURE
    assert contar_raw(conexion) == (EVENTOS_FIXTURE, EVENTOS_FIXTURE, 0)


# Fallas de la API


def test_la_api_caida_a_mitad_de_lote_deja_el_lote_fallido_sin_filas(conexion, api, esperas):
    cliente = ClienteApi(api, dormir=esperas.append, limite_pagina=5)
    configurar_fallas(api, {"error_servidor": {"pagina": 2, "veces": 10}})
    fallido = ejecutar_lote(conexion, cliente)
    pasos = leer_pasos(conexion, fallido.id_lote)
    assert fallido.estado == "fallido"
    assert "Página 2: código 500 tras 5 intentos" in fallido.mensaje
    assert esperas == [1.0, 2.0, 4.0, 8.0]
    assert list(pasos) == PASOS
    assert pasos["ventana"][0] == "fallido"
    assert all(pasos[nombre][0] == "omitido" for nombre in PASOS[1:])
    assert contar_raw(conexion) == (0, 0, 0)
    assert leer_marca(conexion) is None

    configurar_fallas(api, {})
    reintento = ejecutar_lote(conexion, cliente)
    assert reintento.estado == "publicado"
    assert contar_raw(conexion) == (EVENTOS_FIXTURE, EVENTOS_FIXTURE, 0)


def test_la_api_caida_desde_el_inicio_no_abre_ventana(conexion, cliente, api):
    configurar_fallas(api, {"caida": True})
    resultado = ejecutar_lote(conexion, cliente)
    reloj = conexion.execute(
        "SELECT RelojApi FROM ctrl.lote WHERE IdLote = ?;", resultado.id_lote
    ).fetchval()
    assert resultado.estado == "fallido"
    assert "código 503" in resultado.mensaje
    assert reloj is None


def test_los_500_y_429_transitorios_se_reintentan_y_el_lote_publica(conexion, api, esperas):
    cliente = ClienteApi(api, dormir=esperas.append, limite_pagina=5)
    configurar_fallas(
        api,
        {
            "error_servidor": {"pagina": 2, "veces": 2},
            "limite_tasa": {"cada": 3, "reintentar_en_segundos": 7},
        },
    )
    resultado = ejecutar_lote(conexion, cliente)
    assert resultado.estado == "publicado"
    assert resultado.filas_nuevas == EVENTOS_FIXTURE
    assert 7.0 in esperas
    assert 2.0 in esperas


def test_el_cambio_de_esquema_frena_el_lote_por_cs01(conexion, cliente, api):
    configurar_fallas(api, {"cambio_esquema": True})
    frenado = ejecutar_lote(conexion, cliente)
    regla = conexion.execute(
        "SELECT Valor, Resultado, Detalle FROM ctrl.resultado_regla"
        " WHERE IdLote = ? AND IdRegla = 'CS01';",
        frenado.id_lote,
    ).fetchone()
    pasos = leer_pasos(conexion, frenado.id_lote)
    assert frenado.estado == "frenado"
    assert (regla.Valor, regla.Resultado) == (2, "FRENA")
    assert regla.Detalle == "faltan closed_code; sobran close_code"
    assert pasos["carga_raw"][0] == "fallido"
    assert pasos["calidad"][0] == pasos["publicacion"][0] == "omitido"
    assert contar_raw(conexion) == (0, 0, 0)
    assert leer_marca(conexion) is None

    configurar_fallas(api, {})
    siguiente = ejecutar_lote(conexion, cliente)
    resultado_cs01 = conexion.execute(
        "SELECT Resultado FROM ctrl.resultado_regla WHERE IdLote = ? AND IdRegla = 'CS01';",
        siguiente.id_lote,
    ).fetchval()
    assert siguiente.estado == "publicado"
    assert resultado_cs01 == "OK"
    assert contar_raw(conexion) == (EVENTOS_FIXTURE, EVENTOS_FIXTURE, 0)


def test_el_retraso_de_visibilidad_lo_recuperan_el_barrido_y_el_refresco(conexion, cliente, api):
    # 22 % retrasa solo INC9000001 (crc32 % 100 = 21): el barrido trae sus primeros eventos,
    # que la ventana ya dejó atrás, y el refresco trae su cierre, que llega 72 h tarde.
    conexion.execute(
        "UPDATE cfg.parametro SET Valor = 3 WHERE CodigoParametro = 'barrido_cada_lotes';"
    )
    conexion.commit()
    configurar_fallas(api, {"retraso_visibilidad": {"porcentaje": 22, "horas": 72}})
    relojes = [datetime(2016, 3, dia) for dia in range(2, 12)] + [datetime(2016, 6, 2)]
    resultado = simular(conexion, cliente, relojes)
    assert resultado.todos_publicados
    assert len(resultado.lotes) == len(relojes)
    assert sumar_filas_escritas(conexion, "barrido") == 3
    assert sumar_filas_escritas(conexion, "refresco") == 1
    assert contar_raw(conexion) == (EVENTOS_FIXTURE, EVENTOS_FIXTURE, 0)
    assert leer_marca(conexion) == MARCA_FIXTURE


def test_un_freno_de_calidad_deja_el_lote_frenado_hasta_recalibrar(conexion, cliente):
    conexion.execute(
        "UPDATE cfg.regla SET UmbralAviso = NULL, UmbralFreno = 0 WHERE IdRegla = 'GR01';"
    )
    conexion.commit()
    frenado = ejecutar_lote(conexion, cliente)
    pasos = leer_pasos(conexion, frenado.id_lote)
    assert frenado.estado == "frenado"
    assert "GR01" in frenado.mensaje
    assert pasos["calidad"][0] == "fallido"
    assert pasos["publicacion"][0] == "omitido"
    assert contar_raw(conexion) == (EVENTOS_FIXTURE, EVENTOS_FIXTURE, EVENTOS_FIXTURE)
    assert leer_marca(conexion) is None

    # La cuarentena del lote frenado se conserva y sigue contando: el freno persiste.
    repetido = ejecutar_lote(conexion, cliente)
    assert repetido.estado == "frenado"

    conexion.execute(
        "UPDATE cfg.regla SET UmbralAviso = 0, UmbralFreno = 10 WHERE IdRegla = 'GR01';"
    )
    conexion.commit()
    publicado = ejecutar_lote(conexion, cliente)
    cuarentena = conexion.execute("SELECT COUNT(*) FROM ctrl.cuarentena;").fetchval()
    conexion.commit()
    assert publicado.estado == "publicado"
    assert contar_raw(conexion) == (EVENTOS_FIXTURE, EVENTOS_FIXTURE, 0)
    assert cuarentena == 1


def test_una_cifra_de_control_que_no_cuadra_deja_el_lote_frenado_por_cc01(conexion, cliente):
    # Con la cifra vigente desde antes del fixture, las 9 cifras del log completo no cuadran.
    conexion.execute("UPDATE cfg.cifra_control SET RelojDesde = '2016-01-01';")
    conexion.commit()
    frenado = ejecutar_lote(conexion, cliente)
    pasos = leer_pasos(conexion, frenado.id_lote)
    incidentes_gold = conexion.execute("SELECT COUNT(*) FROM gold.hecho_incidente;").fetchval()
    conexion.commit()
    assert frenado.estado == "frenado"
    assert frenado.mensaje.startswith("CC01 frena el lote: ")
    assert pasos["publicacion"][0] == "fallido"
    assert leer_resultados(conexion, frenado.id_lote)["CC01"] == (9, "FRENA")
    assert contar_raw(conexion) == (EVENTOS_FIXTURE, EVENTOS_FIXTURE, EVENTOS_FIXTURE)
    assert leer_marca(conexion) is None
    assert incidentes_gold == 0

    conexion.execute("UPDATE cfg.cifra_control SET RelojDesde = '2017-02-18T15:00:00';")
    conexion.commit()
    publicado = ejecutar_lote(conexion, cliente)
    assert publicado.estado == "publicado"
    assert leer_resultados(conexion, publicado.id_lote)["CC01"] == (0, "OK")
    assert contar_raw(conexion) == (EVENTOS_FIXTURE, EVENTOS_FIXTURE, 0)


# Publicación y lotes abandonados


def test_publicar_un_lote_incluye_lo_pendiente_de_un_lote_frenado(conexion):
    frenado = abrir_lote(conexion)
    cargar_eventos(conexion, frenado, {"ventana": leer_oraculo()})
    cerrar_lote(conexion, frenado, "frenado", "prueba")
    siguiente = abrir_lote(conexion)
    # Como en la ingesta, el lote registra su reloj antes de publicar: gold lo usa como
    # FechaPublicacion.
    registrar_ventana(conexion, siguiente, MARCA_FIXTURE, None, MARCA_FIXTURE)
    # Como en la ingesta, la calidad corre antes de publicar: GR01 aparta la clave repetida del
    # fixture, que el grano de gold.hecho_transicion rechazaría.
    conexion.execute("EXEC ctrl.EvaluarReglas @IdLote = ?;", siguiente).fetchall()
    conexion.commit()
    with registrar_paso(conexion, siguiente, "publicacion"):
        fila = conexion.execute(
            "EXEC ctrl.PublicarLote @IdLote = ?, @NombreFuente = ?;", siguiente, NOMBRE_FUENTE
        ).fetchone()
        conexion.commit()
    publicados = conexion.execute(
        "SELECT COUNT(*) FROM raw.evento_incidente WHERE IdLote = ? AND IdLotePublicacion = ?;",
        frenado,
        siguiente,
    ).fetchval()
    assert (fila.FilasPublicadas, fila.MarcaAgua) == (EVENTOS_FIXTURE, MARCA_FIXTURE)
    assert publicados == EVENTOS_FIXTURE
    assert leer_pasos(conexion, siguiente)["publicacion"] == (
        "ok", EVENTOS_FIXTURE, EVENTOS_FIXTURE,
    )  # fmt: skip
    with pytest.raises(pyodbc.Error, match="no está en curso"):
        conexion.execute(
            "EXEC ctrl.PublicarLote @IdLote = ?, @NombreFuente = ?;", frenado, NOMBRE_FUENTE
        ).fetchall()
    conexion.rollback()


def test_un_lote_abandonado_bloquea_hasta_cerrarlo(conexion, cliente):
    abandonado = abrir_lote(conexion)
    with pytest.raises(LoteEnCursoError, match="--cerrar-lote-abandonado"):
        ejecutar_lote(conexion, cliente)
    assert cerrar_lote_abandonado(conexion) == abandonado
    assert cerrar_lote_abandonado(conexion) is None
    estado = conexion.execute(
        "SELECT Estado FROM ctrl.lote WHERE IdLote = ?;", abandonado
    ).fetchval()
    assert estado == "fallido"
    assert list(leer_pasos(conexion, abandonado)) == PASOS
    assert ejecutar_lote(conexion, cliente).estado == "publicado"


# Fuente real


@pytest.mark.skipif(not RUTA_REAL.exists(), reason="falta el CSV real de UCI 498")
def test_la_carga_completa_del_log_real_deja_141712_eventos_y_no_se_duplica(conexion):
    configuracion = Configuracion(CLAVE_PRUEBA, es_admin=True, ruta_fuente=RUTA_REAL)
    api = TestClient(crear_aplicacion(configuracion), headers={"X-Api-Key": CLAVE_PRUEBA})
    cliente = ClienteApi(api, dormir=lambda _segundos: None)
    primero = ejecutar_lote(conexion, cliente)
    segundo = ejecutar_lote(conexion, cliente)
    assert primero.filas_nuevas == EVENTOS_REALES
    assert segundo.filas_nuevas == 0
    assert contar_raw(conexion) == (EVENTOS_REALES, EVENTOS_REALES, 0)
    assert primero.marca_agua == datetime(2017, 2, 18, 15, 0)

    resultados = leer_resultados(conexion, primero.id_lote)
    cuarentena = dict(
        conexion.execute(
            "SELECT IdRegla, COUNT(*) FROM ctrl.cuarentena GROUP BY IdRegla;"
        ).fetchall()
    )
    eventos_silver = conexion.execute("SELECT COUNT(*) FROM silver.evento;").fetchval()
    eventos_gold = conexion.execute("SELECT COUNT(*) FROM gold.hecho_transicion;").fetchval()
    incidentes = conexion.execute(
        SQL_RESUMEN_INCIDENTES.format(tabla="silver.incidente")
    ).fetchone()
    incidentes_gold = conexion.execute(
        SQL_RESUMEN_INCIDENTES.format(tabla="gold.hecho_incidente")
    ).fetchone()
    horas_gold = conexion.execute(SQL_HORAS_GOLD).fetchone()
    conexion.commit()
    assert cuarentena == {"ES01": 5, "GR01": 5}
    assert resultados["GR01"] == resultados["ES01"] == (5, "AVISA")
    assert resultados["CS02"] == resultados["PR01"] == resultados["FE01"] == (0, "OK")
    assert resultados["RE01"] == (13, "AVISA")
    assert resultados["RE02"] == (1543, "AVISA")
    assert resultados["RA01"][1] == "OK"
    assert resultados["CI01"] == (3114, "AVISA")
    assert eventos_silver == eventos_gold == EVENTOS_REALES - 10
    assert tuple(incidentes) == tuple(incidentes_gold) == (24_918, 24_905, 15_803, 275, 23_414)
    assert tuple(horas_gold) == (Decimal("16.08"), Decimal("167.28"))
    # Con el reloj al final del log, CC01 exige además las 9 cifras de la sección 8.
    assert resultados["CC01"] == (0, "OK")
