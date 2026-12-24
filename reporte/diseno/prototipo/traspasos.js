// Propósito : dibuja Traspasos entre grupos: el cumplimiento de SLA según cuántas veces cambió de grupo el incidente,
//             los pares de grupos que más se pasan casos con su acción y 3 cifras de contexto.
// Entradas  : las cifras del estado elegido en datos.json.
// Salidas   : el titular y el marcado de la página.

import {
  MAXIMO_TITULAR,
  SIN_CASOS,
  accion,
  barra,
  caja,
  complementar,
  entero,
  escapar,
  escribirMinimo,
  horas,
  nombrar,
  nombrarDueno,
  porcentaje,
  titularBloque,
  ubicarFinal,
} from "./comun.js";

const COLUMNAS = ["Sin cambios", "1 cambio", "2 cambios", "3 cambios", "4 o más"];
const ALTO_COLUMNA = 380;
const MINIMO_CASOS = 10;
const ACCION_RUTA = "Acordar qué casos atiende cada uno";
const ZONAS = {
  cambios: { x: 112, y: 128, w: 1096, h: 700 },
  indicadores: { x: 112, y: 840, w: 1096, h: 204 },
  rutas: { x: 1220, y: 128, w: 676, h: 916 },
};

/**
 * El titular de la página: el cumplimiento sin cambios de grupo y con ellos.
 * @param {object} corte - cifras del estado.
 * @param {object} estado - estado de la URL.
 * @returns {string} el titular.
 */
function titular(corte, estado) {
  const [sinCambios] = corte.cambios.columnas;
  const conCambios = { enSla: corte.enSla - sinCambios.enSla, resueltos: corte.resueltos - sinCambios.resueltos };
  const medir = ({ enSla, resueltos }) => porcentaje(enSla, resueltos);
  if (!conCambios.resueltos) {
    return `Ningún incidente${complementar(estado)} cambió de grupo`;
  }
  if (!sinCambios.resueltos) {
    return `Todos los incidentes${complementar(estado)} cambiaron de grupo y ${medir(conCambios)} cumplió el SLA`;
  }
  const [sin, con] = [medir(sinCambios), medir(conCambios)];
  const inicio = `El cumplimiento${nombrarDueno(estado)}`;
  if (sin === con) {
    return `${inicio} es de ${sin} con o sin cambios de grupo`;
  }
  const verbo = conCambios.enSla / conCambios.resueltos < sinCambios.enSla / sinCambios.resueltos ? "cae" : "sube";
  const completo = `${inicio} ${verbo} de ${sin} sin cambios de grupo a ${con} con al menos uno`;
  return completo.length <= MAXIMO_TITULAR ? completo : `${inicio} ${verbo} de ${sin} a ${con} con cambios de grupo`;
}

/**
 * El panel en foco: una columna por cantidad de cambios, con sus casos y su tiempo.
 * @param {object} corte - cifras del estado.
 * @param {object} estado - estado de la URL.
 * @returns {string} el marcado.
 */
function dibujarCambios({ cambios }, estado) {
  const columnas = cambios.columnas
    .map(({ resueltos, enSla, mediana }, indice) => {
      const alto = resueltos ? Math.round((ALTO_COLUMNA * enSla) / resueltos) : 0;
      return (
        `<div class="columna-cambios"><b class="num">${resueltos ? porcentaje(enSla, resueltos) : SIN_CASOS}</b>` +
        `<div class="torre"><i class="${indice ? "foco" : "contexto"}" style="height:${alto}px"></i></div>` +
        `<span class="nombre-columna">${COLUMNAS[indice]}</span><span class="num">${entero(resueltos)}</span>` +
        `<span class="num">${resueltos ? horas(mediana) : ""}</span></div>`
      );
    })
    .join("");
  return caja(
    ZONAS.cambios,
    `<h2>${escapar(titularBloque("Cumplimiento de SLA por cambios de grupo", estado))}</h2>` +
      `<p class="sub">Parte de los incidentes que se resolvió a tiempo, según cuántas veces cambiaron de grupo</p>` +
      `<div class="columnas-cambios"><div class="nombres-cambios"><span>A tiempo</span><i></i><span></span><span>Incidentes</span><span>La mitad tardó menos de</span></div>${columnas}</div>`,
    "superficie panel",
  );
}

/**
 * Las 3 cifras de contexto.
 * @param {object} corte - cifras del estado.
 * @returns {string} el marcado.
 */
function dibujarIndicadores({ cambios, resueltos, reabiertos }) {
  const conCambio = resueltos - cambios.columnas[0].resueltos;
  const indicadores = [
    {
      nombre: "Incidentes con cambio de grupo",
      cifra: entero(conCambio),
      detalle: `${porcentaje(conCambio, resueltos)} de los resueltos`,
    },
    {
      nombre: "Cambios de grupo por incidente",
      cifra: cambios.total ? escribirMinimo(cambios.total / resueltos) : "0",
      detalle: `${entero(cambios.total)} en total`,
    },
    {
      nombre: "Incidentes reabiertos",
      cifra: entero(reabiertos),
      detalle: `${porcentaje(reabiertos, resueltos)} de los resueltos`,
    },
  ];
  const celdas = indicadores
    .map(
      ({ nombre, cifra, detalle }) =>
        `<div class="indicador-traspaso"><p class="nombre-indicador">${nombre}</p><p class="cifra num">${cifra}</p>` +
        `<p class="detalle">${detalle}</p></div>`,
    )
    .join("");
  return caja(ZONAS.indicadores, `<div class="indicadores-traspaso">${celdas}</div>`, "superficie panel");
}

/**
 * La lectura y la acción sobre el par de grupos con más traspasos.
 * @param {{total: number, pares: object[]}} rutas - los traspasos del estado.
 * @returns {{lectura: string, consejo: string}} los 2 textos; la acción puede ir vacía.
 */
function leerRutas({ total, pares }) {
  if (!total) {
    return { lectura: "Sin traspasos entre grupos", consejo: "" };
  }
  const [{ origen, destino, ida, vuelta }] = pares;
  const numeros = [origen, destino]
    .map((grupo) => Number(grupo.split(" ")[1]))
    .sort((a, b) => a - b)
    .join(" y ");
  if (total === 1) {
    return { lectura: `Hubo 1 traspaso, entre los grupos ${numeros}`, consejo: "" };
  }
  return {
    lectura: `Los grupos ${numeros} suman ${porcentaje(ida + vuelta, total)} de los ${entero(total)} traspasos`,
    consejo: ida + vuelta >= MINIMO_CASOS ? ACCION_RUTA : "",
  };
}

/**
 * Los pares de grupos que más se pasan casos, con sus 2 sentidos.
 * @param {{total: number, pares: object[]}} rutas - los traspasos del estado.
 * @param {object} estado - estado de la URL.
 * @returns {string} el marcado.
 */
function dibujarRutas(rutas, estado) {
  // El filtro es el grupo final y los pares incluyen otros grupos: con un grupo elegido se dice.
  const subtitulo = estado.grupo
    ? `De los incidentes${ubicarFinal(estado.grupo)}, las veces que pasaron de un grupo a otro`
    : "Veces que un incidente pasó de un grupo a otro";
  const mayor = Math.max(...rutas.pares.map(({ ida }) => ida), 1);
  const filas = rutas.pares
    .map(({ origen, destino, ida, vuelta }, indice) => {
      const [desde, hacia] = [nombrar(origen), nombrar(destino)].map(escapar);
      const sentido = (de, a, cantidad) =>
        `<div class="sentido"><span>${de} a ${a}</span>${barra(cantidad / mayor, indice ? "contexto" : "foco")}<span class="num">${entero(cantidad)}</span></div>`;
      return (
        `<div class="fila-ruta"><div class="fila-titulo"><b>${desde} y ${hacia}</b><b class="num">${entero(ida + vuelta)}</b></div>` +
        `${sentido(desde, hacia, ida)}${sentido(hacia, desde, vuelta)}</div>`
      );
    })
    .join("");
  const { lectura, consejo } = leerRutas(rutas);
  return caja(
    ZONAS.rutas,
    `<h2>Traspasos entre pares de grupos</h2><p class="sub subtitulo-rutas">${escapar(subtitulo)}</p>${filas}` +
      `<div class="cierre-panel"><p class="lectura texto-ruta" data-prosa>${escapar(lectura)}</p>` +
      `${consejo ? accion(consejo, "texto-ruta") : ""}</div>`,
    "superficie panel",
  );
}

/**
 * Dibuja la página.
 * @param {object} corte - cifras del estado.
 * @param {object} estado - estado de la URL.
 * @returns {{titular: string, contenido: string}} el titular y el marcado.
 */
export function dibujarTraspasos(corte, estado) {
  return {
    titular: titular(corte, estado),
    contenido: dibujarCambios(corte, estado) + dibujarIndicadores(corte) + dibujarRutas(corte.rutas, estado),
  };
}
