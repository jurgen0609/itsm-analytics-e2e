"""Extrae de gold las cifras del rediseño del reporte, una vez por estado de los filtros.

Entradas  : la base ``itsm_dw`` (``DWH_*`` del ``.env``) y las consultas
            ``prototipo_incidentes.sql``, ``prototipo_intervalos.sql``,
            ``prototipo_eventos_grupo.sql``, ``prototipo_confianza.sql`` y
            ``prototipo_cuarentena.sql`` de ``herramientas/sql/``.
Salidas   : ``reporte/diseno/propuesta/prototipo/datos.json``; un estado por período (marzo a mayo
            y cada mes) y filtro (ninguno, cada prioridad y cada grupo de la lista), y lo que falta
            en los datos. Código de salida 1 si las horas de los tramos no suman las de gold o si
            el backlog por grupo no suma el del día.
Ejecución : ``.venv/Scripts/python -m herramientas.extraer_estados``; solo lee la base y
            reescribe el archivo, así que es reejecutable.
"""

import argparse
import json
import logging
import sys
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Sequence
from contextlib import closing
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import groupby
from pathlib import Path

from herramientas.bloques_detalle import (
    armar_antiguedad,
    armar_cambios,
    armar_confianza,
    armar_flujo,
    armar_meses_por_grupo,
    armar_prioridades,
    armar_rutas,
    armar_tiempo_por_sla,
)
from herramientas.extraer_prototipo import (
    CLASES_ESTADO,
    RAIZ,
    calcular_backlog_diario,
    calcular_lunes,
    calcular_percentil,
    leer_filas,
)
from ingesta.conexion_dw import cargar_entorno, conectar, leer_configuracion_dw

RUTA_SALIDA = RAIZ / "reporte" / "diseno" / "propuesta" / "prototipo" / "datos.json"
MESES = ("2016-03", "2016-04", "2016-05")
# El período de la clave vacía es el que abre el reporte: los 3 meses juntos.
PERIODOS = {"": MESES, **{mes: (mes,) for mes in MESES}}
GRUPOS_EN_LISTA = 10
SIN_GRUPO = "Sin grupo"
ESPERA_DE_USUARIO = "Awaiting User Info"
CLASE_ESPERA = "espera"
# Tope de cada tramo de duración, en horas: 1, 3 y 5 días; el último queda abierto.
TOPES_DURACION_HORAS = (24, 72, 120)
TOPE_ESPERA_HORAS = TOPES_DURACION_HORAS[-1]
DECIMALES = 4
# Cada tramo se guarda con 4 decimales: la suma de miles de ellos difiere en centésimas de hora.
TOLERANCIA_HORAS = 0.1

logger = logging.getLogger(__name__)


@dataclass
class Espera:
    """Una espera por respuesta del usuario, de principio a fin.

    Attributes:
        incidente: número del incidente.
        horas: lo que duró, aunque el incidente se haya actualizado en el medio.
    """

    incidente: str
    horas: float


def unir_esperas(intervalos: Iterable[dict]) -> list[Espera]:
    """Une los tramos seguidos en espera del usuario: una actualización no corta la espera.

    Args:
        intervalos: filas de ``prototipo_intervalos.sql``, en orden de incidente y evento.

    Returns:
        Las esperas con duración mayor que cero.
    """
    esperas = []
    por_racha = groupby(
        intervalos, key=lambda fila: (fila["NumeroIncidente"], fila["NombreEstado"])
    )
    for (incidente, estado), tramos in por_racha:
        horas = sum(tramo["HorasDesdeAnterior"] for tramo in tramos)
        if estado == ESPERA_DE_USUARIO and horas > 0:
            esperas.append(Espera(incidente, horas))
    return esperas


def ordenar(conteo: Counter) -> list[tuple[str, float]]:
    """Ordena un conteo de mayor a menor, con el nombre como desempate.

    Args:
        conteo: cantidad por nombre.

    Returns:
        Los pares con cantidad mayor que cero.
    """
    pares = [(nombre, cantidad) for nombre, cantidad in conteo.items() if cantidad > 0]
    return sorted(pares, key=lambda par: (-par[1], par[0]))


def medir_sla(incidentes: Sequence[dict]) -> dict:
    """Cuenta los resueltos y los que cumplieron el SLA.

    Args:
        incidentes: los resueltos de un corte.

    Returns:
        Las dos cantidades.
    """
    return {
        "resueltos": len(incidentes),
        "enSla": sum(1 for incidente in incidentes if incidente["CumpleSla"]),
    }


def armar_tiempo(resueltos: Sequence[dict]) -> dict:
    """Mide el tiempo de resolución y su reparto por fase.

    Args:
        resueltos: los incidentes resueltos del estado.

    Returns:
        Las horas totales, la mediana y las horas de cada fase.
    """
    horas = [incidente["HorasAResolucion"] for incidente in resueltos]
    return {
        "horas": round(sum(horas), DECIMALES),
        "mediana": calcular_percentil(horas, 0.5),
        "fases": [
            {"fase": fase, "horas": round(sum(fila[columna] for fila in resueltos), DECIMALES)}
            for fase, columna in CLASES_ESTADO
        ],
    }


def armar_semanas(resueltos: Sequence[dict], meses: Sequence[str]) -> list[dict]:
    """Agrupa los resueltos por semana, de lunes a domingo y recortada al período.

    Args:
        resueltos: los incidentes resueltos del estado.
        meses: los meses del período.

    Returns:
        Una fila por semana del período, también las que no tienen resueltos.
    """
    inicio, fin = calcular_limites(meses)
    por_lunes = defaultdict(list)
    for incidente in resueltos:
        por_lunes[calcular_lunes(incidente["FechaResolucion"].date())].append(incidente)
    semanas = []
    lunes = calcular_lunes(inicio)
    while lunes <= fin:
        semanas.append(
            {
                "desde": max(lunes, inicio).isoformat(),
                "hasta": min(lunes + timedelta(days=6), fin).isoformat(),
                **medir_sla(por_lunes[lunes]),
            }
        )
        lunes += timedelta(days=7)
    return semanas


def calcular_limites(meses: Sequence[str]) -> tuple[date, date]:
    """Calcula el primer y el último día de un período.

    Args:
        meses: los meses, como ``2016-03``.

    Returns:
        El primer día del primer mes y el último del último.
    """
    inicio = date.fromisoformat(f"{meses[0]}-01")
    siguiente = date.fromisoformat(f"{meses[-1]}-28") + timedelta(days=4)
    return inicio, siguiente.replace(day=1) - timedelta(days=1)


def armar_espera(intervalos: Sequence[dict], esperas: Sequence[Espera]) -> dict:
    """Reparte la espera por motivo, por grupo a cargo y por duración.

    Args:
        intervalos: los tramos de los incidentes del estado.
        esperas: sus esperas por respuesta del usuario, ya unidas.

    Returns:
        Las horas de espera por estado; por grupo, sus horas de espera y las que lo tuvo a cargo;
        y las esperas del usuario por tramo de duración.
    """
    por_estado, por_grupo, a_cargo = Counter(), Counter(), Counter()
    for tramo in intervalos:
        a_cargo[tramo["GrupoACargo"]] += tramo["HorasDesdeAnterior"]
        if tramo["ClaseEstado"] == CLASE_ESPERA:
            por_estado[tramo["NombreEstado"]] += tramo["HorasDesdeAnterior"]
            por_grupo[tramo["GrupoACargo"]] += tramo["HorasDesdeAnterior"]
    duraciones = [{"esperas": 0, "horas": 0.0} for _ in range(len(TOPES_DURACION_HORAS) + 1)]
    for espera in esperas:
        tramo = sum(espera.horas > tope for tope in TOPES_DURACION_HORAS)
        duraciones[tramo]["esperas"] += 1
        duraciones[tramo]["horas"] += espera.horas
    return {
        "motivos": [
            {"estado": estado, "horas": round(horas, DECIMALES)}
            for estado, horas in ordenar(por_estado)
        ],
        "grupos": [
            {
                "grupo": grupo,
                "horas": round(horas, DECIMALES),
                "horasACargo": round(a_cargo[grupo], DECIMALES),
            }
            for grupo, horas in ordenar(por_grupo)
        ],
        "duraciones": [
            {**tramo, "horas": round(tramo["horas"], DECIMALES)} for tramo in duraciones
        ],
        "horasSobreTope": round(
            sum(max(espera.horas - TOPE_ESPERA_HORAS, 0) for espera in esperas), DECIMALES
        ),
    }


def contar_por(
    incidentes: Iterable[dict], columna: str, es_contado: Callable[[dict], bool]
) -> list[dict]:
    """Cuenta los incumplimientos por el valor de una columna, de mayor a menor.

    Args:
        incidentes: los resueltos del estado.
        columna: la columna que agrupa.
        es_contado: qué incidente cuenta como incumplimiento.

    Returns:
        Por valor, sus incumplimientos y sus resueltos.
    """
    resueltos, contados = Counter(), Counter()
    for incidente in incidentes:
        resueltos[incidente[columna]] += 1
        contados[incidente[columna]] += es_contado(incidente)
    return [
        {"nombre": nombre, "fuera": cantidad, "resueltos": resueltos[nombre]}
        for nombre, cantidad in ordenar(contados)
    ]


def medir_antiguedades(
    incidentes: Sequence[dict], eventos: dict[str, list[dict]], meses: Sequence[str]
) -> dict:
    """Mide el backlog por grupo y antigüedad al cierre del período y del mes anterior.

    Args:
        incidentes: los que deja pasar el filtro, de todo el registro.
        eventos: los cambios de grupo de cada incidente.
        meses: los meses del período.

    Returns:
        Los grupos al cierre del período y los incidentes viejos del cierre anterior; None si el
        registro no cubre el mes anterior.
    """
    _, fin = calcular_limites(meses)
    previo = None
    if meses[-1] != MESES[0]:
        _, fin_previo = calcular_limites((MESES[MESES.index(meses[-1]) - 1],))
        grupos = armar_antiguedad(incidentes, eventos, fin_previo)
        previo = sum(grupo["tramos"][-1] for grupo in grupos)
    return {"grupos": armar_antiguedad(incidentes, eventos, fin), "viejosPrevio": previo}


def armar_estado(
    incidentes: Sequence[dict],
    intervalos: dict[str, list[dict]],
    esperas: dict[str, list[Espera]],
    eventos: dict[str, list[dict]],
    meses: Sequence[str],
) -> dict:
    """Arma las cifras de un estado de los filtros.

    Args:
        incidentes: los que deja pasar el filtro, de todo el registro.
        intervalos: los tramos de cada incidente.
        esperas: las esperas por usuario de cada incidente.
        eventos: los cambios de grupo de cada incidente.
        meses: los meses del período.

    Returns:
        Las cifras que usan las páginas.
    """
    resueltos = [fila for fila in incidentes if fila["AnioMesResolucion"] in meses]
    abiertos = [fila for fila in incidentes if fila["AnioMesApertura"] in meses]
    inicio, fin = calcular_limites(meses)
    por_mes = {
        mes: [fila for fila in incidentes if fila["AnioMesResolucion"] == mes] for mes in MESES
    }
    return {
        **medir_sla(resueltos),
        "abiertos": len(abiertos),
        "tiempo": armar_tiempo(resueltos),
        "meses": [
            {"mes": mes, **medir_sla(filas), "tiempo": armar_tiempo(filas)}
            for mes, filas in por_mes.items()
        ],
        "semanas": armar_semanas(resueltos, meses),
        "backlog": [dia["backlog"] for dia in calcular_backlog_diario(incidentes, inicio, fin)],
        "fueraPorGrupo": contar_por(resueltos, "NombreGrupo", lambda fila: not fila["CumpleSla"]),
        "fueraPorPrioridad": contar_por(
            resueltos, "NombrePrioridad", lambda fila: not fila["CumpleSla"]
        ),
        "espera": armar_espera(
            [tramo for fila in resueltos for tramo in intervalos.get(fila["NumeroIncidente"], ())],
            [una for fila in resueltos for una in esperas.get(fila["NumeroIncidente"], ())],
        ),
        "mesesPorGrupo": armar_meses_por_grupo(resueltos, por_mes),
        "prioridades": armar_prioridades(resueltos),
        "tiempoPorSla": armar_tiempo_por_sla(resueltos),
        "antiguedad": medir_antiguedades(incidentes, eventos, meses),
        "flujo": armar_flujo(abiertos, resueltos, inicio, fin),
        "cambios": armar_cambios(resueltos),
        "reabiertos": sum(1 for fila in resueltos if fila["CantidadReaperturas"]),
        "rutas": armar_rutas(resueltos, eventos),
    }


def elegir_filtros(incidentes: Sequence[dict]) -> dict[str, tuple[str, str]]:
    """Elige los valores que ofrece cada filtro del prototipo.

    Args:
        incidentes: filas de ``prototipo_incidentes.sql``.

    Returns:
        Por clave de estado, la columna y su valor; la clave vacía no filtra.
    """
    resueltos = [fila for fila in incidentes if fila["AnioMesResolucion"] in MESES]
    prioridades = sorted({fila["NombrePrioridad"] for fila in incidentes})
    grupos = ordenar(Counter(fila["NombreGrupo"] for fila in resueltos))[:GRUPOS_EN_LISTA]
    return {
        "": ("", ""),
        **{prioridad: ("NombrePrioridad", prioridad) for prioridad in prioridades},
        **{grupo: ("NombreGrupo", grupo) for grupo, _ in grupos},
    }


def armar_estados(
    incidentes: Sequence[dict], intervalos: Sequence[dict], eventos: Sequence[dict]
) -> dict:
    """Arma el documento del prototipo: los valores de los filtros y las cifras de cada estado.

    Args:
        incidentes: filas de ``prototipo_incidentes.sql``.
        intervalos: filas de ``prototipo_intervalos.sql``.
        eventos: filas de ``prototipo_eventos_grupo.sql``.

    Returns:
        Los filtros y un estado por clave ``periodo|valor``.
    """
    tramos, esperas, grupos = defaultdict(list), defaultdict(list), defaultdict(list)
    for tramo in intervalos:
        tramos[tramo["NumeroIncidente"]].append(tramo)
    for espera in unir_esperas(intervalos):
        esperas[espera.incidente].append(espera)
    for evento in eventos:
        grupos[evento["NumeroIncidente"]].append(evento)
    filtros = elegir_filtros(incidentes)
    estados = {}
    for valor, (columna, buscado) in filtros.items():
        filtrados = [fila for fila in incidentes if not columna or fila[columna] == buscado]
        for periodo, meses in PERIODOS.items():
            estados[f"{periodo}|{valor}"] = armar_estado(filtrados, tramos, esperas, grupos, meses)
    return {
        "prioridades": [v for v, (columna, _) in filtros.items() if columna == "NombrePrioridad"],
        "grupos": [v for v, (columna, _) in filtros.items() if columna == "NombreGrupo"],
        "estados": estados,
    }


def cuadrar_horas(estados: dict) -> list[str]:
    """Compara las horas de los tramos con las que gold guarda por incidente.

    Args:
        estados: los estados del documento.

    Returns:
        Un texto por estado que no cuadra.
    """
    desvios = []
    for clave, estado in estados.items():
        en_gold = next(f["horas"] for f in estado["tiempo"]["fases"] if f["fase"] == "Espera")
        en_tramos = sum(motivo["horas"] for motivo in estado["espera"]["motivos"])
        por_grupo = sum(grupo["horas"] for grupo in estado["espera"]["grupos"])
        if max(abs(en_gold - en_tramos), abs(en_gold - por_grupo)) > TOLERANCIA_HORAS:
            desvios.append(f"{clave}: gold {en_gold}, tramos {en_tramos}, grupos {por_grupo}")
    return desvios


def cuadrar_backlog(estados: dict) -> list[str]:
    """Compara el backlog por grupo a cargo con el del último día del período.

    Args:
        estados: los estados del documento.

    Returns:
        Un texto por estado que no cuadra.
    """
    desvios = []
    for clave, estado in estados.items():
        por_grupo = sum(sum(grupo["tramos"]) for grupo in estado["antiguedad"]["grupos"])
        if por_grupo != estado["backlog"][-1]:
            desvios.append(f"{clave}: día {estado['backlog'][-1]}, grupos {por_grupo}")
    return desvios


def main(argumentos: list[str] | None = None) -> int:
    """Lee gold, arma los estados y los escribe.

    Args:
        argumentos: argumentos de la línea de comandos; None, los del proceso.

    Returns:
        0 si las horas y el backlog cuadran; 1 si no.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--salida", type=Path, default=RUTA_SALIDA)
    opciones = parser.parse_args(argumentos)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cargar_entorno()
    configuracion = leer_configuracion_dw()
    with closing(conectar(configuracion, configuracion.base)) as conexion:
        incidentes = leer_filas(conexion, "prototipo_incidentes.sql")
        intervalos = leer_filas(conexion, "prototipo_intervalos.sql")
        eventos = leer_filas(conexion, "prototipo_eventos_grupo.sql")
        [faltantes] = leer_filas(conexion, "prototipo_confianza.sql")
        excluidos = leer_filas(conexion, "prototipo_cuarentena.sql")
    logger.info("Leídos %d incidentes y %d tramos", len(incidentes), len(intervalos))
    documento = armar_estados(incidentes, intervalos, eventos)
    documento["confianza"] = armar_confianza(faltantes, excluidos)
    opciones.salida.parent.mkdir(parents=True, exist_ok=True)
    texto = json.dumps(documento, ensure_ascii=False, separators=(",", ":")) + "\n"
    opciones.salida.write_text(texto, encoding="utf-8", newline="\n")
    desvios = cuadrar_horas(documento["estados"])
    for desvio in desvios:
        logger.warning("Espera sin cuadre en %s", desvio)
    desvios_backlog = cuadrar_backlog(documento["estados"])
    for desvio in desvios_backlog:
        logger.warning("Backlog sin cuadre en %s", desvio)
    total = len(documento["estados"])
    logger.info("Cuadrados %d de %d estados en %s", total - len(desvios), total, opciones.salida)
    return 1 if desvios or desvios_backlog else 0


if __name__ == "__main__":
    sys.exit(main())
