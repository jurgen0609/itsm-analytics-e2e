// Propósito : arma el prototipo navegable: pone sobre el chrome SVG lo que pinta el BI (titular, interruptor,
//             "¿Cómo leer?", chips de filtro, contador y "Limpiar") en las zonas de zonas.json, dibuja la página
//             y maneja la navegación por el riel, el modo, el período y los tooltips.
// Entradas  : prototipo/datos.json, tokens.json, chrome/claro/zonas.json y los SVG de chrome/<modo>/svg/.
// Salidas   : la página en un lienzo de 1920x1080 escalado a la ventana; ?modo=oscuro, ?periodo=todo,
//             ?ayuda=1, ?tip=<clave>, ?captura=1 y #p1 a #p6.

import { PAGINAS } from "./paginas.js";
import { TEXTO_PERIODO, caja, escapar, estado, fechaLarga, fuente, marcadorAyuda } from "./comun.js";

const ARCHIVOS = ["prototipo/datos.json", "tokens.json", "chrome/claro/zonas.json"];
const LIENZO = { ancho: 1920, alto: 1080 };
const ZONA_PIE_DERECHO = { x: 1400, y: 1042, w: 496, h: 36 };
const ZONA_AYUDA = { x: 1480, y: 96, w: 440, h: 984 };
const SEPARACION_TIP = 16;
const ANCHO_TIP = 280;
const ICONOS_CHROME = {
  sol: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2.5v2M12 19.5v2M4.6 4.6l1.4 1.4M18 18l1.4 1.4M2.5 12h2M19.5 12h2M4.6 19.4L6 18M18 6l1.4-1.4"/></svg>',
  luna: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/></svg>',
  ayuda:
    '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M9.6 9.4a2.5 2.5 0 1 1 3.4 2.4c-.6.3-1 .8-1 1.5v.6"/><path d="M12 17h.01"/></svg>',
  cerrar:
    '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>',
  desplegar:
    '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>',
};
const parametros = new URLSearchParams(location.search);
let paginaDibujada = null;

// Chrome que pinta el BI encima del SVG

/**
 * Arma el titular dinámico de la cabecera, con las cifras resaltadas.
 * @param {object} zona - zonas.json, titular.
 * @param {{texto: string, resalte?: boolean}[]} partes - el titular por tramos.
 * @param {string} contexto - la línea de contexto.
 * @returns {string} el bloque del titular.
 */
function armarTitular(zona, partes, contexto) {
  const lead = partes
    .map((parte) => (parte.resalte ? `<b>${escapar(parte.texto)}</b>` : escapar(parte.texto)))
    .join("");
  return caja(zona, "titular", `<div class="lead">${lead}</div><div class="ctx">${escapar(contexto)}</div>`);
}

/**
 * Arma el interruptor de modo con sol y luna, y la perilla en el modo activo.
 * @param {object} zona - zonas.json, huecoCabecera.
 * @returns {string} el interruptor.
 */
function armarInterruptor(zona) {
  const esClaro = estado.modo === "claro";
  return caja(
    zona,
    "interruptor",
    `<div role="group" aria-label="Modo de color"><span class="perilla" style="left:${esClaro ? 3 : 45}px"></span>
    <button type="button" data-modo="claro" aria-label="Modo claro" aria-pressed="${esClaro}" class="${esClaro ? "activo" : ""}">${ICONOS_CHROME.sol}</button>
    <button type="button" data-modo="oscuro" aria-label="Modo oscuro" aria-pressed="${!esClaro}" class="${esClaro ? "" : "activo"}">${ICONOS_CHROME.luna}</button></div>`,
  );
}

/**
 * Devuelve el valor que muestra cada chip de filtro de la página.
 * @param {object} filtro - zonas.json, un filtro.
 * @returns {{html: string, esActivo: boolean}} el valor y si el filtro está aplicado.
 */
function valorFiltro(filtro) {
  if (filtro.etiqueta === "Período") {
    const opciones = Object.entries(TEXTO_PERIODO)
      .map(
        ([clave, texto]) => `<option value="${clave}" ${clave === estado.periodo ? "selected" : ""}>${texto}</option>`,
      )
      .join("");
    return { html: `<select id="selector-periodo" aria-label="Período">${opciones}</select>`, esActivo: true };
  }
  if (filtro.etiqueta === "Fecha de corte") {
    return {
      html: `<span class="valor">${fechaLarga(fuente.datos.backlogACorte.fechaCorte)}</span>${ICONOS_CHROME.desplegar}`,
      esActivo: true,
    };
  }
  const femenino = ["Prioridad", "Categoría", "Capa", "Severidad", "Regla"].includes(filtro.etiqueta);
  return {
    html: `<span class="valor">${femenino ? "Todas" : "Todos"}</span>${ICONOS_CHROME.desplegar}`,
    esActivo: false,
  };
}

/**
 * Arma los chips de filtro: el valor sobre la zona del segmentador y, si está aplicado, el chip resaltado.
 * @param {object[]} filtros - zonas.json, filtros de la página.
 * @returns {{html: string, activos: number}} los chips y la cantidad de filtros aplicados.
 */
function armarFiltros(filtros) {
  let activos = 0;
  const html = filtros
    .map((filtro) => {
      const valor = valorFiltro(filtro);
      if (!valor.esActivo) {
        return caja(filtro.slicer, "valor-filtro", valor.html);
      }
      activos += 1;
      return caja(filtro, "chip-activo", `<span class="chip-etiqueta">${escapar(filtro.etiqueta)}</span>${valor.html}`);
    })
    .join("");
  return { html, activos };
}

/**
 * Arma el contador de filtros activos y el botón "Limpiar".
 * @param {object} pagina - zonas.json, la página.
 * @param {number} activos - filtros aplicados.
 * @returns {string} el contador y el botón.
 */
function armarContador(pagina, activos) {
  const texto = activos === 1 ? "filtro activo" : "filtros activos";
  const contador = activos ? `<span class="contador-numero">${activos}</span>${texto}` : "Sin filtros";
  const habilitado = estado.periodo !== "representativo";
  return (
    caja(pagina.contadorFiltros, "contador", contador) +
    caja(
      pagina.botonRestablecer,
      "",
      `<button type="button" id="limpiar" class="limpiar" ${habilitado ? "" : "disabled"}>Limpiar</button>`,
    )
  );
}

/**
 * Arma los botones de navegación sobre los íconos del riel horneados en el SVG.
 * @param {object[]} iconos - zonas.json, riel.iconos.
 * @returns {string} los botones transparentes.
 */
function armarNavegacion(iconos) {
  return iconos
    .map((icono) => {
      const pagina = PAGINAS.find((candidata) => candidata.id === icono.pagina);
      const actual = icono.activa ? ' aria-current="page"' : "";
      return `<a class="abs navegacion" href="#${icono.pagina}" aria-label="${escapar(pagina.nombre)}" title="${escapar(pagina.nombre)}"${actual} style="left:${icono.x}px;top:${icono.y}px;width:${icono.w}px;height:${icono.h}px"></a>`;
    })
    .join("");
}

/**
 * Arma el panel lateral "¿Cómo leer?" y sus marcadores numerados.
 * @param {object} dibujo - la página dibujada.
 * @returns {string} los marcadores y el panel, o vacío si está cerrado.
 */
function armarAyuda(dibujo) {
  if (!estado.ayuda) {
    return "";
  }
  const entradas = dibujo.ayuda
    .map(
      ([titulo, texto], indice) =>
        `<div class="ayuda-entrada"><span class="marcador-lista">${indice + 1}</span><div><div class="ayuda-titulo">${escapar(titulo)}</div><div class="ayuda-texto">${escapar(texto)}</div></div></div>`,
    )
    .join("");
  const nota =
    '<div class="ayuda-nota">Período: SLA y tiempos se cuentan por fecha de resolución; el volumen, por fecha de apertura. Fuera de marzo a mayo de 2016 aparece la insignia D4.</div>';
  return (
    dibujo.marcadores.map(marcadorAyuda).join("") +
    `<aside class="ayuda" aria-label="Cómo leer esta página" style="left:${ZONA_AYUDA.x}px;top:${ZONA_AYUDA.y}px;width:${ZONA_AYUDA.w}px;height:${ZONA_AYUDA.h}px">
      <div class="ayuda-cabecera"><h2>¿Cómo leer esta página?</h2><button type="button" id="cerrar-ayuda" aria-label="Cerrar">${ICONOS_CHROME.cerrar}</button></div>
      <p class="ayuda-texto">Los números coinciden con los marcadores sobre la página.</p>${entradas}${nota}</aside>`
  );
}

// Dibujo e interacción

/**
 * Copia los colores del modo activo a variables CSS.
 */
function aplicarModo() {
  const colores = fuente.tokens.color[estado.modo];
  Object.entries(colores).forEach(([rol, nodo]) => document.documentElement.style.setProperty(`--${rol}`, nodo.$value));
  document.body.classList.toggle("oscuro", estado.modo === "oscuro");
}

/**
 * Muestra el tooltip de un elemento, junto a él y dentro del lienzo.
 * @param {Element} elemento - el que tiene data-tip.
 */
function mostrarTip(elemento) {
  const contenido = paginaDibujada?.tips[elemento.dataset.tip];
  const tip = document.getElementById("tip");
  if (!contenido || !tip) {
    return;
  }
  const lienzo = document.getElementById("lienzo").getBoundingClientRect();
  const factor = lienzo.width / LIENZO.ancho;
  const limites = elemento.getBoundingClientRect();
  const derecha = (limites.right - lienzo.left) / factor;
  const izquierda = (limites.left - lienzo.left) / factor;
  const arriba = (limites.top - lienzo.top) / factor;
  tip.innerHTML = contenido;
  tip.hidden = false;
  const x =
    derecha + SEPARACION_TIP + ANCHO_TIP < LIENZO.ancho - 24
      ? derecha + SEPARACION_TIP
      : izquierda - SEPARACION_TIP - ANCHO_TIP;
  tip.style.left = `${Math.max(24, x)}px`;
  tip.style.top = `${Math.max(104, Math.min(arriba - 40, LIENZO.alto - tip.offsetHeight - 48))}px`;
}

/**
 * Esconde el tooltip, salvo el fijado por parámetro para una captura.
 */
function esconderTip() {
  const tip = document.getElementById("tip");
  if (tip && !estado.tipFijo) {
    tip.hidden = true;
  }
}

/**
 * Conecta los controles del lienzo recién dibujado.
 */
function conectarControles() {
  document.querySelectorAll("[data-modo]").forEach((boton) =>
    boton.addEventListener("click", () => {
      estado.modo = boton.dataset.modo;
      dibujar();
    }),
  );
  document.getElementById("abrir-ayuda").addEventListener("click", () => {
    estado.ayuda = !estado.ayuda;
    dibujar();
  });
  document.getElementById("cerrar-ayuda")?.addEventListener("click", () => {
    estado.ayuda = false;
    dibujar();
  });
  document.getElementById("selector-periodo")?.addEventListener("change", (evento) => {
    estado.periodo = evento.target.value;
    dibujar();
  });
  document.getElementById("limpiar").addEventListener("click", () => {
    estado.periodo = "representativo";
    dibujar();
  });
  const lienzo = document.getElementById("lienzo");
  lienzo.addEventListener("mouseover", (evento) => {
    const elemento = evento.target.closest("[data-tip]");
    if (elemento) {
      mostrarTip(elemento);
    }
  });
  lienzo.addEventListener("focusin", (evento) => {
    const elemento = evento.target.closest("[data-tip]");
    if (elemento) {
      mostrarTip(elemento);
    }
  });
  lienzo.addEventListener("mouseout", (evento) => {
    if (evento.target.closest("[data-tip]")) {
      esconderTip();
    }
  });
}

/**
 * Dibuja la página activa con su chrome, en el modo y el período del estado.
 */
function dibujar() {
  aplicarModo();
  const indice = PAGINAS.findIndex((pagina) => pagina.id === estado.pagina);
  const pagina = fuente.zonas.paginas[indice];
  paginaDibujada = PAGINAS[indice].dibujar();
  const filtros = armarFiltros(pagina.filtros);
  const datos = fuente.datos;
  const lienzo = document.getElementById("lienzo");
  lienzo.innerHTML =
    `<img class="fondo" alt="" src="chrome/${estado.modo}/svg/${estado.pagina}-${estado.modo}.svg">` +
    armarNavegacion(pagina.riel.iconos) +
    armarTitular(pagina.titular, paginaDibujada.titular, paginaDibujada.contexto) +
    armarInterruptor(pagina.huecoCabecera) +
    caja(
      pagina.botonComoLeer,
      "",
      `<button type="button" id="abrir-ayuda" class="boton-ayuda" aria-expanded="${estado.ayuda}">${ICONOS_CHROME.ayuda}¿Cómo leer?</button>`,
    ) +
    filtros.html +
    armarContador(pagina, filtros.activos) +
    caja(
      ZONA_PIE_DERECHO,
      "pie-derecho",
      `Dato al ${fechaLarga(datos.fechaDato)}, lote ${datos.calidad.ultimoLote.idLote}`,
    ) +
    paginaDibujada.html +
    armarAyuda(paginaDibujada) +
    '<div id="tip" class="tip" role="status" hidden></div>';
  conectarControles();
  document.title = `${PAGINAS[indice].nombre}: Observatorio de servicio TI`;
  if (estado.tipFijo) {
    const elemento = document.querySelector(`[data-tip="${estado.tipFijo}"]`);
    if (elemento) {
      mostrarTip(elemento);
    }
  }
  escalar();
}

/**
 * Escala el lienzo de 1920x1080 para que entre en la ventana.
 */
function escalar() {
  const factor = Math.min(window.innerWidth / LIENZO.ancho, window.innerHeight / LIENZO.alto);
  const lienzo = document.getElementById("lienzo");
  lienzo.style.transform = `scale(${factor})`;
  lienzo.style.left = `${Math.max(0, (window.innerWidth - LIENZO.ancho * factor) / 2)}px`;
}

/**
 * Cambia a la página del ancla, o a la primera si el ancla no es una página.
 * @param {string} id - id de la página, como "p3".
 */
function irA(id) {
  estado.pagina = PAGINAS.some((pagina) => pagina.id === id) ? id : "p1";
  estado.ayuda = parametros.get("ayuda") === "1";
  dibujar();
}

/**
 * Carga los datos, los tokens y las zonas, y dibuja la página del ancla.
 */
async function iniciar() {
  estado.modo = parametros.get("modo") === "oscuro" ? "oscuro" : "claro";
  estado.periodo = parametros.get("periodo") === "todo" ? "todo" : "representativo";
  estado.tipFijo = parametros.get("tip");
  document.body.classList.toggle("captura", parametros.get("captura") === "1");
  const respuestas = await Promise.all(ARCHIVOS.map((ruta) => fetch(ruta)));
  const fallida = respuestas.find((respuesta) => !respuesta.ok);
  if (fallida) {
    throw new Error(`No se pudo leer ${fallida.url}: código ${fallida.status}`);
  }
  [fuente.datos, fuente.tokens, fuente.zonas] = await Promise.all(respuestas.map((respuesta) => respuesta.json()));
  window.addEventListener("hashchange", () => irA(location.hash.slice(1)));
  window.addEventListener("resize", escalar);
  irA(location.hash.slice(1) || "p1");
}

iniciar().catch((error) => {
  document.getElementById("lienzo").innerHTML =
    `<p class="error-carga">No se pudo cargar el prototipo: ${escapar(error.message)}. Sírvalo con http.server desde reporte/diseno.</p>`;
});
