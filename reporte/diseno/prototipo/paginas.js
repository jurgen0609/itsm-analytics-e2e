// Propósito : dibuja las 6 páginas del prototipo en el lenguaje firmado: un protagonista por página, títulos que
//             dicen el hallazgo, anotaciones, tooltips y la ayuda "¿Cómo leer?" con sus marcadores.
// Entradas  : las cifras de prototipo/datos.json y el estado (modo y período) de comun.js.
// Salidas   : por página, el titular, el contexto, el HTML del contenido, los tooltips y la ayuda.

import { DIBUJO_DETALLE } from "./paginas-detalle.js";
import {
  CANALETA,
  COLUMNA_ANCHA,
  COLUMNA_ANGOSTA,
  CONTENIDO,
  ESPACIO_DURO,
  EXPLICACION_D1,
  TEXTO_PERIODO,
  anotacion,
  backlogEnRango,
  caja,
  capaSvg,
  color,
  conSigno,
  contenidoTip,
  diaMes,
  diasEntre,
  enlacePagina,
  esTodoElRegistro,
  escalaLineal,
  escapar,
  estado,
  fechaLarga,
  fuente,
  insignia,
  insigniaPeriodo,
  leyenda,
  mesCorto,
  nombreMes,
  nombrePrioridad,
  numero,
  panel,
  pastilla,
  periodoActual,
  porcentaje,
  rangoDias,
  redondearArriba,
  rotulo,
  tarjetaKpi,
  trazo,
  zonaTip,
} from "./comun.js";

const ALTO_TARJETAS = 156;
const PASO_EJE_BACKLOG = 500;
const NIVELES_ALTOS = ["1", "2"];

// Series compartidas

/**
 * Devuelve los meses del período representativo, en orden.
 * @returns {object[]} las filas de porMes con esRepresentativo.
 */
function mesesRepresentativos() {
  return fuente.datos.porMes.filter((mes) => mes.esRepresentativo);
}

/**
 * Calcula la variación del último mes de D4 contra el anterior, con su color.
 * @param {(mes: object) => number} medir - cifra del mes.
 * @param {{enPuntos?: boolean, mejoraSiBaja?: boolean, neutral?: boolean}} opciones - cómo leerla.
 * @returns {{texto: string, rol: string, sube: boolean, rotulo: string}} la variación lista para la tarjeta.
 */
function variarMensual(medir, opciones = {}) {
  const meses = mesesRepresentativos();
  const [anterior, ultimo] = meses.slice(-2);
  const actual = medir(ultimo);
  const previo = medir(anterior);
  const cambio = opciones.enPuntos ? actual - previo : (actual - previo) / previo;
  const sube = cambio > 0;
  const mejora = opciones.mejoraSiBaja ? !sube : sube;
  let rol = mejora ? "bien" : "falla";
  if (opciones.neutral) {
    rol = "tintaSuave";
  }
  const unidad = opciones.enPuntos ? "pp" : "%";
  const texto = `${conSigno(cambio * 100)}${ESPACIO_DURO}${unidad}`;
  return { texto, rol, sube, rotulo: `${nombreMes(ultimo.mes)} vs ${nombreMes(anterior.mes)}` };
}

/**
 * Devuelve las semanas completas de D4, para las minilíneas.
 * @returns {object[]} las filas de porSemana con 7 días.
 */
function semanasCompletas() {
  return fuente.datos.porSemana.filter((semana) => semana.completa);
}

/**
 * Arma los puntos de la curva de SLA: semanas de D4, o meses con "Todo el registro".
 * @returns {{desde: string, hasta: string, etiqueta: string, resueltos: number, enSla: number, pctSla: number}[]} los puntos.
 */
function puntosSla() {
  if (!esTodoElRegistro()) {
    return fuente.datos.porSemana.map((semana) => ({
      ...semana,
      etiqueta: `Semana del ${rangoDias(semana.desde, semana.hasta)}`,
    }));
  }
  return fuente.datos.porMes
    .filter((mes) => mes.resueltos > 0)
    .map((mes) => {
      const desde = `${mes.mes}-01`;
      const hasta = new Date(Date.UTC(Number(mes.mes.slice(0, 4)), Number(mes.mes.slice(5, 7)), 0))
        .toISOString()
        .slice(0, 10);
      return { ...mes, desde, hasta, etiqueta: `${nombreMes(mes.mes)} de ${mes.mes.slice(0, 4)}` };
    });
}

/**
 * Busca el punto más bajo y los más altos antes y después de él.
 * @param {{pctSla: number}[]} puntos - la curva.
 * @returns {{minimo: number, antes: number|null, despues: number|null}} los índices.
 */
function buscarExtremos(puntos) {
  let minimo = 0;
  puntos.forEach((punto, indice) => {
    if (punto.pctSla < puntos[minimo].pctSla) {
      minimo = indice;
    }
  });
  const mayorEntre = (desde, hasta) => {
    let mayor = null;
    for (let indice = desde; indice < hasta; indice += 1) {
      if (mayor === null || puntos[indice].pctSla > puntos[mayor].pctSla) {
        mayor = indice;
      }
    }
    return mayor;
  };
  return { minimo, antes: mayorEntre(0, minimo), despues: mayorEntre(minimo + 1, puntos.length) };
}

// Resumen

/**
 * Arma las cinco tarjetas del Resumen.
 * @returns {object[]} las tarjetas para tarjetaKpi.
 */
function armarTarjetasResumen() {
  const tarjetas = periodoActual().tarjetas;
  const semanas = semanasCompletas();
  const serie = (medir) => semanas.map(medir);
  const insignias = insigniaPeriodo(true);
  return [
    {
      etiqueta: "Incidentes abiertos",
      valor: numero(tarjetas.incidentes),
      variacion: variarMensual((mes) => mes.abiertos, { neutral: true }),
      nota: "por fecha de apertura",
      serie: serie((semana) => semana.abiertos),
      aria: "Incidentes abiertos por semana completa de D4",
      extra: insignias,
    },
    {
      etiqueta: "% en SLA",
      valor: numero(tarjetas.pctSla * 100, 1),
      unidad: "%",
      variacion: variarMensual((mes) => mes.pctSla, { enPuntos: true }),
      nota: `${numero(tarjetas.enSla)} de ${numero(tarjetas.conResolucion)} resueltos`,
      serie: serie((semana) => semana.pctSla),
      anillo: tarjetas.pctSla,
      aria: "% en SLA por semana completa de D4",
      extra: insignia("D1", EXPLICACION_D1) + insignias,
    },
    {
      etiqueta: "Mediana a resolución",
      valor: numero(tarjetas.medianaHoras, 1),
      unidad: "h",
      variacion: variarMensual((mes) => mes.medianaHoras, { mejoraSiBaja: true }),
      nota: `p90 de ${numero(tarjetas.p90Horas, 1)} h`,
      serie: serie((semana) => semana.medianaHoras),
      aria: "Mediana de horas por semana completa de D4",
      extra: insignias,
    },
    {
      etiqueta: "MTTR",
      valor: numero(tarjetas.promedioHoras, 1),
      unidad: "h",
      variacion: variarMensual((mes) => mes.promedioHoras, { mejoraSiBaja: true }),
      nota: `${numero(tarjetas.promedioHoras / tarjetas.medianaHoras, 1)} veces la mediana (D5)`,
      serie: serie((semana) => semana.promedioHoras),
      aria: "MTTR por semana completa de D4",
      extra: insignias,
    },
    {
      etiqueta: "Tasa de reapertura",
      valor: numero(tarjetas.tasaReapertura * 100, 1),
      unidad: "%",
      variacion: variarMensual((mes) => mes.reabiertos / mes.resueltos, { enPuntos: true, mejoraSiBaja: true }),
      nota: `${numero(tarjetas.reabiertos)} de ${numero(tarjetas.conResolucion)} resueltos`,
      serie: serie((semana) => semana.reabiertos / semana.resueltos),
      aria: "Tasa de reapertura por semana completa de D4",
      extra: insignias,
    },
  ];
}

/**
 * Ubica en el panel de la curva cada punto, el backlog y los ejes.
 * @param {object[]} puntos - de puntosSla.
 * @param {{x0: number, x1: number, y0: number, y1: number}} marco - área del gráfico dentro del panel.
 * @returns {object} las escalas, el backlog del rango y los puntos con su x e y.
 */
function ubicarCurva(puntos, marco) {
  const desde = puntos[0].desde;
  const hasta = puntos[puntos.length - 1].hasta;
  const backlog = backlogEnRango(desde, hasta);
  const topeBacklog = redondearArriba(backlog.pico.backlog, PASO_EJE_BACKLOG);
  const xDia = escalaLineal(0, diasEntre(desde, hasta), marco.x0, marco.x1);
  const ySla = escalaLineal(0, 1, marco.y1, marco.y0);
  const yBacklog = escalaLineal(0, topeBacklog, marco.y1, marco.y0);
  const ubicados = puntos.map((punto) => ({
    ...punto,
    x: xDia((diasEntre(desde, punto.desde) + diasEntre(desde, punto.hasta)) / 2),
    y: ySla(punto.pctSla),
  }));
  return { desde, hasta, backlog, topeBacklog, xDia, ySla, yBacklog, ubicados };
}

/**
 * Arma los rótulos de mes bajo la curva y las divisiones entre meses.
 * @param {object} curva - de ubicarCurva.
 * @param {{y0: number, y1: number}} marco - área del gráfico.
 * @returns {{rotulos: string, divisiones: string}} los rótulos HTML y el trazo de las divisiones.
 */
function armarMesesCurva(curva, marco) {
  const meses = [...new Set(curva.backlog.serie.map((dia) => dia.fecha.slice(0, 7)))];
  const largo = meses.length > 4;
  let divisiones = "";
  const rotulos = meses.map((mes, indice) => {
    const inicio = Math.max(0, diasEntre(curva.desde, `${mes}-01`));
    const fin = Math.min(diasEntre(curva.desde, curva.hasta), inicio + 30);
    if (indice > 0) {
      divisiones += `M${curva.xDia(inicio - 0.5).toFixed(1)},${marco.y0} V${marco.y1} `;
    }
    const centro = curva.xDia((inicio + fin) / 2);
    const texto = largo ? mesCorto(mes) : nombreMes(mes).replace(/^./, (letra) => letra.toUpperCase());
    return rotulo({ x: centro - 60, y: marco.y1 + 12, w: 120, texto, alinear: "center", clase: "eje fuerte" });
  });
  return { rotulos: rotulos.join(""), divisiones };
}

/**
 * Arma las anotaciones de la curva: el máximo antes de la caída, el mínimo, el pico de backlog.
 * @param {object} curva - de ubicarCurva.
 * @param {object} extremos - de buscarExtremos.
 * @returns {{html: string, guias: string}} las anotaciones y sus líneas guía.
 */
function anotarCurva(curva, extremos) {
  const puntos = curva.ubicados;
  const minimo = puntos[extremos.minimo];
  const pico = {
    x: curva.xDia(diasEntre(curva.desde, curva.backlog.pico.fecha)),
    y: curva.yBacklog(curva.backlog.pico.backlog),
  };
  let html = "";
  let guias = "";
  if (extremos.antes !== null) {
    const antes = puntos[extremos.antes];
    html += anotacion({
      x: antes.x + 16,
      y: 98,
      cifra: `${porcentaje(antes.pctSla)} en SLA`,
      texto: `${antes.etiqueta.toLowerCase()}, antes de la caída`,
      rol: "principal",
    });
    guias += `M${antes.x + 4},${antes.y - 9} L${antes.x + 14},136 `;
  }
  html += anotacion({
    x: Math.min(pico.x + 34, 860),
    y: pico.y - 34,
    cifra: `Pico de backlog: ${numero(curva.backlog.pico.backlog)}`,
    texto: `abiertos al ${fechaLarga(curva.backlog.pico.fecha)}`,
  });
  guias += `M${pico.x + 6},${pico.y - 2} L${Math.min(pico.x + 30, 856)},${pico.y - 12} `;
  html += pastilla({
    x: Math.min(minimo.x + 30, 800),
    y: minimo.y - 13,
    cifra: porcentaje(minimo.pctSla),
    texto: `${minimo.etiqueta.toLowerCase()}: ${numero(minimo.enSla)} de ${numero(minimo.resueltos)} en SLA`,
  });
  guias += `M${minimo.x + 9},${minimo.y} L${Math.min(minimo.x + 26, 796)},${minimo.y}`;
  html += `<span class="punto-pico" style="left:${pico.x - 5}px;top:${pico.y - 5}px"></span>`;
  return { html, guias };
}

/**
 * Arma el contenido del tooltip de un punto de la curva.
 * @param {object} punto - un punto ubicado.
 * @param {object} curva - de ubicarCurva.
 * @returns {string} el HTML del tooltip.
 */
function armarTipCurva(punto, curva) {
  const cierre = curva.backlog.serie.find((dia) => dia.fecha === punto.hasta);
  return contenidoTip({
    encabezado: punto.etiqueta,
    cifra: porcentaje(punto.pctSla),
    sufijo: "en SLA",
    fraccion: punto.pctSla,
    filas: [
      ["En SLA", numero(punto.enSla)],
      ["Fuera de SLA", numero(punto.resueltos - punto.enSla)],
      ["Resueltos", numero(punto.resueltos)],
      ["Backlog al cierre", cierre ? numero(cierre.backlog) : "s/d"],
    ],
  });
}

/**
 * Dibuja la curva protagonista del Resumen: % en SLA sobre el backlog diario.
 * @param {{x: number, y: number, w: number, h: number}} zona - posición del panel.
 * @param {object} tips - mapa de tooltips de la página, que esta función completa.
 * @returns {string} el panel.
 */
function dibujarCurvaSla(zona, tips) {
  const marco = { x0: 72, x1: zona.w - 84, y0: 150, y1: zona.h - 58 };
  const curva = ubicarCurva(puntosSla(), marco);
  const extremos = buscarExtremos(curva.ubicados);
  const meses = armarMesesCurva(curva, marco);
  const notas = anotarCurva(curva, extremos);
  const marcas = [0, 0.25, 0.5, 0.75, 1];
  const reja = marcas.map((marca) => `M${marco.x0},${curva.ySla(marca)} H${marco.x1}`).join(" ");
  const backlogPuntos = curva.backlog.serie.map((dia) => ({
    x: curva.xDia(diasEntre(curva.desde, dia.fecha)),
    y: curva.yBacklog(dia.backlog),
  }));
  const area = `${trazo(backlogPuntos)} L${backlogPuntos.at(-1).x},${marco.y1} L${backlogPuntos[0].x},${marco.y1} Z`;
  const svg = `<path d="${reja}" fill="none" stroke="${color("reja")}"/>
    <path d="${meses.divisiones}" fill="none" stroke="${color("reja")}" stroke-dasharray="4 4"/>
    <path d="${area}" fill="${color("grisTenue")}"/>
    <path d="${trazo(backlogPuntos)}" fill="none" stroke="${color("filtroBorde")}" stroke-width="1.5"/>
    <path d="${trazo(curva.ubicados)}" fill="none" stroke="${color("principal")}" stroke-width="3" stroke-linejoin="round"/>
    <path d="${notas.guias}" fill="none" stroke="${color("tintaSuave")}" stroke-width="1.2"/>`;
  const ejes =
    marcas
      .map((marca) => rotulo({ x: 16, y: curva.ySla(marca) - 9, w: 46, texto: porcentaje(marca, 0), alinear: "right" }))
      .join("") +
    [0, 0.25, 0.5, 0.75, 1]
      .map((parte) =>
        rotulo({
          x: marco.x1 + 10,
          y: curva.yBacklog(curva.topeBacklog * parte) - 9,
          texto: numero(curva.topeBacklog * parte),
        }),
      )
      .join("") +
    rotulo({ x: 24, y: 118, w: 80, texto: "% en SLA", clase: "eje fuerte" }) +
    rotulo({ x: marco.x1 + 10, y: 118, w: 80, texto: "Backlog", clase: "eje fuerte" });
  const puntos = curva.ubicados
    .map((punto, indice) => {
      tips[`curva-${indice}`] = armarTipCurva(punto, curva);
      return `<button type="button" class="punto-curva" data-tip="curva-${indice}" aria-label="${escapar(`${punto.etiqueta}: ${porcentaje(punto.pctSla)} en SLA`)}" style="left:${punto.x - 14}px;top:${punto.y - 14}px"><span></span></button>`;
    })
    .join("");
  const minimo = curva.ubicados[extremos.minimo];
  const despues = extremos.despues === null ? null : curva.ubicados[extremos.despues];
  const dice = esTodoElRegistro()
    ? `% en SLA por mes: cae a ${porcentaje(minimo.pctSla)} en ${minimo.etiqueta}${despues ? ` y sube a ${porcentaje(despues.pctSla)} en ${despues.etiqueta}` : ""}`
    : `El SLA se hundió a ${porcentaje(minimo.pctSla)} con la ola de tickets y volvió a ${porcentaje(despues.pctSla)} al bajar el backlog`;
  const unidad = esTodoElRegistro() ? "mes" : "semana";
  return panel({
    zona,
    aria: "% en SLA y backlog",
    que: `% en SLA por ${unidad} de resolución, con el backlog diario detrás`,
    extra: insignia("D1: meta no pública", EXPLICACION_D1) + insigniaPeriodo(),
    dice,
    derecha: leyenda([
      { glifo: "linea", rol: "principal", texto: "% en SLA, eje izquierdo" },
      { glifo: "area", rol: "filtroBorde", texto: "Backlog abierto, eje derecho" },
    ]),
    cuerpo:
      capaSvg(zona, svg, `% en SLA por ${unidad}, con el backlog diario`) + ejes + meses.rotulos + notas.html + puntos,
  });
}

/**
 * Dibuja las barras de incidentes fuera de SLA por prioridad, con la mayor en el color protagonista.
 * @param {{x: number, y: number, w: number, h: number}} zona - posición del panel.
 * @returns {string} el panel.
 */
function dibujarFueraPorPrioridad(zona) {
  const prioridades = periodoActual().slaPorPrioridad;
  const total = prioridades.reduce((suma, prioridad) => suma + prioridad.fueraSla, 0);
  const mayor = prioridades.reduce((tope, prioridad) => (prioridad.fueraSla > tope.fueraSla ? prioridad : tope));
  const filas = prioridades
    .map((prioridad, indice) => {
      const ancho = Math.max(3, (prioridad.fueraSla / mayor.fueraSla) * 300);
      const relleno = prioridad === mayor ? color("principal") : color("filtroBorde");
      return `<div class="fila-barra" style="top:${108 + indice * 42}px"><span class="fila-nombre">${escapar(nombrePrioridad(prioridad.prioridad))}</span><span class="barra" style="width:${ancho}px;background:${relleno}"></span><b>${numero(prioridad.fueraSla)}</b><span class="suave">de ${numero(prioridad.resueltos)} resueltos</span></div>`;
    })
    .join("");
  return panel({
    zona,
    aria: "Incidentes fuera de SLA por prioridad",
    que: "Incidentes fuera de SLA por prioridad",
    dice: `${nombrePrioridad(mayor.prioridad)} concentra ${porcentaje(mayor.fueraSla / total)} de los ${numero(total)} fuera de SLA`,
    tamano: "mediano",
    derecha: enlacePagina("p2", "Ver SLA y resolución"),
    cuerpo: filas,
  });
}

/**
 * Arma las tres tarjetas-historia del Resumen, que llevan a su página.
 * @param {number} x - borde izquierdo de la columna.
 * @param {number} ancho - ancho de la columna.
 * @returns {string} las tres tarjetas.
 */
function armarHistorias(x, ancho) {
  const datosPeriodo = periodoActual();
  const corte = fuente.datos.backlogACorte;
  const pico = backlogEnRango(puntosSla()[0].desde, puntosSla().at(-1).hasta).pico;
  const viejos = corte.antiguedad.at(-1).incidentes;
  const traspasos = datosPeriodo.traspasos;
  const composicion = Object.fromEntries(datosPeriodo.espera.composicion.map((clase) => [clase.clase, clase.pct]));
  const historias = [
    {
      pagina: "p3",
      icono: "backlog",
      titulo: "Backlog",
      cifra: `${numero(pico.backlog)} abiertos en el pico`,
      texto: `el ${fechaLarga(pico.fecha)}; al ${diaMes(corte.fechaCorte)} quedan ${numero(corte.backlog)}, de ellos ${numero(viejos)} con más de 30 días`,
    },
    {
      pagina: "p4",
      icono: "flujo",
      titulo: "Flujo",
      cifra: `${numero(traspasos.total)} traspasos entre grupos`,
      texto: `${traspasos.masRecibidos[0].grupo} recibe ${numero(traspasos.masRecibidos[0].traspasos)}; ${numero(datosPeriodo.tarjetas.reasignacionesPromedio, 2)} reasignaciones por incidente`,
    },
    {
      pagina: "p5",
      icono: "espera",
      titulo: "Tiempo en espera",
      cifra: `${porcentaje(composicion.Cola + composicion.Espera)} del tiempo sin trabajo`,
      texto: `cola ${porcentaje(composicion.Cola)} y espera ${porcentaje(composicion.Espera)} de las horas a resolución`,
    },
  ];
  return historias
    .map((historia, indice) => {
      const y = 648 + indice * 136;
      return `<a class="abs historia" href="#${historia.pagina}" style="left:${x}px;top:${y}px;width:${ancho}px;height:124px"><span class="historia-icono">${ICONOS[historia.icono]}</span><span class="historia-texto"><span class="suave fuerte">${escapar(historia.titulo)}</span><span class="historia-cifra">${escapar(historia.cifra)}</span><span class="suave">${escapar(historia.texto)}</span></span>${ICONOS.chevron}</a>`;
    })
    .join("");
}

const ICONOS = {
  backlog:
    '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 13h5l1.5 3h5l1.5-3h5"/><path d="M5.5 5h13L21 13v6H3v-6z"/></svg>',
  flujo:
    '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 8h15l-3.5-3.5M20 16H5l3.5 3.5"/></svg>',
  espera:
    '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 3h12M6 21h12M7.5 3v3.5L12 12l4.5-5.5V3M7.5 21v-3.5L12 12l4.5 5.5V21"/></svg>',
  chevron:
    '<svg class="historia-flecha" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 6l6 6-6 6"/></svg>',
};

/**
 * Dibuja la página Resumen.
 * @returns {object} titular, contexto, html, tips, marcadores y ayuda.
 */
function dibujarResumen() {
  const tarjetas = periodoActual().tarjetas;
  const tips = {};
  const anchoTarjeta = (CONTENIDO.ancho - 4 * CANALETA) / 5;
  const html =
    armarTarjetasResumen()
      .map((tarjeta, indice) =>
        caja(
          { x: CONTENIDO.x + indice * (anchoTarjeta + CANALETA), y: CONTENIDO.y, w: anchoTarjeta, h: ALTO_TARJETAS },
          "kpi",
          tarjetaKpi(tarjeta),
        ),
      )
      .join("") +
    dibujarCurvaSla({ x: COLUMNA_ANCHA.x, y: 336, w: COLUMNA_ANCHA.ancho, h: 708 }, tips) +
    dibujarFueraPorPrioridad({ x: COLUMNA_ANGOSTA.x, y: 336, w: COLUMNA_ANGOSTA.ancho, h: 300 }) +
    armarHistorias(COLUMNA_ANGOSTA.x, COLUMNA_ANGOSTA.ancho);
  const meses = mesesRepresentativos();
  const [anterior, ultimo] = meses.slice(-2);
  return {
    titular: [
      { texto: porcentaje(tarjetas.pctSla), resalte: true },
      { texto: ` de los incidentes resueltos cumplió el SLA; ${nombreMes(ultimo.mes)} cerró en ` },
      { texto: porcentaje(ultimo.pctSla), resalte: true },
      { texto: `, ${conSigno((ultimo.pctSla - anterior.pctSla) * 100)} puntos sobre ${nombreMes(anterior.mes)}` },
    ],
    contexto: `${TEXTO_PERIODO[estado.periodo]}: ${numero(tarjetas.conResolucion)} resueltos de ${numero(tarjetas.incidentes)} abiertos`,
    html,
    tips,
    marcadores: [
      { n: 1, x: 82, y: 154 },
      { n: 2, x: 444, y: 154 },
      { n: 3, x: 82, y: 322 },
      { n: 4, x: 1282, y: 322 },
      { n: 5, x: 1282, y: 634 },
    ],
    ayuda: [
      [
        "Tarjetas",
        `Cifra del período filtrado. La variación compara ${nombreMes(ultimo.mes)} con ${nombreMes(anterior.mes)}, el último mes de D4 contra el anterior: verde si mejora, rojo si empeora y gris si no es bueno ni malo. La minilínea va por semana completa de D4.`,
      ],
      [
        "% en SLA (K1)",
        "Incidentes con CumpleSla = 1 entre los que tienen fecha de resolución. D1: la meta de SLA de la fuente no es pública; el dato es made_sla del último evento.",
      ],
      [
        "Curva principal",
        "Cada punto es una semana de resolución, de lunes a domingo, recortada a marzo y mayo; con Todo el registro, un mes. El área gris es el backlog a cada fecha (K5), en el eje derecho. Pase el cursor por un punto para ver el desglose.",
      ],
      [
        "Fuera de SLA (K2)",
        "Incidentes resueltos con CumpleSla = 0 por prioridad. El azul marca la prioridad que más pesa; el resto va en gris.",
      ],
      ["Historias", "Cada tarjeta resume el hallazgo de otra página y lleva a ella."],
    ],
  };
}

// SLA y resolución

/**
 * Indica si una prioridad es alta (Critical o High), las de la paradoja.
 * @param {{prioridad: string}} fila - fila de slaPorPrioridad.
 * @returns {boolean} true para los niveles 1 y 2.
 */
function esPrioridadAlta(fila) {
  return NIVELES_ALTOS.includes(fila.prioridad.slice(0, 1));
}

/**
 * Arma el tooltip de una prioridad: tiempos y los grupos con más incidentes fuera de SLA.
 * @param {object} fila - fila de slaPorPrioridad.
 * @returns {string} el HTML del tooltip.
 */
function armarTipPrioridad(fila) {
  const celdas = periodoActual()
    .matrizSla.celdas.filter((celda) => celda.prioridad === fila.prioridad && celda.fueraSla > 0)
    .sort((a, b) => b.fueraSla - a.fueraSla)
    .slice(0, 5);
  return contenidoTip({
    encabezado: nombrePrioridad(fila.prioridad),
    cifra: porcentaje(fila.pctSla),
    sufijo: "en SLA",
    fraccion: fila.pctSla,
    filas: [
      ["Mediana a resolución", `${numero(fila.medianaHoras, 1)} h`],
      ["p90 a resolución", `${numero(fila.p90Horas, 1)} h`],
      ...celdas.map((celda) => [escapar(celda.grupo), `${numero(celda.fueraSla)} fuera`]),
    ],
    nota: "Grupos con más incidentes fuera de SLA, entre los 10 que más fallan",
  });
}

/**
 * Dibuja los chupetines de % en SLA por prioridad, con el punto escalado por volumen.
 * @param {{x: number, y: number, w: number, h: number}} zona - posición del panel.
 * @param {object} tips - mapa de tooltips de la página.
 * @returns {string} el panel.
 */
function dibujarChupetines(zona, tips) {
  const datosPeriodo = periodoActual();
  const filas = datosPeriodo.slaPorPrioridad;
  const total = datosPeriodo.tarjetas.pctSla;
  const marco = { x0: 200, x1: 1060, y0: 130, y1: 376 };
  const xPct = escalaLineal(0, 1, marco.x0, marco.x1);
  const mayorVolumen = Math.max(...filas.map((fila) => fila.resueltos));
  let svg = [0, 0.25, 0.5, 0.75, 1]
    .map((marca) => `<path d="M${xPct(marca)},${marco.y0} V${marco.y1}" stroke="${color("reja")}"/>`)
    .join("");
  svg += `<path d="M${xPct(total)},${marco.y0 - 8} V${marco.y1}" stroke="${color("tintaSuave")}" stroke-dasharray="4 4"/>`;
  let html = rotulo({
    x: xPct(total) - 70,
    y: marco.y0 - 30,
    w: 140,
    texto: `Total ${porcentaje(total)}`,
    alinear: "center",
    clase: "eje fuerte",
  });
  html += [0, 0.25, 0.5, 0.75, 1]
    .map((marca) => rotulo({ x: xPct(marca) - 30, y: marco.y1 + 8, texto: porcentaje(marca, 0), alinear: "center" }))
    .join("");
  filas.forEach((fila, indice) => {
    const y = 158 + indice * 58;
    const x = xPct(fila.pctSla);
    const radio = 6 + 22 * Math.sqrt(fila.resueltos / mayorVolumen);
    const tono = esPrioridadAlta(fila) ? color("principal") : color("filtroBorde");
    svg += `<path d="M${marco.x0},${y} H${Math.max(marco.x0, x - radio)}" stroke="${tono}" stroke-width="2.5"/><circle cx="${x}" cy="${y}" r="${radio}" fill="${tono}" fill-opacity="0.9" stroke="${color("panel")}" stroke-width="2"/>`;
    html += rotulo({
      x: 24,
      y: y - 10,
      w: 160,
      texto: nombrePrioridad(fila.prioridad),
      alinear: "right",
      clase: "eje oscuro",
    });
    html += rotulo({
      x: x + radio + 10,
      y: y - 10,
      w: 220,
      texto: `${porcentaje(fila.pctSla)} (${numero(fila.enSla)} de ${numero(fila.resueltos)})`,
      clase: "eje oscuro",
    });
    tips[`prioridad-${indice}`] = armarTipPrioridad(fila);
    html += zonaTip(
      { x: 16, y: y - 26, w: zona.w - 32, h: 52 },
      `prioridad-${indice}`,
      `${nombrePrioridad(fila.prioridad)}: ${porcentaje(fila.pctSla)} en SLA`,
    );
  });
  const altas = filas.filter(esPrioridadAlta);
  const enAltas = altas.reduce((suma, fila) => suma + fila.enSla, 0);
  const resueltasAltas = altas.reduce((suma, fila) => suma + fila.resueltos, 0);
  html += pastilla({
    x: 384,
    y: 174,
    cifra: `${altas.map((fila) => nombrePrioridad(fila.prioridad)).join(" y ")}:`,
    texto: ` ${numero(enAltas)} de ${numero(resueltasAltas)} en SLA, la paradoja de la prioridad`,
  });
  const [primera, segunda] = altas;
  return panel({
    zona,
    aria: "% en SLA por prioridad",
    que: "% en SLA por prioridad; el punto crece con los incidentes resueltos",
    extra: insignia("D1: meta no pública", EXPLICACION_D1) + insigniaPeriodo(),
    dice: `${nombrePrioridad(primera.prioridad)} cumple el SLA en ${porcentaje(primera.pctSla)} (${numero(primera.enSla)} de ${numero(primera.resueltos)}) y ${nombrePrioridad(segunda.prioridad)} en ${porcentaje(segunda.pctSla)} (${numero(segunda.enSla)} de ${numero(segunda.resueltos)})`,
    derecha: leyenda([
      { glifo: "punto", rol: "principal", texto: "Prioridad alta" },
      { glifo: "punto", rol: "filtroBorde", texto: "Resto" },
    ]),
    cuerpo: capaSvg(zona, svg, "% en SLA por prioridad") + html,
  });
}

/**
 * Formatea el borde de un tramo del histograma.
 * @param {number} horas - el borde en horas.
 * @returns {string} como "15 min" o "2.048 h".
 */
function etiquetarBorde(horas) {
  return horas < 1 ? `${numero(horas * 60)} min` : `${numero(horas)} h`;
}

/**
 * Dibuja el histograma de horas a resolución en escala base 2, con mediana y p90.
 * @param {{x: number, y: number, w: number, h: number}} zona - posición del panel.
 * @returns {string} el panel.
 */
function dibujarHistograma(zona) {
  const datosPeriodo = periodoActual();
  const tramos = datosPeriodo.histogramaHoras;
  const tarjetas = datosPeriodo.tarjetas;
  const marco = { x0: 72, ancho: (zona.w - 96) / tramos.length, y1: 352, alto: 220 };
  const tope = Math.max(...tramos.map((tramo) => tramo.incidentes)) * 1.06;
  const xTramo = (indice) => marco.x0 + indice * marco.ancho;
  const xHoras = (horas) => xTramo(Math.log2(horas) + 3);
  const altura = (valor) => (valor / tope) * marco.alto;
  let svg = `<path d="M${marco.x0},${marco.y1} H${xTramo(tramos.length)}" stroke="${color("reja")}"/>`;
  let html = "";
  tramos.forEach((tramo, indice) => {
    const alto = altura(tramo.incidentes);
    svg += `<rect x="${xTramo(indice) + 8}" y="${marco.y1 - alto}" width="${marco.ancho - 16}" height="${alto}" rx="4" fill="${color("filtroBorde")}"/>`;
    html += rotulo({
      x: xTramo(indice),
      y: marco.y1 - alto - 20,
      w: marco.ancho,
      texto: numero(tramo.incidentes),
      alinear: "center",
      clase: "eje oscuro",
    });
    if (indice > 0) {
      html += rotulo({
        x: xTramo(indice) - 30,
        y: marco.y1 + 8,
        texto: etiquetarBorde(tramo.desdeHoras),
        alinear: "center",
      });
    }
  });
  const marcas = [
    { horas: tarjetas.medianaHoras, texto: `Mediana ${numero(tarjetas.medianaHoras, 1)} h`, trazos: "" },
    { horas: tarjetas.p90Horas, texto: `p90 ${numero(tarjetas.p90Horas, 1)} h`, trazos: ' stroke-dasharray="5 4"' },
  ];
  marcas.forEach((marca) => {
    const x = xHoras(marca.horas);
    svg += `<path d="M${x},${marco.y1 - marco.alto - 24} V${marco.y1}" stroke="${color("principal")}" stroke-width="2"${marca.trazos}/>`;
    html += rotulo({ x: x + 6, y: marco.y1 - marco.alto - 30, w: 160, texto: marca.texto, clase: "eje principal" });
  });
  const menosDeUnaHora = tramos.slice(0, 3).reduce((suma, tramo) => suma + tramo.incidentes, 0);
  const segundaModa = tramos.slice(9, 12).reduce((suma, tramo) => suma + tramo.incidentes, 0);
  html += pastilla({ x: xTramo(0) + 4, y: 384, cifra: numero(menosDeUnaHora), texto: " en menos de 1 h" });
  html += pastilla({
    x: xTramo(9) + 4,
    y: 384,
    cifra: numero(segundaModa),
    texto: " entre 64 y 512 h: la segunda moda",
  });
  return panel({
    zona,
    aria: "Distribución de horas a resolución",
    que: "Horas a resolución en escala base 2, desde 15 minutos (K3, D5)",
    extra: insigniaPeriodo(),
    dice: `La mitad se resuelve en menos de ${numero(tarjetas.medianaHoras, 1)} h y el 10 % tarda más de ${numero(tarjetas.p90Horas / 24, 0)} días`,
    derecha: leyenda([
      { glifo: "linea", rol: "principal", texto: "Mediana" },
      { glifo: "trazos", rol: "principal", texto: "p90" },
    ]),
    cuerpo: capaSvg(zona, svg, "Histograma de horas a resolución") + html,
  });
}

/**
 * Dibuja la mediana y el p90 por mes en escala logarítmica.
 * @param {{x: number, y: number, w: number, h: number}} zona - posición del panel.
 * @returns {string} el panel.
 */
function dibujarTendencia(zona) {
  const meses = esTodoElRegistro() ? fuente.datos.porMes.filter((mes) => mes.resueltos > 0) : mesesRepresentativos();
  const marco = { x0: 120, x1: zona.w - 60, y0: 128, y1: 252 };
  const xMes = escalaLineal(0, Math.max(meses.length - 1, 1), marco.x0, marco.x1);
  const yHoras = (horas) => marco.y1 - (Math.log2(Math.max(horas, 1)) / 9) * (marco.y1 - marco.y0);
  let svg = [1, 8, 64, 512]
    .map((horas) => `<path d="M${marco.x0 - 20},${yHoras(horas)} H${marco.x1 + 20}" stroke="${color("reja")}"/>`)
    .join("");
  let html = [1, 8, 64, 512]
    .map((horas) => rotulo({ x: 14, y: yHoras(horas) - 9, w: 40, texto: `${numero(horas)} h`, alinear: "right" }))
    .join("");
  const series = [
    { campo: "p90Horas", rol: "filtroBorde", trazos: ' stroke-dasharray="5 4"' },
    { campo: "medianaHoras", rol: "principal", trazos: "" },
  ];
  series.forEach((serie) => {
    const puntos = meses.map((mes, indice) => ({ x: xMes(indice), y: yHoras(mes[serie.campo]) }));
    svg += `<path d="${trazo(puntos)}" fill="none" stroke="${color(serie.rol)}" stroke-width="2.5"${serie.trazos}/>`;
    svg += puntos.map((punto) => `<circle cx="${punto.x}" cy="${punto.y}" r="4" fill="${color(serie.rol)}"/>`).join("");
    if (meses.length <= 4) {
      html += puntos
        .map((punto, indice) =>
          rotulo({
            x: punto.x - 40,
            y: punto.y - 26,
            w: 80,
            texto: `${numero(meses[indice][serie.campo], 1)} h`,
            alinear: "center",
            clase: "eje oscuro",
          }),
        )
        .join("");
    }
  });
  const paso = Math.ceil(meses.length / 6);
  html += meses
    .map((mes, indice) =>
      indice % paso === 0
        ? rotulo({
            x: xMes(indice) - 40,
            y: marco.y1 + 14,
            w: 80,
            texto: meses.length > 4 ? mesCorto(mes.mes) : nombreMes(mes.mes),
            alinear: "center",
            clase: "eje fuerte",
          })
        : "",
    )
    .join("");
  const primero = meses[0];
  const ultimo = meses.at(-1);
  const verbo = ultimo.medianaHoras < primero.medianaHoras ? "cayó" : "subió";
  const minimoP90 = Math.min(...meses.map((mes) => mes.p90Horas));
  return panel({
    zona,
    aria: "Mediana y p90 por mes",
    que: "Mediana y p90 de horas a resolución por mes (K3)",
    dice: `La mediana ${verbo} de ${numero(primero.medianaHoras, 1)} h a ${numero(ultimo.medianaHoras, 1)} h; el p90 no bajó de ${numero(minimoP90, 0)} h`,
    tamano: "mediano",
    derecha: leyenda([
      { glifo: "linea", rol: "principal", texto: "Mediana" },
      { glifo: "trazos", rol: "filtroBorde", texto: "p90" },
    ]),
    cuerpo: capaSvg(zona, svg, "Mediana y p90 por mes, escala logarítmica") + html,
  });
}

/**
 * Resume cada grupo de la matriz: resueltos, fuera de SLA y % que cumple.
 * @param {object} matriz - matrizSla del período.
 * @returns {{grupo: string, resueltos: number, fuera: number, pct: number}[]} un resumen por grupo.
 */
function resumirGrupos(matriz) {
  return matriz.grupos.map((grupo) => {
    const propias = matriz.celdas.filter((celda) => celda.grupo === grupo);
    const resueltos = propias.reduce((suma, celda) => suma + celda.resueltos, 0);
    const fuera = propias.reduce((suma, celda) => suma + celda.fueraSla, 0);
    return { grupo, resueltos, fuera, pct: resueltos ? 1 - fuera / resueltos : 0 };
  });
}

/**
 * Dibuja la matriz de incidentes fuera de SLA por grupo y prioridad.
 * @param {{x: number, y: number, w: number, h: number}} zona - posición del panel.
 * @returns {string} el panel.
 */
function dibujarMatriz(zona) {
  const matriz = periodoActual().matrizSla;
  const resumen = resumirGrupos(matriz);
  const columnas = { grupo: 24, primera: 130, ancho: 86, cumple: 486 };
  let html = matriz.prioridades
    .map((prioridad, indice) =>
      rotulo({
        x: columnas.primera + indice * columnas.ancho,
        y: 116,
        w: columnas.ancho - 6,
        texto: nombrePrioridad(prioridad),
        alinear: "center",
        clase: "eje fuerte",
      }),
    )
    .join("");
  html += rotulo({ x: columnas.cumple, y: 116, w: 90, texto: "% cumple", alinear: "right", clase: "eje fuerte" });
  resumen.forEach((fila, indiceFila) => {
    const y = 146 + indiceFila * 40;
    html += rotulo({ x: columnas.grupo, y: y + 9, w: 100, texto: fila.grupo, clase: "eje oscuro" });
    matriz.prioridades.forEach((prioridad, indice) => {
      const celda = matriz.celdas.find(
        (candidata) => candidata.prioridad === prioridad && candidata.grupo === fila.grupo,
      );
      const fraccion = celda && celda.resueltos ? celda.fueraSla / celda.resueltos : 0;
      const fondo = celda
        ? `background:${color("principal")}${Math.round((0.06 + 0.39 * fraccion) * 255)
            .toString(16)
            .padStart(2, "0")}`
        : `background:${color("chip")}`;
      const texto = celda ? numero(celda.fueraSla) : "";
      html += `<span class="celda" title="${escapar(`${fila.grupo}, ${nombrePrioridad(prioridad)}: ${texto} fuera de SLA`)}" style="left:${columnas.primera + indice * columnas.ancho}px;top:${y}px;width:${columnas.ancho - 6}px;${fondo}">${texto}</span>`;
    });
    html += rotulo({
      x: columnas.cumple,
      y: y + 9,
      w: 90,
      texto: porcentaje(fila.pct),
      alinear: "right",
      clase: "eje oscuro",
    });
  });
  const mayorVolumen = resumen.reduce((tope, fila) => (fila.resueltos > tope.resueltos ? fila : tope));
  const peor = resumen.reduce((tope, fila) => (fila.pct < tope.pct ? fila : tope));
  return panel({
    zona,
    aria: "Fuera de SLA por grupo y prioridad",
    que: "Fuera de SLA por grupo y prioridad: los 10 grupos que más fallan (K2)",
    dice: `${mayorVolumen.grupo} cumple ${porcentaje(mayorVolumen.pct)} con ${numero(mayorVolumen.resueltos)} resueltos; ${peor.grupo}, ${porcentaje(peor.pct)}`,
    tamano: "mediano",
    cuerpo: html,
  });
}

/**
 * Dibuja la página SLA y resolución.
 * @returns {object} titular, contexto, html, tips, marcadores y ayuda.
 */
function dibujarSla() {
  const datosPeriodo = periodoActual();
  const tarjetas = datosPeriodo.tarjetas;
  const altas = datosPeriodo.slaPorPrioridad.filter(esPrioridadAlta);
  const tips = {};
  const html =
    dibujarChupetines({ x: COLUMNA_ANCHA.x, y: CONTENIDO.y, w: COLUMNA_ANCHA.ancho, h: 432 }, tips) +
    dibujarHistograma({ x: COLUMNA_ANCHA.x, y: 612, w: COLUMNA_ANCHA.ancho, h: 432 }) +
    dibujarTendencia({ x: COLUMNA_ANGOSTA.x, y: CONTENIDO.y, w: COLUMNA_ANGOSTA.ancho, h: 300 }) +
    dibujarMatriz({ x: COLUMNA_ANGOSTA.x, y: 480, w: COLUMNA_ANGOSTA.ancho, h: 564 });
  const moderada = datosPeriodo.slaPorPrioridad.find((fila) => fila.prioridad.startsWith("3"));
  return {
    titular: [
      { texto: "Las prioridades altas casi no cumplen el SLA: " },
      {
        texto: altas.map((fila) => `${nombrePrioridad(fila.prioridad)} ${porcentaje(fila.pctSla)}`).join(" y "),
        resalte: true,
      },
      { texto: `, contra ${porcentaje(moderada.pctSla)} de Moderate` },
    ],
    contexto: `${TEXTO_PERIODO[estado.periodo]}: ${numero(tarjetas.conResolucion)} resueltos; mediana de ${numero(tarjetas.medianaHoras, 1)} h y p90 de ${numero(tarjetas.p90Horas, 1)} h`,
    html,
    tips,
    marcadores: [
      { n: 1, x: 82, y: 154 },
      { n: 2, x: 82, y: 598 },
      { n: 3, x: 1282, y: 154 },
      { n: 4, x: 1282, y: 466 },
    ],
    ayuda: [
      [
        "% en SLA por prioridad (K1)",
        "Incidentes con CumpleSla = 1 entre los resueltos de cada prioridad. El punto crece con el volumen resuelto; la línea punteada es el total. Pase el cursor por una fila para ver tiempos y grupos.",
      ],
      [
        "Distribución (K3, D5)",
        "Cada barra es un tramo de horas que dobla al anterior, desde 15 minutos. Hay dos modas, una de horas y otra de semanas: por eso la mediana es la cifra principal y el promedio (MTTR) es secundario.",
      ],
      ["Tendencia", "Mediana y p90 por mes de resolución, en escala logarítmica para ver los dos en el mismo eje."],
      [
        "Matriz (K2)",
        "Incidentes fuera de SLA por grupo final y prioridad. El tono crece con la proporción fuera de SLA de la celda.",
      ],
    ],
  };
}

export const PAGINAS = [
  { id: "p1", nombre: "Resumen", dibujar: dibujarResumen },
  { id: "p2", nombre: "SLA y resolución", dibujar: dibujarSla },
  ...DIBUJO_DETALLE,
];
