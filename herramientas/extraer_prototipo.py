"""Extrae de gold las cifras del prototipo HTML del reporte y las cuadra con la cifra de control.

Entradas  : la base ``itsm_dw`` (``DWH_*`` del ``.env``) y las consultas
            ``herramientas/sql/prototipo_*.sql``.
Salidas   : ``reporte/diseno/prototipo/datos.json`` con las cifras de cada bloque del wireframe
            para el período representativo (D4) y para todo el registro, las series por mes, por
            semana de D4 y por día, el cuadre contra ``cfg.cifra_control`` y el de las series
            contra las tarjetas. Código de salida 1 si alguna cifra o suma no cuadra.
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
# Bordes del histograma de K3 en horas: doblan desde 15 minutos hasta 2.048 h y el último tramo
# queda abierto. En escala base 2 los tramos tienen el mismo ancho y se ven las dos modas (D5).
BORDES_HISTOGRAMA_HORAS = tuple(0.25 * 2**potencia for potencia in range(14))
DIAS_SEMANA = 7
# Clases de estado en que se reparten las horas a resolución (K10), con su columna de gold.
CLASES_ESTADO = (
    ("Cola", "HorasEnCola"),
    ("Trabajo", "HorasEnTrabajo"),
    ("Espera", "HorasEnEspera"),
    ("Resuelto antes de la resolución final", "HorasEnResueltoPrevio"),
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


def medir_resueltos(resueltos: Sequence[dict]) -> dict:
    """Mide SLA, tiempos y reapertura de un grupo de incidentes resueltos.

    Args:
        resueltos: incidentes con fecha de resolución, de una semana, un mes o una prioridad.

    Returns:
        Resueltos, en SLA, % en SLA, mediana, p90 y promedio de horas, y reabiertos.
    """
    horas = [incidente["HorasAResolucion"] for incidente in resueltos]
    en_sla = sum(bool(incidente["CumpleSla"]) for incidente in resueltos)
    return {
        "resueltos": len(resueltos),
        "enSla": en_sla,
        "pctSla": dividir(en_sla, len(resueltos)),
        "medianaHoras": calcular_percentil(horas, 0.5),
        "p90Horas": calcular_percentil(horas, PERCENTIL_ALTO),
        "promedioHoras": dividir(sum(horas), len(horas)),
        "reabiertos": sum(incidente["CantidadReaperturas"] > 0 for incidente in resueltos),
    }


def calcular_limites_representativo(incidentes: Iterable[dict]) -> tuple[date, date]:
    """Devuelve el primer y el último día del período representativo (D4).

    Args:
        incidentes: filas de ``prototipo_incidentes.sql``.

    Returns:
        El primer día del primer mes marcado y el último día del último mes marcado.

    Raises:
        ValueError: si ningún incidente cae en el período representativo.
    """
    meses = set()
    for incidente in incidentes:
        if incidente["EsAperturaRepresentativa"]:
            meses.add(incidente["AnioMesApertura"])
        if incidente["EsResolucionRepresentativa"]:
            meses.add(incidente["AnioMesResolucion"])
    meses.discard(None)
    if not meses:
        raise ValueError("Período representativo inválido en gold: ningún mes marcado")
    ultimo_mes = date.fromisoformat(f"{max(meses)}-01")
    # El día 28 más 4 días cae siempre en el mes siguiente, sea cual sea el largo del mes.
    mes_siguiente = (ultimo_mes.replace(day=28) + timedelta(days=4)).replace(day=1)
    return date.fromisoformat(f"{min(meses)}-01"), mes_siguiente - timedelta(days=1)


def calcular_lunes(dia: date) -> date:
    """Devuelve el lunes de la semana de un día.

    Args:
        dia: cualquier día.

    Returns:
        El lunes de esa semana, que la identifica.
    """
    return dia - timedelta(days=dia.weekday())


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
    """Calcula volumen, SLA, tiempos y reapertura por mes, con la marca del período representativo.

    El volumen se cuenta por mes de apertura y el resto por mes de resolución, igual que las
    tarjetas.

    Args:
        incidentes: filas de ``prototipo_incidentes.sql``.

    Returns:
        Una fila por mes con aperturas o resoluciones, en orden, con los abiertos y las cifras de
        ``medir_resueltos``.
    """
    resueltos_por_mes = defaultdict(list)
    for incidente in filtrar_resueltos(incidentes, PERIODO_TODO):
        resueltos_por_mes[incidente["AnioMesResolucion"]].append(incidente)
    abiertos_por_mes = Counter(
        incidente["AnioMesApertura"]
        for incidente in incidentes
        if incidente["AnioMesApertura"] is not None
    )
    inicio, fin = calcular_limites_representativo(incidentes)
    return [
        {
            "mes": mes,
            "esRepresentativo": inicio <= date.fromisoformat(f"{mes}-01") <= fin,
            "abiertos": abiertos_por_mes[mes],
            **medir_resueltos(resueltos_por_mes[mes]),
        }
        for mes in sorted(set(resueltos_por_mes) | set(abiertos_por_mes))
    ]


def armar_por_semana(incidentes: Sequence[dict]) -> list[dict]:
    """Calcula volumen, SLA, tiempos y reapertura por semana del período representativo (D4).

    Las semanas van de lunes a domingo y se recortan a los bordes del período, así que la primera
    y la última pueden tener menos de 7 días: ``completa`` lo marca para las minilíneas.

    Args:
        incidentes: filas de ``prototipo_incidentes.sql``.

    Returns:
        Una fila por semana, en orden, con sus días, los abiertos y las cifras de
        ``medir_resueltos``.
    """
    inicio, fin = calcular_limites_representativo(incidentes)
    resueltos_por_semana = defaultdict(list)
    for incidente in filtrar_resueltos(incidentes, PERIODO_REPRESENTATIVO):
        resueltos_por_semana[calcular_lunes(incidente["FechaResolucion"].date())].append(incidente)
    abiertos_por_semana = Counter(
        calcular_lunes(incidente["FechaApertura"].date())
        for incidente in filtrar_aperturas(incidentes, PERIODO_REPRESENTATIVO)
    )
    filas = []
    lunes = calcular_lunes(inicio)
    while lunes <= fin:
        desde = max(lunes, inicio)
        hasta = min(lunes + timedelta(days=DIAS_SEMANA - 1), fin)
        dias = (hasta - desde).days + 1
        filas.append(
            {
                "desde": desde.isoformat(),
                "hasta": hasta.isoformat(),
                "dias": dias,
                "completa": dias == DIAS_SEMANA,
                "abiertos": abiertos_por_semana[lunes],
                **medir_resueltos(resueltos_por_semana[lunes]),
            }
        )
        lunes += timedelta(days=DIAS_SEMANA)
    return filas


def armar_sla_por_prioridad(incidentes: Sequence[dict], periodo: str) -> list[dict]:
    """Mide SLA y tiempos por prioridad (K1, K2 y K3).

    Args:
        incidentes: filas de ``prototipo_incidentes.sql``.
        periodo: ``representativo`` o ``todo``.

    Returns:
        Una fila por prioridad, en el orden de su nombre (que empieza por el nivel), con los fuera
        de SLA y las cifras de ``medir_resueltos``.
    """
    por_prioridad = defaultdict(list)
    for incidente in filtrar_resueltos(incidentes, periodo):
        por_prioridad[incidente["NombrePrioridad"]].append(incidente)
    filas = []
    for prioridad, resueltos in sorted(por_prioridad.items()):
        medidas = medir_resueltos(resueltos)
        fuera_sla = medidas["resueltos"] - medidas["enSla"]
        filas.append({"prioridad": prioridad, "fueraSla": fuera_sla, **medidas})
    return filas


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


def armar_histograma_horas(incidentes: Sequence[dict], periodo: str) -> list[dict]:
    """Reparte las horas a resolución en tramos de escala base 2 desde 15 minutos (K3, D5).

    Args:
        incidentes: filas de ``prototipo_incidentes.sql``.
        periodo: ``representativo`` o ``todo``.

    Returns:
        Un tramo por fila con sus bordes en horas (el último sin borde superior) y la cantidad de
        incidentes; un valor igual a un borde cae en el tramo que empieza en él.
    """
    cantidades = [0] * (len(BORDES_HISTOGRAMA_HORAS) + 1)
    for incidente in filtrar_resueltos(incidentes, periodo):
        horas = incidente["HorasAResolucion"]
        cantidades[sum(horas >= borde for borde in BORDES_HISTOGRAMA_HORAS)] += 1
    limites = (0.0, *BORDES_HISTOGRAMA_HORAS, None)
    return [
        {"desdeHoras": limites[indice], "hastaHoras": limites[indice + 1], "incidentes": cantidad}
        for indice, cantidad in enumerate(cantidades)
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
        El total, los incidentes por tramo de antigüedad y los grupos con más backlog, cada uno
        con su reparto por tramo.
    """
    abiertos = [
        incidente
        for incidente in incidentes
        if incidente["FechaApertura"] is not None
        and incidente["FechaApertura"].date() <= fecha_corte
        and (calcular_fin(incidente) is None or calcular_fin(incidente).date() > fecha_corte)
    ]
    tramos_por_grupo = defaultdict(Counter)
    for incidente in abiertos:
        tramo = nombrar_tramo_antiguedad((fecha_corte - incidente["FechaApertura"].date()).days)
        tramos_por_grupo[incidente["NombreGrupo"]][tramo] += 1
    tramos = sum(tramos_por_grupo.values(), Counter())
    etiquetas = [etiqueta for _, _, etiqueta in TRAMOS_ANTIGUEDAD] + [ETIQUETA_TRAMO_ABIERTO]
    por_grupo = Counter(incidente["NombreGrupo"] for incidente in abiertos)

    def repartir(conteo: Counter) -> list[dict]:
        return [{"tramo": etiqueta, "incidentes": conteo[etiqueta]} for etiqueta in etiquetas]

    return {
        "fechaCorte": fecha_corte.isoformat(),
        "backlog": len(abiertos),
        "antiguedad": repartir(tramos),
        "porGrupo": [
            {
                "grupo": grupo,
                "incidentes": cantidad,
                "antiguedad": repartir(tramos_por_grupo[grupo]),
            }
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
        La composición de las horas, con la mediana y el promedio por incidente de cada clase, y
        el % en espera y en trabajo por prioridad y por los grupos con más horas.
    """
    resueltos = filtrar_resueltos(incidentes, periodo)
    total = sum(incidente["HorasAResolucion"] for incidente in resueltos)

    def medir(atributo: str, limite: int | None) -> list[dict]:
        horas = defaultdict(lambda: [0.0, 0.0, 0.0])
        for incidente in resueltos:
            horas[incidente[atributo]][0] += incidente["HorasEnEspera"]
            horas[incidente[atributo]][1] += incidente["HorasEnTrabajo"]
            horas[incidente[atributo]][2] += incidente["HorasAResolucion"]
        orden = sorted(horas.items(), key=lambda par: par[1][2], reverse=True)
        return [
            {
                "nombre": nombre,
                "pctEspera": dividir(espera, total_nombre),
                "pctTrabajo": dividir(trabajo, total_nombre),
                "horas": total_nombre,
            }
            for nombre, (espera, trabajo, total_nombre) in orden[:limite]
        ]

    def componer(nombre: str, columna: str) -> dict:
        horas = [incidente[columna] for incidente in resueltos]
        return {
            "clase": nombre,
            "horas": sum(horas),
            "pct": dividir(sum(horas), total),
            "medianaHoras": calcular_percentil(horas, 0.5),
            "promedioHoras": dividir(sum(horas), len(horas)),
        }

    return {
        "composicion": [componer(nombre, columna) for nombre, columna in CLASES_ESTADO],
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


def comparar_suma(serie: str, cifra: str, esperado: int, filas: Iterable[dict]) -> dict:
    """Compara la suma de una cifra en las filas de una serie con su total esperado.

    Args:
        serie: nombre de la serie, para el reporte.
        cifra: clave que se suma en cada fila.
        esperado: total contra el que se cuadra.
        filas: filas de la serie.

    Returns:
        La serie, la cifra, el esperado, el obtenido y si cuadran.
    """
    obtenido = sum(fila[cifra] for fila in filas)
    return {
        "serie": serie,
        "cifra": cifra,
        "esperado": esperado,
        "obtenido": obtenido,
        "cuadra": obtenido == esperado,
    }


def cuadrar_series(
    por_semana: Sequence[dict],
    por_mes: Sequence[dict],
    periodos: Mapping,
    backlog_a_corte: Mapping,
) -> list[dict]:
    """Cuadra las series del prototipo contra las tarjetas del período y el backlog por grupo.

    Las semanas y los meses del período representativo suman las tarjetas de D4; cada histograma
    suma los resueltos de su período, y el reparto por antigüedad suma el backlog de su grupo.

    Args:
        por_semana: filas de ``armar_por_semana``.
        por_mes: filas de ``armar_por_mes``.
        periodos: bloques por período de ``armar_datos``, con tarjetas e histograma.
        backlog_a_corte: bloque de ``armar_backlog_a_fecha``.

    Returns:
        Una fila por comparación, de ``comparar_suma``.
    """
    tarjetas = periodos[PERIODO_REPRESENTATIVO]["tarjetas"]
    esperadas = {
        "abiertos": tarjetas["incidentes"],
        "resueltos": tarjetas["conResolucion"],
        "enSla": tarjetas["enSla"],
        "reabiertos": tarjetas["reabiertos"],
    }
    meses_representativos = [fila for fila in por_mes if fila["esRepresentativo"]]
    filas = [
        comparar_suma(nombre, cifra, esperado, serie)
        for nombre, serie in (("porSemana", por_semana), ("porMes D4", meses_representativos))
        for cifra, esperado in esperadas.items()
    ]
    filas += [
        comparar_suma(
            f"histogramaHoras {periodo}",
            "incidentes",
            periodos[periodo]["tarjetas"]["conResolucion"],
            periodos[periodo]["histogramaHoras"],
        )
        for periodo in PERIODOS
    ]
    filas += [
        comparar_suma(
            f"antigüedad de {grupo['grupo']}",
            "incidentes",
            grupo["incidentes"],
            grupo["antiguedad"],
        )
        for grupo in backlog_a_corte["porGrupo"]
    ]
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
            "histogramaHoras": armar_histograma_horas(incidentes, periodo),
            "traspasos": armar_traspasos(traspasos, periodo),
            "vueltasDesdeResuelto": vueltas[claves_vueltas[periodo]],
            "espera": armar_espera(incidentes, periodo),
        }
        for periodo in PERIODOS
    }
    por_semana = armar_por_semana(incidentes)
    por_mes = armar_por_mes(incidentes)
    backlog_a_corte = armar_backlog_a_fecha(incidentes, FECHA_CORTE_POR_DEFECTO)
    return {
        "fechaDato": calidad["ultimoLote"]["relojApi"],
        "periodos": periodos,
        "porMes": por_mes,
        "porSemana": por_semana,
        "backlogDiario": calcular_backlog_diario(incidentes, min(aperturas), hasta),
        "backlogACorte": backlog_a_corte,
        "calidad": calidad,
        "cuadre": cuadrar(cifras, periodos[PERIODO_TODO]["tarjetas"]),
        "cuadreSeries": cuadrar_series(por_semana, por_mes, periodos, backlog_a_corte),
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
    series_sin_cuadre = [fila for fila in datos["cuadreSeries"] if not fila["cuadra"]]
    for fila in series_sin_cuadre:
        logger.warning(
            "Serie %s sin cuadre en %s: esperado %s, obtenido %s",
            fila["serie"],
            fila["cifra"],
            fila["esperado"],
            fila["obtenido"],
        )
    logger.info(
        "Cuadradas %d de %d sumas de series",
        len(datos["cuadreSeries"]) - len(series_sin_cuadre),
        len(datos["cuadreSeries"]),
    )
    return 1 if sin_cuadre or series_sin_cuadre else 0


if __name__ == "__main__":
    sys.exit(main())
