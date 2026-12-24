"""Arma las cifras de las páginas de SLA, Backlog, Traspasos y Confianza del rediseño del reporte.

Entradas  : las filas de ``herramientas/sql/`` que lee ``extraer_estados.py``, ya filtradas.
Salidas   : un bloque de ``datos.json`` por función. No lee la base ni escribe archivos.
"""

from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from datetime import date, timedelta

from herramientas.extraer_prototipo import calcular_fin, calcular_lunes, calcular_percentil

MEDIANA = 0.5
NUEVE_DE_DIEZ = 0.9
# Tope de cada tramo de antigüedad, en días (K6); el último queda abierto.
TOPES_ANTIGUEDAD_DIAS = (1, 7, 30)
# Desde 4 cambios de grupo, los incidentes van en una sola columna.
MAXIMO_CAMBIOS = 4
PARES_EN_LISTA = 7
REGLA_REPETIDO = "GR01"
REGLA_ESTADO = "ES01"


def contar_incumplidos(incidentes: Sequence[dict]) -> int:
    """Cuenta los incidentes que incumplieron el SLA.

    Args:
        incidentes: los resueltos.

    Returns:
        La cantidad.
    """
    return sum(1 for incidente in incidentes if not incidente["CumpleSla"])


def armar_meses_por_grupo(
    resueltos: Sequence[dict], por_mes: Mapping[str, Sequence[dict]]
) -> dict[str, list[list[int]]]:
    """Cuenta los incumplimientos de cada mes en los grupos que incumplieron en el período.

    Args:
        resueltos: los incidentes resueltos en el período.
        por_mes: los resueltos de cada mes, también fuera del período elegido.

    Returns:
        Por grupo, un par de incumplimientos y resueltos por mes.
    """
    grupos = {fila["NombreGrupo"] for fila in resueltos if not fila["CumpleSla"]}
    medidas = {grupo: [[0, 0] for _ in por_mes] for grupo in sorted(grupos)}
    for indice, filas in enumerate(por_mes.values()):
        for fila in filas:
            if fila["NombreGrupo"] in medidas:
                medidas[fila["NombreGrupo"]][indice][0] += not fila["CumpleSla"]
                medidas[fila["NombreGrupo"]][indice][1] += 1
    return medidas


def armar_prioridades(resueltos: Sequence[dict]) -> dict[str, list[int]]:
    """Cuenta los incumplimientos de cada prioridad, también las que no tienen.

    Args:
        resueltos: los incidentes resueltos en el período.

    Returns:
        Por prioridad con resueltos, sus incumplimientos y sus resueltos.
    """
    medidas = defaultdict(lambda: [0, 0])
    for fila in resueltos:
        medidas[fila["NombrePrioridad"]][0] += not fila["CumpleSla"]
        medidas[fila["NombrePrioridad"]][1] += 1
    return dict(sorted(medidas.items()))


def armar_tiempo_por_sla(resueltos: Sequence[dict]) -> dict[str, dict | None]:
    """Mide el tiempo de resolución de los que cumplieron el SLA y de los que no.

    Args:
        resueltos: los incidentes resueltos en el período.

    Returns:
        La mediana y el percentil 90 de cada lado; None si no tiene incidentes.
    """

    def medir(cumple: bool) -> dict | None:
        horas = [
            fila["HorasAResolucion"] for fila in resueltos if bool(fila["CumpleSla"]) == cumple
        ]
        if not horas:
            return None
        return {
            "mediana": calcular_percentil(horas, MEDIANA),
            "p90": calcular_percentil(horas, NUEVE_DE_DIEZ),
        }

    return {"cumplieron": medir(True), "incumplieron": medir(False)}


def buscar_grupo(eventos: Sequence[dict], dia: date) -> str:
    """Busca el grupo que tenía un incidente al cierre de un día.

    Args:
        eventos: sus cambios de grupo, en orden; el primero es el que lo abre.
        dia: el día del corte.

    Returns:
        El grupo del último cambio hasta ese día o, si el primer evento llegó después, el de ese
        primer evento.
    """
    vigentes = [evento for evento in eventos if evento["FechaEvento"].date() <= dia]
    return (vigentes[-1] if vigentes else eventos[0])["Grupo"]


def armar_antiguedad(
    incidentes: Sequence[dict], eventos: Mapping[str, Sequence[dict]], dia: date
) -> list[dict]:
    """Reparte el backlog al cierre de un día por grupo a cargo y antigüedad (K5 y K6).

    Args:
        incidentes: los que deja pasar el filtro, de todo el registro.
        eventos: los cambios de grupo de cada incidente.
        dia: el día del corte.

    Returns:
        Por grupo, sus incidentes en cada tramo; primero el que tiene más incidentes viejos.
    """
    grupos = defaultdict(lambda: [0] * (len(TOPES_ANTIGUEDAD_DIAS) + 1))
    for incidente in incidentes:
        apertura, fin = incidente["FechaApertura"].date(), calcular_fin(incidente)
        if apertura > dia or (fin is not None and fin.date() <= dia):
            continue
        dias = (dia - apertura).days
        tramo = sum(dias > tope for tope in TOPES_ANTIGUEDAD_DIAS)
        grupos[buscar_grupo(eventos[incidente["NumeroIncidente"]], dia)][tramo] += 1
    ordenados = sorted(grupos.items(), key=lambda par: (-par[1][-1], -sum(par[1]), par[0]))
    return [{"grupo": grupo, "tramos": tramos} for grupo, tramos in ordenados]


def armar_flujo(
    abiertos: Sequence[dict], resueltos: Sequence[dict], inicio: date, fin: date
) -> list[dict]:
    """Cuenta los incidentes abiertos y resueltos de cada semana, de lunes a domingo.

    Args:
        abiertos: los que se abrieron en el período.
        resueltos: los que se resolvieron en el período.
        inicio: primer día del período.
        fin: último día del período.

    Returns:
        Una fila por semana, recortada al período.
    """
    entran = Counter(calcular_lunes(fila["FechaApertura"].date()) for fila in abiertos)
    salen = Counter(calcular_lunes(fila["FechaResolucion"].date()) for fila in resueltos)
    semanas = []
    lunes = calcular_lunes(inicio)
    while lunes <= fin:
        semanas.append(
            {
                "desde": max(lunes, inicio).isoformat(),
                "hasta": min(lunes + timedelta(days=6), fin).isoformat(),
                "abiertos": entran[lunes],
                "resueltos": salen[lunes],
            }
        )
        lunes += timedelta(days=7)
    return semanas


def armar_cambios(resueltos: Sequence[dict]) -> dict:
    """Mide el cumplimiento según cuántas veces cambió de grupo el incidente (K7).

    Args:
        resueltos: los incidentes resueltos en el período.

    Returns:
        Los cambios en total y, por cantidad de cambios, los resueltos, los que cumplieron el SLA
        y la mediana de horas; la última columna junta desde 4 cambios.
    """
    por_cantidad = [[] for _ in range(MAXIMO_CAMBIOS + 1)]
    for fila in resueltos:
        por_cantidad[min(fila["CantidadReasignaciones"], MAXIMO_CAMBIOS)].append(fila)
    return {
        "total": sum(fila["CantidadReasignaciones"] for fila in resueltos),
        "columnas": [
            {
                "resueltos": len(filas),
                "enSla": len(filas) - contar_incumplidos(filas),
                "mediana": calcular_percentil(
                    [fila["HorasAResolucion"] for fila in filas], MEDIANA
                ),
            }
            for filas in por_cantidad
        ],
    }


def armar_rutas(resueltos: Sequence[dict], eventos: Mapping[str, Sequence[dict]]) -> dict:
    """Cuenta los traspasos entre cada par de grupos conocidos, en los 2 sentidos (K8).

    Args:
        resueltos: los incidentes resueltos en el período.
        eventos: los cambios de grupo de cada incidente.

    Returns:
        Los traspasos en total y los pares con más traspasos; en cada par va primero el sentido
        con más.
    """
    sentidos = Counter(
        (evento["GrupoAnterior"], evento["Grupo"])
        for fila in resueltos
        for evento in eventos[fila["NumeroIncidente"]]
        if evento["EsTraspasoGrupo"]
    )
    pares = []
    for (origen, destino), ida in sentidos.items():
        vuelta = sentidos.get((destino, origen), 0)
        if (ida, destino) > (vuelta, origen):
            pares.append({"origen": origen, "destino": destino, "ida": ida, "vuelta": vuelta})
    pares.sort(key=lambda par: (-(par["ida"] + par["vuelta"]), par["origen"], par["destino"]))
    return {"total": sentidos.total(), "pares": pares[:PARES_EN_LISTA]}


def armar_confianza(faltantes: Mapping[str, int], excluidos: Sequence[dict]) -> dict:
    """Junta lo que falta en los datos con los registros que quedaron fuera.

    Args:
        faltantes: la fila de ``prototipo_confianza.sql``.
        excluidos: filas de ``prototipo_cuarentena.sql``.

    Returns:
        Los conteos de la página de Confianza.
    """
    por_regla = {fila["IdRegla"]: fila["Eventos"] for fila in excluidos}
    return {
        "dias": faltantes["Dias"],
        "diasConRegistros": faltantes["DiasConEventos"],
        "registrosValidos": faltantes["EventosValidos"],
        "repetidos": por_regla.get(REGLA_REPETIDO, 0),
        "estadoInexistente": por_regla.get(REGLA_ESTADO, 0),
        "resueltos": faltantes["Resueltos"],
        "fechasDelHistorial": faltantes["FechasDelHistorial"],
        "sinGrupo": faltantes["SinGrupo"],
        "conHuecos": faltantes["ConHuecos"],
    }
