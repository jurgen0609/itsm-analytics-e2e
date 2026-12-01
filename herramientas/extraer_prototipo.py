"""Extrae de gold las cifras del prototipo HTML del reporte y las cuadra con la cifra de control.

Entradas  : la base ``itsm_dw`` (``DWH_*`` del ``.env``) y las consultas
            ``herramientas/sql/prototipo_*.sql``.
Salidas   : ``reporte/diseno/prototipo/datos.json`` con las cifras de cada bloque del wireframe
            para el período representativo (D4) y para todo el registro, y el cuadre contra
            ``cfg.cifra_control``. Código de salida 1 si alguna cifra no cuadra.
Ejecución : ``.venv/Scripts/python -m herramientas.extraer_prototipo``; solo lee la base y
            reescribe el archivo, así que es reejecutable.
"""

import argparse
import json
import logging
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from contextlib import closing
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pyodbc

from ingesta.conexion_dw import cargar_entorno, conectar, leer_configuracion_dw

RAIZ = Path(__file__).resolve().parent.parent
CARPETA_SQL = Path(__file__).resolve().parent / "sql"
RUTA_SALIDA = RAIZ / "reporte" / "diseno" / "prototipo" / "datos.json"
PERIODO_REPRESENTATIVO = "representativo"
PERIODO_TODO = "todo"
PERIODOS = (PERIODO_REPRESENTATIVO, PERIODO_TODO)
# La fecha de corte por defecto del backlog es el último día del período representativo (D4).
FECHA_CORTE_POR_DEFECTO = date(2016, 5, 31)
CANTIDAD_GRUPOS_VISIBLES = 10
ETIQUETA_OTROS_GRUPOS = "Otros grupos"
# Tramos de antigüedad del backlog en días (K6); None deja el tramo abierto.
TRAMOS_ANTIGUEDAD = ((0, 1, "0 a 1 días"), (2, 7, "2 a 7 días"), (8, 30, "8 a 30 días"))
ETIQUETA_TRAMO_ABIERTO = "Más de 30 días"
# Cortes en horas de la distribución de K3; la escala crece por factores para ver las dos modas.
CORTES_HORAS = (1, 4, 8, 24, 72, 168, 720)
ETIQUETAS_HORAS = (
    "Menos de 1 h",
    "1 a 4 h",
    "4 a 8 h",
    "8 a 24 h",
    "1 a 3 días",
    "3 a 7 días",
    "7 a 30 días",
    "Más de 30 días",
)
PERCENTIL_ALTO = 0.9
DECIMALES_CUADRE = 2
# Cifras de control que muestra el reporte y la tarjeta de todo el registro que las calcula.
CIFRAS_DEL_REPORTE = {
    "incidentes": "incidentes",
    "incidentes_resueltos": "conResolucion",
    "incidentes_en_sla": "incidentesEnSla",
    "mediana_horas_resolucion": "medianaHoras",
    "promedio_horas_resolucion": "promedioHoras",
    "incidentes_reabiertos": "reabiertos",
    "suma_reasignaciones": "sumaReasignaciones",
}

logger = logging.getLogger(__name__)


# Lectura


def convertir_valor(valor: object) -> object:
    """Convierte un valor de pyodbc a un tipo que el cálculo y JSON entienden.

    Args:
        valor: valor de una columna.

    Returns:
        ``float`` para un ``Decimal``, ``bool`` para un bit y el resto sin cambios.
    """
    if isinstance(valor, Decimal):
        return float(valor)
    return valor


def leer_filas(conexion: pyodbc.Connection, nombre_consulta: str) -> list[dict]:
    """Corre una consulta de ``herramientas/sql/`` y devuelve sus filas como diccionarios.

    Args:
        conexion: conexión abierta a ``itsm_dw``.
        nombre_consulta: archivo de la consulta, como ``prototipo_lotes.sql``.

    Returns:
        Una fila por diccionario, con el nombre de columna como clave.
    """
    texto = (CARPETA_SQL / nombre_consulta).read_text(encoding="utf-8")
    cursor = conexion.execute(texto)
    columnas = [descripcion[0] for descripcion in cursor.description]
    return [
        dict(zip(columnas, map(convertir_valor, fila), strict=True)) for fila in cursor.fetchall()
    ]


# Cálculos puros


def calcular_percentil(valores: Sequence[float], fraccion: float) -> float | None:
    """Calcula un percentil con interpolación lineal, igual que ``PERCENTILE_CONT``.

    Args:
        valores: valores sin orden.
        fraccion: percentil entre 0 y 1 (0,5 es la mediana).

    Returns:
        El percentil, o None si no hay valores.
    """
    if not valores:
        return None
    ordenados = sorted(valores)
    posicion = fraccion * (len(ordenados) - 1)
    inferior = int(posicion)
    superior = min(inferior + 1, len(ordenados) - 1)
    return ordenados[inferior] + (posicion - inferior) * (
        ordenados[superior] - ordenados[inferior]
    )


def dividir(numerador: float, denominador: float) -> float | None:
    """Divide sin fallar cuando el denominador es 0.

    Args:
        numerador: valor de arriba.
        denominador: valor de abajo.

    Returns:
        El cociente, o None si el denominador es 0.
    """
    return numerador / denominador if denominador else None


def filtrar_aperturas(incidentes: Iterable[dict], periodo: str) -> list[dict]:
    """Deja los incidentes abiertos en el período (población de volumen, K11 y K7).

    Args:
        incidentes: filas de ``prototipo_incidentes.sql``.
        periodo: ``representativo`` o ``todo``.

    Returns:
        Los incidentes del período por fecha de apertura.
    """
    return [
        incidente
        for incidente in incidentes
        if periodo == PERIODO_TODO or incidente["EsAperturaRepresentativa"]
    ]


def filtrar_resueltos(incidentes: Iterable[dict], periodo: str) -> list[dict]:
    """Deja los incidentes resueltos en el período (población de SLA y tiempos, K1 a K4, K9, K10).

    Args:
        incidentes: filas de ``prototipo_incidentes.sql``.
        periodo: ``representativo`` o ``todo``.

    Returns:
        Los incidentes con fecha de resolución dentro del período.
    """
    return [
        incidente
        for incidente in incidentes
        if incidente["FechaResolucion"] is not None
        and (periodo == PERIODO_TODO or incidente["EsResolucionRepresentativa"])
    ]


def armar_tarjetas(incidentes: Sequence[dict], periodo: str) -> dict:
    """Calcula las cifras de las tarjetas del Resumen.

    Args:
        incidentes: filas de ``prototipo_incidentes.sql``.
        periodo: ``representativo`` o ``todo``.

    Returns:
        Volumen, SLA, tiempos, reapertura y reasignaciones del período.
    """
    abiertos = filtrar_aperturas(incidentes, periodo)
    resueltos = filtrar_resueltos(incidentes, periodo)
    horas = [incidente["HorasAResolucion"] for incidente in resueltos]
    en_sla = sum(bool(incidente["CumpleSla"]) for incidente in resueltos)
    reabiertos = sum(incidente["CantidadReaperturas"] > 0 for incidente in resueltos)
    suma_reasignaciones = sum(incidente["CantidadReasignaciones"] for incidente in abiertos)
    return {
        "incidentes": len(abiertos),
        # Cifra de control: made_sla true sobre todos los incidentes, incluidos los sin resolución.
        "incidentesEnSla": sum(bool(incidente["CumpleSla"]) for incidente in abiertos),
        "conResolucion": len(resueltos),
        # Numerador de K1: solo incidentes con resolución (spec, sección 6).
        "enSla": en_sla,
        "pctSla": dividir(en_sla, len(resueltos)),
        "medianaHoras": calcular_percentil(horas, 0.5),
        "p90Horas": calcular_percentil(horas, PERCENTIL_ALTO),
        "promedioHoras": dividir(sum(horas), len(horas)),
        "reabiertos": reabiertos,
        "tasaReapertura": dividir(reabiertos, len(resueltos)),
        "sumaReasignaciones": suma_reasignaciones,
        "reasignacionesPromedio": dividir(suma_reasignaciones, len(abiertos)),
    }


def armar_por_mes(incidentes: Sequence[dict]) -> list[dict]:
    """Calcula SLA y tiempos por mes de resolución, con la marca del período representativo.

    Args:
        incidentes: filas de ``prototipo_incidentes.sql``.

    Returns:
        Una fila por mes con resolución, en orden: resueltos, en SLA, % en SLA, mediana y p90.
    """
    por_mes = defaultdict(list)
    for incidente in filtrar_resueltos(incidentes, PERIODO_TODO):
        por_mes[incidente["AnioMesResolucion"]].append(incidente)
    filas = []
    for mes in sorted(por_mes):
        grupo = por_mes[mes]
        horas = [incidente["HorasAResolucion"] for incidente in grupo]
        en_sla = sum(bool(incidente["CumpleSla"]) for incidente in grupo)
        filas.append(
            {
                "mes": mes,
                "esRepresentativo": bool(grupo[0]["EsResolucionRepresentativa"]),
                "resueltos": len(grupo),
                "enSla": en_sla,
                "pctSla": dividir(en_sla, len(grupo)),
                "medianaHoras": calcular_percentil(horas, 0.5),
                "p90Horas": calcular_percentil(horas, PERCENTIL_ALTO),
            }
        )
    return filas


def armar_sla_por_prioridad(incidentes: Sequence[dict], periodo: str) -> list[dict]:
    """Cuenta resueltos, en SLA y fuera de SLA por prioridad (K1 y K2).

    Args:
        incidentes: filas de ``prototipo_incidentes.sql``.
        periodo: ``representativo`` o ``todo``.

    Returns:
        Una fila por prioridad, en el orden de su nombre (que empieza por el nivel).
    """
    conteo = defaultdict(lambda: [0, 0])
    for incidente in filtrar_resueltos(incidentes, periodo):
        conteo[incidente["NombrePrioridad"]][0] += 1
        conteo[incidente["NombrePrioridad"]][1] += bool(incidente["CumpleSla"])
    return [
        {
            "prioridad": prioridad,
            "resueltos": resueltos,
            "enSla": en_sla,
            "fueraSla": resueltos - en_sla,
            "pctSla": dividir(en_sla, resueltos),
        }
        for prioridad, (resueltos, en_sla) in sorted(conteo.items())
    ]


def armar_matriz_sla(incidentes: Sequence[dict], periodo: str) -> dict:
    """Arma la matriz de incidentes fuera de SLA por prioridad y grupo (K2).

    Args:
        incidentes: filas de ``prototipo_incidentes.sql``.
        periodo: ``representativo`` o ``todo``.

    Returns:
        Los grupos con más incidentes fuera de SLA, las prioridades y una celda por par con
        resueltos y fuera de SLA.
    """
    resueltos = filtrar_resueltos(incidentes, periodo)
    fuera_por_grupo = Counter(
        incidente["NombreGrupo"] for incidente in resueltos if not incidente["CumpleSla"]
    )
    grupos = [grupo for grupo, _ in fuera_por_grupo.most_common(CANTIDAD_GRUPOS_VISIBLES)]
    celdas = defaultdict(lambda: [0, 0])
    for incidente in resueltos:
        if incidente["NombreGrupo"] in grupos:
            clave = (incidente["NombrePrioridad"], incidente["NombreGrupo"])
            celdas[clave][0] += 1
            celdas[clave][1] += not incidente["CumpleSla"]
    return {
        "grupos": grupos,
        "prioridades": sorted({incidente["NombrePrioridad"] for incidente in resueltos}),
        "celdas": [
            {"prioridad": prioridad, "grupo": grupo, "resueltos": total, "fueraSla": fuera}
            for (prioridad, grupo), (total, fuera) in sorted(celdas.items())
        ],
    }


def armar_distribucion_horas(incidentes: Sequence[dict], periodo: str) -> list[dict]:
    """Reparte las horas a resolución en tramos que crecen por factores (K3 y K4).

    Args:
        incidentes: filas de ``prototipo_incidentes.sql``.
        periodo: ``representativo`` o ``todo``.

    Returns:
        Un tramo por fila con su etiqueta y la cantidad de incidentes.
    """
    cantidades = [0] * len(ETIQUETAS_HORAS)
    for incidente in filtrar_resueltos(incidentes, periodo):
        indice = sum(incidente["HorasAResolucion"] >= corte for corte in CORTES_HORAS)
        cantidades[indice] += 1
    return [
        {"tramo": etiqueta, "incidentes": cantidad}
        for etiqueta, cantidad in zip(ETIQUETAS_HORAS, cantidades, strict=True)
    ]


def calcular_fin(incidente: Mapping) -> datetime | None:
    """Devuelve el momento en que el incidente deja el backlog (K5).

    Args:
        incidente: fila de ``prototipo_incidentes.sql``.

    Returns:
        La fecha de resolución; sin ella, la de cierre; sin ninguna, None.
    """
    return incidente["FechaResolucion"] or incidente["FechaCierre"]


def calcular_backlog_diario(incidentes: Sequence[dict], desde: date, hasta: date) -> list[dict]:
    """Calcula el backlog al cierre de cada día con un barrido de altas y bajas (K5).

    Un incidente está en el backlog del día D si abrió hasta el fin de D y su fin es posterior:
    cuenta desde el día de apertura y deja de contar el día de su fin.

    Args:
        incidentes: filas de ``prototipo_incidentes.sql``.
        desde: primer día de la serie.
        hasta: último día de la serie.

    Returns:
        Una fila por día con la fecha ISO y el backlog.
    """
    variaciones = Counter()
    for incidente in incidentes:
        if incidente["FechaApertura"] is None:
            continue
        variaciones[incidente["FechaApertura"].date()] += 1
        fin = calcular_fin(incidente)
        if fin is not None:
            variaciones[fin.date()] -= 1
    acumulado = sum(cantidad for dia, cantidad in variaciones.items() if dia < desde)
    serie = []
    dia = desde
    while dia <= hasta:
        acumulado += variaciones.get(dia, 0)
        serie.append({"fecha": dia.isoformat(), "backlog": acumulado})
        dia += timedelta(days=1)
    return serie


def nombrar_tramo_antiguedad(dias: int) -> str:
    """Devuelve el tramo de antigüedad de un incidente del backlog (K6).

    Args:
        dias: días desde la apertura hasta la fecha de corte.

    Returns:
        La etiqueta del tramo.
    """
    for minimo, maximo, etiqueta in TRAMOS_ANTIGUEDAD:
        if minimo <= dias <= maximo:
            return etiqueta
    return ETIQUETA_TRAMO_ABIERTO


def armar_backlog_a_fecha(incidentes: Sequence[dict], fecha_corte: date) -> dict:
    """Describe el backlog a una fecha de corte: total, antigüedad y grupos (K5 y K6).

    Args:
        incidentes: filas de ``prototipo_incidentes.sql``.
        fecha_corte: día de corte; cuenta lo abierto al cierre de ese día.

    Returns:
        El total, los incidentes por tramo de antigüedad y los grupos con más backlog.
    """
    abiertos = [
        incidente
        for incidente in incidentes
        if incidente["FechaApertura"] is not None
        and incidente["FechaApertura"].date() <= fecha_corte
        and (calcular_fin(incidente) is None or calcular_fin(incidente).date() > fecha_corte)
    ]
    tramos = Counter(
        nombrar_tramo_antiguedad((fecha_corte - incidente["FechaApertura"].date()).days)
        for incidente in abiertos
    )
    etiquetas = [etiqueta for _, _, etiqueta in TRAMOS_ANTIGUEDAD] + [ETIQUETA_TRAMO_ABIERTO]
    por_grupo = Counter(incidente["NombreGrupo"] for incidente in abiertos)
    return {
        "fechaCorte": fecha_corte.isoformat(),
        "backlog": len(abiertos),
        "antiguedad": [
            {"tramo": etiqueta, "incidentes": tramos[etiqueta]} for etiqueta in etiquetas
        ],
        "porGrupo": [
            {"grupo": grupo, "incidentes": cantidad}
            for grupo, cantidad in por_grupo.most_common(CANTIDAD_GRUPOS_VISIBLES)
        ],
    }


def armar_traspasos(traspasos: Sequence[dict], periodo: str) -> dict:
    """Arma la matriz de traspasos entre los grupos con más movimiento (K8).

    Los grupos fuera de los más activos se suman en un miembro "Otros grupos", así la matriz
    conserva el total.

    Args:
        traspasos: filas de ``prototipo_traspasos.sql``.
        periodo: ``representativo`` o ``todo``.

    Returns:
        Los grupos visibles, una celda por par origen y destino, el total y los que más reciben.
    """
    filas = [
        fila for fila in traspasos if periodo == PERIODO_TODO or fila["EsPeriodoRepresentativo"]
    ]
    movimiento = Counter()
    recibidos = Counter()
    for fila in filas:
        movimiento[fila["GrupoOrigen"]] += fila["Traspasos"]
        movimiento[fila["GrupoDestino"]] += fila["Traspasos"]
        recibidos[fila["GrupoDestino"]] += fila["Traspasos"]
    visibles = [grupo for grupo, _ in movimiento.most_common(CANTIDAD_GRUPOS_VISIBLES)]

    def agrupar(grupo: str) -> str:
        return grupo if grupo in visibles else ETIQUETA_OTROS_GRUPOS

    celdas = Counter()
    for fila in filas:
        celdas[(agrupar(fila["GrupoOrigen"]), agrupar(fila["GrupoDestino"]))] += fila["Traspasos"]
    return {
        "grupos": [*visibles, ETIQUETA_OTROS_GRUPOS],
        "celdas": [
            {"origen": origen, "destino": destino, "traspasos": cantidad}
            for (origen, destino), cantidad in sorted(celdas.items())
        ],
        "total": sum(celdas.values()),
        "masRecibidos": [
            {"grupo": grupo, "traspasos": cantidad}
            for grupo, cantidad in recibidos.most_common(CANTIDAD_GRUPOS_VISIBLES)
        ],
    }


def armar_espera(incidentes: Sequence[dict], periodo: str) -> dict:
    """Reparte las horas a resolución por clase de estado y mide la espera por grupo (K10).

    Args:
        incidentes: filas de ``prototipo_incidentes.sql``.
        periodo: ``representativo`` o ``todo``.

    Returns:
        La composición de las horas, el % en espera por prioridad y por los grupos con más horas.
    """
    resueltos = filtrar_resueltos(incidentes, periodo)
    clases = (
        ("Cola", "HorasEnCola"),
        ("Trabajo", "HorasEnTrabajo"),
        ("Espera", "HorasEnEspera"),
        ("Resuelto antes de la resolución final", "HorasEnResueltoPrevio"),
    )
    total = sum(incidente["HorasAResolucion"] for incidente in resueltos)

    def medir(atributo: str, limite: int | None) -> list[dict]:
        horas = defaultdict(lambda: [0.0, 0.0])
        for incidente in resueltos:
            horas[incidente[atributo]][0] += incidente["HorasEnEspera"]
            horas[incidente[atributo]][1] += incidente["HorasAResolucion"]
        orden = sorted(horas.items(), key=lambda par: par[1][1], reverse=True)
        return [
            {"nombre": nombre, "pctEspera": dividir(espera, total_nombre), "horas": total_nombre}
            for nombre, (espera, total_nombre) in orden[:limite]
        ]

    return {
        "composicion": [
            {
                "clase": nombre,
                "horas": sum(incidente[columna] for incidente in resueltos),
                "pct": dividir(sum(incidente[columna] for incidente in resueltos), total),
            }
            for nombre, columna in clases
        ],
        "porPrioridad": sorted(medir("NombrePrioridad", None), key=lambda fila: fila["nombre"]),
        "porGrupo": medir("NombreGrupo", CANTIDAD_GRUPOS_VISIBLES),
    }


def armar_calidad(
    lotes: Sequence[dict], reglas: Sequence[dict], cuarentena: Sequence[dict]
) -> dict:
    """Arma los bloques de la página de Calidad.

    Args:
        lotes: filas de ``prototipo_lotes.sql``, en orden de reloj.
        reglas: filas de ``prototipo_reglas.sql``.
        cuarentena: filas de ``prototipo_cuarentena.sql``.

    Returns:
        El último lote, las reglas, la cuarentena y el historial de lotes.
    """
    ultimo = lotes[-1]
    return {
        "ultimoLote": {
            "idLote": ultimo["IdLote"],
            "estado": ultimo["Estado"],
            "relojApi": ultimo["RelojApi"].isoformat(),
            "reglasAvisa": ultimo["ReglasAvisa"],
            "reglasFrena": ultimo["ReglasFrena"],
            "lotes": len(lotes),
            "lotesPublicados": sum(lote["Estado"] == "publicado" for lote in lotes),
        },
        "reglas": [
            {
                "regla": regla["IdRegla"],
                "nombre": regla["NombreRegla"],
                "capa": regla["Capa"],
                "severidad": regla["Severidad"],
                "valor": regla["Valor"],
                "unidad": regla["Unidad"],
                "resultado": regla["Resultado"],
                "lotesAvisa": regla["LotesAvisa"],
                "lotesFrena": regla["LotesFrena"],
            }
            for regla in reglas
        ],
        "cuarentena": [
            {
                "regla": fila["IdRegla"],
                "eventos": fila["Eventos"],
                "incidentes": fila["Incidentes"],
            }
            for fila in cuarentena
        ],
        "historial": [
            {
                "reloj": lote["RelojApi"].date().isoformat(),
                "filasNuevas": lote["FilasNuevas"] or 0,
                "reglasAvisa": lote["ReglasAvisa"],
                "reglasFrena": lote["ReglasFrena"],
            }
            for lote in lotes
        ],
    }


def cuadrar(cifras: Sequence[dict], tarjetas_todo: Mapping) -> list[dict]:
    """Compara las cifras que muestra el reporte con las de ``cfg.cifra_control``.

    Args:
        cifras: filas de ``prototipo_cifras.sql``.
        tarjetas_todo: tarjetas de todo el registro, de ``armar_tarjetas``.

    Returns:
        Una fila por cifra del reporte con el valor esperado, el obtenido y si cuadran a 2
        decimales.
    """
    filas = []
    for cifra in cifras:
        clave = CIFRAS_DEL_REPORTE.get(cifra["CodigoCifra"])
        if clave is None:
            continue
        obtenido = round(tarjetas_todo[clave], DECIMALES_CUADRE)
        esperado = round(cifra["ValorEsperado"], DECIMALES_CUADRE)
        filas.append(
            {
                "codigo": cifra["CodigoCifra"],
                "nombre": cifra["NombreCifra"],
                "esperado": esperado,
                "obtenido": obtenido,
                "cuadra": obtenido == esperado,
            }
        )
    return filas


def armar_datos(
    incidentes: Sequence[dict],
    traspasos: Sequence[dict],
    vueltas: Mapping,
    calidad: dict,
    cifras: Sequence[dict],
) -> dict:
    """Arma el documento completo del prototipo.

    Args:
        incidentes: filas de ``prototipo_incidentes.sql``.
        traspasos: filas de ``prototipo_traspasos.sql``.
        vueltas: fila única de ``prototipo_vueltas.sql``.
        calidad: bloques de ``armar_calidad``.
        cifras: filas de ``prototipo_cifras.sql``.

    Returns:
        Las cifras por período, las series por mes y por día, la calidad y el cuadre.
    """
    aperturas = [i["FechaApertura"].date() for i in incidentes if i["FechaApertura"] is not None]
    hasta = datetime.fromisoformat(calidad["ultimoLote"]["relojApi"]).date()
    claves_vueltas = {
        PERIODO_REPRESENTATIVO: "IncidentesConVueltaRepresentativo",
        PERIODO_TODO: "IncidentesConVuelta",
    }
    periodos = {
        periodo: {
            "tarjetas": armar_tarjetas(incidentes, periodo),
            "slaPorPrioridad": armar_sla_por_prioridad(incidentes, periodo),
            "matrizSla": armar_matriz_sla(incidentes, periodo),
            "distribucionHoras": armar_distribucion_horas(incidentes, periodo),
            "traspasos": armar_traspasos(traspasos, periodo),
            "vueltasDesdeResuelto": vueltas[claves_vueltas[periodo]],
            "espera": armar_espera(incidentes, periodo),
        }
        for periodo in PERIODOS
    }
    return {
        "fechaDato": calidad["ultimoLote"]["relojApi"],
        "periodos": periodos,
        "porMes": armar_por_mes(incidentes),
        "backlogDiario": calcular_backlog_diario(incidentes, min(aperturas), hasta),
        "backlogACorte": armar_backlog_a_fecha(incidentes, FECHA_CORTE_POR_DEFECTO),
        "calidad": calidad,
        "cuadre": cuadrar(cifras, periodos[PERIODO_TODO]["tarjetas"]),
    }


def main(argumentos: list[str] | None = None) -> int:
    """Lee gold, arma el documento del prototipo y lo escribe.

    Args:
        argumentos: argumentos de la línea de comandos; None, los del proceso.

    Returns:
        0 si todas las cifras cuadran; 1 si alguna no.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--salida", type=Path, default=RUTA_SALIDA)
    opciones = parser.parse_args(argumentos)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cargar_entorno()

    configuracion = leer_configuracion_dw()
    with closing(conectar(configuracion, configuracion.base)) as conexion:
        incidentes = leer_filas(conexion, "prototipo_incidentes.sql")
        traspasos = leer_filas(conexion, "prototipo_traspasos.sql")
        vueltas = leer_filas(conexion, "prototipo_vueltas.sql")[0]
        calidad = armar_calidad(
            leer_filas(conexion, "prototipo_lotes.sql"),
            leer_filas(conexion, "prototipo_reglas.sql"),
            leer_filas(conexion, "prototipo_cuarentena.sql"),
        )
        cifras = leer_filas(conexion, "prototipo_cifras.sql")
    logger.info("Leídos %d incidentes y %d pares de traspaso", len(incidentes), len(traspasos))

    datos = armar_datos(incidentes, traspasos, vueltas, calidad, cifras)
    opciones.salida.parent.mkdir(parents=True, exist_ok=True)
    texto = json.dumps(datos, ensure_ascii=False, indent=1) + "\n"
    # newline vacío no traduce los saltos: el archivo queda en LF también en Windows.
    opciones.salida.write_text(texto, encoding="utf-8", newline="")
    sin_cuadre = [fila for fila in datos["cuadre"] if not fila["cuadra"]]
    for fila in sin_cuadre:
        logger.warning(
            "Cifra %s sin cuadre: esperado %s, obtenido %s",
            fila["codigo"],
            fila["esperado"],
            fila["obtenido"],
        )
    logger.info(
        "Cuadradas %d de %d cifras", len(datos["cuadre"]) - len(sin_cuadre), len(datos["cuadre"])
    )
    return 1 if sin_cuadre else 0


if __name__ == "__main__":
    sys.exit(main())
