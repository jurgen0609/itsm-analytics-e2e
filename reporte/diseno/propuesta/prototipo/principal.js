// Propósito : arma el prototipo: pone sobre el chrome SVG lo que pinta el BI (titular, filtros, «Restablecer
//             filtros», «¿Cómo leer?» y un enlace sobre cada página del riel) y dibuja la página pedida.
// Entradas  : prototipo/datos.json, los tokens y su chrome (zonas.json y el SVG de cada página).
// Salidas   : la página en un lienzo de 1920x1080 escalado a la ventana; de #p1 a #p6, ?mes=&prioridad=&grupo=,
//             ?panel= con la lista de un filtro abierta, ?ayuda=leer, ?caras=1 y ?captura=1.

import { dibujarBacklogs } from "./backlog.js";
import { caja, enlace, escapar, leerColores, leerCorte, leerEstado } from "./comun.js";
import { dibujarConfianza } from "./confianza.js";
import { dibujarEspera } from "./espera.js";
import { armarFiltros } from "./filtros.js";
import { dibujarComoLeer } from "./overlays.js";
import { dibujarResumen } from "./resumen.js";
import { dibujarSla } from "./sla.js";
import { dibujarTraspasos } from "./traspasos.js";

const ARCHIVOS = ["prototipo/datos.json", "tokens.json", "chrome/salida/zonas.json"];
const LIENZO = { ancho: 1920, alto: 1080 };
const PAGINAS = {
  p1: dibujarResumen,
  p2: dibujarSla,
  p3: dibujarBacklogs,
  p4: dibujarTraspasos,
  p5: dibujarEspera,
  p6: (_corte, _estado, _sinFiltro, datos) => dibujarConfianza(datos.confianza),
};
const ICONO_AYUDA =
  '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M9.6 9.4a2.5 2.5 0 1 1 3.4 2.4c-.6.3-1 .8-1 1.5v.6"/><path d="M12 17h.01"/></svg>';
const ICONO_RESTABLECER =
  '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/></svg>';
const parametros = new URLSearchParams(location.search);

/**
 * Lee un archivo JSON relativo a la página.
 * @param {string} ruta - ruta relativa.
 * @returns {Promise<object>} el contenido.
 * @throws {Error} si la respuesta no es correcta.
 */
async function leerJson(ruta) {
  const respuesta = await fetch(ruta);
  if (!respuesta.ok) {
    throw new Error(`No se pudo leer ${ruta}: código ${respuesta.status}`);
  }
  return respuesta.json();
}

/**
 * El chrome que pinta el BI encima del SVG.
 * @param {object} zonas - la página de zonas.json.
 * @param {{titular: string, estado: object, datos: object, clave: string}} contexto - lo que necesita el chrome.
 * @returns {string} el marcado del chrome.
 */
function armarChrome(zonas, { titular, estado, datos, clave }) {
  const navegacion = zonas.navegacion
    .map((pagina) => {
      const actual = pagina.activa ? ' aria-current="page"' : "";
      return caja(
        pagina,
        `<a class="pagina" href="${enlace(estado, {}, pagina.pagina)}"${actual} aria-label="${escapar(pagina.texto)}"></a>`,
      );
    })
    .join("");
  const ayuda = `<a class="boton lleno" href="${enlace(estado, { ayuda: "leer" }, clave)}">${ICONO_AYUDA}¿Cómo leer?</a>`;
  // Una página sin filtros no tiene nada que restablecer.
  const restablecer = zonas.filtros.length
    ? caja(
        zonas.botonRestablecer,
        `<a class="boton contorno" href="?#${clave}">${ICONO_RESTABLECER}Restablecer filtros</a>`,
      )
    : "";
  return (
    caja(zonas.titular, `<h1 class="titular" data-prosa>${escapar(titular)}</h1>`) +
    restablecer +
    caja(zonas.botonComoLeer, ayuda) +
    navegacion +
    armarFiltros(zonas.filtros, estado, datos, clave)
  );
}

/**
 * Escala el lienzo a la ventana, salvo en modo captura.
 * @param {HTMLElement} lienzo - el contenedor de 1920x1080.
 */
function escalar(lienzo) {
  const escala =
    parametros.get("captura") === "1"
      ? 1
      : Math.min(window.innerWidth / LIENZO.ancho, window.innerHeight / LIENZO.alto);
  lienzo.style.transform = `scale(${escala})`;
}

/**
 * Dibuja la página del hash actual con su chrome y, si se pidió, su ayuda sobre un velo que la cierra.
 * @param {{datos: object, zonas: object}} recursos - lo leído al arrancar.
 */
function dibujar({ datos, zonas }) {
  const clave = location.hash.slice(1) in PAGINAS ? location.hash.slice(1) : "p1";
  const estado = leerEstado(parametros, datos);
  const { titular, contenido } = PAGINAS[clave](
    leerCorte(datos, estado),
    estado,
    leerCorte(datos, { ...estado, prioridad: "", grupo: "" }),
    datos,
  );
  const cierre = enlace(estado, {}, clave);
  const ayuda = estado.ayuda
    ? `<a class="velo" href="${cierre}" aria-label="Cerrar"></a>${dibujarComoLeer(clave)}`
    : "";
  const lienzo = document.getElementById("lienzo");
  lienzo.innerHTML =
    `<img class="fondo" src="chrome/salida/svg/${clave}.svg" alt="">${contenido}` +
    armarChrome(
      zonas.paginas.find(({ id }) => id === clave),
      { titular, estado, datos, clave },
    ) +
    ayuda;
  for (const cerrar of lienzo.querySelectorAll("[data-cerrar]")) {
    cerrar.href = cierre;
  }
  escalar(lienzo);
}

/**
 * Pasa los tokens a variables de la hoja de estilos: ningún color, radio ni sombra se repite en el HTML.
 * @param {object} tokens - tokens.json del reporte.
 */
function aplicarTokens(tokens) {
  const raiz = document.documentElement.style;
  const medida = ({ $value: { value: valor, unit: unidad } }) => `${valor}${unidad}`;
  for (const [rol, color] of Object.entries(leerColores(tokens))) {
    raiz.setProperty(`--${rol}`, color);
  }
  const { desplazamientoX, desplazamientoY, desenfoque, extension, color } = tokens.elevacion;
  raiz.setProperty("--radio", medida(tokens.dimension.radio));
  raiz.setProperty(
    "--sombra",
    `${[desplazamientoX, desplazamientoY, desenfoque, extension].map(medida).join(" ")} ${color.$value}`,
  );
}

/**
 * Punto de entrada: lee los archivos, dibuja y vuelve a dibujar al cambiar de página o de tamaño.
 */
async function iniciar() {
  try {
    const [datos, tokens, zonas] = await Promise.all(ARCHIVOS.map(leerJson));
    aplicarTokens(tokens);
    dibujar({ datos, zonas });
    window.addEventListener("hashchange", () => dibujar({ datos, zonas }));
    window.addEventListener("resize", () => escalar(document.getElementById("lienzo")));
  } catch (error) {
    document.getElementById("lienzo").innerHTML = `<p class="error-carga">${escapar(error.message)}</p>`;
    throw error;
  }
}

iniciar();
