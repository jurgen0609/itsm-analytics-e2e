// Propósito : dibuja Confianza de la información para quien usa el reporte: qué tan completo está cada tema, qué
//             registros quedaron fuera y qué corregir en el sistema de origen.
// Entradas  : el bloque «confianza» de datos.json; la página no tiene filtros.
// Salidas   : el titular y el marcado de la página.

import { accion, barra, caja, entero, porcentaje } from "./comun.js";

const TODO = "100 %";
const CASI_TODO = "> 99.9 %";
const ESTADOS = {
  orden: { nombre: "En orden", clase: "bien", trazo: "M5 12.5l4.5 4.5L19 7.5" },
  cuidado: { nombre: "Usar con cuidado", clase: "aviso", trazo: "M12 4v10M12 19v.5" },
  falta: { nombre: "No disponible", clase: "neutro", trazo: "M5 12h14" },
};
const ZONAS = {
  temas: { x: 112, y: 128, w: 1784, h: 580 },
  excluidos: { x: 112, y: 720, w: 586, h: 324 },
  correcciones: { x: 710, y: 720, w: 1186, h: 324 },
};

/**
 * Escribe una cobertura sin mostrar 100 % si falta algo.
 * @param {number} parte - lo que está completo.
 * @param {number} total - el total.
 * @returns {string} el porcentaje, o «> 99.9 %» si redondea a 100 sin llegar.
 */
function cubrir(parte, total) {
  const texto = porcentaje(parte, total);
  return parte < total && texto === TODO ? CASI_TODO : texto;
}

/**
 * Los temas de la tabla, del más completo al que falta.
 * @param {object} datos - el bloque «confianza».
 * @returns {object[]} por tema, su estado, lo completo, su total y su efecto.
 */
function listarTemas(datos) {
  const excluidos = datos.repetidos + datos.estadoInexistente;
  const { resueltos } = datos;
  return [
    {
      nombre: "Días con registros",
      estado: ESTADOS.orden,
      completo: datos.diasConRegistros,
      total: datos.dias,
      efecto: "Sin días faltantes",
    },
    {
      nombre: "Registros válidos",
      estado: ESTADOS.orden,
      completo: datos.registrosValidos,
      total: datos.registrosValidos + excluidos,
      efecto: `${entero(excluidos)} quedan fuera`,
    },
    {
      nombre: "Fecha de resolución",
      estado: ESTADOS.orden,
      completo: resueltos - datos.fechasDelHistorial,
      total: resueltos,
      efecto: `${entero(datos.fechasDelHistorial)} fechas se tomaron del historial`,
    },
    {
      nombre: "Grupo asignado",
      estado: ESTADOS.cuidado,
      completo: resueltos - datos.sinGrupo,
      total: resueltos,
      efecto: `${entero(datos.sinGrupo)} incidentes no tienen grupo`,
    },
    {
      nombre: "Historial completo",
      estado: ESTADOS.cuidado,
      completo: resueltos - datos.conHuecos,
      total: resueltos,
      efecto: "Los tiempos por fase son aproximados",
    },
    {
      nombre: "Plazo de SLA",
      estado: ESTADOS.falta,
      completo: 0,
      total: resueltos,
      efecto: "El sistema solo dice si se cumplió",
    },
  ];
}

/**
 * La tabla en foco: qué tan completo está cada tema y qué efecto tiene en el reporte.
 * @param {object[]} temas - los temas.
 * @returns {string} el marcado.
 */
function dibujarTemas(temas) {
  const filas = temas
    .map(
      ({ nombre, estado, completo, total, efecto }) =>
        `<div class="fila-tema"><b>${nombre}</b><span><span class="chip ${estado.clase}">` +
        `<svg class="marca-estado" viewBox="0 0 24 24" aria-hidden="true"><path d="${estado.trazo}"/></svg>${estado.nombre}</span></span>` +
        `${barra(completo / total, estado === ESTADOS.cuidado ? "foco" : "contexto")}<b class="num">${cubrir(completo, total)}</b>` +
        `<span data-prosa>${efecto}</span></div>`,
    )
    .join("");
  return caja(
    ZONAS.temas,
    `<h2>Estado por tema</h2><p class="sub">Qué parte de la información está completa</p>` +
      `<div class="cabeza-tema"><span>Tema</span><span>Estado</span><span class="ancha derecha">Completo</span><span>Efecto en el reporte</span></div>${filas}`,
    "superficie panel",
  );
}

/**
 * Los registros que quedaron fuera, con su motivo.
 * @param {object} datos - el bloque «confianza».
 * @returns {string} el marcado.
 */
function dibujarExcluidos({ repetidos, estadoInexistente, registrosValidos }) {
  const excluidos = repetidos + estadoInexistente;
  const fila = (motivo, cantidad) =>
    `<div class="fila-excluido"><span>${motivo}</span><b class="num">${entero(cantidad)}</b></div>`;
  return caja(
    ZONAS.excluidos,
    `<h2>Registros excluidos</h2><p class="cifra num">${entero(excluidos)}</p>` +
      `<p class="detalle total-excluidos">de ${entero(registrosValidos + excluidos)} registros</p>` +
      `<div class="filas-excluido">${fila("Registro repetido", repetidos)}${fila("Estado que no existe", estadoInexistente)}</div>`,
    "superficie panel",
  );
}

/**
 * Qué corregir en el sistema de origen, primero lo que afecta a más incidentes.
 * @param {object} datos - el bloque «confianza».
 * @returns {string} el marcado.
 */
function dibujarCorrecciones({ conHuecos, sinGrupo, fechasDelHistorial, resueltos }) {
  const filas = [
    ["Registrar cada cambio de estado", conHuecos],
    ["Asignar un grupo al abrir", sinGrupo],
    ["Llenar la fecha al resolver", fechasDelHistorial],
  ]
    .map(
      ([texto, cantidad]) =>
        `<div class="fila-correccion">${accion(texto)}${barra(cantidad / resueltos, "foco")}` +
        `<b class="num">${entero(cantidad)}</b><span class="num">${porcentaje(cantidad, resueltos)}</span></div>`,
    )
    .join("");
  return caja(
    ZONAS.correcciones,
    `<h2>Correcciones en el sistema de origen</h2>` +
      `<div class="cabeza-correccion"><i></i><i></i><span>Incidentes</span><span>% de los resueltos</span></div>${filas}`,
    "superficie panel",
  );
}

/**
 * Dibuja la página.
 * @param {object} datos - el bloque «confianza».
 * @returns {{titular: string, contenido: string}} el titular y el marcado.
 */
export function dibujarConfianza(datos) {
  return {
    titular: "Los 3 meses están completos, aunque los tiempos por fase son aproximados",
    contenido: dibujarTemas(listarTemas(datos)) + dibujarExcluidos(datos) + dibujarCorrecciones(datos),
  };
}
