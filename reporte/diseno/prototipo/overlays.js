// Propósito : dibuja «¿Cómo leer?», con marcadores numerados sobre la página y un panel a la derecha con la misma
//             numeración y los mismos títulos; cierra con el crédito que pide la licencia de los datos.
// Entradas  : la página activa.
// Salidas   : el marcado del overlay, en coordenadas del lienzo de 1920x1080.

import { caja, escapar } from "./comun.js";

const ZONA_PANEL = { x: 1480, y: 0, w: 440, h: 1080 };
const LADO_MARCADOR = 28;
const CREDITO =
  "Registro de incidentes: Amaral, Fantinato y Peres (2018), Incident management process enriched event log, " +
  "UCI, CC BY 4.0. La empresa no existe.";
const ENTRADA_FILTROS = {
  bloque: { x: 1264, y: 96 },
  titulo: "Filtros y período",
  texto:
    "Al abrir se ven los 3 meses juntos. El mes, la prioridad y el grupo cambian todas las páginas. El grupo es el " +
    "último que tuvo el incidente. «Restablecer filtros» vuelve al inicio.",
};
// Cada entrada lleva la esquina de su bloque: ahí va su marcador. Los textos no citan cifras que cambien al filtrar.
const AYUDA = {
  p1: {
    entradas: [
      {
        bloque: { x: 124, y: 140 },
        titulo: "Cumplimiento de SLA y backlog",
        texto:
          "La curva de arriba dice cuántos de cada 100 incidentes de la semana se resolvieron a tiempo. La de abajo " +
          "cuenta los que seguían abiertos cada día. Al pasar el mouse por un punto se ven sus cantidades.",
      },
      {
        bloque: { x: 124, y: 684 },
        titulo: "Tiempo medio de resolución",
        texto:
          "Unos pocos casos muy largos suben el promedio. Por eso al lado va el tiempo en que se resolvió la mitad. " +
          "Al pasar el mouse se ve en qué fase se va ese tiempo.",
      },
      {
        bloque: { x: 722, y: 684 },
        titulo: "Espera por respuesta de usuarios",
        texto:
          "Son las horas en que el incidente estuvo detenido hasta que el usuario respondió. Las barras comparan cuántas " +
          "esperas pasaron de 5 días con las horas que sumaron.",
      },
      {
        bloque: { x: 1321, y: 684 },
        titulo: "Incumplimientos por grupo",
        texto:
          "Primero van los grupos con más incumplimientos. El porcentaje dice qué parte de sus casos incumplió. Si " +
          "eliges un grupo, la lista muestra sus prioridades.",
      },
      ENTRADA_FILTROS,
    ],
  },
  p2: {
    entradas: [
      {
        bloque: { x: 124, y: 140 },
        titulo: "Incumplimientos por grupo",
        texto:
          "El grupo es el último que tuvo el incidente. Van primero los que suman más incumplimientos. Un mes con el " +
          "fondo más oscuro incumplió en más casos.",
      },
      {
        bloque: { x: 1232, y: 140 },
        titulo: "Incumplimientos por prioridad",
        texto:
          "La barra llena serían todos los casos de esa prioridad. Se ven siempre las 4: elegir una la resalta y no " +
          "quita a las demás.",
      },
      {
        bloque: { x: 1232, y: 604 },
        titulo: "Tiempo de resolución según SLA",
        texto:
          "El punto lleno marca en cuánto se resolvió la mitad de los casos y el vacío, 9 de cada 10. El eje no es " +
          "parejo: de una marca a la otra el tiempo se multiplica.",
      },
      ENTRADA_FILTROS,
    ],
  },
  p3: {
    entradas: [
      {
        bloque: { x: 124, y: 140 },
        titulo: "Backlog por antigüedad",
        texto:
          "Son los días entre la apertura del incidente y el último día del período elegido. El registro empieza el 29 de " +
          "febrero, así que en marzo casi nada pasa de 30 días.",
      },
      {
        bloque: { x: 124, y: 388 },
        titulo: "Backlog por grupo a cargo",
        texto:
          "Cuenta al grupo que tenía el incidente ese día, aunque después lo resolviera otro. Va primero el que tiene " +
          "más casos de más de 30 días.",
      },
      {
        bloque: { x: 1232, y: 388 },
        titulo: "Abiertos y resueltos por semana",
        texto:
          "A la izquierda van los que entraron y a la derecha, los que se resolvieron. La primera y la última semana " +
          "pueden tener menos de 7 días.",
      },
      ENTRADA_FILTROS,
    ],
  },
  p4: {
    entradas: [
      {
        bloque: { x: 124, y: 140 },
        titulo: "Cumplimiento de SLA por cambios de grupo",
        texto:
          "Que bajen juntos no prueba que el cambio de grupo sea la causa: un caso difícil también suele pasar por " +
          "más grupos. Abajo va el tiempo en que se resolvió la mitad de los casos.",
      },
      {
        bloque: { x: 124, y: 852 },
        titulo: "Cifras de cambios y reaperturas",
        texto:
          "Los cambios de grupo los cuenta el sistema en cada incidente. Un incidente reabierto se dio por resuelto y " +
          "volvió a trabajarse.",
      },
      {
        bloque: { x: 1232, y: 140 },
        titulo: "Traspasos entre pares de grupos",
        texto:
          "Salen del historial y solo cuentan pasos entre 2 grupos con nombre, por eso suman menos que los cambios. " +
          "Se ven los 7 pares con más traspasos.",
      },
      ENTRADA_FILTROS,
    ],
  },
  p5: {
    entradas: [
      {
        bloque: { x: 124, y: 140 },
        titulo: "Horas de espera por grupo a cargo",
        texto:
          "Cada hora se cuenta al grupo que tenía el incidente mientras esperaba, aunque después lo resolviera otro. " +
          "La última columna dice qué parte del tiempo que lo tuvo fue espera.",
      },
      {
        bloque: { x: 1232, y: 140 },
        titulo: "Esperas de usuarios por duración",
        texto:
          "Compara cuántas esperas hay en cada tramo con las horas que suman. El tope cuenta solo las horas después " +
          "del quinto día, y es un máximo: algunos usuarios sí responden más tarde.",
      },
      {
        bloque: { x: 124, y: 772 },
        titulo: "Tiempo medio por fase",
        texto:
          "Un incidente está en cola hasta que alguien lo toma, y en espera cuando depende de otra persona. Si se " +
          "reabre, el tiempo que pasó resuelto va aparte. Son tiempos aproximados: a algunos les faltan pasos en el " +
          "historial.",
      },
      {
        bloque: { x: 1232, y: 772 },
        titulo: "Motivo de la espera",
        texto:
          "Dice qué faltaba para seguir: la respuesta del usuario, la solución de un problema de fondo o la del proveedor.",
      },
      ENTRADA_FILTROS,
    ],
  },
  p6: {
    entradas: [
      {
        bloque: { x: 124, y: 140 },
        titulo: "Estado por tema",
        texto:
          "Los días van del 1 de marzo al 31 de mayo de 2016. Los registros válidos son de todo el historial. Los " +
          "demás temas miran los incidentes resueltos en esos 3 meses.",
      },
      {
        bloque: { x: 124, y: 732 },
        titulo: "Registros excluidos",
        texto:
          "De un registro repetido queda la versión más reciente. Un estado que no existe en el sistema no se puede " +
          "ubicar en ninguna fase.",
      },
      {
        bloque: { x: 722, y: 732 },
        titulo: "Correcciones en el sistema de origen",
        texto:
          "Van ordenadas por la cantidad de incidentes que mejorarían. La barra llena serían todos los resueltos. El " +
          "plazo de cada SLA tampoco viene en los datos: solo si se cumplió o no.",
      },
    ],
  },
};

/**
 * Dibuja «¿Cómo leer?»: los marcadores sobre cada bloque y el panel con la misma numeración.
 * @param {string} pagina - la página activa.
 * @returns {string} el marcado del overlay, sin el velo; vacío si la página no tiene ayuda.
 */
export function dibujarComoLeer(pagina) {
  const entradas = AYUDA[pagina]?.entradas ?? [];
  const marcadores = entradas
    .map(({ bloque }, indice) =>
      caja(
        { x: bloque.x - LADO_MARCADOR / 2, y: bloque.y - LADO_MARCADOR / 2, w: LADO_MARCADOR, h: LADO_MARCADOR },
        String(indice + 1),
        "marcador sobre",
      ),
    )
    .join("");
  const lista = entradas
    .map(
      ({ titulo, texto }, indice) =>
        `<div class="entrada"><span class="marcador">${indice + 1}</span><div><b>${escapar(titulo)}</b>` +
        `<p>${escapar(texto)}</p></div></div>`,
    )
    .join("");
  const contenido =
    `<div class="fila-titulo"><h2>¿Cómo leer esta página?</h2><a class="cerrar" href="#" data-cerrar>Cerrar</a></div>` +
    `<p class="guia-ayuda">Los números coinciden con los marcadores sobre la página.</p>${lista}` +
    `<p class="credito">${escapar(CREDITO)}</p>`;
  return marcadores + caja(ZONA_PANEL, contenido, "overlay lateral");
}
