// Propósito : dibuja Resumen del servicio: la curva semanal de SLA sobre el backlog diario con sus 3 cifras, el
//             tiempo medio de resolución con sus fases al reverso y 2 hallazgos con tamaño, acción y enlace.
// Entradas  : las cifras del estado elegido en datos.json.
// Salidas   : el titular y el marcado de la página.

import {
  ACCION_SIN_GRUPO,
  ACCION_USUARIO,
  MESES,
  NOMBRES_MES,
  PRIORIDADES,
  SIN_GRUPO,
  accion,
  barra,
  caja,
  complementar,
  enlace,
  entero,
  escapar,
  escribirDia,
  horas,
  leerEspera,
  leerFases,
  marcaEstado,
  mayuscula,
  mesPrevio,
  nombrar,
  porcentaje,
  puntos,
  titularBloque,
} from "./comun.js";
import { dibujarCurva } from "./curva.js";

const MAXIMO_TITULAR = 90;
const MITAD = 50;
const FILAS_HALLAZGO = 4;
const ZONAS = {
  curva: { x: 112, y: 128, w: 1784, h: 532 },
  tiempo: { x: 112, y: 672, w: 586, h: 372 },
  usuario: { x: 710, y: 672, w: 587, h: 372 },
  incumplimientos: { x: 1309, y: 672, w: 587, h: 372 },
};
const ICONO_GIRA =
  '<svg class="gira" viewBox="0 0 24 24" role="img" aria-label="Al pasar el mouse se ve el tiempo por fase"><path d="M4 12a8 8 0 0 1 14-5.3L20 9M20 4v5h-5M20 12a8 8 0 0 1-14 5.3L4 15M4 20v-5h5"/></svg>';

/**
 * Los días de un período, en ISO.
 * @param {object} corte - cifras del estado: un valor de backlog por día.
 * @returns {string[]} una fecha por día.
 */
function listarDias(corte) {
  const inicio = new Date(`${corte.semanas[0].desde}T00:00:00Z`);
  return corte.backlog.map((_, indice) => {
    const dia = new Date(inicio);
    dia.setUTCDate(inicio.getUTCDate() + indice);
    return dia.toISOString().slice(0, 10);
  });
}

/**
 * La segunda parte del titular de los 3 meses: cómo va mayo frente al período.
 * @param {object} corte - cifras del estado.
 * @returns {string} el cierre, con su coma.
 */
function cerrarConMayo(corte) {
  const { enSla, resueltos } = corte.meses[MESES.length - 1];
  if (!resueltos) {
    return "";
  }
  if (!enSla) {
    return ", y en mayo ninguno lo cumplió";
  }
  if (enSla === resueltos) {
    return ", aunque en mayo todos lo cumplieron";
  }
  const mayo = porcentaje(enSla, resueltos);
  const periodo = porcentaje(corte.enSla, corte.resueltos);
  if (mayo === periodo) {
    return `, y mayo sigue en ${mayo}`;
  }
  const mejora = enSla / resueltos > corte.enSla / corte.resueltos;
  return mejora && 100 * enSla >= MITAD * resueltos
    ? `, aunque mayo ya cumple ${mayo}`
    : `, y mayo solo cumple ${mayo}`;
}

/**
 * Si todos o ninguno cumplieron, el titular completo.
 * @param {object} corte - cifras del estado.
 * @param {string} quienes - la cantidad de incidentes con su filtro.
 * @returns {string} el titular en minúscula inicial, o vacío si hubo de los dos.
 */
function contarExtremo(corte, quienes) {
  if (corte.enSla === corte.resueltos) {
    return `los ${quienes} cumplieron el SLA`;
  }
  return corte.enSla ? "" : `ninguno de los ${quienes} cumplió el SLA`;
}

/**
 * De quién es el porcentaje en el titular de un mes.
 * @param {object} estado - estado de la URL.
 * @returns {string} «del Grupo 70», «de la prioridad alta» o «de los incidentes».
 */
function nombrarBase(estado) {
  if (estado.grupo && estado.grupo !== SIN_GRUPO) {
    return `del ${nombrar(estado.grupo)}`;
  }
  return estado.prioridad
    ? `de la prioridad ${PRIORIDADES[estado.prioridad]}`
    : `de los incidentes${complementar(estado)}`;
}

/**
 * El titular con un solo mes elegido.
 * @param {object} corte - cifras del estado.
 * @param {object} estado - estado de la URL.
 * @returns {string} el titular.
 */
function titularMes(corte, estado) {
  const mes = NOMBRES_MES[estado.mes];
  const quienes = `${entero(corte.resueltos)} incidentes${complementar(estado)}`;
  const extremo = contarExtremo(corte, quienes);
  if (extremo) {
    return `En ${mes}, ${extremo}`;
  }
  const fuera = corte.resueltos - corte.enSla;
  const previo = corte.meses.find((fila) => fila.mes === mesPrevio(estado.mes));
  if (!previo?.resueltos) {
    return `En ${mes}, ${entero(fuera)} de ${quienes} ${fuera === 1 ? "incumplió" : "incumplieron"} el SLA`;
  }
  const ahora = porcentaje(fuera, corte.resueltos);
  const antes = porcentaje(previo.resueltos - previo.enSla, previo.resueltos);
  const nombrePrevio = NOMBRES_MES[previo.mes];
  const cierre = ahora === antes ? `, igual que en ${nombrePrevio}` : `, vs ${antes} en ${nombrePrevio}`;
  return `En ${mes} incumplió el SLA el ${ahora} ${nombrarBase(estado)}${cierre}`;
}

/**
 * El titular de la página.
 * @param {object} corte - cifras del estado.
 * @param {object} estado - estado de la URL.
 * @returns {string} el titular.
 */
function titular(corte, estado) {
  if (estado.mes) {
    return titularMes(corte, estado);
  }
  const quienes = `${entero(corte.resueltos)} incidentes${complementar(estado)}`;
  const extremo = contarExtremo(corte, quienes);
  if (extremo) {
    return mayuscula(extremo);
  }
  const fuera = corte.resueltos - corte.enSla;
  const cierre = `${fuera === 1 ? "incumplió" : "incumplieron"} el SLA${cerrarConMayo(corte)}`;
  const completo = `${entero(fuera)} de ${quienes} ${cierre}`;
  if (completo.length <= MAXIMO_TITULAR || !estado.prioridad) {
    return completo;
  }
  // «Incidentes moderados» en vez de «incidentes de prioridad moderada», para no pasar del máximo.
  const adjetivo = `${PRIORIDADES[estado.prioridad].slice(0, -1)}os`;
  return `${entero(fuera)} de ${entero(corte.resueltos)} incidentes ${adjetivo} ${cierre}`;
}

/**
 * La variación del cumplimiento vs el mes anterior.
 * @param {object} corte - cifras del estado.
 * @param {string} mes - el mes elegido, o vacío.
 * @returns {string} el chip, o vacío si no hay con qué comparar.
 */
function dibujarVariacion(corte, mes) {
  const previo = corte.meses.find((fila) => fila.mes === mesPrevio(mes));
  if (!previo?.resueltos) {
    return "";
  }
  const delta = (100 * corte.enSla) / corte.resueltos - (100 * previo.enSla) / previo.resueltos;
  const texto = puntos(delta);
  const nombre = NOMBRES_MES[previo.mes];
  if (!texto) {
    return `<span class="chip neutro">Igual que en ${nombre}</span>`;
  }
  const clase = delta > 0 ? "bien" : "falla";
  return `<span class="chip ${clase}">${marcaEstado(clase)}${texto} vs ${nombre}</span>`;
}

/**
 * Las 3 cifras del panel principal.
 * @param {object} corte - cifras del estado.
 * @param {object} estado - estado de la URL.
 * @param {string[]} dias - las fechas del período.
 * @returns {string} el marcado.
 */
function dibujarIndicadores(corte, estado, dias) {
  const maximo = Math.max(...corte.backlog);
  const ultimo = corte.backlog[corte.backlog.length - 1];
  const detalleBacklog =
    ultimo === maximo
      ? "Es el máximo del período"
      : `Máximo: ${entero(maximo)} el ${escribirDia(dias[corte.backlog.indexOf(maximo)])}`;
  const filas = [
    {
      nombre: "Cumplimiento de SLA",
      cifra: porcentaje(corte.enSla, corte.resueltos),
      chip: dibujarVariacion(corte, estado.mes),
      detalle: `${entero(corte.enSla)} de ${entero(corte.resueltos)} a tiempo`,
    },
    {
      nombre: "Incidentes resueltos",
      cifra: entero(corte.resueltos),
      chip: "",
      detalle: `${entero(corte.abiertos)} abiertos en el período`,
    },
    {
      nombre: `Backlog al ${escribirDia(dias[dias.length - 1])}`,
      cifra: entero(ultimo),
      chip: "",
      detalle: detalleBacklog,
    },
  ];
  return filas
    .map(
      ({ nombre, cifra, chip, detalle }) =>
        `<div class="indicador"><p class="nombre-indicador">${escapar(nombre)}</p>` +
        `<p class="cifra num">${cifra}</p>${chip}<p class="detalle">${escapar(detalle)}</p></div>`,
    )
    .join("");
}

/**
 * El panel de la curva, a todo el ancho.
 * @param {object} corte - cifras del estado.
 * @param {object} estado - estado de la URL.
 * @returns {string} el marcado.
 */
function dibujarPanelCurva(corte, estado) {
  const dias = listarDias(corte);
  return caja(
    ZONAS.curva,
    `<div class="cuerpo-curva"><div><h2>${escapar(titularBloque("Cumplimiento de SLA y backlog", estado))}</h2>` +
      `<p class="sub">Porcentaje resuelto dentro del plazo cada semana e incidentes abiertos cada día</p>` +
      `${dibujarCurva(corte, dias, estado.mes)}</div>` +
      `<div class="columna-cifras">${dibujarIndicadores(corte, estado, dias)}</div></div>`,
    "superficie panel",
  );
}

/**
 * El tiempo medio de resolución: por mes al frente y por fase al reverso.
 * @param {object} corte - cifras del estado.
 * @param {object} estado - estado de la URL.
 * @returns {string} el marcado.
 */
function dibujarTiempo(corte, estado) {
  const media = ({ tiempo, resueltos }) => (resueltos ? tiempo.horas / resueltos : 0);
  const mayor = Math.max(...corte.meses.map(media)) || 1;
  const filas = corte.meses
    .map(
      (fila) =>
        `<div class="fila-tiempo${fila.mes === estado.mes ? " elegida" : ""}"><span>${mayuscula(NOMBRES_MES[fila.mes])}</span>` +
        `${barra(media(fila) / mayor)}<b class="num">${horas(media(fila))}</b>` +
        `<span class="num">${horas(fila.tiempo.mediana)}</span></div>`,
    )
    .join("");
  const fases = leerFases(corte);
  const mayorFase = Math.max(...fases.map(({ valor }) => valor)) || 1;
  const reverso = fases
    .map(
      (fase) =>
        `<div class="fila-fase"><span>${fase.nombre}</span>${barra(fase.valor / mayorFase, fase.clase === "espera" ? "foco" : "contexto")}` +
        `<b class="num">${fase.media}</b><span class="num">${fase.parte}</span></div>`,
    )
    .join("");
  return caja(
    ZONAS.tiempo,
    `<div class="fila-titulo"><h2>Tiempo medio de resolución</h2>${ICONO_GIRA}</div>` +
      `<div class="frente-tiempo"><p class="cifra num">${horas(media(corte))}</p><p class="detalle">por incidente</p>` +
      `<div class="fila-tiempo cabeza"><i></i><span class="ancha">Promedio</span><span>La mitad tardó menos de</span></div>${filas}</div>` +
      `<div class="reverso"><p class="titulo-reverso">Tiempo medio por fase</p>${reverso}` +
      `<a class="enlace" href="${enlace(estado, {}, "p5")}">Ver el tiempo de espera</a></div>`,
    `superficie panel tarjeta${estado.caras ? " girada" : ""}`,
  );
}

/**
 * Las barras y la acción de las esperas de más de 5 días.
 * @param {object} corte - cifras del estado.
 * @param {number} usuario - las horas de espera por el usuario, mayores que cero.
 * @returns {string} el marcado.
 */
function dibujarLargas({ espera }, usuario) {
  const largas = espera.duraciones[espera.duraciones.length - 1];
  if (!largas.esperas) {
    return `<p class="lectura" data-prosa>Ninguna espera pasó de 5 días</p>`;
  }
  const total = espera.duraciones.reduce((suma, tramo) => suma + tramo.esperas, 0);
  const frase = largas.esperas === 1 ? "1 espera pasó" : `${entero(largas.esperas)} esperas pasaron`;
  const fila = (nombre, parte, todo, clase) =>
    `<div class="fila-parte"><span>${nombre}</span>${barra(parte / todo, clase)}<b class="num">${porcentaje(parte, todo)}</b></div>`;
  return (
    `<p class="lectura" data-prosa>${frase} de 5 días</p>` +
    fila("De las esperas", largas.esperas, total, "contexto") +
    fila("De sus horas", largas.horas, usuario, "foco") +
    accion(ACCION_USUARIO)
  );
}

/**
 * El hallazgo de la espera por respuesta del usuario.
 * @param {object} corte - cifras del estado.
 * @param {object} estado - estado de la URL.
 * @returns {string} el marcado.
 */
function dibujarUsuario(corte, estado) {
  const { total, usuario } = leerEspera(corte);
  const cuerpo = usuario
    ? `<p class="detalle">${porcentaje(usuario, total)} de la espera</p>${dibujarLargas(corte, usuario)}`
    : `<p class="lectura" data-prosa>Sin esperas por respuesta del usuario</p>`;
  return caja(
    ZONAS.usuario,
    `<div class="hallazgo hallazgo-usuario"><h2>Espera por respuesta de usuarios</h2><p class="cifra num">${horas(usuario)}</p>${cuerpo}</div>` +
      `<a class="enlace" href="${enlace(estado, {}, "p5")}">Ver el tiempo de espera</a>`,
    "superficie panel",
  );
}

/**
 * La lectura y la acción sobre quienes suman más incumplimientos.
 * @param {object[]} filas - incumplimientos por grupo o por prioridad, de mayor a menor.
 * @param {number} fuera - los incumplimientos del estado.
 * @param {string} grupo - el grupo elegido, o vacío.
 * @returns {{lectura: string, consejo: string}} los 2 textos.
 */
function leerIncumplimientos(filas, fuera, grupo) {
  const primeros = filas.slice(0, grupo ? 1 : 2);
  const parte = porcentaje(
    primeros.reduce((suma, fila) => suma + fila.fuera, 0),
    fuera,
  );
  const faltaGrupo = [grupo, ...primeros.map(({ nombre }) => nombre)].includes(SIN_GRUPO);
  if (grupo) {
    const prioridad = PRIORIDADES[primeros[0].nombre];
    return {
      lectura: `La prioridad ${prioridad} suma ${parte} del total`,
      consejo: faltaGrupo ? ACCION_SIN_GRUPO : `Revisar los casos de prioridad ${prioridad}`,
    };
  }
  const sujetos = primeros.map(({ nombre }) =>
    nombre === SIN_GRUPO ? "los incidentes sin grupo" : `el ${nombrar(nombre)}`,
  );
  const esPlural = primeros.length > 1 || primeros[0].nombre === SIN_GRUPO;
  return {
    lectura: `${mayuscula(sujetos.join(" y "))} ${esPlural ? "suman" : "suma"} ${parte} del total`,
    consejo: faltaGrupo
      ? ACCION_SIN_GRUPO
      : `Revisar los ${entero(primeros[0].fuera)} casos del ${nombrar(primeros[0].nombre)}`,
  };
}

/**
 * El hallazgo de incumplimientos: por grupo o, con un grupo elegido, por prioridad.
 * @param {object} corte - cifras del estado.
 * @param {object} estado - estado de la URL.
 * @returns {string} el marcado.
 */
function dibujarIncumplimientos(corte, estado) {
  const filas = estado.grupo ? corte.fueraPorPrioridad : corte.fueraPorGrupo;
  let cuerpo = `<p class="lectura" data-prosa>Ningún incidente incumplió el SLA</p>`;
  if (filas.length) {
    const { lectura, consejo } = leerIncumplimientos(filas, corte.resueltos - corte.enSla, estado.grupo);
    const renglones = filas
      .slice(0, FILAS_HALLAZGO)
      .map(
        ({ nombre, fuera, resueltos }, indice) =>
          `<div class="fila-incumplimiento"><span>${escapar(nombrar(nombre))}</span>` +
          `${barra(fuera / filas[0].fuera, indice < (estado.grupo ? 1 : 2) ? "foco" : "contexto")}` +
          `<b class="num">${entero(fuera)}</b><span class="num">${porcentaje(fuera, resueltos)}</span></div>`,
      )
      .join("");
    cuerpo =
      `<div class="fila-incumplimiento cabeza"><i></i><span class="ancha">Incumplieron</span><span>% de sus casos</span></div>${renglones}` +
      `<p class="lectura" data-prosa>${escapar(lectura)}</p>${accion(consejo)}`;
  }
  return caja(
    ZONAS.incumplimientos,
    `<div class="hallazgo hallazgo-incumplimientos"><h2>Incumplimientos por ${estado.grupo ? "prioridad" : "grupo"}</h2>${cuerpo}</div>` +
      `<a class="enlace" href="${enlace(estado, {}, "p2")}">Ver el cumplimiento de SLA</a>`,
    "superficie panel",
  );
}

/**
 * Dibuja la página.
 * @param {object} corte - cifras del estado.
 * @param {object} estado - estado de la URL.
 * @returns {{titular: string, contenido: string}} el titular y el marcado.
 */
export function dibujarResumen(corte, estado) {
  return {
    titular: titular(corte, estado),
    contenido:
      dibujarPanelCurva(corte, estado) +
      dibujarTiempo(corte, estado) +
      dibujarUsuario(corte, estado) +
      dibujarIncumplimientos(corte, estado),
  };
}
