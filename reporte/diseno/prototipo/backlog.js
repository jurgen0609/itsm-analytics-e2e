// Propósito : dibuja Backlog: la antigüedad de los incidentes abiertos al corte, el reparto por grupo a cargo con su
//             acción y los abiertos y resueltos de cada semana.
// Entradas  : las cifras del estado elegido en datos.json.
// Salidas   : el titular y el marcado de la página.

import {
  MAXIMO_TITULAR,
  MENOS,
  SIN_GRUPO,
  accion,
  barra,
  caja,
  calcularCorte,
  complementar,
  enPlural,
  entero,
  escapar,
  escribirDia,
  escribirSemana,
  marcaEstado,
  mesPrevio,
  nombrar,
  porcentaje,
  titularBloque,
} from "./comun.js";

const FILAS_GRUPOS = 10;
const TRAMOS = [
  { nombre: "Hasta 1 día", clase: "nuevo" },
  { nombre: "De 2 a 7 días", clase: "semana" },
  { nombre: "De 8 a 30 días", clase: "mes" },
  { nombre: "Más de 30 días", clase: "viejo" },
];
const ZONAS = {
  antiguedad: { x: 112, y: 128, w: 1784, h: 236 },
  grupos: { x: 112, y: 376, w: 1096, h: 668 },
  flujo: { x: 1220, y: 376, w: 676, h: 668 },
};
const sumar = (cantidades) => cantidades.reduce((suma, cantidad) => suma + cantidad, 0);
const contarViejos = ({ tramos }) => tramos[tramos.length - 1];

/**
 * El titular de la página: cuántos de los abiertos llevan más de 30 días.
 * @param {number} abiertos - los incidentes abiertos al corte.
 * @param {number} viejos - los de más de 30 días.
 * @param {object} estado - estado de la URL.
 * @returns {string} el titular.
 */
function titular(abiertos, viejos, estado) {
  const inicio = `Al ${escribirDia(calcularCorte(estado.mes))}`;
  const complemento = complementar(estado);
  if (!abiertos) {
    return `${inicio} no quedaban incidentes abiertos${complemento}`;
  }
  if (abiertos === 1) {
    return `${inicio}, el único incidente abierto${complemento} ${viejos ? "lleva más de" : "no pasa de"} 30 días`;
  }
  const armar = (quienes) => {
    if (!viejos) {
      return `${inicio}, ninguno de los ${entero(abiertos)} ${quienes} pasa de 30 días`;
    }
    if (viejos === abiertos) {
      return `${inicio}, los ${entero(abiertos)} ${quienes} llevan más de 30 días`;
    }
    return `${inicio}, ${entero(viejos)} de los ${entero(abiertos)} ${quienes} ${viejos === 1 ? "lleva" : "llevan"} más de 30 días`;
  };
  const completo = armar(`incidentes abiertos${complemento}`);
  return completo.length <= MAXIMO_TITULAR || !estado.prioridad
    ? completo
    : armar(`incidentes ${enPlural(estado.prioridad)} abiertos`);
}

/**
 * La variación de los incidentes viejos vs el cierre del mes anterior.
 * @param {number} viejos - los de más de 30 días al corte.
 * @param {number|null} previo - los del cierre anterior; null si el registro no lo cubre.
 * @param {string} mes - el mes elegido, o vacío.
 * @returns {string} el chip, o vacío si no hay con qué comparar.
 */
function dibujarVariacion(viejos, previo, mes) {
  if (previo === null) {
    return "";
  }
  const dia = escribirDia(calcularCorte(mesPrevio(mes || "2016-05")));
  const delta = viejos - previo;
  if (!delta) {
    return `<span class="chip neutro">Igual que el ${dia}</span>`;
  }
  const clase = delta > 0 ? "falla" : "bien";
  return `<span class="chip ${clase}">${marcaEstado(clase)}${delta > 0 ? "+" : MENOS}${entero(Math.abs(delta))} vs ${dia}</span>`;
}

/**
 * La antigüedad del backlog en una sola barra, a todo el ancho.
 * @param {number[]} tramos - los incidentes de cada tramo.
 * @param {number|null} previo - los viejos del cierre anterior.
 * @param {object} estado - estado de la URL.
 * @returns {string} el marcado.
 */
function dibujarAntiguedad(tramos, previo, estado) {
  const total = sumar(tramos);
  const partes = tramos
    .map((cantidad, indice) =>
      cantidad ? `<i class="edad-${TRAMOS[indice].clase}" style="flex-grow:${cantidad}"></i>` : "",
    )
    .join("");
  const celdas = tramos
    .map(
      (cantidad, indice) =>
        `<div class="fila-antiguedad"><span class="clave"><i class="edad-${TRAMOS[indice].clase}"></i>${TRAMOS[indice].nombre}</span>` +
        `<b class="num">${entero(cantidad)}</b><span class="num">${porcentaje(cantidad, total)}</span>` +
        `${indice === TRAMOS.length - 1 ? dibujarVariacion(cantidad, previo, estado.mes) : ""}</div>`,
    )
    .join("");
  return caja(
    ZONAS.antiguedad,
    `<h2>${escapar(titularBloque("Backlog por antigüedad", estado))}</h2><p class="sub total-backlog">Incidentes abiertos: ${entero(total)}</p>` +
      `<div class="barra-fases barra-antiguedad">${partes}</div><div class="celdas-antiguedad">${celdas}</div>`,
    "superficie panel",
  );
}

/**
 * La lectura y la acción sobre el grupo con más incidentes viejos.
 * @param {object[]} grupos - los grupos, primero el que tiene más viejos.
 * @param {number} viejos - los incidentes de más de 30 días.
 * @param {object} estado - estado de la URL.
 * @returns {{lectura: string, consejo: string}} los 2 textos; la acción puede ir vacía.
 */
function leerGrupos(grupos, viejos, estado) {
  if (!viejos) {
    return {
      lectura: grupos.length ? "Ningún incidente abierto pasa de 30 días" : "Sin incidentes abiertos",
      consejo: "",
    };
  }
  const [{ grupo }] = grupos;
  const propios = contarViejos(grupos[0]);
  const casos = propios === 1 ? "el caso" : `los ${entero(propios)} casos`;
  let cuantos = `${porcentaje(propios, viejos)} de los incidentes`;
  if (viejos === 1) {
    cuantos = "el único incidente";
  } else if (propios === viejos) {
    cuantos = "todos los incidentes";
  }
  const cierre = cerrarLectura(grupo, viejos, estado);
  // Con un grupo elegido la acción es corta: la lectura de encima ya dice que son los de más de 30 días.
  const esos = propios === 1 ? "ese caso" : `esos ${entero(propios)} casos`;
  if (grupo === SIN_GRUPO) {
    return {
      lectura: `Sin grupo a cargo ${propios === 1 ? "está" : "están"} ${cuantos} de más de 30 días${cierre}`,
      consejo: `Asignar un grupo a ${casos} de más de 30 días`,
    };
  }
  return {
    lectura: `El ${nombrar(grupo)} tiene ${cuantos} de más de 30 días${cierre}`,
    consejo: estado.grupo
      ? `Revisar con el ${nombrar(grupo)} ${esos}`
      : `Revisar ${casos} de más de 30 días del ${nombrar(grupo)}`,
  };
}

/**
 * Con un grupo elegido, de quiénes son los incidentes que cuenta la lectura: el filtro es el grupo final y la tabla va
 * por grupo a cargo.
 * @param {string} primero - el primer grupo de la tabla.
 * @param {number} viejos - los incidentes de más de 30 días.
 * @param {object} estado - estado de la URL.
 * @returns {string} el cierre de la lectura, o vacío sin grupo elegido.
 */
function cerrarLectura(primero, viejos, estado) {
  if (!estado.grupo) {
    return "";
  }
  const verbo = viejos === 1 ? "quedó" : "quedaron";
  if (estado.grupo === SIN_GRUPO) {
    return ` que ${verbo} sin grupo`;
  }
  return primero === estado.grupo ? ` que ${verbo} en él` : ` que ${verbo} en el ${nombrar(estado.grupo)}`;
}

/**
 * El subtítulo del reparto por grupo a cargo.
 * @param {object} estado - estado de la URL.
 * @returns {string} el subtítulo; con un grupo elegido, dice de qué incidentes es la tabla.
 */
function subtitularGrupos(estado) {
  if (!estado.grupo) {
    return "El grupo que tenía cada incidente ese día, con los colores de arriba";
  }
  const destino = estado.grupo === SIN_GRUPO ? "sin grupo" : `en el ${nombrar(estado.grupo)}`;
  return `De los incidentes que quedaron ${destino}, el grupo que tenía cada uno ese día, con los colores de arriba`;
}

/**
 * El panel en foco: el backlog de cada grupo a cargo, partido por antigüedad.
 * @param {object[]} grupos - los grupos, primero el que tiene más viejos.
 * @param {number} viejos - los incidentes de más de 30 días.
 * @param {object} estado - estado de la URL.
 * @returns {string} el marcado.
 */
function dibujarGrupos(grupos, viejos, estado) {
  const filas = grupos.slice(0, FILAS_GRUPOS).map(({ grupo, tramos }) => ({ nombre: nombrar(grupo), tramos }));
  const resto = grupos.slice(FILAS_GRUPOS);
  // El resto junta decenas de grupos: su barra no entra en la escala de los demás.
  const mayor = Math.max(...filas.map(({ tramos }) => sumar(tramos)), 1);
  if (resto.length) {
    filas.push({
      nombre: resto.length === 1 ? "Otro grupo" : `Otros ${resto.length} grupos`,
      tramos: TRAMOS.map((_, indice) => sumar(resto.map(({ tramos }) => tramos[indice]))),
      esResto: true,
    });
  }
  const renglones = filas
    .map(({ nombre, tramos, esResto }) => {
      const total = sumar(tramos);
      // Los más viejos van primero para compararlos desde la misma línea de base.
      const partes = [...tramos]
        .map((cantidad, indice) => ({ cantidad, clase: TRAMOS[indice].clase }))
        .reverse()
        .map(({ cantidad, clase }) =>
          cantidad ? `<i class="edad-${clase}" style="width:${((100 * cantidad) / mayor).toFixed(2)}%"></i>` : "",
        )
        .join("");
      return (
        `<div class="fila-backlog"><span>${escapar(nombre)}</span><span class="riel-edades">${esResto ? "" : partes}</span>` +
        `<span class="num">${entero(total)}</span><b class="num">${entero(contarViejos({ tramos }))}</b>` +
        `<span class="num">${porcentaje(contarViejos({ tramos }), total)}</span></div>`
      );
    })
    .join("");
  const cabeza = filas.length
    ? `<div class="cabeza-backlog"><i></i><i></i><span>Abiertos</span><span>Más de 30 días</span><span>% de sus abiertos</span></div>`
    : "";
  const { lectura, consejo } = leerGrupos(grupos, viejos, estado);
  return caja(
    ZONAS.grupos,
    `<h2>Backlog por grupo a cargo</h2><p class="sub">${escapar(subtitularGrupos(estado))}</p>${cabeza}${renglones}` +
      `<div class="cierre-panel junto"><p class="lectura texto-backlog" data-prosa>${escapar(lectura)}</p>` +
      `${consejo ? accion(consejo, "texto-backlog") : ""}</div>`,
    "superficie panel",
  );
}

/**
 * Los abiertos y los resueltos de cada semana, a los 2 lados de su fecha.
 * @param {object[]} flujo - las semanas del período.
 * @returns {string} el marcado.
 */
function dibujarFlujo(flujo) {
  const mayor = Math.max(...flujo.flatMap(({ abiertos, resueltos }) => [abiertos, resueltos]), 1);
  const suben = flujo.filter(({ abiertos, resueltos }) => abiertos > resueltos).length;
  const lectura = suben
    ? `En ${suben} de ${flujo.length} semanas entraron más de los que se resolvieron`
    : "En ninguna semana entraron más de los que se resolvieron";
  const filas = flujo
    .map(({ desde, hasta, abiertos, resueltos }) => {
      const clase = abiertos > resueltos ? "foco" : "contexto";
      return (
        `<div class="fila-flujo"><b class="num">${entero(abiertos)}</b><span class="invertida">${barra(abiertos / mayor, clase)}</span>` +
        `<span class="semana">${escribirSemana({ desde, hasta })}</span>${barra(resueltos / mayor, "tenue")}<span class="num">${entero(resueltos)}</span></div>`
      );
    })
    .join("");
  return caja(
    ZONAS.flujo,
    `<h2>Abiertos y resueltos por semana</h2><p class="sub lectura-flujo" data-prosa>${lectura}</p>` +
      `<div class="cabeza-flujo"><span>Abiertos</span><span>Resueltos</span></div>` +
      `<div class="semanas-flujo">${filas}</div><p class="clave nota-flujo"><i class="edad-viejo"></i>Semanas en que el backlog subió</p>`,
    "superficie panel",
  );
}

/**
 * Dibuja la página.
 * @param {object} corte - cifras del estado.
 * @param {object} estado - estado de la URL.
 * @returns {{titular: string, contenido: string}} el titular y el marcado.
 */
export function dibujarBacklogs(corte, estado) {
  const { grupos, viejosPrevio } = corte.antiguedad;
  const tramos = TRAMOS.map((_, indice) => sumar(grupos.map((grupo) => grupo.tramos[indice])));
  const viejos = contarViejos({ tramos });
  return {
    titular: titular(sumar(tramos), viejos, estado),
    contenido:
      dibujarAntiguedad(tramos, viejosPrevio, estado) +
      dibujarGrupos(grupos, viejos, estado) +
      dibujarFlujo(corte.flujo),
  };
}
