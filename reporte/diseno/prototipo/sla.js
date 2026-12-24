// Propósito : dibuja Cumplimiento de SLA: los incumplimientos por grupo con su porcentaje de cada mes y su acción, los
//             de cada prioridad y el tiempo de resolución de los que cumplieron y de los que no.
// Entradas  : las cifras del estado elegido en datos.json y las del mismo período sin prioridad ni grupo.
// Salidas   : el titular y el marcado de la página.

import {
  ACCION_SIN_GRUPO,
  MAXIMO_TITULAR,
  MESES,
  NOMBRES_MES,
  PRIORIDADES,
  SIN_CASOS,
  SIN_GRUPO,
  accion,
  barra,
  caja,
  complementar,
  enPlural,
  entero,
  escapar,
  horas,
  mayuscula,
  nombrar,
  nombrarDueno,
  porcentaje,
} from "./comun.js";

const FILAS_RANKING = 12;
const PRIMEROS = 2;
// Con menos casos no se recomienda una acción, y desde este incumplimiento el plazo parece imposible de cumplir.
const MINIMO_CASOS = 10;
const CASI_TODOS = 0.9;
const URGENTES = ["1 - Critical", "2 - High"];
const ACCION_PLAZO = "Revisar si su plazo de SLA es alcanzable";
const ZONAS = {
  ranking: { x: 112, y: 128, w: 1096, h: 916 },
  prioridad: { x: 1220, y: 128, w: 676, h: 452 },
  tiempo: { x: 1220, y: 592, w: 676, h: 452 },
};
// El eje va en escala logarítmica: de minutos a semanas no caben en una lineal.
const EJE_TIEMPO = { ancho: 628, desde: 118, hasta: 600, minimo: 0.1, maximo: 1000 };
const MARCAS_TIEMPO = [
  { horas: 1, texto: "1 h" },
  { horas: 24, texto: "1 día" },
  { horas: 168, texto: "1 semana" },
  { horas: 720, texto: "1 mes" },
];

/**
 * Un grupo como dueño de sus casos.
 * @param {string} grupo - el nombre en los datos.
 * @returns {string} «el Grupo 70» o «los casos sin grupo».
 */
function nombrarCasos(grupo) {
  return grupo === SIN_GRUPO ? "los casos sin grupo" : `el ${nombrar(grupo)}`;
}

/**
 * El titular con un grupo elegido: su puesto entre los que más incumplen.
 * @param {object} corte - cifras del estado.
 * @param {object} estado - estado de la URL.
 * @param {object[]} filas - los grupos por incumplimientos.
 * @returns {string} el titular.
 */
function titularGrupo(corte, estado, filas) {
  const puesto = filas.findIndex(({ nombre }) => nombre === estado.grupo) + 1;
  const cifras = `Con ${entero(corte.resueltos - corte.enSla)} de ${entero(corte.resueltos)} casos`;
  const esSinGrupo = estado.grupo === SIN_GRUPO;
  const sujeto = esSinGrupo ? "los incidentes sin grupo" : `el ${nombrar(estado.grupo)}`;
  if (puesto === 1) {
    return `${cifras}, ${sujeto} ${esSinGrupo ? "son los que más incumplen" : "es el que más incumple"} el SLA`;
  }
  return `${cifras}, ${sujeto} ${esSinGrupo ? "ocupan" : "ocupa"} el puesto ${puesto} en incumplimientos`;
}

/**
 * El titular de la página: quiénes suman más incumplimientos.
 * @param {object} corte - cifras del estado.
 * @param {object} estado - estado de la URL.
 * @param {object[]} filas - los grupos por incumplimientos.
 * @returns {string} el titular.
 */
function titular(corte, estado, filas) {
  const fuera = corte.resueltos - corte.enSla;
  if (!fuera) {
    const dueno = estado.grupo === SIN_GRUPO ? " sin grupo" : nombrarDueno(estado);
    return `Sin incumplimientos en los ${entero(corte.resueltos)} casos${dueno}`;
  }
  if (estado.grupo) {
    return titularGrupo(corte, estado, filas);
  }
  if (filas.length === 1) {
    const [{ nombre }] = filas;
    return `Todos los incumplimientos son ${nombre === SIN_GRUPO ? "de los casos sin grupo" : `del ${nombrar(nombre)}`}`;
  }
  const suma = filas[0].fuera + filas[1].fuera;
  const inicio = `Entre ${nombrarCasos(filas[0].nombre)} y ${nombrarCasos(filas[1].nombre)} suman`;
  const sonTodos = suma === fuera;
  if (!estado.prioridad) {
    const total = `${entero(fuera)} incumplimientos`;
    return sonTodos ? `${inicio} los ${total}` : `${inicio} ${porcentaje(suma, fuera)} de los ${total}`;
  }
  const quienes = enPlural(estado.prioridad);
  const cuales = sonTodos ? "todos los" : `${porcentaje(suma, fuera)} de los`;
  const completo = `${inicio} ${cuales} incidentes ${quienes} que incumplieron`;
  return completo.length <= MAXIMO_TITULAR ? completo : `${inicio} ${cuales} ${quienes} que incumplieron`;
}

/**
 * Los grupos que van en el ranking, con el elegido siempre a la vista, y los demás en una sola fila.
 * @param {object} contexto - cifras del período sin el filtro de grupo.
 * @param {string} elegido - el grupo elegido, o vacío.
 * @returns {{nombre: string, clave: string, fuera: number, resueltos: number, meses: number[][]}[]} las filas.
 */
function resumirGrupos(contexto, elegido) {
  const filas = contexto.fueraPorGrupo;
  let visibles = filas.slice(0, FILAS_RANKING);
  const propia = filas.find(({ nombre }) => nombre === elegido);
  if (propia && !visibles.includes(propia)) {
    visibles = [...visibles.slice(0, -1), propia];
  }
  const resto = filas.filter((fila) => !visibles.includes(fila));
  const juntar = (nombre, clave, miembros) => ({
    nombre,
    clave,
    fuera: miembros.reduce((suma, fila) => suma + fila.fuera, 0),
    resueltos: miembros.reduce((suma, fila) => suma + fila.resueltos, 0),
    meses: MESES.map((_, mes) =>
      [0, 1].map((columna) =>
        miembros.reduce((suma, fila) => suma + contexto.mesesPorGrupo[fila.nombre][mes][columna], 0),
      ),
    ),
  });
  return [
    ...visibles.map((fila) => juntar(nombrar(fila.nombre), fila.nombre, [fila])),
    ...(resto.length
      ? [juntar(resto.length === 1 ? "Otro grupo" : `Otros ${resto.length} grupos`, "resto", resto)]
      : []),
  ];
}

/**
 * La lectura y la acción de un grupo del ranking frente al total del período.
 * @param {{nombre: string, fuera: number, resueltos: number}} fila - los conteos del grupo.
 * @param {string} todo - el porcentaje de incumplimiento del total.
 * @returns {{lectura: string, consejo: string}} los 2 textos.
 */
function leerGrupo({ nombre, fuera, resueltos }, todo) {
  const parte = porcentaje(fuera, resueltos);
  if (nombre === SIN_GRUPO) {
    return { lectura: `Los casos sin grupo incumplieron ${parte}, vs ${todo} del total`, consejo: ACCION_SIN_GRUPO };
  }
  const cierre = parte === todo ? "igual que el total" : `vs ${todo} del total`;
  return {
    lectura: `El ${nombrar(nombre)} incumplió ${parte} de sus casos, ${cierre}`,
    consejo: `Revisar ${fuera === 1 ? "el caso" : `los ${entero(fuera)} casos`} del ${nombrar(nombre)}`,
  };
}

/**
 * La lectura y la acción del ranking: la falta de grupo si pesa, o el grupo con más incumplimientos.
 * @param {object} corte - cifras del estado.
 * @param {object} contexto - cifras del período sin el filtro de grupo.
 * @param {object} estado - estado de la URL.
 * @returns {{lectura: string, consejo: string}} los 2 textos; sin acción si nadie incumplió.
 */
function leerRanking(corte, contexto, estado) {
  if (corte.enSla === corte.resueltos) {
    return { lectura: `Ningún incidente${complementar(estado)} incumplió el SLA`, consejo: "" };
  }
  const filas = contexto.fueraPorGrupo;
  const fueraTotal = contexto.resueltos - contexto.enSla;
  const sin = filas.find(({ nombre }) => nombre === SIN_GRUPO) ?? { fuera: 0, resueltos: 0 };
  const con = { fuera: fueraTotal - sin.fuera, resueltos: contexto.resueltos - sin.resueltos };
  const primeros = estado.grupo ? [estado.grupo] : filas.slice(0, PRIMEROS).map(({ nombre }) => nombre);
  const esPeor = sin.resueltos && con.resueltos && sin.fuera / sin.resueltos > con.fuera / con.resueltos;
  if (primeros.includes(SIN_GRUPO) && esPeor) {
    const cumplir = ({ fuera, resueltos }) => porcentaje(resueltos - fuera, resueltos);
    return {
      lectura: `Los casos sin grupo cumplieron ${cumplir(sin)}, vs ${cumplir(con)} de los demás`,
      consejo: ACCION_SIN_GRUPO,
    };
  }
  const grupo = primeros.find((nombre) => nombre !== SIN_GRUPO) ?? SIN_GRUPO;
  return leerGrupo(
    filas.find(({ nombre }) => nombre === grupo),
    porcentaje(fueraTotal, contexto.resueltos),
  );
}

/**
 * El porcentaje de un mes, con un fondo más intenso cuanto más se incumplió.
 * @param {number[]} medida - incumplimientos y resueltos del mes.
 * @param {boolean} esElegido - si es el mes del filtro.
 * @returns {string} la celda.
 */
function dibujarMes([fuera, resueltos], esElegido) {
  const intensidad = resueltos ? Math.round((40 * fuera) / resueltos) : 0;
  return (
    `<span class="celda-mes num${esElegido ? " elegida" : ""}" style="--intensidad:${intensidad}%">` +
    `${resueltos ? porcentaje(fuera, resueltos) : SIN_CASOS}</span>`
  );
}

/**
 * El panel en foco: los incumplimientos de cada grupo, su peso y su evolución.
 * @param {object} corte - cifras del estado.
 * @param {object} contexto - cifras del período sin el filtro de grupo.
 * @param {object} estado - estado de la URL.
 * @returns {string} el marcado.
 */
function dibujarRanking(corte, contexto, estado) {
  const filas = resumirGrupos(contexto, estado.grupo);
  const fuera = contexto.resueltos - contexto.enSla;
  const mayor = Math.max(...filas.map((fila) => fila.fuera), 1);
  const enFoco = estado.grupo ? [estado.grupo] : filas.slice(0, PRIMEROS).map(({ clave }) => clave);
  const elegirClase = (clave) => (clave === "resto" ? "tenue" : enFoco.includes(clave) ? "foco" : "contexto");
  const renglones = filas
    .map(
      (fila) =>
        `<div class="fila-sla${fila.clave === estado.grupo ? " elegida" : ""}"><span>${escapar(fila.nombre)}</span>${barra(fila.fuera / mayor, elegirClase(fila.clave))}` +
        `<b class="num">${entero(fila.fuera)}</b><span class="num">${porcentaje(fila.fuera, fuera)}</span>` +
        `<span class="num">${porcentaje(fila.fuera, fila.resueltos)}</span>` +
        `${fila.meses.map((medida, indice) => dibujarMes(medida, MESES[indice] === estado.mes)).join("")}</div>`,
    )
    .join("");
  const cabeza = filas.length
    ? `<div class="cabeza-sla"><i></i><i></i><span>Incumplieron</span><span>% del total</span><span>% de sus casos</span>` +
      `${MESES.map((mes) => `<span>${mayuscula(NOMBRES_MES[mes])}</span>`).join("")}</div>`
    : "";
  const { lectura, consejo } = leerRanking(corte, contexto, estado);
  const titulo = estado.prioridad
    ? `Incumplimientos por grupo: prioridad ${PRIORIDADES[estado.prioridad]}`
    : "Incumplimientos por grupo";
  return caja(
    ZONAS.ranking,
    `<h2>${titulo}</h2><p class="sub">Los meses muestran el porcentaje de sus casos que incumplió</p>${cabeza}${renglones}` +
      `<div class="cierre-panel"><p class="lectura texto-sla" data-prosa>${escapar(lectura)}</p>` +
      `${consejo ? accion(consejo, "texto-sla") : ""}</div>`,
    "superficie panel",
  );
}

/**
 * La lectura de los incidentes críticos y altos, con su acción si casi todos incumplen.
 * @param {Record<string, number[]>} prioridades - incumplimientos y resueltos por prioridad.
 * @returns {{lectura: string, consejo: string}} los 2 textos; la acción puede ir vacía.
 */
function leerUrgentes(prioridades) {
  const [fuera, total] = [0, 1].map((columna) =>
    URGENTES.reduce((suma, clave) => suma + (prioridades[clave]?.[columna] ?? 0), 0),
  );
  if (!total) {
    return { lectura: "Sin incidentes críticos ni altos", consejo: "" };
  }
  if (total === 1) {
    return { lectura: `El único incidente crítico o alto ${fuera ? "incumplió" : "cumplió"} el SLA`, consejo: "" };
  }
  if (!fuera) {
    return { lectura: `Los ${entero(total)} incidentes críticos y altos cumplieron el SLA`, consejo: "" };
  }
  const verbo = fuera === 1 ? "incumplió" : "incumplieron";
  return {
    lectura: `${entero(fuera)} de ${entero(total)} incidentes críticos y altos ${verbo} el SLA`,
    consejo: total >= MINIMO_CASOS && fuera / total >= CASI_TODOS ? ACCION_PLAZO : "",
  };
}

/**
 * Los incumplimientos de cada prioridad. La prioridad elegida se resalta y las demás quedan como referencia.
 * @param {Record<string, number[]>} prioridades - incumplimientos y resueltos por prioridad.
 * @param {string} elegida - la prioridad elegida, o vacío.
 * @returns {string} el marcado.
 */
function dibujarPrioridades(prioridades, elegida) {
  const filas = Object.keys(PRIORIDADES)
    .map((clave) => {
      const [fuera, total] = prioridades[clave] ?? [0, 0];
      const cifras = total
        ? `${barra(fuera / total, URGENTES.includes(clave) ? "foco" : "contexto")}` +
          `<span class="num">${entero(fuera)} de ${entero(total)}</span><b class="num">${porcentaje(fuera, total)}</b>`
        : `<span class="detalle">${SIN_CASOS}</span>`;
      return `<div class="fila-prioridad${clave === elegida ? " elegida" : ""}"><span>${nombrar(clave)}</span>${cifras}</div>`;
    })
    .join("");
  const { lectura, consejo } = leerUrgentes(prioridades);
  return caja(
    ZONAS.prioridad,
    `<h2>Incumplimientos por prioridad</h2><p class="sub">Parte de los casos de cada prioridad que incumplió</p>${filas}` +
      `<div class="cierre-panel"><p class="lectura texto-prioridad" data-prosa>${lectura}</p>` +
      `${consejo ? accion(consejo, "texto-prioridad") : ""}</div>`,
    "superficie panel",
  );
}

/**
 * La posición de una cantidad de horas en el eje.
 * @param {number} valor - las horas.
 * @returns {number} la x; lo que sale del eje queda en su borde.
 */
function ubicarHoras(valor) {
  const { desde, hasta, minimo, maximo } = EJE_TIEMPO;
  const limitado = Math.min(Math.max(valor, minimo), maximo);
  return desde + ((hasta - desde) * Math.log(limitado / minimo)) / Math.log(maximo / minimo);
}

/**
 * El tiempo de resolución de los que cumplieron y de los que no: de la mitad de los casos a 9 de cada 10.
 * @param {object} tiempoPorSla - la mediana y el percentil 90 de cada lado.
 * @returns {string} el marcado.
 */
function dibujarTiempo({ cumplieron, incumplieron }) {
  const marcas = MARCAS_TIEMPO.map(({ horas: valor, texto }) => {
    const x = ubicarHoras(valor).toFixed(1);
    return `<line class="guia" x1="${x}" x2="${x}" y1="10" y2="126"/><text class="eje" x="${x}" y="146" text-anchor="middle">${texto}</text>`;
  }).join("");
  const lados = [
    { nombre: "Cumplieron", medida: cumplieron, clase: "contexto", y: 40 },
    { nombre: "Incumplieron", medida: incumplieron, clase: "foco", y: 96 },
  ];
  const tramos = lados
    .filter(({ medida }) => medida)
    .map(({ medida, clase, y }) => {
      const [desde, hasta] = [medida.mediana, medida.p90].map((valor) => ubicarHoras(valor).toFixed(1));
      // Si las dos cifras caen en el mismo punto, un aro relleno taparía la mediana.
      const aro = desde === hasta ? 'r="12" style="fill:none"' : 'r="7"';
      return (
        `<g class="tramo-${clase}"><line x1="${desde}" x2="${hasta}" y1="${y}" y2="${y}"/>` +
        `<circle cx="${desde}" cy="${y}" r="8"/><circle class="hueco" cx="${hasta}" cy="${y}" ${aro}/></g>`
      );
    })
    .join("");
  const nombres = lados
    .map(({ nombre, y }) => `<text class="nombre-tramo" x="0" y="${y + 5}">${nombre}</text>`)
    .join("");
  const filas = lados
    .map(({ nombre, medida }) => {
      const cifras = medida
        ? `<b class="num">${horas(medida.mediana)}</b><b class="num">${horas(medida.p90)}</b>`
        : `<span class="detalle">${SIN_CASOS}</span>`;
      return `<div class="fila-plazo"><span>${nombre}</span>${cifras}</div>`;
    })
    .join("");
  return caja(
    ZONAS.tiempo,
    `<h2>Tiempo de resolución según SLA</h2><p class="sub">Horas desde que se abre el incidente hasta que se resuelve</p>` +
      `<svg class="grafico-plazo" width="${EJE_TIEMPO.ancho}" height="156" role="img" aria-label="Tiempo de resolución de los que cumplieron y de los que incumplieron">${marcas}${tramos}${nombres}</svg>` +
      `<div class="cabeza-plazo"><i></i><span class="clave"><i class="lleno"></i>La mitad tardó menos de</span>` +
      `<span class="clave"><i class="hueco"></i>9 de cada 10, menos de</span></div>${filas}`,
    "superficie panel",
  );
}

/**
 * Dibuja la página.
 * @param {object} corte - cifras del estado.
 * @param {object} estado - estado de la URL.
 * @param {object} sinFiltro - cifras del período sin prioridad ni grupo.
 * @returns {{titular: string, contenido: string}} el titular y el marcado.
 */
export function dibujarSla(corte, estado, sinFiltro) {
  // El ranking conserva a los demás grupos y el panel de prioridad, a las demás prioridades.
  const contexto = estado.grupo ? sinFiltro : corte;
  const { prioridades } = estado.prioridad ? sinFiltro : corte;
  return {
    titular: titular(corte, estado, contexto.fueraPorGrupo),
    contenido:
      dibujarRanking(corte, contexto, estado) +
      dibujarPrioridades(prioridades, estado.prioridad) +
      dibujarTiempo(corte.tiempoPorSla),
  };
}
