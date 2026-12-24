// Propósito : dibuja Tiempo de espera: las horas por grupo a cargo, las esperas del usuario por duración con su
//             acción, el tiempo medio por fase y el motivo de la espera.
// Entradas  : las cifras del estado elegido en datos.json.
// Salidas   : el titular y el marcado de la página.

import {
  ACCION_USUARIO,
  ESPERA_DE_USUARIO,
  MAXIMO_TITULAR,
  SIN_GRUPO,
  accion,
  barra,
  caja,
  complementar,
  entero,
  escapar,
  formatear,
  horas,
  leerEspera,
  leerFases,
  nombrar,
  porcentaje,
  titularBloque,
  ubicarFinal,
} from "./comun.js";

const FILAS_RANKING = 10;
const PRIMEROS = 3;
const TRAMOS = ["Hasta 1 día", "De 1 a 3 días", "De 3 a 5 días", "Más de 5 días"];
const MOTIVOS = {
  [ESPERA_DE_USUARIO]: "Respuesta del usuario",
  "Awaiting Problem": "Solución de un problema",
  "Awaiting Vendor": "Respuesta del proveedor",
  "Awaiting Evidence": "Entrega de evidencia",
};
const ZONAS = {
  ranking: { x: 112, y: 128, w: 1096, h: 620 },
  duraciones: { x: 1220, y: 128, w: 676, h: 620 },
  fases: { x: 112, y: 760, w: 1096, h: 284 },
  motivos: { x: 1220, y: 760, w: 676, h: 284 },
};

/**
 * El titular con un grupo elegido: cuánto esperaron sus incidentes y qué parte fue por el usuario.
 * @param {{total: number, usuario: number}} espera - las horas.
 * @param {object} estado - estado de la URL.
 * @returns {string} el titular.
 */
function titularGrupo({ total, usuario }, estado) {
  const parte = porcentaje(usuario, total);
  let cola = parte;
  if (usuario === total) {
    cola = "todas";
  } else if (parte === "100 %") {
    cola = "casi todas";
  }
  return `Los incidentes${complementar(estado)} esperaron ${formatear(total)} horas, ${cola} por respuesta del usuario`;
}

/**
 * El titular de la página: quién tuvo más horas de espera a cargo.
 * @param {object} corte - cifras del estado.
 * @param {object} estado - estado de la URL.
 * @returns {string} el titular, sin su segunda parte si pasa del máximo.
 */
function titular(corte, estado) {
  const espera = leerEspera(corte);
  const complemento = complementar(estado);
  if (!espera.total) {
    return `Los incidentes${complemento} no tuvieron horas de espera`;
  }
  if (estado.grupo) {
    return titularGrupo(espera, estado);
  }
  const [mayor] = corte.espera.grupos;
  const cifra = formatear(mayor.horas);
  const inicio = complemento ? `En${complemento.slice(3)}, el` : "El";
  const [base, cola] =
    mayor.grupo === SIN_GRUPO
      ? [`Sin grupo a cargo, los incidentes${complemento} esperaron ${cifra} horas`, ", más que con cualquier grupo"]
      : [`${inicio} ${nombrar(mayor.grupo)} sumó ${cifra} horas de espera`, ", más que ningún otro grupo"];
  return (base + cola).length <= MAXIMO_TITULAR ? base + cola : base;
}

/**
 * El subtítulo del ranking: cuánto suman los primeros o en cuántos grupos está la espera.
 * @param {object[]} grupos - la espera por grupo a cargo, de mayor a menor.
 * @param {number} total - las horas de espera.
 * @param {object} estado - estado de la URL.
 * @returns {string} el texto; con un grupo elegido dice de qué incidentes es la espera.
 */
function leerRanking(grupos, total, estado) {
  if (!grupos.length) {
    return "Sin horas de espera";
  }
  // La tabla va por grupo a cargo y el filtro es el grupo final: con un grupo elegido se dice.
  const deQuienes = estado.grupo ? ` de los incidentes${ubicarFinal(estado.grupo)}` : "";
  if (grupos.length <= PRIMEROS) {
    const cuantos = grupos.length === 1 ? "un grupo" : `${grupos.length} grupos`;
    return `Toda la espera${deQuienes} ocurrió en ${cuantos}`;
  }
  const suma = grupos.slice(0, PRIMEROS).reduce((horasGrupo, grupo) => horasGrupo + grupo.horas, 0);
  return `Los ${PRIMEROS} primeros suman ${porcentaje(suma, total)} de la espera${deQuienes}`;
}

/**
 * Las filas del ranking: los 10 primeros y, en una sola, los demás.
 * @param {object[]} grupos - la espera por grupo a cargo, de mayor a menor.
 * @returns {{nombre: string, horas: number, horasACargo: number}[]} las filas.
 */
function resumirGrupos(grupos) {
  const filas = grupos.slice(0, FILAS_RANKING).map((grupo) => ({ ...grupo, nombre: nombrar(grupo.grupo) }));
  const resto = grupos.slice(FILAS_RANKING);
  if (resto.length) {
    const sumar = (columna) => resto.reduce((suma, grupo) => suma + grupo[columna], 0);
    filas.push({
      nombre: resto.length === 1 ? "Otro grupo" : `Otros ${resto.length} grupos`,
      horas: sumar("horas"),
      horasACargo: sumar("horasACargo"),
    });
  }
  return filas;
}

/**
 * El color de una fila del ranking: los primeros en foco y la suma de los demás, tenue, porque no es un grupo.
 * @param {number} indice - la posición de la fila.
 * @returns {string} la clase de la barra.
 */
function elegirClase(indice) {
  if (indice < PRIMEROS) {
    return "foco";
  }
  return indice < FILAS_RANKING ? "contexto" : "tenue";
}

/**
 * El panel en foco: las horas de espera de cada grupo a cargo.
 * @param {object} corte - cifras del estado.
 * @param {object} estado - estado de la URL.
 * @returns {string} el marcado.
 */
function dibujarRanking({ espera }, estado) {
  const total = espera.motivos.reduce((suma, motivo) => suma + motivo.horas, 0);
  const filas = resumirGrupos(espera.grupos);
  const mayor = Math.max(...filas.map((fila) => fila.horas), 1);
  const renglones = filas
    .map(
      (fila, indice) =>
        `<div class="fila-ranking"><span>${escapar(fila.nombre)}</span>${barra(fila.horas / mayor, elegirClase(indice))}` +
        `<b class="num">${horas(fila.horas)}</b><span class="num">${porcentaje(fila.horas, total)}</span>` +
        `<span class="num">${porcentaje(fila.horas, fila.horasACargo)}</span></div>`,
    )
    .join("");
  const cabeza = filas.length
    ? `<div class="cabeza-ranking"><i></i><i></i><span>Horas</span><span>% de la espera</span><span>% de su tiempo</span></div>`
    : "";
  return caja(
    ZONAS.ranking,
    `<h2>${escapar(titularBloque("Horas de espera por grupo a cargo", estado))}</h2>` +
      `<p class="sub lectura-ranking" data-prosa>${leerRanking(espera.grupos, total, estado)}</p>${cabeza}${renglones}`,
    "superficie panel",
  );
}

/**
 * La lectura y la acción sobre las esperas de más de 5 días.
 * @param {object} espera - la espera del estado.
 * @returns {string} el marcado.
 */
function dibujarTope(espera) {
  if (!espera.duraciones[TRAMOS.length - 1].esperas) {
    return `<p class="lectura texto-tope" data-prosa>Ninguna espera pasó de 5 días</p>`;
  }
  return (
    `<p class="lectura texto-tope" data-prosa>Con un tope de 5 días se evitarían hasta ${formatear(espera.horasSobreTope)} horas</p>` +
    accion(ACCION_USUARIO, "texto-tope")
  );
}

/**
 * Las esperas por respuesta del usuario según cuánto duraron: pocas esperas largas explican casi todas las horas.
 * @param {object} corte - cifras del estado.
 * @returns {string} el marcado.
 */
function dibujarDuraciones(corte) {
  const { espera } = corte;
  const { usuario } = leerEspera(corte);
  let cuerpo = `<p class="lectura texto-tope" data-prosa>Sin esperas por respuesta del usuario</p>`;
  if (usuario) {
    const total = espera.duraciones.reduce((suma, tramo) => suma + tramo.esperas, 0);
    const filas = espera.duraciones
      .map((tramo, indice) => {
        const clase = indice === TRAMOS.length - 1 ? "foco" : "contexto";
        return (
          `<div class="fila-duracion"><span>${TRAMOS[indice]}</span><span class="num">${entero(tramo.esperas)}</span>` +
          `<span class="par">${barra(tramo.esperas / total, "contexto")}<b class="num">${porcentaje(tramo.esperas, total)}</b></span>` +
          `<span class="par">${barra(tramo.horas / usuario, clase)}<b class="num">${porcentaje(tramo.horas, usuario)}</b></span></div>`
        );
      })
      .join("");
    cuerpo =
      `<div class="cabeza-duracion"><i></i><span>Esperas</span><span>% de las esperas</span><span>% de las horas</span></div>` +
      `${filas}<div class="cierre-panel">${dibujarTope(espera)}</div>`;
  }
  return caja(
    ZONAS.duraciones,
    `<h2>Esperas de usuarios por duración</h2><p class="sub">Desde que se le pide información hasta que el caso continúa</p>${cuerpo}`,
    "superficie panel",
  );
}

/**
 * El tiempo medio de resolución partido en sus fases, en una sola barra.
 * @param {object} corte - cifras del estado.
 * @returns {string} el marcado.
 */
function dibujarFases(corte) {
  const fases = leerFases(corte);
  const tramos = fases
    .filter(({ valor }) => valor > 0)
    .map(({ clase, valor }) => `<i class="fase-${clase}" style="flex-grow:${valor}"></i>`)
    .join("");
  const celdas = fases
    .map(
      ({ nombre, clase, media, parte }) =>
        `<div class="fila-fase"><span class="clave"><i class="fase-${clase}"></i>${nombre}</span><b class="num">${media}</b><span class="num">${parte}</span></div>`,
    )
    .join("");
  return caja(
    ZONAS.fases,
    `<h2>Tiempo medio por fase</h2><p class="sub promedio-fases">Promedio por incidente: ${horas(corte.tiempo.horas / corte.resueltos)}</p>` +
      `<div class="barra-fases">${tramos}</div><div class="celdas-fases">${celdas}</div>`,
    "superficie panel",
  );
}

/**
 * Las horas de espera según lo que se esperaba.
 * @param {object} corte - cifras del estado.
 * @returns {string} el marcado.
 */
function dibujarMotivos(corte) {
  const { motivos } = corte.espera;
  const { total } = leerEspera(corte);
  const filas = motivos
    .map(
      ({ estado, horas: valor }, indice) =>
        `<div class="fila-motivo"><span>${MOTIVOS[estado]}</span>${barra(valor / total, indice ? "contexto" : "foco")}` +
        `<b class="num">${horas(valor)}</b><span class="num">${porcentaje(valor, total)}</span></div>`,
    )
    .join("");
  return caja(
    ZONAS.motivos,
    `<h2>Motivo de la espera</h2><p class="sub">${motivos.length ? "Horas y parte del total" : "Sin horas de espera"}</p>${filas}`,
    "superficie panel",
  );
}

/**
 * Dibuja la página.
 * @param {object} corte - cifras del estado.
 * @param {object} estado - estado de la URL.
 * @returns {{titular: string, contenido: string}} el titular y el marcado.
 */
export function dibujarEspera(corte, estado) {
  return {
    titular: titular(corte, estado),
    contenido: dibujarRanking(corte, estado) + dibujarDuraciones(corte) + dibujarFases(corte) + dibujarMotivos(corte),
  };
}
