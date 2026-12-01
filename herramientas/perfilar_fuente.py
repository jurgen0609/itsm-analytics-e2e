"""Perfila el log de incidentes UCI 498 y escribe el diccionario de la fuente en Markdown.

Entradas  : ``incident_event_log.csv`` y ``manifiesto.json`` que deja descargar_fuente.py.
Salidas   : un Markdown con columnas, faltantes, fechas, grano, coherencia, proceso y cifras
            candidatas a control; describe un evento por fila y un incidente por clave.
Ejecución : ``py -3.13 -I herramientas/perfilar_fuente.py --fuente data/fuente
            --salida docs/fuente-uci-498.md``; solo lee la fuente y el resultado es
            determinista: dos corridas sobre el mismo CSV dejan el mismo archivo.
"""

import argparse
import csv
import json
import logging
import statistics
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

NOMBRE_CSV = "incident_event_log.csv"
NOMBRE_MANIFIESTO = "manifiesto.json"
# Columnas tal como las lista la ficha de UCI 498, para contrastar con el CSV real.
COLUMNAS_FICHA = (
    "number", "incident_state", "active", "reassignment_count", "reopen_count",
    "sys_mod_count", "made_sla", "caller_id", "opened_by", "opened_at", "sys_created_by",
    "sys_created_at", "sys_updated_by", "sys_updated_at", "contact_type", "location",
    "category", "subcategory", "u_symptom", "cmdb_ci", "impact", "urgency", "priority",
    "assignment_group", "assigned_to", "knowledge", "u_priority_confirmation", "notify",
    "problem_id", "rfc", "vendor", "caused_by", "close_code", "resolved_by", "resolved_at",
    "closed_at",
)  # fmt: skip
COLUMNAS_FECHA = ("opened_at", "sys_created_at", "sys_updated_at", "resolved_at", "closed_at")
# Campos que el diseño necesita saber si son foto final o historia por evento.
COLUMNAS_ESTABILIDAD = (
    "opened_at", "resolved_at", "closed_at", "made_sla", "caller_id", "category",
    "subcategory", "priority", "impact", "urgency", "assignment_group", "assigned_to",
    "contact_type", "location", "reopen_count", "reassignment_count", "closed_code",
)  # fmt: skip
# Estados del proceso de incidentes de ServiceNow que la ficha describe como ocho niveles.
ESTADOS_DOMINIO = (
    "New", "Active", "Awaiting User Info", "Awaiting Vendor", "Awaiting Problem",
    "Awaiting Evidence", "Resolved", "Closed",
)  # fmt: skip
ESTADO_RESUELTO = "Resolved"
SEGUNDOS_POR_DIA = 86400
MARCADOR_FALTANTE = "?"
FORMATO_FECHA = "%d/%m/%Y %H:%M"
VALORES_BOOLEANOS = {"true", "false"}
TOP_VALORES = 5
TOP_TRANSICIONES = 30
SEGUNDOS_POR_HORA = 3600
PERCENTILES = (50, 90, 99)

logger = logging.getLogger(__name__)


# Utilidades de formato


def tabla_markdown(encabezado: list[str], filas: list[list[object]]) -> list[str]:
    """Arma una tabla Markdown.

    Args:
        encabezado: nombres de las columnas.
        filas: valores de cada fila, en el orden del encabezado.

    Returns:
        Las líneas de la tabla.
    """
    lineas = ["| " + " | ".join(encabezado) + " |", "|" + "---|" * len(encabezado)]
    lineas += ["| " + " | ".join(str(valor) for valor in fila) + " |" for fila in filas]
    return lineas + [""]


def formatear_numero(valor: float, decimales: int = 0) -> str:
    """Formatea un número con separador de miles en punto y decimales en coma.

    Args:
        valor: número a formatear.
        decimales: cantidad de decimales.

    Returns:
        El número como texto, en formato de Perú para documentos.
    """
    texto = f"{valor:,.{decimales}f}"
    return texto.replace(",", "_").replace(".", ",").replace("_", ".")


def formatear_porcentaje(parte: int, total: int) -> str:
    """Devuelve la parte sobre el total como porcentaje con un decimal.

    Args:
        parte: numerador.
        total: denominador; si es 0 el resultado es «n/a».

    Returns:
        El porcentaje como texto.
    """
    if total == 0:
        return "n/a"
    return formatear_numero(100 * parte / total, 1) + " %"


def parsear_fecha(texto: str) -> datetime | None:
    """Convierte una fecha de la fuente; devuelve None si falta o no cumple el formato.

    Args:
        texto: valor crudo de una columna de fecha.

    Returns:
        La fecha, o None.
    """
    if texto in ("", MARCADOR_FALTANTE):
        return None
    try:
        return datetime.strptime(texto, FORMATO_FECHA)
    except ValueError:
        return None


def resumir_horas(horas: list[float]) -> str:
    """Resume una lista de duraciones en horas con mediana y percentiles.

    Args:
        horas: duraciones en horas.

    Returns:
        Texto con n, mínimo, percentiles y máximo.
    """
    if len(horas) < 2:
        return "sin datos suficientes"
    cortes = statistics.quantiles(horas, n=100, method="inclusive")
    partes = [f"n={formatear_numero(len(horas))}", f"mín={formatear_numero(min(horas), 1)}"]
    partes += [f"p{p}={formatear_numero(cortes[p - 1], 1)}" for p in PERCENTILES]
    partes.append(f"máx={formatear_numero(max(horas), 1)}")
    return ", ".join(partes)


# Lectura


def leer_eventos(ruta_csv: Path) -> tuple[list[str], list[dict[str, str]]]:
    """Lee el CSV completo en memoria.

    Args:
        ruta_csv: archivo de la fuente.

    Returns:
        Los nombres de columna y una lista con un diccionario por evento.
    """
    with ruta_csv.open(encoding="utf-8", newline="") as archivo:
        lector = csv.DictReader(archivo)
        eventos = list(lector)
        return list(lector.fieldnames or []), eventos


def agrupar_por_incidente(eventos: list[dict[str, str]]) -> dict[str, list[dict[str, str]]]:
    """Agrupa los eventos por incidente, ordenados por ``sys_mod_count``.

    Args:
        eventos: eventos de la fuente.

    Returns:
        Un diccionario de número de incidente a su lista de eventos.
    """
    incidentes: dict[str, list[dict[str, str]]] = defaultdict(list)
    for evento in eventos:
        incidentes[evento["number"]].append(evento)
    for lista in incidentes.values():
        lista.sort(key=lambda evento: int(evento["sys_mod_count"]))
    return dict(sorted(incidentes.items()))


# Secciones del perfil


def seccionar_origen(manifiesto: dict, columnas: list[str], eventos: list[dict]) -> list[str]:
    """Describe el origen del archivo y contrasta las columnas con la ficha.

    Args:
        manifiesto: contenido de ``manifiesto.json``.
        columnas: columnas del CSV real.
        eventos: eventos de la fuente.

    Returns:
        Las líneas de la sección.
    """
    huella_csv = manifiesto["archivos"][NOMBRE_CSV]
    lineas = [
        "## 1. Origen y forma",
        "",
        f"- URL: {manifiesto['url']}",
        f"- CSV: `{NOMBRE_CSV}`, {formatear_numero(huella_csv['bytes'])} bytes, "
        f"sha256 `{huella_csv['sha256']}`.",
        f"- Filas (eventos): {formatear_numero(len(eventos))}. "
        f"Columnas: {len(columnas)} (la ficha declara {len(COLUMNAS_FICHA)}).",
        "",
    ]
    solo_csv = [columna for columna in columnas if columna not in COLUMNAS_FICHA]
    solo_ficha = [columna for columna in COLUMNAS_FICHA if columna not in columnas]
    lineas.append(f"- En el CSV y no en la ficha: {', '.join(solo_csv) or 'ninguna'}.")
    lineas.append(f"- En la ficha y no en el CSV: {', '.join(solo_ficha) or 'ninguna'}.")
    return lineas + [""]


def inferir_tipo(valores: Counter) -> str:
    """Infiere el tipo de una columna a partir de sus valores no faltantes.

    Args:
        valores: conteo de valores de la columna.

    Returns:
        «booleano», «entero», «fecha», «texto» o «vacía».
    """
    presentes = [valor for valor in valores if valor not in ("", MARCADOR_FALTANTE)]
    if not presentes:
        return "vacía"
    if all(valor in VALORES_BOOLEANOS for valor in presentes):
        return "booleano"
    if all(valor.lstrip("-").isdigit() for valor in presentes):
        return "entero"
    if all(parsear_fecha(valor) is not None for valor in presentes):
        return "fecha"
    return "texto"


def seccionar_columnas(columnas: list[str], eventos: list[dict[str, str]]) -> list[str]:
    """Perfila cada columna: tipo, faltantes, distintos y valores más frecuentes.

    Args:
        columnas: columnas del CSV.
        eventos: eventos de la fuente.

    Returns:
        Las líneas de la sección.
    """
    total = len(eventos)
    filas = []
    for columna in columnas:
        valores = Counter(evento[columna] for evento in eventos)
        frecuentes = "; ".join(
            f"`{valor}` ({formatear_numero(cantidad)})"
            for valor, cantidad in sorted(valores.items(), key=lambda par: (-par[1], par[0]))[
                :TOP_VALORES
            ]
        )
        filas.append([
            f"`{columna}`",
            inferir_tipo(valores),
            formatear_porcentaje(valores[MARCADOR_FALTANTE], total),
            formatear_numero(valores[""]),
            formatear_numero(len(valores)),
            frecuentes,
        ])  # fmt: skip
    encabezado = ["Columna", "Tipo", "% `?`", "Vacíos", "Distintos", "Más frecuentes"]
    lineas = ["## 2. Columnas", "", f"Faltante codificado como `{MARCADOR_FALTANTE}`.", ""]
    return lineas + tabla_markdown(encabezado, filas)


def contar_componentes_ambiguos(textos: list[str]) -> tuple[int, int]:
    """Cuenta fechas cuyo primer o segundo componente supera 12, para fijar día o mes primero.

    Args:
        textos: valores crudos de una columna de fecha, sin faltantes.

    Returns:
        Las cantidades con primer componente mayor que 12 y con segundo mayor que 12.
    """
    primero_mayor = segundo_mayor = 0
    for texto in textos:
        partes = texto.split(" ")[0].split("/")
        primero_mayor += int(partes[0]) > 12
        segundo_mayor += int(partes[1]) > 12
    return primero_mayor, segundo_mayor


def seccionar_fechas(eventos: list[dict[str, str]]) -> list[str]:
    """Perfila las columnas de fecha: formato, fallas de parseo y rango.

    Args:
        eventos: eventos de la fuente.

    Returns:
        Las líneas de la sección.
    """
    filas = []
    for columna in COLUMNAS_FECHA:
        textos = [evento[columna] for evento in eventos]
        presentes = [texto for texto in textos if texto not in ("", MARCADOR_FALTANTE)]
        fechas = [fecha for fecha in map(parsear_fecha, presentes) if fecha is not None]
        primero_mayor, segundo_mayor = contar_componentes_ambiguos(presentes)
        filas.append([
            f"`{columna}`",
            formatear_numero(len(textos) - len(presentes)),
            formatear_numero(len(presentes) - len(fechas)),
            formatear_numero(primero_mayor),
            formatear_numero(segundo_mayor),
            min(fechas).isoformat(sep=" ") if fechas else "n/a",
            max(fechas).isoformat(sep=" ") if fechas else "n/a",
        ])  # fmt: skip
    encabezado = [
        "Columna", "Faltantes", "Fallan parseo", "1er comp. > 12", "2do comp. > 12",
        "Mínimo", "Máximo",
    ]  # fmt: skip
    lineas = [
        "## 3. Fechas",
        "",
        f"Formato probado: `{FORMATO_FECHA}` (día primero, sin segundos, sin zona horaria).",
        "Un primer componente mayor que 12 solo es posible si el día va primero.",
        "",
    ]
    return lineas + tabla_markdown(encabezado, filas)


def seccionar_grano(
    eventos: list[dict[str, str]], incidentes: dict[str, list[dict[str, str]]]
) -> list[str]:
    """Verifica el grano del evento y la forma de la secuencia por incidente.

    Args:
        eventos: eventos de la fuente.
        incidentes: eventos agrupados por incidente.

    Returns:
        Las líneas de la sección.
    """
    claves = Counter((evento["number"], evento["sys_mod_count"]) for evento in eventos)
    duplicadas = sum(1 for cantidad in claves.values() if cantidad > 1)
    filas_sobrantes = sum(cantidad - 1 for cantidad in claves.values() if cantidad > 1)
    incidentes_duplicados = sorted({numero for (numero, _), n in claves.items() if n > 1})
    eventos_por_incidente = [len(lista) for lista in incidentes.values()]
    secuencias = [
        [int(evento["sys_mod_count"]) for evento in lista] for lista in incidentes.values()
    ]
    inician_en_cero = sum(1 for secuencia in secuencias if secuencia[0] == 0)
    sin_huecos = sum(
        1 for secuencia in secuencias if secuencia == list(range(secuencia[0], secuencia[-1] + 1))
    )
    reloj_retrocede = sum(
        1
        for lista in incidentes.values()
        if any(
            (parsear_fecha(siguiente["sys_updated_at"]) or datetime.min)
            < (parsear_fecha(anterior["sys_updated_at"]) or datetime.min)
            for anterior, siguiente in zip(lista, lista[1:], strict=False)
        )
    )
    total = len(incidentes)
    return [
        "## 4. Grano",
        "",
        f"- Incidentes distintos (`number`): {formatear_numero(total)}.",
        f"- Claves (`number`, `sys_mod_count`) repetidas: {formatear_numero(duplicadas)}, "
        f"con {formatear_numero(filas_sobrantes)} filas sobrantes, en los incidentes "
        f"{', '.join(incidentes_duplicados) or 'ninguno'}.",
        f"- Eventos por incidente: mín {min(eventos_por_incidente)}, mediana "
        f"{formatear_numero(statistics.median(eventos_por_incidente), 1)}, "
        f"máx {max(eventos_por_incidente)}.",
        f"- Incidentes cuya secuencia de `sys_mod_count` empieza en 0: "
        f"{formatear_numero(inician_en_cero)} ({formatear_porcentaje(inician_en_cero, total)}).",
        f"- Incidentes sin huecos en `sys_mod_count`: {formatear_numero(sin_huecos)} "
        f"({formatear_porcentaje(sin_huecos, total)}).",
        f"- Incidentes donde `sys_updated_at` retrocede al avanzar `sys_mod_count`: "
        f"{formatear_numero(reloj_retrocede)}.",
        "",
    ]


def seccionar_estabilidad(incidentes: dict[str, list[dict[str, str]]]) -> list[str]:
    """Mide qué campos cambian entre los eventos de un mismo incidente.

    Args:
        incidentes: eventos agrupados por incidente.

    Returns:
        Las líneas de la sección.
    """
    total = len(incidentes)
    filas = []
    for columna in COLUMNAS_ESTABILIDAD:
        cambian = sum(
            1 for lista in incidentes.values() if len({evento[columna] for evento in lista}) > 1
        )
        filas.append(
            [f"`{columna}`", formatear_numero(cambian), formatear_porcentaje(cambian, total)]
        )
    lineas = [
        "## 5. Estabilidad por incidente",
        "",
        "Un campo que no cambia en ningún incidente es una foto del estado final repetida en",
        "cada evento, no historia.",
        "",
    ]
    return lineas + tabla_markdown(["Columna", "Incidentes donde cambia", "%"], filas)


def seccionar_coherencia(incidentes: dict[str, list[dict[str, str]]]) -> list[str]:
    """Revisa el orden de las fechas del ciclo en el último evento de cada incidente.

    Args:
        incidentes: eventos agrupados por incidente.

    Returns:
        Las líneas de la sección.
    """
    conteo: Counter = Counter()
    for lista in incidentes.values():
        ultimo = lista[-1]
        apertura = parsear_fecha(ultimo["opened_at"])
        resolucion = parsear_fecha(ultimo["resolved_at"])
        cierre = parsear_fecha(ultimo["closed_at"])
        conteo["sin_resolucion"] += resolucion is None
        conteo["sin_cierre"] += cierre is None
        if apertura and resolucion:
            conteo["resolucion_antes_apertura"] += resolucion < apertura
        if resolucion and cierre:
            conteo["cierre_antes_resolucion"] += cierre < resolucion
        if apertura and cierre:
            conteo["cierre_antes_apertura"] += cierre < apertura
    total = len(incidentes)
    filas = [
        ["`resolved_at` faltante", conteo["sin_resolucion"]],
        ["`closed_at` faltante", conteo["sin_cierre"]],
        ["`resolved_at` < `opened_at`", conteo["resolucion_antes_apertura"]],
        ["`closed_at` < `resolved_at`", conteo["cierre_antes_resolucion"]],
        ["`closed_at` < `opened_at`", conteo["cierre_antes_apertura"]],
    ]
    filas = [[regla, formatear_numero(n), formatear_porcentaje(n, total)] for regla, n in filas]
    lineas = ["## 6. Coherencia de fechas (último evento de cada incidente)", ""]
    return lineas + tabla_markdown(["Chequeo", "Incidentes", "%"], filas)


def seccionar_estados(
    eventos: list[dict[str, str]], incidentes: dict[str, list[dict[str, str]]]
) -> list[str]:
    """Cuenta estados por evento y por último evento, con el valor de ``active``.

    Args:
        eventos: eventos de la fuente.
        incidentes: eventos agrupados por incidente.

    Returns:
        Las líneas de la sección.
    """
    por_evento = Counter(evento["incident_state"] for evento in eventos)
    por_final = Counter(lista[-1]["incident_state"] for lista in incidentes.values())
    activos = Counter((evento["incident_state"], evento["active"]) for evento in eventos)
    filas = [
        [
            f"`{estado}`",
            formatear_numero(por_evento[estado]),
            formatear_numero(por_final[estado]),
            formatear_numero(activos[(estado, "true")]),
            formatear_numero(activos[(estado, "false")]),
        ]
        for estado in sorted(por_evento, key=lambda estado: (-por_evento[estado], estado))
    ]
    encabezado = ["Estado", "Eventos", "Incidentes (último evento)", "active=true", "active=false"]
    return ["## 7. Estados", ""] + tabla_markdown(encabezado, filas)


def seccionar_transiciones(incidentes: dict[str, list[dict[str, str]]]) -> list[str]:
    """Cuenta cambios de estado consecutivos y las horas que se pasa en cada estado.

    Las horas de un evento van desde su ``sys_updated_at`` hasta el del evento siguiente.

    Args:
        incidentes: eventos agrupados por incidente.

    Returns:
        Las líneas de la sección.
    """
    transiciones: Counter = Counter()
    horas_por_estado: Counter = Counter()
    for lista in incidentes.values():
        for anterior, siguiente in zip(lista, lista[1:], strict=False):
            if anterior["incident_state"] != siguiente["incident_state"]:
                transiciones[(anterior["incident_state"], siguiente["incident_state"])] += 1
            inicio = parsear_fecha(anterior["sys_updated_at"])
            fin = parsear_fecha(siguiente["sys_updated_at"])
            if inicio and fin:
                horas_por_estado[anterior["incident_state"]] += (
                    fin - inicio
                ).total_seconds() / SEGUNDOS_POR_HORA
    ordenadas = sorted(transiciones.items(), key=lambda par: (-par[1], par[0]))
    filas_transicion = [
        [f"`{origen}`", f"`{destino}`", formatear_numero(n)]
        for (origen, destino), n in ordenadas[:TOP_TRANSICIONES]
    ]
    total_horas = sum(horas_por_estado.values())
    filas_horas = [
        [
            f"`{estado}`",
            formatear_numero(horas),
            formatear_porcentaje(round(horas), round(total_horas)),
        ]
        for estado, horas in sorted(horas_por_estado.items(), key=lambda par: -par[1])
    ]
    lineas = [
        "## 8. Transiciones y tiempo por estado",
        "",
        f"Transiciones distintas: {len(transiciones)}. Se listan las {TOP_TRANSICIONES} más "
        "frecuentes.",
        "",
    ]
    lineas += tabla_markdown(["Desde", "Hacia", "Veces"], filas_transicion)
    lineas += ["Horas entre eventos, atribuidas al estado del evento anterior:", ""]
    return lineas + tabla_markdown(["Estado", "Horas", "% del total"], filas_horas)


def seccionar_prioridad(eventos: list[dict[str, str]]) -> list[str]:
    """Cruza ``impact`` y ``urgency`` con ``priority`` para ver si la regla se cumple.

    Args:
        eventos: eventos de la fuente.

    Returns:
        Las líneas de la sección.
    """
    cruce = Counter((e["impact"], e["urgency"], e["priority"]) for e in eventos)
    filas = [
        [f"`{impacto}`", f"`{urgencia}`", f"`{prioridad}`", formatear_numero(n)]
        for (impacto, urgencia, prioridad), n in sorted(cruce.items())
    ]
    encabezado = ["impact", "urgency", "priority", "Eventos"]
    return ["## 9. Prioridad contra impacto y urgencia", ""] + tabla_markdown(encabezado, filas)


def horas_resolucion(evento: dict[str, str]) -> float | None:
    """Calcula las horas de apertura a resolución de un evento.

    Args:
        evento: evento con ``opened_at`` y ``resolved_at``.

    Returns:
        Las horas, o None si falta alguna fecha.
    """
    apertura = parsear_fecha(evento["opened_at"])
    resolucion = parsear_fecha(evento["resolved_at"])
    if apertura is None or resolucion is None:
        return None
    return (resolucion - apertura).total_seconds() / SEGUNDOS_POR_HORA


def seccionar_sla(incidentes: dict[str, list[dict[str, str]]]) -> list[str]:
    """Perfila ``made_sla`` y el tiempo de resolución por prioridad en el último evento.

    Args:
        incidentes: eventos agrupados por incidente.

    Returns:
        Las líneas de la sección.
    """
    grupos: dict[tuple[str, str], list[float]] = defaultdict(list)
    conteo: Counter = Counter()
    for lista in incidentes.values():
        ultimo = lista[-1]
        clave = (ultimo["priority"], ultimo["made_sla"])
        conteo[clave] += 1
        horas = horas_resolucion(ultimo)
        if horas is not None and horas >= 0:
            grupos[clave].append(horas)
    filas = [
        [
            f"`{prioridad}`",
            f"`{hizo_sla}`",
            formatear_numero(n),
            resumir_horas(grupos[(prioridad, hizo_sla)]),
        ]
        for (prioridad, hizo_sla), n in sorted(conteo.items())
    ]
    lineas = [
        "## 10. `made_sla` y horas de apertura a resolución (último evento)",
        "",
        "Si `made_sla=false` concentra tiempos más largos, `true` significa que se cumplió.",
        "",
    ]
    return lineas + tabla_markdown(["priority", "made_sla", "Incidentes", "Horas"], filas)


def seccionar_contadores(incidentes: dict[str, list[dict[str, str]]]) -> list[str]:
    """Perfila reaperturas y reasignaciones en el último evento de cada incidente.

    Args:
        incidentes: eventos agrupados por incidente.

    Returns:
        Las líneas de la sección.
    """
    reaperturas = Counter(int(lista[-1]["reopen_count"]) for lista in incidentes.values())
    reasignaciones = [int(lista[-1]["reassignment_count"]) for lista in incidentes.values()]
    resuelto_y_vuelve = sum(
        1
        for lista in incidentes.values()
        if any(
            anterior["incident_state"] == "Resolved"
            and siguiente["incident_state"] not in ("Resolved", "Closed")
            for anterior, siguiente in zip(lista, lista[1:], strict=False)
        )
    )
    filas = [[n, formatear_numero(cantidad)] for n, cantidad in sorted(reaperturas.items())]
    lineas = [
        "## 11. Reaperturas y reasignaciones (último evento)",
        "",
        f"- `reassignment_count`: media {formatear_numero(statistics.mean(reasignaciones), 2)}, "
        f"mediana {formatear_numero(statistics.median(reasignaciones), 1)}, "
        f"máx {max(reasignaciones)}; con al menos una: "
        f"{formatear_numero(sum(1 for n in reasignaciones if n > 0))}.",
        f"- Incidentes que en el log pasan de `Resolved` a un estado distinto de `Closed`: "
        f"{formatear_numero(resuelto_y_vuelve)}.",
        "",
    ]
    return lineas + tabla_markdown(["reopen_count", "Incidentes"], filas)


def seccionar_volumen(incidentes: dict[str, list[dict[str, str]]]) -> list[str]:
    """Cuenta incidentes por mes de apertura.

    Args:
        incidentes: eventos agrupados por incidente.

    Returns:
        Las líneas de la sección.
    """
    meses: Counter = Counter()
    for lista in incidentes.values():
        apertura = parsear_fecha(lista[-1]["opened_at"])
        meses[apertura.strftime("%Y-%m") if apertura else "sin fecha"] += 1
    filas = [[mes, formatear_numero(n)] for mes, n in sorted(meses.items())]
    return ["## 12. Volumen por mes de apertura", ""] + tabla_markdown(
        ["Mes", "Incidentes"], filas
    )


def fecha_resolucion_derivada(lista: list[dict[str, str]]) -> tuple[datetime | None, str]:
    """Obtiene la fecha de resolución de un incidente y de dónde sale.

    ``resolved_at`` del último evento manda; si falta, se toma el ``sys_updated_at`` del
    último evento en estado ``Resolved``.

    Args:
        lista: eventos del incidente, ordenados por ``sys_mod_count``.

    Returns:
        La fecha, o None, y su origen: «fuente», «log» o «ninguno».
    """
    resolucion = parsear_fecha(lista[-1]["resolved_at"])
    if resolucion is not None:
        return resolucion, "fuente"
    resueltos = [evento for evento in lista if evento["incident_state"] == ESTADO_RESUELTO]
    if resueltos:
        return parsear_fecha(resueltos[-1]["sys_updated_at"]), "log"
    return None, "ninguno"


def horas_resolucion_derivada(incidentes: dict[str, list[dict[str, str]]]) -> list[float]:
    """Calcula las horas de apertura a resolución con la fecha de resolución derivada.

    Args:
        incidentes: eventos agrupados por incidente.

    Returns:
        Las horas de cada incidente que tiene fecha de resolución.
    """
    horas = []
    for lista in incidentes.values():
        resolucion, _ = fecha_resolucion_derivada(lista)
        apertura = parsear_fecha(lista[-1]["opened_at"])
        if resolucion is not None and apertura is not None:
            horas.append((resolucion - apertura).total_seconds() / SEGUNDOS_POR_HORA)
    return horas


def contar_coincidencias_log(incidentes: dict[str, list[dict[str, str]]]) -> tuple[int, int]:
    """Compara ``resolved_at`` con el último evento ``Resolved`` del log.

    Args:
        incidentes: eventos agrupados por incidente.

    Returns:
        Los incidentes comparables y los que coinciden al minuto.
    """
    comparables = coinciden = 0
    for lista in incidentes.values():
        resolucion = parsear_fecha(lista[-1]["resolved_at"])
        resueltos = [evento for evento in lista if evento["incident_state"] == ESTADO_RESUELTO]
        if resolucion is None or not resueltos:
            continue
        comparables += 1
        coinciden += parsear_fecha(resueltos[-1]["sys_updated_at"]) == resolucion
    return comparables, coinciden


def seccionar_resolucion(incidentes: dict[str, list[dict[str, str]]]) -> list[str]:
    """Perfila la fecha de resolución derivada, el cierre automático y el cierre masivo.

    Args:
        incidentes: eventos agrupados por incidente.

    Returns:
        Las líneas de la sección.
    """
    origenes = Counter(fecha_resolucion_derivada(lista)[1] for lista in incidentes.values())
    comparables, coinciden = contar_coincidencias_log(incidentes)
    dias_hasta_cierre = []
    for lista in incidentes.values():
        resolucion, _ = fecha_resolucion_derivada(lista)
        cierre = parsear_fecha(lista[-1]["closed_at"])
        if resolucion is not None and cierre is not None:
            dias_hasta_cierre.append((cierre - resolucion).total_seconds() / SEGUNDOS_POR_DIA)
    cierres_por_dia = Counter(
        lista[-1]["closed_at"].split(" ")[0] for lista in incidentes.values()
    ).most_common(TOP_VALORES)
    cortes = statistics.quantiles(dias_hasta_cierre, n=100, method="inclusive")
    lineas = [
        "## 13. Fecha de resolución derivada y cierre",
        "",
        "Regla probada: `resolved_at` del último evento; si falta, `sys_updated_at` del último",
        f"evento `{ESTADO_RESUELTO}`.",
        "",
        f"- Origen de la fecha: fuente {formatear_numero(origenes['fuente'])}, log "
        f"{formatear_numero(origenes['log'])}, ninguno {formatear_numero(origenes['ninguno'])}.",
        f"- Donde existen los dos, el último evento `{ESTADO_RESUELTO}` coincide al minuto con "
        f"`resolved_at` en {formatear_numero(coinciden)} de {formatear_numero(comparables)} "
        f"({formatear_porcentaje(coinciden, comparables)}).",
        f"- Horas de apertura a resolución derivada: "
        f"{resumir_horas(horas_resolucion_derivada(incidentes))}.",
        f"- Días de resolución a cierre: p50={formatear_numero(cortes[49], 2)}, "
        f"p90={formatear_numero(cortes[89], 2)}.",
        "",
        "Días con más cierres (`closed_at`):",
        "",
    ]
    filas = [[dia, formatear_numero(n)] for dia, n in cierres_por_dia]
    return lineas + tabla_markdown(["Día", "Incidentes cerrados"], filas)


def seccionar_anomalias(incidentes: dict[str, list[dict[str, str]]]) -> list[str]:
    """Lista estados fuera del dominio y la dirección de los cambios de ``made_sla``.

    Args:
        incidentes: eventos agrupados por incidente.

    Returns:
        Las líneas de la sección.
    """
    fuera_de_dominio = {
        numero: sum(1 for evento in lista if evento["incident_state"] not in ESTADOS_DOMINIO)
        for numero, lista in incidentes.items()
    }
    fuera_de_dominio = {numero: n for numero, n in fuera_de_dominio.items() if n > 0}
    cambios_sla = Counter(
        (lista[0]["made_sla"], lista[-1]["made_sla"])
        for lista in incidentes.values()
        if len({evento["made_sla"] for evento in lista}) > 1
    )
    detalle_sla = "; ".join(
        f"{inicio} a {fin}: {formatear_numero(n)}"
        for (inicio, fin), n in sorted(cambios_sla.items())
    )
    return [
        "## 14. Anomalías",
        "",
        f"- Eventos con estado fuera de los {len(ESTADOS_DOMINIO)} del dominio: "
        f"{formatear_numero(sum(fuera_de_dominio.values()))}, en los incidentes "
        f"{', '.join(sorted(fuera_de_dominio)) or 'ninguno'}.",
        f"- Cambios de `made_sla` del primer al último evento: {detalle_sla or 'ninguno'}.",
        "",
    ]


def seccionar_cifras(
    eventos: list[dict[str, str]], incidentes: dict[str, list[dict[str, str]]]
) -> list[str]:
    """Calcula las cifras candidatas a control sobre el archivo completo.

    Args:
        eventos: eventos de la fuente.
        incidentes: eventos agrupados por incidente.

    Returns:
        Las líneas de la sección.
    """
    ultimos = [lista[-1] for lista in incidentes.values()]
    cerrados = sum(1 for evento in ultimos if evento["incident_state"] == "Closed")
    con_sla = sum(1 for evento in ultimos if evento["made_sla"] == "true")
    reabiertos = sum(1 for evento in ultimos if int(evento["reopen_count"]) > 0)
    horas = horas_resolucion_derivada(incidentes)
    filas = [
        ["Eventos", formatear_numero(len(eventos))],
        ["Incidentes", formatear_numero(len(incidentes))],
        ["Incidentes con último estado `Closed`", formatear_numero(cerrados)],
        ["Incidentes con `made_sla=true` (último evento)", formatear_numero(con_sla)],
        ["% `made_sla=true` sobre incidentes", formatear_porcentaje(con_sla, len(incidentes))],
        ["Incidentes con fecha de resolución derivada", formatear_numero(len(horas))],
        ["Mediana de horas a resolución derivada", formatear_numero(statistics.median(horas), 2)],
        ["Promedio de horas a resolución derivada", formatear_numero(statistics.mean(horas), 2)],
        ["Incidentes con `reopen_count` > 0", formatear_numero(reabiertos)],
        ["Suma de `reassignment_count` (último evento)",
         formatear_numero(sum(int(evento["reassignment_count"]) for evento in ultimos))],
    ]  # fmt: skip
    lineas = [
        "## 15. Cifras candidatas a control",
        "",
        "Calculadas sobre el archivo completo, sin filtros. Se acuerdan en la spec.",
        "",
    ]
    return lineas + tabla_markdown(["Cifra", "Valor"], filas)


def armar_documento(manifiesto: dict, columnas: list[str], eventos: list[dict]) -> str:
    """Arma el Markdown completo del perfil.

    Args:
        manifiesto: contenido de ``manifiesto.json``.
        columnas: columnas del CSV.
        eventos: eventos de la fuente.

    Returns:
        El documento como texto.
    """
    incidentes = agrupar_por_incidente(eventos)
    lineas = [
        "# Perfil de la fuente: UCI 498, Incident management process enriched event log",
        "",
        "Generado por `herramientas/perfilar_fuente.py`; no se edita a mano.",
        "Dataset de Amaral, Fantinato y Peres (2018), UCI Machine Learning Repository,",
        "https://doi.org/10.24432/C57S4H, licencia CC BY 4.0.",
        "",
    ]
    lineas += seccionar_origen(manifiesto, columnas, eventos)
    lineas += seccionar_columnas(columnas, eventos)
    lineas += seccionar_fechas(eventos)
    lineas += seccionar_grano(eventos, incidentes)
    lineas += seccionar_estabilidad(incidentes)
    lineas += seccionar_coherencia(incidentes)
    lineas += seccionar_estados(eventos, incidentes)
    lineas += seccionar_transiciones(incidentes)
    lineas += seccionar_prioridad(eventos)
    lineas += seccionar_sla(incidentes)
    lineas += seccionar_contadores(incidentes)
    lineas += seccionar_volumen(incidentes)
    lineas += seccionar_resolucion(incidentes)
    lineas += seccionar_anomalias(incidentes)
    lineas += seccionar_cifras(eventos, incidentes)
    return "\n".join(lineas).rstrip() + "\n"


def main() -> None:
    """Punto de entrada: lee la fuente y escribe el perfil."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fuente", type=Path, required=True, help="carpeta de la descarga")
    parser.add_argument("--salida", type=Path, required=True, help="Markdown destino")
    argumentos = parser.parse_args()

    manifiesto = json.loads((argumentos.fuente / NOMBRE_MANIFIESTO).read_text(encoding="utf-8"))
    columnas, eventos = leer_eventos(argumentos.fuente / NOMBRE_CSV)
    documento = armar_documento(manifiesto, columnas, eventos)
    argumentos.salida.parent.mkdir(parents=True, exist_ok=True)
    argumentos.salida.write_text(documento, encoding="utf-8", newline="\n")
    logger.info("Perfilados %d eventos en %s", len(eventos), argumentos.salida)


if __name__ == "__main__":
    main()
