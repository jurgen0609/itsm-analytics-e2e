// Propósito : dibuja la curva semanal de cumplimiento de SLA y, debajo y con el mismo eje de tiempo, el backlog
//             diario. Van en 2 franjas para no mezclar 2 escalas en un solo eje.
// Entradas  : las semanas y el backlog del estado elegido y las fechas de su período.
// Salidas   : el SVG, con el detalle de cada semana al pasar el mouse.

import { MESES, NOMBRES_MES, entero, escribirSemana, mayuscula, porcentaje } from "./comun.js";

const MEDIDA = { ancho: 1330, alto: 430 };
const EJE_X = { desde: 52, hasta: 1296 };
const FRANJA_SLA = { arriba: 34, abajo: 256 };
const FRANJA_BACKLOG = { arriba: 304, abajo: 398 };
const NIVELES = [0, 50, 100];
const RADIO_PUNTO = 4.5;
const BORDE_ROTULO = 200;
// El rótulo de la última semana pasa por encima de las vecinas que quedan bajo su texto.
const VECINAS_BAJO_ROTULO = 3;
const ALTO_ROTULO = 20;
// Un rótulo pegado al inicio no pisa el nombre de la franja de abajo.
const FIN_NOMBRE_FRANJA = 110;

/**
 * Arma la escala de tiempo: el centro de un día en el eje.
 * @param {number} cantidad - los días del período.
 * @returns {(posicion: number) => number} de la posición del día a su x.
 */
function escalarDias(cantidad) {
  const paso = (EJE_X.hasta - EJE_X.desde) / cantidad;
  return (posicion) => EJE_X.desde + (posicion + 0.5) * paso;
}

/**
 * La altura de un valor dentro de una franja.
 * @param {number} proporcion - de 0 a 1.
 * @param {{arriba: number, abajo: number}} franja - la franja.
 * @returns {number} la y.
 */
function subir(proporcion, franja) {
  return franja.abajo - proporcion * (franja.abajo - franja.arriba);
}

/**
 * Los puntos de la curva: uno por semana con incidentes resueltos.
 * @param {object[]} semanas - las semanas del estado.
 * @param {string[]} dias - las fechas del período.
 * @returns {object[]} cada semana con su posición y su cumplimiento.
 */
function ubicarSemanas(semanas, dias) {
  const x = escalarDias(dias.length);
  return semanas
    .filter(({ resueltos }) => resueltos)
    .map((semana) => ({
      ...semana,
      tasa: semana.enSla / semana.resueltos,
      x: x((dias.indexOf(semana.desde) + dias.indexOf(semana.hasta)) / 2),
      y: subir(semana.enSla / semana.resueltos, FRANJA_SLA),
    }));
}

/**
 * El rótulo de una semana, junto a su punto y hacia donde haya espacio.
 * @param {object} punto - la semana ubicada.
 * @param {number} y - la altura del texto.
 * @returns {string} el texto SVG.
 */
function rotularSemana(punto, y) {
  const cabeALaDerecha = punto.x < EJE_X.hasta - BORDE_ROTULO;
  const x = cabeALaDerecha ? Math.max(punto.x + 12, FIN_NOMBRE_FRANJA) : Math.min(punto.x + 12, EJE_X.hasta + 26);
  return (
    `<text class="rotulo rotulo-semana" x="${x.toFixed(1)}" y="${y.toFixed(1)}" text-anchor="${cabeALaDerecha ? "start" : "end"}">` +
    `${escribirSemana(punto)}: ${porcentaje(punto.enSla, punto.resueltos)}</text>`
  );
}

/**
 * La franja de cumplimiento: guías, curva, puntos y los rótulos de la semana más baja y la última.
 * @param {object[]} puntos - las semanas ubicadas.
 * @returns {string} el marcado.
 */
function dibujarSla(puntos) {
  const guias = NIVELES.map((nivel) => {
    const y = subir(nivel / 100, FRANJA_SLA);
    return (
      `<line class="guia" x1="${EJE_X.desde}" x2="${EJE_X.hasta}" y1="${y}" y2="${y}"/>` +
      `<text class="eje" x="${EJE_X.desde - 10}" y="${y + 4}" text-anchor="end">${nivel} %</text>`
    );
  }).join("");
  const linea = puntos.map(({ x, y }) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
  const ultimo = puntos[puntos.length - 1];
  const peor = puntos.reduce((bajo, punto) => (punto.tasa < bajo.tasa ? punto : bajo));
  const alturaUltimo = Math.min(...puntos.slice(-VECINAS_BAJO_ROTULO).map(({ y }) => y)) - 14;
  const marcas = puntos
    .map((punto) => {
      const esClave = punto === peor || punto === ultimo;
      const detalle = `${escribirSemana(punto)}: ${porcentaje(punto.enSla, punto.resueltos)}, ${entero(punto.enSla)} de ${entero(punto.resueltos)} a tiempo`;
      return (
        `<g class="punto-semana"><title>${detalle}</title><circle class="toque" cx="${punto.x.toFixed(1)}" cy="${punto.y.toFixed(1)}" r="18"/>` +
        `<circle class="${esClave ? "clave" : ""}" cx="${punto.x.toFixed(1)}" cy="${punto.y.toFixed(1)}" r="${esClave ? RADIO_PUNTO + 1.5 : RADIO_PUNTO}"/></g>`
      );
    })
    .join("");
  // Con todas las semanas iguales no hay una peor que señalar.
  const esPlana = puntos.every(({ tasa }) => tasa === peor.tasa);
  const rotulos =
    (esPlana || peor === ultimo ? "" : rotularSemana(peor, peor.y + ALTO_ROTULO)) + rotularSemana(ultimo, alturaUltimo);
  return `<g class="curva-sla">${guias}<polyline class="linea-sla" points="${linea}"/>${marcas}</g>${rotulos}`;
}

/**
 * La franja del backlog: el área y los rótulos del máximo y del último día.
 * @param {number[]} backlog - los abiertos de cada día.
 * @returns {string} el marcado.
 */
function dibujarBacklog(backlog) {
  const x = escalarDias(backlog.length);
  const maximo = Math.max(...backlog);
  const y = (cantidad) => subir(cantidad / (maximo || 1), FRANJA_BACKLOG);
  const borde = backlog.map((cantidad, dia) => `${x(dia).toFixed(1)},${y(cantidad).toFixed(1)}`);
  const ultimo = backlog.length - 1;
  const area = `${x(0).toFixed(1)},${FRANJA_BACKLOG.abajo} ${borde.join(" ")} ${x(ultimo).toFixed(1)},${FRANJA_BACKLOG.abajo}`;
  const rotular = (dia, ancla) =>
    `<circle class="punto-backlog" cx="${x(dia).toFixed(1)}" cy="${y(backlog[dia]).toFixed(1)}" r="3.5"/>` +
    `<text class="rotulo rotulo-backlog" x="${(x(dia) + (ancla === "end" ? 6 : 0)).toFixed(1)}" y="${(y(backlog[dia]) - 9).toFixed(1)}" text-anchor="${ancla}">${entero(backlog[dia])}</text>`;
  const diaMaximo = backlog.indexOf(maximo);
  const deMaximo = maximo === backlog[ultimo] ? "" : rotular(diaMaximo, "middle");
  return (
    `<polygon class="area-backlog" points="${area}"/><polyline class="linea-backlog" points="${borde.join(" ")}"/>` +
    `<line class="base" x1="${EJE_X.desde}" x2="${EJE_X.hasta}" y1="${FRANJA_BACKLOG.abajo}" y2="${FRANJA_BACKLOG.abajo}"/>` +
    deMaximo +
    rotular(ultimo, "end")
  );
}

/**
 * El eje de tiempo que comparten las 2 franjas: los meses o, con uno elegido, sus semanas.
 * @param {string[]} dias - las fechas del período.
 * @param {object[]} semanas - las semanas del período.
 * @param {string} mes - el mes elegido, o vacío.
 * @returns {string} el marcado.
 */
function dibujarTiempo(dias, semanas, mes) {
  const x = escalarDias(dias.length);
  const tramos = mes
    ? semanas.map((semana) => ({ ...semana, texto: escribirSemana(semana) }))
    : MESES.map((clave) => {
        const propios = dias.filter((dia) => dia.startsWith(clave));
        return { desde: propios[0], hasta: propios[propios.length - 1], texto: mayuscula(NOMBRES_MES[clave]) };
      });
  return tramos
    .map(({ desde, hasta, texto }, indice) => {
      const inicio = dias.indexOf(desde);
      const centro = x((inicio + dias.indexOf(hasta)) / 2).toFixed(1);
      const borde = x(inicio - 0.5).toFixed(1);
      const corte = indice
        ? `<line class="corte-mes" x1="${borde}" x2="${borde}" y1="${FRANJA_SLA.arriba}" y2="${FRANJA_BACKLOG.abajo}"/>`
        : "";
      return `${corte}<text class="eje" x="${centro}" y="${FRANJA_BACKLOG.abajo + 22}" text-anchor="middle">${texto}</text>`;
    })
    .join("");
}

/**
 * Dibuja las 2 franjas.
 * @param {object} corte - cifras del estado.
 * @param {string[]} dias - las fechas del período.
 * @param {string} mes - el mes elegido, o vacío.
 * @returns {string} el SVG.
 */
export function dibujarCurva(corte, dias, mes) {
  const nombre = (texto, franja) =>
    `<text class="nombre-franja" x="${EJE_X.desde}" y="${franja.arriba - 16}">${texto}</text>`;
  return (
    `<svg class="grafico-curva" width="${MEDIDA.ancho}" height="${MEDIDA.alto}" role="img" aria-label="Cumplimiento de SLA por semana y backlog por día">` +
    dibujarTiempo(dias, corte.semanas, mes) +
    nombre("Cumplimiento de SLA", FRANJA_SLA) +
    dibujarSla(ubicarSemanas(corte.semanas, dias)) +
    nombre("Backlog", FRANJA_BACKLOG) +
    dibujarBacklog(corte.backlog) +
    "</svg>"
  );
}
