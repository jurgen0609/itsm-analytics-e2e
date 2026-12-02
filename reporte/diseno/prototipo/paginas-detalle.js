// Propósito : dibuja las páginas de detalle del prototipo (Backlog, Flujo, Tiempo en espera y Calidad de datos) en el
//             lenguaje firmado, con un protagonista por página y la ayuda "¿Cómo leer?".
// Entradas  : las cifras de prototipo/datos.json y el estado (modo y período) de comun.js.
// Salidas   : por página, el titular, el contexto, el HTML del contenido, los tooltips y la ayuda.

import {
  COLUMNA_ANCHA,
  COLUMNA_ANGOSTA,
  CONTENIDO,
  TEXTO_PERIODO,
  anotacion,
  backlogEnRango,
  caja,
  capaSvg,
  color,
  contenidoTip,
  diaMes,
  diasEntre,
  escalaLineal,
  escapar,
  estado,
  fechaLarga,
  fuente,
  grupoCorto,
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
  redondearArriba,
  rotulo,
  sumarDias,
  tarjetaKpi,
  trazo,
  zonaTip,
} from "./comun.js";

const DIAS_SEMANA = 7;
const DIAS_MINIMOS_ROTULO = 10;
const RUTAS_VISIBLES = 10;
const ETIQUETA_OTROS = "Otros grupos";
const ESTILO_TRAMOS = [
  { rol: "filtroBorde", opacidad: 0.25 },
  { rol: "filtroBorde", opacidad: 0.55 },
  { rol: "filtroBorde", opacidad: 1 },
  { rol: "principal", opacidad: 1 },
];
const ORDEN_CAPAS = ["raw", "silver", "gold", "ctrl"];
const FILAS_MOSAICO = 4;
const EXPLICACION_H7 =
  "El log no trae todas las actualizaciones: las horas por estado se miden entre eventos observados";

/**
 * Agrega a un hex la opacidad como dos dígitos, para fondos de celda.
 * @param {string} hex - color #RRGGBB.
 * @param {number} opacidad - entre 0 y 1.
 * @returns {string} el color #RRGGBBAA.
 */
function conOpacidad(hex, opacidad) {
  const alfa = Math.round(Math.max(0, Math.min(1, opacidad)) * 255);
  return hex.slice(0, 7) + alfa.toString(16).padStart(2, "0");
}

/**
 * Arma una fila de barra horizontal con nombre, barra y cifra, para listas de grupos o prioridades.
 * @param {{y: number, nombre: string, ancho: number, relleno: string, cifra: string, nota?: string}} fila - datos de la fila.
 * @returns {string} la fila posicionada dentro del panel.
 */
function filaBarra(fila) {
  const nota = fila.nota ? `<span class="suave">${escapar(fila.nota)}</span>` : "";
  return `<div class="fila-barra" style="top:${fila.y}px"><span class="fila-nombre">${escapar(fila.nombre)}</span><span class="barra" style="width:${Math.max(3, fila.ancho)}px;background:${fila.relleno}"></span><b>${escapar(fila.cifra)}</b>${nota}</div>`;
}

// Backlog

/**
 * Arma las anotaciones del área de backlog: el pico y la fecha de corte.
 * @param {object} grafico - escalas y fechas del área.
 * @returns {{svg: string, html: string}} las marcas y sus textos.
 */
function anotarBacklog(grafico) {
  const corte = fuente.datos.backlogACorte;
  const pico = { x: grafico.xFecha(grafico.pico.fecha), y: grafico.y(grafico.pico.backlog) };
  const xCorte = grafico.xFecha(corte.fechaCorte);
  const yCorte = grafico.y(corte.backlog);
  const svg = `<path d="M${xCorte},${grafico.marco.y0} V${grafico.marco.y1}" stroke="${color("tinta")}" stroke-dasharray="4 4"/>
    <circle cx="${xCorte}" cy="${yCorte}" r="5" fill="${color("tinta")}" stroke="${color("panel")}" stroke-width="2"/>
    <circle cx="${pico.x}" cy="${pico.y}" r="5" fill="${color("principal")}" stroke="${color("panel")}" stroke-width="2"/>
    <path d="M${pico.x + 6},${pico.y - 2} L${pico.x + 26},${pico.y - 12}" stroke="${color("tintaSuave")}" stroke-width="1.2"/>`;
  const html =
    anotacion({
      x: pico.x + 30,
      y: pico.y - 34,
      cifra: `Pico: ${numero(grafico.pico.backlog)} abiertos`,
      texto: `el ${fechaLarga(grafico.pico.fecha)}`,
      rol: "principal",
    }) +
    pastilla({
      x: xCorte + 12,
      y: yCorte - 40,
      cifra: `Corte ${fechaLarga(corte.fechaCorte)}:`,
      texto: ` ${numero(corte.backlog)} abiertos`,
    });
  return { svg, html };
}

/**
 * Arma los rótulos de mes del área y un tooltip por mes con su máximo y su cierre.
 * @param {object} grafico - escalas, serie y marco del área.
 * @param {object} tips - mapa de tooltips de la página.
 * @returns {string} los rótulos y las zonas sensibles.
 */
function armarMesesBacklog(grafico, tips) {
  const porMes = new Map();
  grafico.serie.forEach((dia) => {
    const mes = dia.fecha.slice(0, 7);
    porMes.set(mes, [...(porMes.get(mes) ?? []), dia]);
  });
  let html = "";
  [...porMes.entries()].forEach(([mes, dias], indice) => {
    const x0 = grafico.xFecha(dias[0].fecha);
    const x1 = grafico.xFecha(dias.at(-1).fecha);
    const maximo = dias.reduce((tope, dia) => (dia.backlog > tope.backlog ? dia : tope));
    // Un mes con pocos días en el borde del registro no lleva rótulo: chocaría con el del mes vecino.
    if (dias.length >= DIAS_MINIMOS_ROTULO) {
      html += rotulo({
        x: (x0 + x1) / 2 - 40,
        y: grafico.marco.y1 + 12,
        w: 80,
        texto: mesCorto(mes),
        alinear: "center",
        clase: "eje fuerte",
      });
    }
    tips[`mes-${indice}`] = contenidoTip({
      encabezado: `${nombreMes(mes)} de ${mes.slice(0, 4)}`,
      cifra: numero(dias.at(-1).backlog),
      sufijo: `abiertos al ${diaMes(dias.at(-1).fecha)}`,
      filas: [
        ["Máximo del mes", numero(maximo.backlog)],
        ["Día del máximo", fechaLarga(maximo.fecha)],
      ],
    });
    html += zonaTip(
      { x: x0, y: grafico.marco.y0, w: Math.max(x1 - x0, 4), h: grafico.marco.y1 - grafico.marco.y0 },
      `mes-${indice}`,
      `${nombreMes(mes)}: backlog`,
    );
  });
  return html;
}

/**
 * Dibuja el área del backlog diario de todo el registro, con el período D4 sombreado.
 * @param {{x: number, y: number, w: number, h: number}} zona - posición del panel.
 * @param {object} tips - mapa de tooltips de la página.
 * @returns {string} el panel.
 */
function dibujarAreaBacklog(zona, tips) {
  const serie = fuente.datos.backlogDiario;
  const desde = serie[0].fecha;
  const { pico } = backlogEnRango(desde, serie.at(-1).fecha);
  const marco = { x0: 72, x1: zona.w - 32, y0: 130, y1: zona.h - 56 };
  const tope = redondearArriba(pico.backlog, 500);
  const xDia = escalaLineal(0, diasEntre(desde, serie.at(-1).fecha), marco.x0, marco.x1);
  const grafico = {
    serie,
    pico,
    marco,
    xFecha: (fecha) => xDia(diasEntre(desde, fecha)),
    y: escalaLineal(0, tope, marco.y1, marco.y0),
  };
  const semanas = fuente.datos.porSemana;
  const bandaX0 = grafico.xFecha(semanas[0].desde);
  const bandaX1 = grafico.xFecha(semanas.at(-1).hasta);
  const puntos = serie.map((dia) => ({ x: grafico.xFecha(dia.fecha), y: grafico.y(dia.backlog) }));
  const notas = anotarBacklog(grafico);
  const svg = `<defs><linearGradient id="degradado-backlog" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${color("principal")}" stop-opacity="0.35"/><stop offset="1" stop-color="${color("principal")}" stop-opacity="0.02"/></linearGradient></defs>
    <rect x="${bandaX0}" y="${marco.y0}" width="${bandaX1 - bandaX0}" height="${marco.y1 - marco.y0}" fill="${conOpacidad(color("filtroBorde"), 0.14)}"/>
    ${[0, 0.5, 1].map((parte) => `<path d="M${marco.x0},${grafico.y(tope * parte)} H${marco.x1}" stroke="${color("reja")}"/>`).join("")}
    <path d="${trazo(puntos)} L${marco.x1},${marco.y1} L${marco.x0},${marco.y1} Z" fill="url(#degradado-backlog)"/>
    <path d="${trazo(puntos)}" fill="none" stroke="${color("principal")}" stroke-width="2"/>${notas.svg}`;
  const ejes =
    [0, 0.5, 1]
      .map((parte) =>
        rotulo({ x: 8, y: grafico.y(tope * parte) - 9, w: 54, texto: numero(tope * parte), alinear: "right" }),
      )
      .join("") +
    rotulo({ x: bandaX0 + 8, y: marco.y1 - 26, w: 220, texto: "Período representativo (D4)", clase: "eje fuerte" });
  const corte = fuente.datos.backlogACorte;
  return panel({
    zona,
    aria: "Backlog al cierre de cada día",
    que: "Incidentes abiertos y sin resolver al cierre de cada día, en todo el registro (K5)",
    dice: `El backlog llegó a ${numero(pico.backlog)} el ${diaMes(pico.fecha)} y al ${fechaLarga(corte.fechaCorte)} quedan ${numero(corte.backlog)} abiertos`,
    derecha: leyenda([
      { glifo: "linea", rol: "principal", texto: "Backlog diario" },
      { glifo: "cuadro", rol: "filtroBorde", opacidad: 0.3, texto: "Período D4" },
    ]),
    cuerpo: capaSvg(zona, svg, "Backlog diario del registro") + ejes + notas.html + armarMesesBacklog(grafico, tips),
  });
}

/**
 * Dibuja una barra partida en tramos de antigüedad.
 * @param {{tramo: string, incidentes: number}[]} tramos - reparto del grupo o del total.
 * @param {(valor: number) => number} ancho - escala de cantidad a píxeles.
 * @returns {string} los segmentos de la barra.
 */
function partirBarra(tramos, ancho) {
  return tramos
    .map((tramo, indice) => {
      const estilo = ESTILO_TRAMOS[indice];
      return `<span style="width:${ancho(tramo.incidentes)}px;background:${conOpacidad(color(estilo.rol), estilo.opacidad)}"></span>`;
    })
    .join("");
}

/**
 * Dibuja el backlog de los grupos con más incidentes, partido por antigüedad.
 * @param {{x: number, y: number, w: number, h: number}} zona - posición del panel.
 * @param {object} tips - mapa de tooltips de la página.
 * @returns {string} el panel.
 */
function dibujarBarrasPartidas(zona, tips) {
  const corte = fuente.datos.backlogACorte;
  const mayor = Math.max(...corte.porGrupo.map((grupo) => grupo.incidentes));
  const ancho = (valor) => (valor / mayor) * (zona.w - 320);
  let html = "";
  corte.porGrupo.forEach((grupo, indice) => {
    const y = 118 + indice * 25;
    html += `<div class="fila-barra" style="top:${y}px;height:22px"><span class="fila-nombre">${escapar(grupo.grupo)}</span><span class="barra-partida">${partirBarra(grupo.antiguedad, ancho)}</span><b>${numero(grupo.incidentes)}</b></div>`;
    tips[`grupo-${indice}`] = contenidoTip({
      encabezado: grupo.grupo,
      cifra: numero(grupo.incidentes),
      sufijo: `abiertos al ${diaMes(corte.fechaCorte)}`,
      filas: grupo.antiguedad.map((tramo) => [tramo.tramo, numero(tramo.incidentes)]),
    });
    html += zonaTip(
      { x: 16, y: y - 2, w: zona.w - 32, h: 25 },
      `grupo-${indice}`,
      `${grupo.grupo}: ${numero(grupo.incidentes)} abiertos`,
    );
  });
  const viejos = (grupo) => grupo.antiguedad.at(-1).incidentes;
  const masViejo = corte.porGrupo.reduce((tope, grupo) => (viejos(grupo) > viejos(tope) ? grupo : tope));
  return panel({
    zona,
    aria: "Backlog por grupo y antigüedad",
    que: `Backlog por grupo al ${fechaLarga(corte.fechaCorte)}, partido por días desde la apertura: los 10 grupos con más incidentes (K5, K6)`,
    dice: `${masViejo.grupo} concentra ${numero(viejos(masViejo))} de los ${numero(corte.antiguedad.at(-1).incidentes)} incidentes con más de 30 días`,
    tamano: "mediano",
    derecha: leyenda(
      corte.antiguedad.map((tramo, indice) => ({
        glifo: "cuadro",
        rol: ESTILO_TRAMOS[indice].rol,
        opacidad: ESTILO_TRAMOS[indice].opacidad,
        texto: tramo.tramo,
      })),
    ),
    cuerpo: html,
  });
}

/**
 * Arma las tres tarjetas de la columna de Backlog.
 * @param {object} pico - el día de mayor backlog.
 * @returns {string} las tres cajas.
 */
function armarTarjetasBacklog(pico) {
  const corte = fuente.datos.backlogACorte;
  const viejos = corte.antiguedad.at(-1).incidentes;
  const ancho = (valor) => (valor / corte.backlog) * 240;
  const barra = `<div class="barra-partida tarjeta-barra">${partirBarra(corte.antiguedad, ancho)}</div>`;
  const tarjetas = [
    {
      etiqueta: `Backlog al ${fechaLarga(corte.fechaCorte)}`,
      valor: numero(corte.backlog),
      nota: "abiertos y sin resolver al cierre del día de corte",
    },
    {
      etiqueta: "Con más de 30 días",
      valor: numero(viejos),
      nota: `${porcentaje(viejos / corte.backlog)} del backlog al corte`,
      cola: barra,
    },
    { etiqueta: "Pico del registro", valor: numero(pico.backlog), nota: `abiertos el ${fechaLarga(pico.fecha)}` },
  ];
  return tarjetas
    .map((tarjeta, indice) =>
      caja(
        { x: COLUMNA_ANGOSTA.x, y: CONTENIDO.y + indice * 164, w: COLUMNA_ANGOSTA.ancho, h: 152 },
        "kpi",
        tarjetaKpi(tarjeta) + (tarjeta.cola ?? ""),
      ),
    )
    .join("");
}

/**
 * Dibuja la página Backlog.
 * @returns {object} titular, contexto, html, tips, marcadores y ayuda.
 */
function dibujarBacklog() {
  const corte = fuente.datos.backlogACorte;
  const serie = fuente.datos.backlogDiario;
  const { pico } = backlogEnRango(serie[0].fecha, serie.at(-1).fecha);
  const viejos = corte.antiguedad.at(-1).incidentes;
  const tips = {};
  const html =
    dibujarAreaBacklog({ x: COLUMNA_ANCHA.x, y: CONTENIDO.y, w: COLUMNA_ANCHA.ancho, h: 480 }, tips) +
    armarTarjetasBacklog(pico) +
    dibujarBarrasPartidas({ x: CONTENIDO.x, y: 660, w: CONTENIDO.ancho, h: 384 }, tips);
  return {
    titular: [
      { texto: `Al ${fechaLarga(corte.fechaCorte)} quedan ` },
      { texto: numero(corte.backlog), resalte: true },
      { texto: " incidentes abiertos; " },
      { texto: numero(viejos), resalte: true },
      { texto: " llevan más de 30 días" },
    ],
    contexto: `Fecha de corte ${fechaLarga(corte.fechaCorte)}; pico del registro de ${numero(pico.backlog)} abiertos el ${fechaLarga(pico.fecha)}`,
    html,
    tips,
    marcadores: [
      { n: 1, x: 82, y: 154 },
      { n: 2, x: 1282, y: 154 },
      { n: 3, x: 82, y: 646 },
    ],
    ayuda: [
      [
        "Backlog a una fecha (K5)",
        "Incidentes abiertos hasta el fin del día cuya resolución (o cierre, si no hay resolución) es posterior. Todos los incidentes terminan cerrados, por eso se reconstruye a cada fecha (H3). La banda marca el período D4. Pase el cursor por un mes para ver su máximo.",
      ],
      [
        "Tarjetas",
        "Cifras a la fecha de corte, que reemplaza al Período en esta página. La barra parte el backlog por antigüedad.",
      ],
      [
        "Antigüedad (K6)",
        "Días desde la apertura hasta la fecha de corte, en tramos de 0 a 1, 2 a 7, 8 a 30 y más de 30. Lo más viejo va en azul; el resto, en grises.",
      ],
    ],
  };
}

// Flujo

/**
 * Elige las rutas de traspaso más frecuentes entre grupos con nombre.
 * @param {object[]} celdas - celdas de la matriz de traspasos.
 * @returns {object[]} las rutas, de mayor a menor.
 */
function elegirRutas(celdas) {
  return celdas
    .filter(
      (celda) => celda.origen !== ETIQUETA_OTROS && celda.destino !== ETIQUETA_OTROS && celda.origen !== celda.destino,
    )
    .sort((a, b) => b.traspasos - a.traspasos)
    .slice(0, RUTAS_VISIBLES);
}

/**
 * Ubica los nodos de un lado del Sankey, de mayor a menor flujo.
 * @param {object[]} rutas - las rutas visibles.
 * @param {string} lado - "origen" o "destino".
 * @param {{y0: number, separacion: number, escala: number}} marco - inicio, separación y píxeles por traspaso.
 * @returns {Map<string, {y: number, alto: number, total: number, cursor: number}>} los nodos por grupo.
 */
function ubicarNodos(rutas, lado, marco) {
  const totales = new Map();
  rutas.forEach((ruta) => totales.set(ruta[lado], (totales.get(ruta[lado]) ?? 0) + ruta.traspasos));
  const nodos = new Map();
  let y = marco.y0;
  [...totales.entries()]
    .sort((a, b) => b[1] - a[1])
    .forEach(([grupo, total]) => {
      nodos.set(grupo, { y, alto: total * marco.escala, total, cursor: y });
      y += total * marco.escala + marco.separacion;
    });
  return nodos;
}

/**
 * Apila las cintas de cada nodo en el orden de los nodos del otro lado, para que se crucen lo menos posible.
 * @param {object[]} rutas - las rutas visibles.
 * @param {Map<string, object>} nodos - los nodos de este lado, de ubicarNodos.
 * @param {string} lado - "origen" o "destino".
 * @param {Map<string, object>} otros - los nodos del otro lado.
 * @param {string} otroLado - "destino" u "origen".
 * @returns {Map<object, number>} la y donde empieza cada cinta en este lado.
 */
function apilarCintas(rutas, nodos, lado, otros, otroLado) {
  const inicios = new Map();
  nodos.forEach((nodo, grupo) => {
    let cursor = nodo.y;
    rutas
      .filter((ruta) => ruta[lado] === grupo)
      .sort((a, b) => otros.get(a[otroLado]).y - otros.get(b[otroLado]).y)
      .forEach((ruta) => {
        inicios.set(ruta, cursor);
        cursor += (ruta.traspasos / nodo.total) * nodo.alto;
      });
  });
  return inicios;
}

/**
 * Arma el tooltip de una ruta, con el flujo de vuelta si existe.
 * @param {object} ruta - la ruta.
 * @param {object} traspasos - bloque de traspasos del período.
 * @returns {string} el HTML del tooltip.
 */
function armarTipRuta(ruta, traspasos) {
  const vuelta = traspasos.celdas.find((celda) => celda.origen === ruta.destino && celda.destino === ruta.origen);
  return contenidoTip({
    encabezado: `${ruta.origen} entrega a ${ruta.destino}`,
    cifra: numero(ruta.traspasos),
    sufijo: "traspasos",
    fraccion: ruta.traspasos / traspasos.total,
    filas: [
      ["Del total de traspasos", porcentaje(ruta.traspasos / traspasos.total)],
      [`De vuelta, de ${escapar(ruta.destino)}`, numero(vuelta ? vuelta.traspasos : 0)],
    ],
  });
}

/**
 * Busca el par de grupos que más se pasan tickets en las dos direcciones.
 * @param {object[]} celdas - celdas de la matriz de traspasos.
 * @returns {{a: string, b: string, total: number}} el par con su suma.
 */
function buscarRebote(celdas) {
  const nombradas = celdas.filter(
    (celda) => celda.origen !== ETIQUETA_OTROS && celda.destino !== ETIQUETA_OTROS && celda.origen < celda.destino,
  );
  let mejor = { a: "", b: "", total: 0 };
  nombradas.forEach((celda) => {
    const vuelta = celdas.find((otra) => otra.origen === celda.destino && otra.destino === celda.origen);
    const total = celda.traspasos + (vuelta ? vuelta.traspasos : 0);
    if (vuelta && total > mejor.total) {
      mejor = { a: celda.origen, b: celda.destino, total };
    }
  });
  return mejor;
}

/**
 * Dibuja el Sankey de las rutas de traspaso más frecuentes.
 * @param {{x: number, y: number, w: number, h: number}} zona - posición del panel.
 * @param {object} tips - mapa de tooltips de la página.
 * @returns {string} el panel.
 */
function dibujarSankey(zona, tips) {
  const traspasos = periodoActual().traspasos;
  const rutas = elegirRutas(traspasos.celdas);
  const totalRutas = rutas.reduce((suma, ruta) => suma + ruta.traspasos, 0);
  const lados = { izquierda: 260, derecha: 900, ancho: 14, y0: 140, alto: zona.h - 220, separacion: 14 };
  const cantidad = Math.max(
    new Set(rutas.map((ruta) => ruta.origen)).size,
    new Set(rutas.map((ruta) => ruta.destino)).size,
  );
  const escala = (lados.alto - lados.separacion * (cantidad - 1)) / totalRutas;
  const marco = { y0: lados.y0, separacion: lados.separacion, escala };
  const origenes = ubicarNodos(rutas, "origen", marco);
  const destinos = ubicarNodos(rutas, "destino", marco);
  const principal = traspasos.masRecibidos[0].grupo;
  const x1 = lados.izquierda + lados.ancho;
  const xMedio = (x1 + lados.derecha) / 2;
  const salidas = apilarCintas(rutas, origenes, "origen", destinos, "destino");
  const llegadas = apilarCintas(rutas, destinos, "destino", origenes, "origen");
  let svg = "";
  rutas.forEach((ruta, indice) => {
    const grosor = ruta.traspasos * escala;
    const a = salidas.get(ruta);
    const b = llegadas.get(ruta);
    const tono =
      ruta.destino === principal ? conOpacidad(color("principal"), 0.5) : conOpacidad(color("filtroBorde"), 0.4);
    tips[`ruta-${indice}`] = armarTipRuta(ruta, traspasos);
    svg += `<path class="cinta" data-tip="ruta-${indice}" d="M${x1},${a} C${xMedio},${a} ${xMedio},${b} ${lados.derecha},${b} L${lados.derecha},${b + grosor} C${xMedio},${b + grosor} ${xMedio},${a + grosor} ${x1},${a + grosor} Z" fill="${tono}"><title>${escapar(`${ruta.origen} entrega a ${ruta.destino}: ${numero(ruta.traspasos)}`)}</title></path>`;
  });
  let html = "";
  const dibujarNodos = (nodos, x, esDerecha) => {
    nodos.forEach((nodo, grupo) => {
      const relleno = grupo === principal ? color("principal") : color("filtroBorde");
      svg += `<rect x="${x}" y="${nodo.y}" width="${lados.ancho}" height="${Math.max(nodo.alto, 2)}" rx="3" fill="${relleno}"/>`;
      const posicion = esDerecha ? { x: x + lados.ancho + 10, alinear: "left" } : { x: x - 210, alinear: "right" };
      const estilo = `left:${posicion.x}px;top:${nodo.y + nodo.alto / 2 - 10}px;width:200px;text-align:${posicion.alinear}`;
      html += `<span class="eje oscuro" style="${estilo}">${escapar(grupo)} <b>${numero(nodo.total)}</b></span>`;
    });
  };
  dibujarNodos(origenes, lados.izquierda, false);
  dibujarNodos(destinos, lados.derecha, true);
  html += rotulo({ x: lados.izquierda - 210, y: 108, w: 224, texto: "Entrega", alinear: "right", clase: "eje fuerte" });
  html += rotulo({ x: lados.derecha, y: 108, w: 200, texto: "Recibe", clase: "eje fuerte" });
  const rebote = buscarRebote(traspasos.celdas);
  html += pastilla({
    x: 24,
    y: zona.h - 52,
    cifra: `${rebote.a} y ${rebote.b}`,
    texto: ` se pasan ${numero(rebote.total)} tickets en las dos direcciones: el rebote más frecuente`,
  });
  const recibidos = traspasos.masRecibidos[0];
  const rutasAlPrincipal = rutas.filter((ruta) => ruta.destino === principal).length;
  return panel({
    zona,
    aria: "Rutas de traspaso más frecuentes",
    que: `Las ${rutas.length} rutas de traspaso más frecuentes entre grupos (K8)`,
    extra: insigniaPeriodo(),
    dice: `${recibidos.grupo} recibe ${numero(recibidos.traspasos)} de los ${numero(traspasos.total)} traspasos y es destino de ${rutasAlPrincipal} de estas ${rutas.length} rutas`,
    derecha: leyenda([
      { glifo: "cuadro", rol: "principal", opacidad: 0.5, texto: `Hacia ${recibidos.grupo}` },
      { glifo: "cuadro", rol: "filtroBorde", opacidad: 0.4, texto: "Otras rutas" },
    ]),
    cuerpo: capaSvg(zona, svg, "Sankey de rutas de traspaso") + html,
  });
}

/**
 * Suma los traspasos de la matriz por origen y por destino.
 * @param {object} traspasos - bloque de traspasos del período.
 * @returns {{porOrigen: Map<string, number>, porDestino: Map<string, number>, maximo: number}} los totales.
 */
function sumarMargenes(traspasos) {
  const porOrigen = new Map();
  const porDestino = new Map();
  let maximo = 1;
  traspasos.celdas.forEach((celda) => {
    porOrigen.set(celda.origen, (porOrigen.get(celda.origen) ?? 0) + celda.traspasos);
    porDestino.set(celda.destino, (porDestino.get(celda.destino) ?? 0) + celda.traspasos);
    maximo = Math.max(maximo, celda.traspasos);
  });
  return { porOrigen, porDestino, maximo };
}

/**
 * Dibuja el mapa de calor de traspasos con totales en los márgenes.
 * @param {{x: number, y: number, w: number, h: number}} zona - posición del panel.
 * @returns {string} el panel.
 */
function dibujarMapaCalor(zona) {
  const traspasos = periodoActual().traspasos;
  const grupos = traspasos.grupos;
  const margenes = sumarMargenes(traspasos);
  const rejilla = { x0: 76, y0: 144, paso: 40 };
  const xTotal = rejilla.x0 + grupos.length * rejilla.paso + 6;
  let html = grupos
    .map((grupo, indice) =>
      rotulo({
        x: rejilla.x0 + indice * rejilla.paso,
        y: 120,
        w: rejilla.paso - 4,
        texto: grupoCorto(grupo),
        alinear: "center",
        clase: "eje fuerte chico",
      }),
    )
    .join("");
  html += rotulo({ x: xTotal, y: 120, w: 60, texto: "Total", alinear: "right", clase: "eje fuerte chico" });
  grupos.forEach((origen, fila) => {
    const y = rejilla.y0 + fila * rejilla.paso;
    html += rotulo({ x: 16, y: y + 10, w: 54, texto: grupoCorto(origen), alinear: "right", clase: "eje oscuro chico" });
    grupos.forEach((destino, columna) => {
      const celda = traspasos.celdas.find((candidata) => candidata.origen === origen && candidata.destino === destino);
      const valor = celda ? celda.traspasos : 0;
      const fondo = valor ? conOpacidad(color("principal"), 0.06 + 0.44 * (valor / margenes.maximo)) : color("chip");
      html += `<span class="celda chica" title="${escapar(`${origen} entrega a ${destino}: ${numero(valor)}`)}" style="left:${rejilla.x0 + columna * rejilla.paso}px;top:${y}px;width:${rejilla.paso - 4}px;height:${rejilla.paso - 4}px;background:${fondo}">${valor ? numero(valor) : ""}</span>`;
    });
    html += rotulo({
      x: xTotal,
      y: y + 10,
      w: 60,
      texto: numero(margenes.porOrigen.get(origen) ?? 0),
      alinear: "right",
      clase: "eje fuerte chico",
    });
  });
  const yTotal = rejilla.y0 + grupos.length * rejilla.paso + 4;
  html += rotulo({ x: 16, y: yTotal + 6, w: 54, texto: "Total", alinear: "right", clase: "eje fuerte chico" });
  html += grupos
    .map((destino, columna) =>
      rotulo({
        x: rejilla.x0 + columna * rejilla.paso - 2,
        y: yTotal + 6,
        w: rejilla.paso,
        texto: numero(margenes.porDestino.get(destino) ?? 0),
        alinear: "center",
        clase: "eje fuerte chico",
      }),
    )
    .join("");
  const principal = traspasos.masRecibidos[0].grupo;
  const propio = traspasos.celdas.find((celda) => celda.origen === principal && celda.destino === principal);
  const participa =
    (margenes.porOrigen.get(principal) ?? 0) +
    (margenes.porDestino.get(principal) ?? 0) -
    (propio ? propio.traspasos : 0);
  return panel({
    zona,
    aria: "Mapa de calor de traspasos",
    que: "Traspasos: entrega (filas) por recibe (columnas), con totales en los márgenes",
    dice: `${principal} participa en ${porcentaje(participa / traspasos.total)} de los traspasos, como origen o destino`,
    tamano: "mediano",
    cuerpo: html,
  });
}

/**
 * Dibuja la página Flujo.
 * @returns {object} titular, contexto, html, tips, marcadores y ayuda.
 */
function dibujarFlujo() {
  const datosPeriodo = periodoActual();
  const traspasos = datosPeriodo.traspasos;
  const tarjetas = datosPeriodo.tarjetas;
  const tips = {};
  const anchoTarjeta = (COLUMNA_ANGOSTA.ancho - 12) / 2;
  const html =
    dibujarSankey({ x: COLUMNA_ANCHA.x, y: CONTENIDO.y, w: COLUMNA_ANCHA.ancho, h: 876 }, tips) +
    caja(
      { x: COLUMNA_ANGOSTA.x, y: CONTENIDO.y, w: anchoTarjeta, h: 156 },
      "kpi",
      tarjetaKpi({
        etiqueta: "Reasignaciones por incidente",
        valor: numero(tarjetas.reasignacionesPromedio, 2),
        nota: "promedio sobre los abiertos (K7)",
        extra: insigniaPeriodo(true),
      }),
    ) +
    caja(
      { x: COLUMNA_ANGOSTA.x + anchoTarjeta + 12, y: CONTENIDO.y, w: anchoTarjeta, h: 156 },
      "kpi",
      tarjetaKpi({
        etiqueta: "Reabiertos",
        valor: numero(tarjetas.reabiertos),
        nota: `${numero(datosPeriodo.vueltasDesdeResuelto)} vuelven desde Resolved en el log (RA01)`,
      }),
    ) +
    dibujarMapaCalor({ x: COLUMNA_ANGOSTA.x, y: 336, w: COLUMNA_ANGOSTA.ancho, h: 708 });
  return {
    titular: [
      { texto: numero(traspasos.total), resalte: true },
      { texto: ` traspasos entre grupos; ${traspasos.masRecibidos[0].grupo} recibe ` },
      { texto: porcentaje(traspasos.masRecibidos[0].traspasos / traspasos.total), resalte: true },
    ],
    contexto: `${TEXTO_PERIODO[estado.periodo]}: ${numero(tarjetas.reasignacionesPromedio, 2)} reasignaciones por incidente; ${numero(tarjetas.reabiertos)} reabiertos (${porcentaje(tarjetas.tasaReapertura)})`,
    html,
    tips,
    marcadores: [
      { n: 1, x: 82, y: 154 },
      { n: 2, x: 1282, y: 154 },
      { n: 3, x: 1282, y: 322 },
    ],
    ayuda: [
      [
        "Traspaso (K8)",
        "Evento en que cambia el grupo asignado y los dos grupos son conocidos. El Sankey muestra las 10 rutas más frecuentes entre grupos con nombre; el ancho de cada cinta es su cantidad. Pase el cursor por una cinta para ver la ruta y su vuelta.",
      ],
      [
        "Reasignaciones (K7) y reaperturas (K9)",
        "Suma de reassignment_count del último evento sobre incidentes abiertos. RA01 compara las vueltas desde Resolved en el log con reopen_count: avisa si difieren más de 5 %.",
      ],
      [
        "Mapa de calor",
        "Los 10 grupos con más movimiento; el resto suma en Otros, así la matriz conserva el total. El tono crece con la cantidad.",
      ],
    ],
  };
}

// Tiempo en espera

/**
 * Dibuja la anatomía de un ticket: las horas promedio por estado, en orden de línea de tiempo.
 * @param {{x: number, y: number, w: number, h: number}} zona - posición del panel.
 * @returns {string} el panel.
 */
function dibujarAnatomia(zona) {
  const espera = periodoActual().espera;
  const clases = Object.fromEntries(espera.composicion.map((clase) => [clase.clase, clase]));
  const segmentos = [
    { nombre: "Cola", clase: clases.Cola, relleno: conOpacidad(color("principal"), 0.55) },
    { nombre: "Trabajo", clase: clases.Trabajo, relleno: color("filtroBorde") },
    { nombre: "Espera", clase: clases.Espera, relleno: color("principal") },
    { nombre: "Resuelto previo", clase: espera.composicion[3], relleno: color("grisTenue") },
  ];
  const total = segmentos.reduce((suma, segmento) => suma + segmento.clase.promedioHoras, 0);
  const barra = { x0: 24, ancho: zona.w - 48, y: 168, alto: 44 };
  let x = barra.x0;
  let svg = "";
  let html = "";
  segmentos.forEach((segmento, indice) => {
    const ancho = (segmento.clase.promedioHoras / total) * barra.ancho;
    const esUltimo = indice === segmentos.length - 1;
    svg += `<rect x="${x}" y="${barra.y}" width="${Math.max(ancho - 3, 2)}" height="${barra.alto}" rx="6" fill="${segmento.relleno}"/>`;
    const rotuloX = esUltimo ? barra.x0 + barra.ancho - 220 : x;
    const alinear = esUltimo ? "right" : "left";
    html += rotulo({ x: rotuloX, y: 112, w: 220, texto: segmento.nombre, alinear, clase: "eje fuerte" });
    html += rotulo({
      x: rotuloX,
      y: 130,
      w: 220,
      texto: `${numero(segmento.clase.promedioHoras, 1)} h, ${porcentaje(segmento.clase.pct)}`,
      alinear,
      clase: "cifra-segmento",
    });
    x += ancho;
  });
  const sinTrabajo = clases.Cola.pct + clases.Espera.pct;
  html += pastilla({
    x: barra.x0,
    y: barra.y + barra.alto + 16,
    cifra: `Cola y espera: ${porcentaje(sinTrabajo)}`,
    texto: " de las horas, sin nadie trabajando el ticket",
  });
  html += rotulo({
    x: barra.x0 + barra.ancho - 300,
    y: barra.y + barra.alto + 20,
    w: 300,
    texto: `Total ${numero(total, 1)} h por incidente resuelto (MTTR)`,
    alinear: "right",
  });
  const dice =
    clases.Espera.pct > clases.Trabajo.pct
      ? `La espera (${porcentaje(clases.Espera.pct)}) supera al trabajo (${porcentaje(clases.Trabajo.pct)}); con la cola, ${porcentaje(sinTrabajo)} de las horas pasan sin trabajo`
      : `Cola y espera suman ${porcentaje(sinTrabajo)} de las horas a resolución; el trabajo, ${porcentaje(clases.Trabajo.pct)}`;
  return panel({
    zona,
    aria: "Anatomía de un ticket",
    que: "Anatomía de un ticket: horas promedio por incidente resuelto, por estado (K10, D2)",
    extra: insignia("H7: aproximación", EXPLICACION_H7) + insigniaPeriodo(),
    dice,
    cuerpo: capaSvg(zona, svg, "Horas promedio por estado") + html,
  });
}

/**
 * Dibuja las pesas de trabajo contra espera por prioridad.
 * @param {{x: number, y: number, w: number, h: number}} zona - posición del panel.
 * @param {object} tips - mapa de tooltips de la página.
 * @returns {string} el panel.
 */
function dibujarPesas(zona, tips) {
  const filas = periodoActual().espera.porPrioridad;
  const marco = { x0: 200, x1: zona.w - 88, y0: 130, y1: 470 };
  const xPct = escalaLineal(0, 1, marco.x0, marco.x1);
  let svg = [0, 0.25, 0.5, 0.75, 1]
    .map((marca) => `<path d="M${xPct(marca)},${marco.y0} V${marco.y1}" stroke="${color("reja")}"/>`)
    .join("");
  let html = [0, 0.25, 0.5, 0.75, 1]
    .map((marca) => rotulo({ x: xPct(marca) - 30, y: marco.y1 + 8, texto: porcentaje(marca, 0), alinear: "center" }))
    .join("");
  filas.forEach((fila, indice) => {
    const y = 176 + indice * 86;
    const xEspera = xPct(fila.pctEspera);
    const xTrabajo = xPct(fila.pctTrabajo);
    svg += `<path d="M${xTrabajo},${y} H${xEspera}" stroke="${color("reja")}" stroke-width="8" stroke-linecap="round"/>`;
    svg += `<circle cx="${xTrabajo}" cy="${y}" r="9" fill="${color("filtroBorde")}"/><circle cx="${xEspera}" cy="${y}" r="9" fill="${color("principal")}"/>`;
    html += rotulo({
      x: 24,
      y: y - 10,
      w: 156,
      texto: nombrePrioridad(fila.nombre),
      alinear: "right",
      clase: "eje oscuro",
    });
    const esperaDerecha = xEspera >= xTrabajo;
    html += rotulo({
      x: esperaDerecha ? xEspera + 16 : xEspera - 96,
      y: y - 10,
      w: 80,
      texto: porcentaje(fila.pctEspera),
      alinear: esperaDerecha ? "left" : "right",
      clase: "eje principal",
    });
    html += rotulo({
      x: esperaDerecha ? xTrabajo - 96 : xTrabajo + 16,
      y: y - 10,
      w: 80,
      texto: porcentaje(fila.pctTrabajo),
      alinear: esperaDerecha ? "right" : "left",
      clase: "eje oscuro",
    });
    tips[`pesa-${indice}`] = contenidoTip({
      encabezado: nombrePrioridad(fila.nombre),
      cifra: porcentaje(fila.pctEspera),
      sufijo: "en espera",
      fraccion: fila.pctEspera,
      filas: [
        ["En trabajo", porcentaje(fila.pctTrabajo)],
        ["En cola y resuelto previo", porcentaje(1 - fila.pctEspera - fila.pctTrabajo)],
        ["Horas a resolución", numero(fila.horas)],
      ],
    });
    html += zonaTip(
      { x: 16, y: y - 30, w: zona.w - 32, h: 60 },
      `pesa-${indice}`,
      `${nombrePrioridad(fila.nombre)}: ${porcentaje(fila.pctEspera)} en espera`,
    );
  });
  const esperaMayor = filas.filter((fila) => fila.pctEspera > fila.pctTrabajo);
  const brecha = (fila) => fila.pctEspera - fila.pctTrabajo;
  const mayor = filas.reduce((tope, fila) => (brecha(fila) > brecha(tope) ? fila : tope));
  const dice =
    esperaMayor.length === 1
      ? `Solo en ${nombrePrioridad(mayor.nombre)} la espera (${porcentaje(mayor.pctEspera)}) supera al trabajo (${porcentaje(mayor.pctTrabajo)})`
      : `En ${esperaMayor.length} de ${filas.length} prioridades la espera supera al trabajo; la mayor brecha, ${nombrePrioridad(mayor.nombre)}`;
  return panel({
    zona,
    aria: "Trabajo contra espera por prioridad",
    que: "% de las horas a resolución en trabajo y en espera, por prioridad (K10)",
    dice,
    derecha: leyenda([
      { glifo: "punto", rol: "principal", texto: "Espera" },
      { glifo: "punto", rol: "filtroBorde", texto: "Trabajo" },
    ]),
    cuerpo: capaSvg(zona, svg, "Pesas de trabajo contra espera por prioridad") + html,
  });
}

/**
 * Dibuja el % del tiempo en espera de los grupos con más horas.
 * @param {{x: number, y: number, w: number, h: number}} zona - posición del panel.
 * @returns {string} el panel.
 */
function dibujarEsperaPorGrupo(zona) {
  const grupos = [...periodoActual().espera.porGrupo].sort((a, b) => b.pctEspera - a.pctEspera);
  const mayor = grupos[0];
  const html = grupos
    .map((grupo, indice) =>
      filaBarra({
        y: 116 + indice * 42,
        nombre: grupo.nombre,
        ancho: (grupo.pctEspera / mayor.pctEspera) * 300,
        relleno: grupo === mayor ? color("principal") : color("filtroBorde"),
        cifra: porcentaje(grupo.pctEspera),
      }),
    )
    .join("");
  return panel({
    zona,
    aria: "% del tiempo en espera por grupo",
    que: "% del tiempo en espera: los 10 grupos con más horas a resolución",
    extra: insignia("H7", EXPLICACION_H7),
    dice: `${mayor.nombre} pasa ${porcentaje(mayor.pctEspera)} de sus horas en espera, el más alto`,
    tamano: "mediano",
    cuerpo: html,
  });
}

/**
 * Dibuja la página Tiempo en espera.
 * @returns {object} titular, contexto, html, tips, marcadores y ayuda.
 */
function dibujarEspera() {
  const datosPeriodo = periodoActual();
  const clases = Object.fromEntries(datosPeriodo.espera.composicion.map((clase) => [clase.clase, clase]));
  const tips = {};
  const html =
    dibujarAnatomia({ x: CONTENIDO.x, y: CONTENIDO.y, w: CONTENIDO.ancho, h: 300 }) +
    dibujarPesas({ x: COLUMNA_ANCHA.x, y: 480, w: COLUMNA_ANCHA.ancho, h: 564 }, tips) +
    dibujarEsperaPorGrupo({ x: COLUMNA_ANGOSTA.x, y: 480, w: COLUMNA_ANGOSTA.ancho, h: 564 });
  return {
    titular: [
      { texto: "Cola y espera suman " },
      { texto: porcentaje(clases.Cola.pct + clases.Espera.pct), resalte: true },
      { texto: " de las horas a resolución; el trabajo, " },
      { texto: porcentaje(clases.Trabajo.pct), resalte: true },
    ],
    contexto: `${TEXTO_PERIODO[estado.periodo]}: ${numero(datosPeriodo.tarjetas.promedioHoras, 1)} h promedio por incidente resuelto; la mediana de espera es ${numero(clases.Espera.medianaHoras, 1)} h`,
    html,
    tips,
    marcadores: [
      { n: 1, x: 82, y: 154 },
      { n: 2, x: 82, y: 466 },
      { n: 3, x: 1282, y: 466 },
    ],
    ayuda: [
      [
        "Anatomía (K10, D2)",
        "Horas promedio por incidente resuelto en cada clase de estado, en el orden en que suele vivirlas un ticket. Suman el MTTR. Va el promedio y no la mediana porque la mediana de espera es 0 h: la mayoría de los tickets nunca espera, y los que esperan concentran las horas.",
      ],
      [
        "Trabajo contra espera",
        "Por prioridad, el % de las horas a resolución en estados de trabajo y en Awaiting. Pase el cursor por una fila para ver el resto.",
      ],
      [
        "Aproximación (H7)",
        "Cada intervalo va de un evento al siguiente y toma el estado del que lo abre. El 37,2 % de los incidentes tiene huecos en sys_mod_count: las duraciones son entre eventos observados.",
      ],
    ],
  };
}

// Calidad de datos

/**
 * Devuelve el color de estado de un resultado de regla.
 * @param {string|null} resultado - "OK", "AVISA" o "FRENA".
 * @returns {string} el color bien, aviso o falla.
 */
function colorResultado(resultado) {
  const roles = { OK: "bien", AVISA: "aviso", FRENA: "falla" };
  return color(roles[resultado] ?? "tintaSuave");
}

/**
 * Arma un mosaico de regla con su resultado en el último lote.
 * @param {object} regla - fila de calidad.reglas.
 * @param {{x: number, y: number, w: number, h: number}} zona - posición dentro del panel.
 * @returns {string} el mosaico.
 */
function armarMosaico(regla, zona) {
  const estilo = `left:${zona.x}px;top:${zona.y}px;width:${zona.w}px;height:${zona.h}px`;
  const historial = regla.lotesFrena
    ? `frenó en ${numero(regla.lotesFrena)} lotes`
    : `avisó en ${numero(regla.lotesAvisa)} lotes`;
  return `<div class="mosaico" style="${estilo}"><div class="mosaico-fila"><b>${escapar(regla.regla)}</b><span class="mosaico-severidad">${escapar(regla.severidad)}</span></div><div class="mosaico-nombre">${escapar(regla.nombre)}</div><div class="mosaico-fila"><span class="mosaico-estado"><span class="marca" style="background:${colorResultado(regla.resultado)}"></span>${escapar(regla.resultado ?? "sin evaluar")}</span><span class="suave">${historial}</span></div></div>`;
}

/**
 * Dibuja las reglas como mosaicos en carriles por capa.
 * @param {{x: number, y: number, w: number, h: number}} zona - posición del panel.
 * @param {object} tips - mapa de tooltips de la página.
 * @returns {string} el panel.
 */
function dibujarMosaicos(zona, tips) {
  const calidad = fuente.datos.calidad;
  const carriles = ORDEN_CAPAS.map((capa) => ({ capa, reglas: calidad.reglas.filter((regla) => regla.capa === capa) }));
  const columnas = carriles.map((carril) => Math.ceil(carril.reglas.length / FILAS_MOSAICO));
  const separacion = { carril: 24, mosaico: 8 };
  const ancho =
    (zona.w -
      48 -
      separacion.carril * (carriles.length - 1) -
      separacion.mosaico * columnas.reduce((suma, cantidad) => suma + cantidad - 1, 0)) /
    columnas.reduce((suma, cantidad) => suma + cantidad, 0);
  let x = 24;
  let html = "";
  carriles.forEach((carril, indice) => {
    html += rotulo({ x, y: 112, w: 200, texto: `${carril.capa} (${carril.reglas.length})`, clase: "eje fuerte" });
    carril.reglas.forEach((regla, posicion) => {
      const zonaMosaico = {
        x: x + Math.floor(posicion / FILAS_MOSAICO) * (ancho + separacion.mosaico),
        y: 138 + (posicion % FILAS_MOSAICO) * 84,
        w: ancho,
        h: 76,
      };
      html += armarMosaico(regla, zonaMosaico);
      tips[`regla-${regla.regla}`] = contenidoTip({
        encabezado: `${regla.regla}: ${regla.nombre}`,
        cifra: regla.resultado ?? "sin evaluar",
        sufijo: `en el último lote, severidad ${regla.severidad}`,
        filas: [
          ["Valor medido", `${numero(regla.valor, regla.valor % 1 ? 2 : 0)} ${escapar(regla.unidad)}`],
          ["Lotes en que avisó", numero(regla.lotesAvisa)],
          ["Lotes en que frenó", numero(regla.lotesFrena)],
        ],
      });
      html += zonaTip(zonaMosaico, `regla-${regla.regla}`, `${regla.regla}: ${regla.resultado}`);
    });
    x += columnas[indice] * ancho + (columnas[indice] - 1) * separacion.mosaico + separacion.carril;
  });
  const avisan = calidad.reglas.filter((regla) => regla.resultado === "AVISA").length;
  const enVerde = calidad.reglas.filter((regla) => regla.resultado === "OK").length;
  const frenan = calidad.ultimoLote.reglasFrena;
  return panel({
    zona,
    aria: "Reglas de calidad por capa",
    que: `Las ${calidad.reglas.length} reglas de calidad por capa, con su resultado en el último lote`,
    dice: frenan
      ? `${frenan} reglas frenan el último lote`
      : `Ninguna regla frena el último lote: ${avisan} avisan y ${enVerde} están en verde`,
    derecha: leyenda([
      { glifo: "punto", rol: "bien", texto: "OK" },
      { glifo: "punto", rol: "aviso", texto: "AVISA" },
      { glifo: "punto", rol: "falla", texto: "FRENA" },
    ]),
    cuerpo: html,
  });
}

/**
 * Dibuja la lista de verificación de las cifras de control y el estado del último lote.
 * @param {{x: number, y: number, w: number, h: number}} zona - posición del panel.
 * @returns {string} el panel.
 */
function dibujarCifrasControl(zona) {
  const { cuadre, calidad } = fuente.datos;
  const lote = calidad.ultimoLote;
  const cuadran = cuadre.filter((fila) => fila.cuadra).length;
  const icono = (cuadra) =>
    cuadra
      ? `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="${color("bien")}" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" aria-label="cuadra"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>`
      : `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="${color("falla")}" stroke-width="2.6" stroke-linecap="round" aria-label="no cuadra"><path d="M6 6l12 12M18 6L6 18"/></svg>`;
  let html = `<div class="lote-estado" style="top:108px"><b><span class="marca grande" style="background:${color(lote.estado === "publicado" ? "bien" : "falla")}"></span>Lote ${lote.idLote}: ${escapar(lote.estado)}</b><span class="suave">reloj de la API ${fechaLarga(lote.relojApi)}; ${numero(lote.lotesPublicados)} de ${numero(lote.lotes)} lotes publicados</span></div>`;
  html += cuadre
    .map((fila, indice) => {
      const decimales = fila.esperado % 1 ? 2 : 0;
      return `<div class="fila-cifra" style="top:${172 + indice * 40}px">${icono(fila.cuadra)}<span>${escapar(fila.nombre)}</span><b>${numero(fila.obtenido, decimales)}</b></div>`;
    })
    .join("");
  const cuarentena = calidad.cuarentena.map((fila) => `${fila.regla} ${numero(fila.eventos)}`).join(", ");
  const eventos = calidad.cuarentena.reduce((suma, fila) => suma + fila.eventos, 0);
  html += `<div class="nota-panel" style="top:${zona.h - 44}px">${numero(eventos)} eventos en cuarentena, retirados de silver con su motivo: ${escapar(cuarentena)}</div>`;
  return panel({
    zona,
    aria: "Cifras de control",
    que: "Cifras de control de la spec contra gold, con todo el registro (CC01)",
    dice: `${cuadran} de ${cuadre.length} cifras de control cuadran a 2 decimales`,
    tamano: "mediano",
    cuerpo: html,
  });
}

/**
 * Agrupa los lotes por día del reloj de la API.
 * @param {object[]} historial - calidad.historial.
 * @returns {Map<string, {lotes: number, filas: number, avisa: number, frena: number}>} un resumen por día.
 */
function agruparLotes(historial) {
  const dias = new Map();
  historial.forEach((lote) => {
    const dia = dias.get(lote.reloj) ?? { lotes: 0, filas: 0, avisa: 0, frena: 0 };
    dias.set(lote.reloj, {
      lotes: dia.lotes + 1,
      filas: dia.filas + lote.filasNuevas,
      avisa: Math.max(dia.avisa, lote.reglasAvisa),
      frena: Math.max(dia.frena, lote.reglasFrena),
    });
  });
  return dias;
}

/**
 * Calcula la mediana de reglas en aviso por lote, para marcar los días atípicos.
 * @param {object[]} historial - calidad.historial.
 * @returns {number} la mediana.
 */
function medianaAvisos(historial) {
  const ordenados = historial.map((lote) => lote.reglasAvisa).sort((a, b) => a - b);
  return ordenados[Math.floor(ordenados.length / 2)];
}

/**
 * Dibuja el calendario de calor de los lotes: un cuadro por día, el tono por filas nuevas.
 * @param {{x: number, y: number, w: number, h: number}} zona - posición del panel.
 * @param {object} tips - mapa de tooltips de la página.
 * @returns {string} el panel.
 */
function dibujarCalendario(zona, tips) {
  const historial = fuente.datos.calidad.historial;
  const dias = agruparLotes(historial);
  const mediana = medianaAvisos(historial);
  const primero = historial[0].reloj;
  const lunes = sumarDias(primero, -((new Date(`${primero}T00:00:00Z`).getUTCDay() + 6) % DIAS_SEMANA));
  const maximo = Math.max(...[...dias.values()].map((dia) => dia.filas), 1);
  const rejilla = { x0: 96, y0: 132, paso: 28, lado: 24 };
  let html = ["lun", "mié", "vie"]
    .map((nombre, indice) => rotulo({ x: 24, y: rejilla.y0 + indice * 2 * rejilla.paso + 3, w: 60, texto: nombre }))
    .join("");
  let atipicos = 0;
  [...dias.entries()].forEach(([fecha, dia]) => {
    const desplazamiento = diasEntre(lunes, fecha);
    const x = rejilla.x0 + Math.floor(desplazamiento / DIAS_SEMANA) * rejilla.paso;
    const y = rejilla.y0 + (desplazamiento % DIAS_SEMANA) * rejilla.paso;
    const fondo = dia.filas
      ? conOpacidad(color("principal"), 0.15 + 0.85 * Math.sqrt(dia.filas / maximo))
      : color("reja");
    const esAtipico = dia.avisa > mediana || dia.frena > 0;
    atipicos += esAtipico ? 1 : 0;
    const borde = esAtipico ? `box-shadow:inset 0 0 0 2px ${color(dia.frena ? "falla" : "aviso")}` : "";
    if (fecha.endsWith("-01")) {
      html += rotulo({ x, y: 104, w: 80, texto: mesCorto(fecha.slice(0, 7)), clase: "eje fuerte" });
    }
    tips[`dia-${fecha}`] = contenidoTip({
      encabezado: `Reloj de la API ${fechaLarga(fecha)}`,
      cifra: numero(dia.filas),
      sufijo: "filas nuevas",
      filas: [
        ["Lotes del día", numero(dia.lotes)],
        ["Reglas en aviso", numero(dia.avisa)],
        ["Reglas en freno", numero(dia.frena)],
      ],
    });
    html += `<button type="button" class="dia-lote" data-tip="dia-${fecha}" aria-label="${escapar(`${fechaLarga(fecha)}: ${numero(dia.filas)} filas nuevas`)}" style="left:${x}px;top:${y}px;width:${rejilla.lado}px;height:${rejilla.lado}px;background:${fondo};${borde}"></button>`;
  });
  const lote = fuente.datos.calidad.ultimoLote;
  return panel({
    zona,
    aria: "Calendario de lotes",
    que: "Un cuadro por día del reloj de la API: el tono crece con las filas nuevas del lote",
    dice: `${numero(lote.lotesPublicados)} de ${numero(lote.lotes)} lotes publicados, ninguno frenado; en ${numero(atipicos)} días avisaron más de ${mediana} reglas, la mediana por lote`,
    tamano: "mediano",
    derecha: leyenda([
      { glifo: "cuadro", rol: "principal", opacidad: 0.3, texto: "Pocas filas" },
      { glifo: "cuadro", rol: "principal", opacidad: 1, texto: "Muchas filas" },
      { glifo: "borde", rol: "aviso", texto: `Más de ${mediana} reglas en aviso` },
    ]),
    cuerpo: html,
  });
}

/**
 * Dibuja la página Calidad de datos.
 * @returns {object} titular, contexto, html, tips, marcadores y ayuda.
 */
function dibujarCalidad() {
  const { calidad, cuadre } = fuente.datos;
  const lote = calidad.ultimoLote;
  const tips = {};
  const html =
    dibujarMosaicos({ x: COLUMNA_ANCHA.x, y: CONTENIDO.y, w: COLUMNA_ANCHA.ancho, h: 500 }, tips) +
    dibujarCifrasControl({ x: COLUMNA_ANGOSTA.x, y: CONTENIDO.y, w: COLUMNA_ANGOSTA.ancho, h: 500 }) +
    dibujarCalendario({ x: CONTENIDO.x, y: 680, w: CONTENIDO.ancho, h: 364 }, tips);
  const cuadran = cuadre.filter((fila) => fila.cuadra).length;
  return {
    titular: [
      { texto: "El dato pasó todas las compuertas: lote " },
      { texto: String(lote.idLote), resalte: true },
      { texto: ` publicado, ${lote.reglasFrena} reglas en freno y ` },
      { texto: `${cuadran} de ${cuadre.length}`, resalte: true },
      { texto: " cifras de control cuadran" },
    ],
    contexto: `Reloj de la API ${fechaLarga(lote.relojApi)}; ${lote.reglasAvisa} reglas en aviso, ninguna frena la publicación`,
    html,
    tips,
    marcadores: [
      { n: 1, x: 82, y: 154 },
      { n: 2, x: 1282, y: 154 },
      { n: 3, x: 82, y: 666 },
    ],
    ayuda: [
      [
        "FRENA y AVISA",
        "FRENA retiene el lote y gold queda en el último lote bueno; AVISA publica y queda a la vista aquí. Cada mosaico es una regla, en el carril de la capa donde se evalúa. Pase el cursor por uno para ver su valor.",
      ],
      [
        "Cifra de control (CC01)",
        "Cuadre entre capas en cada lote y, con el log completo, las 7 cifras de la sección 8 de la spec, a 2 decimales. La cuarentena retira de silver los eventos con clave repetida (GR01) o estado fuera de dominio (ES01).",
      ],
      [
        "Calendario de lotes",
        "Un lote por día del reloj de la API. El borde marca los días con más reglas en aviso que la mediana de los lotes.",
      ],
    ],
  };
}

export const DIBUJO_DETALLE = [
  { id: "p3", nombre: "Backlog", dibujar: dibujarBacklog },
  { id: "p4", nombre: "Flujo", dibujar: dibujarFlujo },
  { id: "p5", nombre: "Tiempo en espera", dibujar: dibujarEspera },
  { id: "p6", nombre: "Calidad de datos", dibujar: dibujarCalidad },
];
