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
  bloque: { x: 128, y: 96 },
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
          "Arriba, de cada 100 incidentes resueltos en la semana, cuántos se resolvieron a tiempo. Abajo, cuántos " +
          "seguían abiertos cada día. Al pasar el mouse por un punto se ven sus cantidades.",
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
          "Horas en que el incidente estuvo detenido hasta que el usuario respondió. Las barras comparan cuántas " +
          "esperas pasaron de 5 días con las horas que sumaron.",
      },
      {
        bloque: { x: 1321, y: 684 },
        titulo: "Incumplimientos por grupo",
        texto:
          "Van ordenados por cantidad, que dice dónde está el problema. El porcentaje de al lado dice qué parte de " +
          "los casos de ese grupo incumplió. Con un grupo elegido, se ven por prioridad.",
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
          "En cola, nadie lo atiende todavía. En trabajo, un grupo lo atiende. En espera, depende de otra persona. " +
          "Resuelto y reabierto es el tiempo resuelto antes de volver a abrirse.",
      },
      {
        bloque: { x: 1232, y: 772 },
        titulo: "Motivo de la espera",
        texto: "Qué se esperaba: una respuesta del usuario, la solución de un problema de fondo o al proveedor.",
      },
      ENTRADA_FILTROS,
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
