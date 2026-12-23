// Propósito : arma los filtros de la fila bajo el titular como listas desplegables, «Más filtros» y la línea de
//             contexto con el período, la base y la unidad. En Power BI cada filtro es un slicer desplegable.
// Entradas  : las cajas de filtro de zonas.json, el estado de la URL y los valores de datos.json.
// Salidas   : el marcado de los campos, de la línea de contexto y, si se pidió con ?panel=, de la lista abierta.

import {
  ANIO,
  MESES,
  NOMBRES_MES,
  PANELES,
  SIN_GRUPO,
  caja,
  calcularCorte,
  enlace,
  escapar,
  escribirDia,
  mayuscula,
  nombrar,
} from "./comun.js";

const ALTO_OPCION = 32;
const SEPARACION = 12;
const ANCHO_MAS_FILTROS = 116;
const BORDE_DERECHO = 1896;
const PERIODO = "Marzo a mayo";
// Backlog cuenta lo abierto a una fecha; las demás páginas, lo resuelto en el período.
const PAGINA_BACKLOG = "p3";
// Todavía no filtran: sus cruces se sacan de gold en la reconstrucción.
const FILTROS_EXTRA = [
  ["Categoría", "Todas"],
  ["Canal", "Todos"],
];
const FLECHA = '<span class="flecha" aria-hidden="true"></span>';

/**
 * Los grupos en el orden en que se buscan: primero sin grupo y luego por número.
 * @param {string[]} grupos - los grupos de datos.json, por volumen.
 * @returns {string[]} los grupos ordenados.
 */
function ordenarGrupos(grupos) {
  const numero = (grupo) => (grupo === SIN_GRUPO ? 0 : Number(grupo.split(" ")[1]));
  return [...grupos].sort((a, b) => numero(a) - numero(b));
}

/**
 * El valor y las opciones de cada filtro.
 * @param {object} estado - estado de la URL.
 * @param {object} datos - datos.json.
 * @returns {Record<string, {valor: string, opciones: {texto: string, cambios: object, esActual: boolean}[]}>} un
 *   elemento por etiqueta.
 */
function armarOpciones(estado, datos) {
  const listar = (clave, todos, valores, escribir, limpia = {}) => ({
    valor: estado[clave] ? escribir(estado[clave]) : todos,
    opciones: ["", ...valores].map((valor) => ({
      texto: valor ? escribir(valor) : todos,
      cambios: { [clave]: valor, ...limpia },
      esActual: estado[clave] === valor,
    })),
  });
  return {
    Año: { valor: String(ANIO), opciones: [{ texto: String(ANIO), cambios: {}, esActual: true }] },
    Mes: listar("mes", PERIODO, MESES, (mes) => mayuscula(NOMBRES_MES[mes])),
    // El prototipo no cruza prioridad con grupo: elegir una quita el otro.
    Prioridad: listar("prioridad", "Todas", datos.prioridades, nombrar, { grupo: "" }),
    Grupo: listar("grupo", "Todos", ordenarGrupos(datos.grupos), nombrar, { prioridad: "" }),
  };
}

/**
 * La lista abierta de un filtro, con una capa transparente que la cierra al hacer clic fuera.
 * @param {{x: number, y: number, w: number, h: number}} campo - la caja del filtro.
 * @param {{alto: number, contenido: string}} lista - el alto y el marcado de lo que se abre.
 * @param {string} cierre - enlace que la cierra.
 * @returns {string} el marcado de la capa y la lista.
 */
function armarLista(campo, { alto, contenido }, cierre) {
  const zona = { x: campo.x, y: campo.y + campo.h + 6, w: Math.max(200, campo.w), h: alto + 12 };
  return (
    `<a class="capa-cierre" href="${cierre}" aria-label="Cerrar la lista"></a>` + caja(zona, contenido, "lista-filtro")
  );
}

/**
 * La línea de contexto: el período o el corte, la base y la unidad.
 * @param {string} mes - el mes elegido, o vacío.
 * @param {string} pagina - de p1 a p6.
 * @returns {string} el texto.
 */
function escribirContexto(mes, pagina) {
  if (pagina === PAGINA_BACKLOG) {
    return `Abiertos al cierre del ${escribirDia(calcularCorte(mes))} de ${ANIO}. Antigüedad en días calendario.`;
  }
  const periodo = mes ? `en ${NOMBRES_MES[mes]}` : "de marzo a mayo";
  return `Resueltos ${periodo} de ${ANIO}. SLA: dentro del plazo. Tiempos en horas calendario.`;
}

/**
 * Los filtros de la página y su línea de contexto.
 * @param {object[]} cajas - zonas.json[].filtros de la página.
 * @param {object} estado - estado de la URL.
 * @param {object} datos - datos.json.
 * @param {string} pagina - de p1 a p6.
 * @returns {string} el marcado de los campos, del contexto y de la lista abierta.
 */
export function armarFiltros(cajas, estado, datos, pagina) {
  if (!cajas.length) {
    return "";
  }
  const opciones = armarOpciones(estado, datos);
  const alternar = (clave) => enlace(estado, { panel: estado.panel === clave ? "" : clave }, pagina);
  const campos = cajas
    .map(({ etiqueta, slicer }) => {
      const { valor } = opciones[etiqueta];
      const marca = `<a class="campo" href="${alternar(PANELES[etiqueta])}"><span>${escapar(valor)}</span>${FLECHA}</a>`;
      return caja(slicer, marca);
    })
    .join("");
  const ultimo = cajas[cajas.length - 1].slicer;
  const mas = { x: ultimo.x + ultimo.w + SEPARACION, y: ultimo.y, w: ANCHO_MAS_FILTROS, h: ultimo.h };
  const inicioContexto = mas.x + mas.w + SEPARACION * 2;
  const zonaContexto = { x: inicioContexto, y: mas.y, w: BORDE_DERECHO - inicioContexto, h: mas.h };
  const cierre = enlace(estado, {}, pagina);
  const abierto = cajas.find(({ etiqueta }) => PANELES[etiqueta] === estado.panel);
  let lista = "";
  if (abierto) {
    const { opciones: filas } = opciones[abierto.etiqueta];
    const contenido = filas
      .map(
        ({ texto, cambios, esActual }) =>
          `<a class="opcion${esActual ? " elegido" : ""}" href="${enlace(estado, cambios, pagina)}">${escapar(texto)}</a>`,
      )
      .join("");
    lista = armarLista(abierto.slicer, { alto: filas.length * ALTO_OPCION, contenido }, cierre);
  } else if (estado.panel) {
    const contenido = FILTROS_EXTRA.map(
      ([nombre, valor]) => `<div class="campo-extra"><span>${nombre}</span><b>${valor}</b>${FLECHA}</div>`,
    ).join("");
    lista = armarLista({ ...mas, w: 240 }, { alto: FILTROS_EXTRA.length * 48, contenido }, cierre);
  }
  return (
    campos +
    caja(mas, `<a class="mas-filtros" href="${alternar(PANELES["Más filtros"])}">Más filtros${FLECHA}</a>`) +
    caja(zonaContexto, `<p class="contexto-filtros">${escapar(escribirContexto(estado.mes, pagina))}</p>`) +
    lista
  );
}
