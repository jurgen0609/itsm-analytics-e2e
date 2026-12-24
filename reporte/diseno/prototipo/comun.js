// Propósito : reúne lo que comparten las páginas del prototipo: el estado de la URL (mes, prioridad o grupo, lista
//             abierta y ayuda), la lectura de datos.json, el formato de cifras y las piezas de marcado.
// Entradas  : los parámetros de la URL, los estados de datos.json y los colores de los tokens del reporte.
// Salidas   : funciones puras que devuelven valores, textos o marcado.

// Las cifras usan coma de miles y punto decimal; el signo menos es U+2212.
const FORMATO = "en-US";
export const MENOS = "−";
// Un empate como 0.175 llega con error de punto flotante: redondear antes a 6 decimales lo deja en un solo lado.
const DECIMALES_ESTABLES = 6;
// Desde 100 el decimal no aporta: la cifra va entera.
const DESDE_SIN_DECIMALES = 100;
export const ANIO = 2016;
export const MESES = ["2016-03", "2016-04", "2016-05"];
export const NOMBRES_MES = { "2016-03": "marzo", "2016-04": "abril", "2016-05": "mayo" };
const CORTOS = { "03": "mar.", "04": "abr.", "05": "may." };
export const PRIORIDADES = {
  "1 - Critical": "crítica",
  "2 - High": "alta",
  "3 - Moderate": "moderada",
  "4 - Low": "baja",
};
export const SIN_GRUPO = "Sin grupo";
export const SIN_CASOS = "Sin casos";
export const MAXIMO_TITULAR = 90;
const ULTIMO_DIA = { "2016-03": 31, "2016-04": 30, "2016-05": 31 };
export const ESPERA_DE_USUARIO = "Awaiting User Info";
export const ACCION_USUARIO = "Recordar al usuario y cerrar a los 5 días sin respuesta";
export const ACCION_SIN_GRUPO = "Asignar un grupo al abrir el incidente";
// La lista abierta se pide con la clave del filtro; el chrome la nombra con su etiqueta.
export const PANELES = { Año: "anio", Mes: "mes", Prioridad: "prioridad", Grupo: "grupo", "Más filtros": "mas" };
const FILTROS = ["mes", "prioridad", "grupo", "panel", "ayuda"];
// Qué dice cada color sin depender de él: un visto si mejora y un signo de admiración si empeora.
const TRAZOS_ESTADO = { bien: "M5 12.5l4.5 4.5L19 7.5", falla: "M12 4v10M12 19v.5" };
const FASES = {
  Cola: { nombre: "En cola", clase: "cola" },
  Trabajo: { nombre: "En trabajo", clase: "trabajo" },
  Espera: { nombre: "En espera", clase: "espera" },
  "Resuelto antes de la resolución final": { nombre: "Resuelto y reabierto", clase: "reabierto" },
};

/**
 * Lee los colores del modo claro de un archivo de tokens DTCG.
 * @param {object} tokens - tokens.json del reporte.
 * @returns {Record<string, string>} el color de cada rol.
 */
export function leerColores(tokens) {
  return Object.fromEntries(Object.entries(tokens.color.claro).map(([rol, token]) => [rol, token.$value]));
}

// Estado en la URL

/**
 * Lee el estado de la URL y lo corrige contra los datos: lo que no existe queda sin elegir. Los datos no cruzan
 * prioridad con grupo, así que manda la prioridad.
 * @param {URLSearchParams} parametros - los parámetros de la página.
 * @param {object} datos - datos.json.
 * @returns {{mes: string, prioridad: string, grupo: string, panel: string, ayuda: string, caras: boolean}} el estado;
 *   cadena vacía en lo que no se eligió. Con caras, la tarjeta se ve por su reverso: sirve para capturarla.
 */
export function leerEstado(parametros, datos) {
  const elegir = (clave, validos) => {
    const pedido = parametros.get(clave) ?? "";
    return validos.includes(pedido) ? pedido : "";
  };
  const prioridad = elegir("prioridad", datos.prioridades);
  return {
    mes: elegir("mes", MESES),
    prioridad,
    grupo: prioridad ? "" : elegir("grupo", datos.grupos),
    panel: elegir("panel", Object.values(PANELES)),
    ayuda: elegir("ayuda", ["leer"]),
    caras: parametros.get("caras") === "1",
  };
}

/**
 * Las cifras del estado elegido.
 * @param {object} datos - datos.json.
 * @param {object} estado - estado de la URL.
 * @returns {object} el bloque de datos.json de ese período y filtro.
 */
export function leerCorte(datos, estado) {
  return datos.estados[`${estado.mes}|${estado.prioridad || estado.grupo}`];
}

/**
 * Arma el enlace a otro estado: el actual con los cambios pedidos, sin lo vacío.
 * @param {object} estado - el estado actual.
 * @param {object} cambios - filtros que cambian; cadena vacía para quitarlos.
 * @param {string} pagina - de p1 a p6.
 * @returns {string} el href relativo.
 */
export function enlace(estado, cambios, pagina) {
  const nuevo = { ...estado, panel: "", ayuda: "", ...cambios };
  const parametros = new URLSearchParams();
  for (const filtro of FILTROS) {
    if (nuevo[filtro]) {
      parametros.set(filtro, nuevo[filtro]);
    }
  }
  return `?${parametros.toString()}#${pagina}`;
}

// Formato de cifras

/**
 * El tamaño de una cifra ya escrita, sin su signo.
 * @param {string} texto - la cifra escrita.
 * @returns {number} su valor absoluto.
 */
function leerNumero(texto) {
  return Number(texto.replace(/[,−]/g, ""));
}

/**
 * Escribe un número con los decimales pedidos.
 * @param {number} valor - la cifra, sin signo.
 * @param {number} decimales - decimales a mostrar.
 * @returns {string} la cifra con coma de miles y punto decimal.
 */
function escribirNumero(valor, decimales) {
  return Number(valor.toFixed(DECIMALES_ESTABLES)).toLocaleString(FORMATO, {
    minimumFractionDigits: decimales,
    maximumFractionDigits: decimales,
  });
}

/**
 * Formatea una medida del reporte: un decimal si es menor que 100 y ninguno desde 100.
 * @param {number} valor - la cifra, sin signo.
 * @returns {string} la cifra; 99.96 se escribe «100».
 */
export function formatear(valor) {
  const conDecimal = escribirNumero(valor, 1);
  return leerNumero(conDecimal) < DESDE_SIN_DECIMALES ? conDecimal : escribirNumero(valor, 0);
}

/**
 * Formatea una medida positiva sin mostrarla como cero.
 * @param {number} valor - la cifra, mayor que cero.
 * @returns {string} la cifra, o «< 0.1» si redondea a cero; un «<» seguido de espacio es texto en HTML.
 */
export function escribirMinimo(valor) {
  const texto = formatear(valor);
  return leerNumero(texto) === 0 ? "< 0.1" : texto;
}

/**
 * Formatea un conteo, siempre entero.
 * @param {number} cantidad - el conteo.
 * @returns {string} el conteo con coma de miles.
 */
export function entero(cantidad) {
  return escribirNumero(cantidad, 0);
}

/**
 * Formatea una cantidad de horas con su unidad.
 * @param {number} valor - las horas.
 * @returns {string} el texto, como «92.7 h»; el cero va sin decimal.
 */
export function horas(valor) {
  return valor === 0 ? "0 h" : `${escribirMinimo(valor)} h`;
}

/**
 * Formatea una proporción como porcentaje.
 * @param {number} parte - la cantidad.
 * @param {number} total - el total, distinto de cero.
 * @returns {string} el texto, como «66.2 %»; el cero va sin decimal.
 */
export function porcentaje(parte, total) {
  return parte === 0 ? "0 %" : `${escribirMinimo((100 * parte) / total)} %`;
}

/**
 * La diferencia entre 2 porcentajes, en puntos y con su signo.
 * @param {number} delta - la diferencia.
 * @returns {string} el texto, o vacío si redondea a cero.
 */
export function puntos(delta) {
  const texto = formatear(Math.abs(delta));
  return leerNumero(texto) === 0 ? "" : `${delta > 0 ? "+" : MENOS}${texto} puntos`;
}

// Nombres

/**
 * El nombre con que se muestra un grupo o una prioridad.
 * @param {string} valor - el nombre en los datos.
 * @returns {string} «Grupo 70», «Sin grupo» o «Moderada».
 */
export function nombrar(valor) {
  return PRIORIDADES[valor] ? mayuscula(PRIORIDADES[valor]) : valor.replace("Group", "Grupo");
}

/**
 * Pone en mayúscula la primera letra.
 * @param {string} texto - el texto.
 * @returns {string} el texto con mayúscula inicial.
 */
export function mayuscula(texto) {
  return texto[0].toUpperCase() + texto.slice(1);
}

/**
 * Lo que el filtro agrega a «incidentes».
 * @param {object} estado - estado de la URL.
 * @returns {string} « del Grupo 70», « sin grupo», « de prioridad alta» o vacío.
 */
export function complementar(estado) {
  if (estado.grupo === SIN_GRUPO) {
    return " sin grupo";
  }
  if (estado.grupo) {
    return ` del ${nombrar(estado.grupo)}`;
  }
  return estado.prioridad ? ` de prioridad ${PRIORIDADES[estado.prioridad]}` : "";
}

/**
 * De quién es una cifra, para un titular.
 * @param {object} estado - estado de la URL.
 * @returns {string} « del Grupo 70», « de los incidentes sin grupo», « de la prioridad alta» o vacío.
 */
export function nombrarDueno(estado) {
  if (estado.prioridad) {
    return ` de la prioridad ${PRIORIDADES[estado.prioridad]}`;
  }
  return estado.grupo === SIN_GRUPO ? " de los incidentes sin grupo" : complementar(estado);
}

/**
 * Dónde quedaron los incidentes de un grupo elegido: el filtro es el grupo final.
 * @param {string} grupo - el grupo en los datos.
 * @returns {string} « que quedaron en el Grupo 9» o « que quedaron sin grupo».
 */
export function ubicarFinal(grupo) {
  return ` que quedaron ${grupo === SIN_GRUPO ? "sin grupo" : `en el ${nombrar(grupo)}`}`;
}

/**
 * Una prioridad como adjetivo de «incidentes», para acortar un titular.
 * @param {string} prioridad - la prioridad en los datos.
 * @returns {string} «críticos», «altos», «moderados» o «bajos».
 */
export function enPlural(prioridad) {
  return `${PRIORIDADES[prioridad].slice(0, -1)}os`;
}

/**
 * Suma a un título el filtro elegido.
 * @param {string} titulo - el título del bloque.
 * @param {object} estado - estado de la URL.
 * @returns {string} «Título: Grupo 70», o el título solo.
 */
export function titularBloque(titulo, estado) {
  if (estado.prioridad) {
    return `${titulo}: prioridad ${PRIORIDADES[estado.prioridad]}`;
  }
  return estado.grupo ? `${titulo}: ${nombrar(estado.grupo)}` : titulo;
}

/**
 * El mes anterior, si el período lo tiene.
 * @param {string} mes - el mes elegido, o vacío.
 * @returns {string} el mes, o vacío.
 */
export function mesPrevio(mes) {
  return MESES[MESES.indexOf(mes) - 1] ?? "";
}

/**
 * El último día del período, en que se cuenta el backlog.
 * @param {string} mes - el mes elegido, o vacío si son los 3.
 * @returns {string} la fecha ISO.
 */
export function calcularCorte(mes) {
  const cierre = mes || MESES[MESES.length - 1];
  return `${cierre}-${ULTIMO_DIA[cierre]}`;
}

/**
 * Escribe un día dentro de una frase.
 * @param {string} fecha - la fecha ISO.
 * @returns {string} el texto, como «5 de abril».
 */
export function escribirDia(fecha) {
  return `${Number(fecha.slice(8))} de ${NOMBRES_MES[fecha.slice(0, 7)]}`;
}

/**
 * Escribe los días de una semana.
 * @param {{desde: string, hasta: string}} semana - su primer y último día, en ISO.
 * @returns {string} «7 al 13 mar.», «28 mar. al 3 abr.» o «31 may.».
 */
export function escribirSemana({ desde, hasta }) {
  const corto = (fecha) => `${Number(fecha.slice(8))} ${CORTOS[fecha.slice(5, 7)]}`;
  if (desde === hasta) {
    return corto(desde);
  }
  const inicio = desde.slice(5, 7) === hasta.slice(5, 7) ? String(Number(desde.slice(8))) : corto(desde);
  return `${inicio} al ${corto(hasta)}`;
}

/**
 * Las fases del tiempo de resolución con su nombre, sus horas por incidente y su parte del total.
 * @param {object} corte - cifras del estado.
 * @returns {{nombre: string, clase: string, valor: number, media: string, parte: string}[]} una fila por fase.
 */
export function leerFases({ tiempo, resueltos }) {
  const total = tiempo.fases.reduce((suma, fase) => suma + fase.horas, 0);
  return tiempo.fases.map((fase) => ({
    ...FASES[fase.fase],
    valor: fase.horas,
    media: horas(fase.horas / resueltos),
    parte: porcentaje(fase.horas, total),
  }));
}

/**
 * Las horas de espera del estado y las que son por respuesta del usuario.
 * @param {object} corte - cifras del estado.
 * @returns {{total: number, usuario: number}} las horas.
 */
export function leerEspera({ espera }) {
  return {
    total: espera.motivos.reduce((suma, motivo) => suma + motivo.horas, 0),
    usuario: espera.motivos.find(({ estado }) => estado === ESPERA_DE_USUARIO)?.horas ?? 0,
  };
}

// Piezas de marcado

/**
 * Escapa un texto para insertarlo en HTML.
 * @param {string} texto - el texto.
 * @returns {string} el texto escapado.
 */
export function escapar(texto) {
  return String(texto).replace(/[&<>"]/g, (caracter) => `&#${caracter.charCodeAt(0)};`);
}

/**
 * Bloque absoluto en el lienzo de 1920x1080.
 * @param {{x: number, y: number, w: number, h: number}} zona - posición y tamaño.
 * @param {string} contenido - marcado interior.
 * @param {string} [clase] - clases CSS.
 * @returns {string} el div posicionado.
 */
export function caja(zona, contenido, clase = "") {
  return (
    `<div class="abs ${clase}" style="left:${zona.x}px;top:${zona.y}px;width:${zona.w}px;height:${zona.h}px">` +
    `${contenido}</div>`
  );
}

/**
 * El símbolo que acompaña al color de una cifra que mejora o empeora.
 * @param {string} estado - «bien» o «falla».
 * @returns {string} el SVG.
 */
export function marcaEstado(estado) {
  return `<svg class="marca-estado" viewBox="0 0 24 24" role="img" aria-label="${estado === "bien" ? "Mejora" : "Empeora"}"><path d="${TRAZOS_ESTADO[estado]}"/></svg>`;
}

/**
 * Una barra horizontal que llena su celda según una proporción.
 * @param {number} proporcion - de 0 a 1.
 * @param {string} [clase] - «foco» o «contexto».
 * @returns {string} el marcado.
 */
export function barra(proporcion, clase = "contexto") {
  return `<span class="riel-barra"><i class="${clase}" style="width:${(100 * proporcion).toFixed(2)}%"></i></span>`;
}

/**
 * La acción recomendada de un hallazgo.
 * @param {string} texto - la acción, que empieza con un verbo.
 * @param {string} [clase] - clase extra.
 * @returns {string} el marcado.
 */
export function accion(texto, clase = "") {
  return `<p class="accion ${clase}" data-prosa>${escapar(texto)}</p>`;
}
