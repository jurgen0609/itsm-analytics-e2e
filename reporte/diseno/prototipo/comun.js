// Propósito : reúne el estado, el formato y las piezas comunes del prototipo en el lenguaje visual firmado:
//             tarjetas KPI, títulos de dos niveles, leyendas en chip, insignias, anotaciones y escalas.
// Entradas  : los tokens de tokens.json y las cifras de prototipo/datos.json, que carga principal.js en fuente.
// Salidas   : funciones que devuelven HTML y SVG como texto, con coordenadas del lienzo de 1920x1080.

export const CONTENIDO = { x: 96, y: 168, ancho: 1800, fin: 1044 };
export const COLUMNA_ANCHA = { x: 96, ancho: 1188 };
export const COLUMNA_ANGOSTA = { x: 1296, ancho: 600 };
export const CANALETA = 12;
export const TEXTO_PERIODO = { representativo: "Marzo a mayo de 2016", todo: "Todo el registro" };
const MESES = [
  "enero",
  "febrero",
  "marzo",
  "abril",
  "mayo",
  "junio",
  "julio",
  "agosto",
  "septiembre",
  "octubre",
  "noviembre",
  "diciembre",
];
const MILISEGUNDOS_DIA = 86400000;
const RADIO_ANILLO = 26;
const MINILINEA = { ancho: 112, alto: 40, margen: 3 };
const SIGNO_MENOS = "−";
// Espacio sin corte entre la cifra y su unidad: el título no deja un "%" solo en la línea siguiente.
export const ESPACIO_DURO = " ";

export const estado = { modo: "claro", periodo: "representativo", pagina: "p1", ayuda: false, tipFijo: null };
export const fuente = { datos: null, tokens: null, zonas: null };

// Formato

/**
 * Formatea un número en español: miles con punto, decimales con coma y signo menos tipográfico.
 * @param {number|null} valor - el número; null o undefined dan "s/d".
 * @param {number} decimales - cantidad de decimales.
 * @returns {string} el número formateado.
 */
export function numero(valor, decimales = 0) {
  if (valor === null || valor === undefined) {
    return "s/d";
  }
  const texto = Math.abs(valor).toFixed(decimales);
  const [entero, fraccion] = texto.split(".");
  const signo = valor < 0 && Number(texto) !== 0 ? SIGNO_MENOS : "";
  return signo + entero.replace(/\B(?=(\d{3})+(?!\d))/g, ".") + (fraccion ? "," + fraccion : "");
}

/**
 * Formatea una fracción como porcentaje.
 * @param {number|null} fraccion - valor entre 0 y 1.
 * @param {number} decimales - cantidad de decimales.
 * @returns {string} el porcentaje con su signo, como "66,2 %".
 */
export function porcentaje(fraccion, decimales = 1) {
  return fraccion === null || fraccion === undefined ? "s/d" : `${numero(fraccion * 100, decimales)}${ESPACIO_DURO}%`;
}

/**
 * Formatea una variación con su signo, siempre visible.
 * @param {number} valor - la variación.
 * @param {number} decimales - cantidad de decimales.
 * @returns {string} la variación, como "+4,3" o "−5,4".
 */
export function conSigno(valor, decimales = 1) {
  return (valor > 0 ? "+" : "") + numero(valor, decimales);
}

/**
 * Escapa un texto para insertarlo en HTML.
 * @param {unknown} texto - el texto.
 * @returns {string} el texto sin caracteres especiales de HTML.
 */
export function escapar(texto) {
  const reemplazos = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
  return String(texto).replace(/[&<>"']/g, (caracter) => reemplazos[caracter]);
}

/**
 * Devuelve el nombre del mes de un año-mes.
 * @param {string} anioMes - como "2016-05".
 * @returns {string} el nombre en minúscula, como "mayo".
 */
export function nombreMes(anioMes) {
  return MESES[Number(anioMes.slice(5, 7)) - 1];
}

/**
 * Devuelve el mes corto con el año, para ejes con muchos meses.
 * @param {string} anioMes - como "2016-05".
 * @returns {string} como "may 16".
 */
export function mesCorto(anioMes) {
  return `${nombreMes(anioMes).slice(0, 3)} ${anioMes.slice(2, 4)}`;
}

/**
 * Formatea una fecha ISO como día, mes y año.
 * @param {string} iso - fecha como "2016-05-31".
 * @returns {string} como "31/05/2016".
 */
export function fechaLarga(iso) {
  const [anio, mes, dia] = iso.slice(0, 10).split("-");
  return `${dia}/${mes}/${anio}`;
}

/**
 * Formatea una fecha ISO como día y mes sin ceros.
 * @param {string} iso - fecha como "2016-03-16".
 * @returns {string} como "16/3".
 */
export function diaMes(iso) {
  return `${Number(iso.slice(8, 10))}/${Number(iso.slice(5, 7))}`;
}

/**
 * Describe un rango de días dentro de un año.
 * @param {string} desde - primer día ISO.
 * @param {string} hasta - último día ISO.
 * @returns {string} como "7 al 13/3/2016" o "28/3 al 3/4/2016".
 */
export function rangoDias(desde, hasta) {
  const anio = hasta.slice(0, 4);
  if (desde.slice(5, 7) === hasta.slice(5, 7)) {
    return `${Number(desde.slice(8, 10))} al ${diaMes(hasta)}/${anio}`;
  }
  return `${diaMes(desde)} al ${diaMes(hasta)}/${anio}`;
}

/**
 * Cuenta los días entre dos fechas ISO.
 * @param {string} desde - fecha ISO.
 * @param {string} hasta - fecha ISO.
 * @returns {number} los días de diferencia; negativo si hasta es anterior.
 */
export function diasEntre(desde, hasta) {
  return Math.round((Date.parse(hasta.slice(0, 10)) - Date.parse(desde.slice(0, 10))) / MILISEGUNDOS_DIA);
}

/**
 * Suma días a una fecha ISO.
 * @param {string} iso - fecha ISO.
 * @param {number} dias - días a sumar.
 * @returns {string} la fecha ISO resultante.
 */
export function sumarDias(iso, dias) {
  return new Date(Date.parse(iso.slice(0, 10)) + dias * MILISEGUNDOS_DIA).toISOString().slice(0, 10);
}

/**
 * Quita el nivel numérico del nombre de una prioridad.
 * @param {string} nombre - como "1 - Critical".
 * @returns {string} como "Critical".
 */
export function nombrePrioridad(nombre) {
  return nombre.replace(/^\d+ - /, "");
}

/**
 * Acorta el nombre de un grupo para ejes estrechos.
 * @param {string} grupo - como "Group 70" u "Otros grupos".
 * @returns {string} como "G70" u "Otros".
 */
export function grupoCorto(grupo) {
  return grupo.replace("Group ", "G").replace("Otros grupos", "Otros");
}

// Datos

/**
 * Devuelve el color de un rol en el modo activo.
 * @param {string} rol - rol de color de tokens.json.
 * @returns {string} el hex del rol, de 6 u 8 dígitos.
 */
export function color(rol) {
  return fuente.tokens.color[estado.modo][rol].$value;
}

/**
 * Devuelve las cifras del período elegido.
 * @returns {object} el bloque de datos.json del período.
 */
export function periodoActual() {
  return fuente.datos.periodos[estado.periodo];
}

/**
 * Indica si el período elegido sale del representativo (D4).
 * @returns {boolean} true con "Todo el registro".
 */
export function esTodoElRegistro() {
  return estado.periodo === "todo";
}

/**
 * Arma una escala lineal.
 * @param {number} dominioDesde - valor de dato del inicio.
 * @param {number} dominioHasta - valor de dato del final.
 * @param {number} rangoDesde - píxel del inicio.
 * @param {number} rangoHasta - píxel del final.
 * @returns {(valor: number) => number} la función que convierte un dato en píxel.
 */
export function escalaLineal(dominioDesde, dominioHasta, rangoDesde, rangoHasta) {
  const pendiente = (rangoHasta - rangoDesde) / (dominioHasta - dominioDesde || 1);
  return (valor) => rangoDesde + (valor - dominioDesde) * pendiente;
}

/**
 * Redondea hacia arriba a un múltiplo, para el tope de un eje.
 * @param {number} valor - el máximo de los datos.
 * @param {number} paso - el múltiplo.
 * @returns {number} el tope del eje.
 */
export function redondearArriba(valor, paso) {
  return Math.max(paso, Math.ceil(valor / paso) * paso);
}

/**
 * Arma el trazo de una línea por puntos.
 * @param {{x: number, y: number}[]} puntos - en orden.
 * @returns {string} el atributo d del path.
 */
export function trazo(puntos) {
  return puntos.map((punto, indice) => `${indice ? "L" : "M"}${punto.x.toFixed(1)},${punto.y.toFixed(1)}`).join(" ");
}

/**
 * Devuelve el backlog diario dentro de un rango, con el índice de su pico.
 * @param {string} desde - primer día ISO.
 * @param {string} hasta - último día ISO.
 * @returns {{serie: {fecha: string, backlog: number}[], pico: {fecha: string, backlog: number}}} la serie y su pico.
 */
export function backlogEnRango(desde, hasta) {
  const serie = fuente.datos.backlogDiario.filter((dia) => dia.fecha >= desde && dia.fecha <= hasta);
  const pico = serie.reduce((mayor, dia) => (dia.backlog > mayor.backlog ? dia : mayor), serie[0]);
  return { serie, pico };
}

// Piezas de HTML

/**
 * Ubica un bloque en el lienzo con coordenadas absolutas.
 * @param {{x: number, y: number, w: number, h: number}} zona - posición y tamaño.
 * @param {string} clase - clases CSS.
 * @param {string} html - contenido.
 * @param {string} estilo - estilo adicional.
 * @returns {string} el div posicionado.
 */
export function caja(zona, clase, html, estilo = "") {
  const posicion = `left:${zona.x}px;top:${zona.y}px;width:${zona.w}px;height:${zona.h}px`;
  return `<div class="abs ${clase}" style="${posicion};${estilo}">${html}</div>`;
}

/**
 * Arma una insignia de aviso (D1, D4, H7) que va junto al dato afectado.
 * @param {string} texto - el texto visible.
 * @param {string} explicacion - el texto del title.
 * @returns {string} el span de la insignia.
 */
export function insignia(texto, explicacion) {
  return `<span class="insignia" title="${escapar(explicacion)}">${escapar(texto)}</span>`;
}

export const EXPLICACION_D1 = "La meta de SLA de la fuente no es pública; el dato es made_sla del último evento";

/**
 * Devuelve la insignia D4 cuando el período sale del representativo.
 * @param {boolean} esCorta - true para una tarjeta, donde va solo "D4" y la explicación queda en el title.
 * @returns {string} la insignia, o vacío con el período por defecto.
 */
export function insigniaPeriodo(esCorta = false) {
  if (!esTodoElRegistro()) {
    return "";
  }
  return insignia(
    esCorta ? "D4" : "D4: fuera del período representativo",
    "Fuera de marzo a mayo de 2016 hay entre 5 y 94 incidentes por mes: esos meses no son representativos",
  );
}

/**
 * Dibuja el glifo de una serie para su chip de leyenda.
 * @param {string} glifo - "linea", "trazos", "area", "cuadro" o "punto".
 * @param {string} rol - rol de color de la serie.
 * @param {number} opacidad - opacidad del relleno.
 * @returns {string} el SVG del glifo.
 */
function dibujarGlifo(glifo, rol, opacidad) {
  const tinta = color(rol);
  const glifos = {
    linea: `<svg width="22" height="10" aria-hidden="true"><path d="M1 5H21" stroke="${tinta}" stroke-width="2.5" stroke-linecap="round"/><circle cx="11" cy="5" r="3.5" fill="${tinta}"/></svg>`,
    trazos: `<svg width="22" height="10" aria-hidden="true"><path d="M1 5H21" stroke="${tinta}" stroke-width="2" stroke-dasharray="4 3"/></svg>`,
    area: `<svg width="16" height="12" aria-hidden="true"><path d="M1 11V5l4-3 4 2 6-3v10z" fill="${color("grisTenue")}" stroke="${tinta}" stroke-width="1.2"/></svg>`,
    cuadro: `<svg width="12" height="12" aria-hidden="true"><rect width="12" height="12" rx="3" fill="${tinta}" fill-opacity="${opacidad}"/></svg>`,
    punto: `<svg width="12" height="12" aria-hidden="true"><circle cx="6" cy="6" r="5" fill="${tinta}"/></svg>`,
    borde: `<svg width="12" height="12" aria-hidden="true"><rect x="1" y="1" width="10" height="10" rx="2" fill="none" stroke="${tinta}" stroke-width="2"/></svg>`,
  };
  return glifos[glifo];
}

/**
 * Arma la leyenda como chips con el glifo de cada serie, para la esquina superior derecha del panel.
 * @param {{glifo: string, rol: string, texto: string, opacidad?: number}[]} series - una por serie.
 * @returns {string} el bloque de chips.
 */
export function leyenda(series) {
  const chips = series.map(
    (serie) =>
      `<span class="chip-leyenda">${dibujarGlifo(serie.glifo, serie.rol, serie.opacidad ?? 1)}${escapar(serie.texto)}</span>`,
  );
  return `<div class="leyenda">${chips.join("")}</div>`;
}

/**
 * Arma un panel del bento con su título de dos niveles: qué es (chico) y qué dice el dato (grande).
 * @param {object} opciones - zona, aria, que, dice, extra (insignias), derecha (leyenda o enlace), cuerpo y tamano.
 * @returns {string} la sección posicionada.
 */
export function panel(opciones) {
  const { zona, aria, que, dice, extra = "", derecha = "", cuerpo = "", tamano = "grande" } = opciones;
  const encabezado = `<div class="que">${escapar(que)}${extra}</div><h2 class="dice ${tamano}">${escapar(dice)}</h2>`;
  const estilo = `left:${zona.x}px;top:${zona.y}px;width:${zona.w}px;height:${zona.h}px`;
  return `<section class="abs panel" aria-label="${escapar(aria)}" style="${estilo}">${encabezado}${derecha}${cuerpo}</section>`;
}

/**
 * Arma el enlace de un panel a la página que lo detalla.
 * @param {string} pagina - id de la página, como "p2".
 * @param {string} texto - texto del enlace.
 * @returns {string} el enlace con su flecha.
 */
export function enlacePagina(pagina, texto) {
  const flecha =
    '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" aria-hidden="true"><path d="M9 6l6 6-6 6"/></svg>';
  return `<a class="enlace-panel" href="#${pagina}">${escapar(texto)}${flecha}</a>`;
}

/**
 * Dibuja la flecha de una variación.
 * @param {boolean} sube - true si la cifra sube.
 * @returns {string} el SVG de la flecha.
 */
function dibujarFlecha(sube) {
  const trazoFlecha = sube ? "M12 19V5M5.5 11.5L12 5l6.5 6.5" : "M12 5v14M5.5 12.5L12 19l6.5-6.5";
  return `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${trazoFlecha}"/></svg>`;
}

/**
 * Calcula la minilínea de una tarjeta, con el último punto marcado.
 * @param {number[]} valores - la serie, en orden.
 * @returns {{d: string, x: number, y: number}} el trazo y el último punto.
 */
function calcularMinilinea(valores) {
  const minimo = Math.min(...valores);
  const maximo = Math.max(...valores);
  const { ancho, alto, margen } = MINILINEA;
  const puntos = valores.map((valor, indice) => ({
    x: margen + (indice * (ancho - 2 * margen)) / Math.max(valores.length - 1, 1),
    y: alto - 4 - ((valor - minimo) / (maximo - minimo || 1)) * (alto - 8),
  }));
  const ultimo = puntos[puntos.length - 1];
  return { d: trazo(puntos), x: ultimo.x, y: ultimo.y };
}

/**
 * Dibuja el anillo de progreso de una tarjeta.
 * @param {number} fraccion - avance entre 0 y 1.
 * @param {string} aria - texto para lectores de pantalla.
 * @returns {string} el SVG del anillo.
 */
function dibujarAnillo(fraccion, aria) {
  const circunferencia = 2 * Math.PI * RADIO_ANILLO;
  const avance = `${(fraccion * circunferencia).toFixed(1)} ${circunferencia.toFixed(1)}`;
  return `<svg class="anillo" width="64" height="64" viewBox="0 0 64 64" role="img" aria-label="${escapar(aria)}">
    <circle cx="32" cy="32" r="${RADIO_ANILLO}" fill="none" stroke="${color("grisTenue")}" stroke-width="7"/>
    <circle cx="32" cy="32" r="${RADIO_ANILLO}" fill="none" stroke="${color("principal")}" stroke-width="7" stroke-linecap="round" stroke-dasharray="${avance}" transform="rotate(-90 32 32)"/></svg>`;
}

/**
 * Arma la línea de variación de una tarjeta: flecha, cifra coloreada y rótulo.
 * @param {{texto: string, rol: string, sube: boolean, rotulo: string}|null} variacion - o null si no lleva.
 * @returns {string} la línea, o vacío.
 */
function armarVariacion(variacion) {
  if (!variacion) {
    return "";
  }
  return `<div class="kpi-variacion"><span style="color:${color(variacion.rol)}">${dibujarFlecha(variacion.sube)}${escapar(variacion.texto)}</span><span class="suave">${escapar(variacion.rotulo)}</span></div>`;
}

/**
 * Arma una tarjeta KPI: cifra grande, variación contra el mes anterior, minilínea y, si aplica, anillo.
 * @param {object} tarjeta - etiqueta, valor, unidad, variacion, nota, serie, anillo, extra y aria.
 * @returns {string} el contenido de la tarjeta, para meterlo en una caja.
 */
export function tarjetaKpi(tarjeta) {
  const {
    etiqueta,
    valor,
    unidad = "",
    variacion = null,
    nota = "",
    serie = null,
    anillo = null,
    extra = "",
  } = tarjeta;
  let graficos = "";
  if (serie) {
    const linea = calcularMinilinea(serie);
    graficos += `<svg class="minilinea" width="${MINILINEA.ancho}" height="${MINILINEA.alto}" role="img" aria-label="${escapar(tarjeta.aria ?? etiqueta)}"><path d="${linea.d}" fill="none" stroke="${color("filtroBorde")}" stroke-width="1.8" stroke-linejoin="round"/><circle cx="${linea.x}" cy="${linea.y}" r="3.5" fill="${color("principal")}"/></svg>`;
  }
  if (anillo !== null) {
    graficos += dibujarAnillo(anillo, `${porcentaje(anillo)} ${etiqueta}`);
  }
  return `<div class="kpi-etiqueta">${escapar(etiqueta)}${extra}</div>
    <div class="kpi-valor">${escapar(valor)}<span class="kpi-unidad">${escapar(unidad)}</span></div>
    ${armarVariacion(variacion)}<div class="kpi-nota">${escapar(nota)}</div>${graficos}`;
}

/**
 * Arma una anotación sobre un gráfico: cifra en negrita y texto suave, en dos líneas.
 * @param {{x: number, y: number, cifra: string, texto: string, rol?: string, alinear?: string}} nota - posición y texto.
 * @returns {string} el bloque posicionado dentro del panel.
 */
export function anotacion(nota) {
  const alinear = nota.alinear ?? "left";
  return `<div class="anotacion" style="left:${nota.x}px;top:${nota.y}px;text-align:${alinear}"><div class="anotacion-cifra" style="color:${color(nota.rol ?? "tinta")}">${escapar(nota.cifra)}</div><div class="anotacion-texto">${escapar(nota.texto)}</div></div>`;
}

/**
 * Arma una anotación en pastilla, de una línea, para el punto que importa.
 * @param {{x: number, y: number, cifra: string, texto: string}} nota - posición y texto.
 * @returns {string} la pastilla posicionada dentro del panel.
 */
export function pastilla(nota) {
  return `<div class="pastilla" style="left:${nota.x}px;top:${nota.y}px"><b>${escapar(nota.cifra)}</b>${escapar(nota.texto)}</div>`;
}

/**
 * Envuelve trazos en un SVG del tamaño del panel.
 * @param {{w: number, h: number}} zona - tamaño del panel.
 * @param {string} contenido - los elementos SVG.
 * @param {string} aria - descripción del gráfico.
 * @returns {string} el SVG.
 */
export function capaSvg(zona, contenido, aria) {
  return `<svg class="capa" width="${zona.w}" height="${zona.h}" viewBox="0 0 ${zona.w} ${zona.h}" role="img" aria-label="${escapar(aria)}">${contenido}</svg>`;
}

/**
 * Escribe un texto de eje como bloque HTML, para que use la tipografía y los colores del panel.
 * @param {{x: number, y: number, w?: number, texto: string, alinear?: string, clase?: string}} rotuloEje - posición y texto.
 * @returns {string} el span posicionado.
 */
export function rotulo(rotuloEje) {
  const { x, y, w = 60, texto, alinear = "left", clase = "eje" } = rotuloEje;
  return `<span class="${clase}" style="left:${x}px;top:${y}px;width:${w}px;text-align:${alinear}">${escapar(texto)}</span>`;
}

/**
 * Arma una zona transparente que abre un tooltip al pasar el cursor o al enfocarla.
 * @param {{x: number, y: number, w: number, h: number}} zona - área sensible dentro del panel.
 * @param {string} id - clave del tooltip en el mapa de la página.
 * @param {string} aria - descripción para lectores de pantalla.
 * @returns {string} el botón transparente.
 */
export function zonaTip(zona, id, aria) {
  const estilo = `left:${zona.x}px;top:${zona.y}px;width:${zona.w}px;height:${zona.h}px`;
  return `<button type="button" class="zona-tip" data-tip="${id}" aria-label="${escapar(aria)}" style="${estilo}"></button>`;
}

/**
 * Arma el contenido de un tooltip: encabezado, cifra grande, barra de proporción y filas de desglose.
 * @param {object} tip - encabezado, cifra, sufijo, fraccion (barra), filas [izquierda, derecha] y nota.
 * @returns {string} el HTML del tooltip.
 */
export function contenidoTip(tip) {
  const { encabezado, cifra, sufijo = "", fraccion = null, filas = [], nota = "" } = tip;
  const barra =
    fraccion === null
      ? ""
      : `<div class="tip-barra"><span style="width:${(Math.max(0, Math.min(1, fraccion)) * 100).toFixed(1)}%"></span></div>`;
  const renglones = filas.map(
    ([izquierda, derecha]) => `<div class="tip-fila"><span>${izquierda}</span><b>${derecha}</b></div>`,
  );
  const pie = nota ? `<div class="tip-nota">${escapar(nota)}</div>` : "";
  return `<div class="tip-encabezado">${escapar(encabezado)}</div><div class="tip-cifra">${escapar(cifra)} <span>${escapar(sufijo)}</span></div>${barra}${renglones.join("")}${pie}`;
}

/**
 * Arma un marcador numerado de "¿Cómo leer?".
 * @param {{n: number, x: number, y: number}} marcador - número y posición en el lienzo.
 * @returns {string} el marcador posicionado.
 */
export function marcadorAyuda(marcador) {
  return `<span class="marcador" aria-hidden="true" style="left:${marcador.x}px;top:${marcador.y}px">${marcador.n}</span>`;
}
