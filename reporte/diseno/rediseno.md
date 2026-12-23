# Rediseño del reporte: lenguaje visual y storytelling

Historia: lo reemplaza el [rediseño del 2026-12-23](wireframe.md#rediseño-del-2026-12-23). Los archivos que
nombra son los del commit `e9557a3`.

Estado: **aprobado** (2026-12-01). Reemplaza el lenguaje visual del primer prototipo
(`prototipo.html`), que quedó correcto en cifras pero genérico en diseño. Se
mantienen el [wireframe](wireframe.md) (qué pregunta responde cada página y qué KPI va en cada una),
los tokens (`tokens.json`), el contraste medido y las cifras de `prototipo/datos.json`.

## Cómo se trabaja

1. Canvas de Claude Design con dos páginas, Resumen y SLA y resolución, en modo claro y oscuro.
   Jurgen las firma.
2. Ese lenguaje se lleva a las 6 páginas de `prototipo.html` y se vuelve a firmar (checkpoint de T7).
3. Con el prototipo firmado, el PBIP (T7, paso 4 en adelante).

Cada pieza tiene que poder construirse en Power BI con un visual nativo, Deneb o HTML Content,
alimentado por medidas. Fuente: Segoe UI, porque es la que Power BI garantiza en el servicio.

## Canvas firmado

Paso 1 **firmado** por Jurgen el 2026-12-01: https://claude.ai/artifact/FoBQmHXupkTC9k3hq33vaC
(Resumen y SLA y resolución, claro y oscuro, y el Resumen con "¿Cómo leer?" abierto y tooltip).
Lo que el canvas resolvió y hay que llevar al repo en el paso 2:

1. **Las cifras de la historia son las del filtro por defecto (D4)**, no las del registro completo.
   En SLA y resolución: Critical cumple 1,7 % (4 de 234), High 0,5 % (2 de 381), Moderate 67,3 %.
   La tabla "Historia por página" de abajo conserva las cifras del registro completo como referencia.
2. **La historia de Tiempo en espera cambia**: en D4 la espera (35,7 %) no supera al trabajo
   (37,0 %); solo pasa en el registro completo (38,6 % contra 34,0 %). Lo que sí se cumple en D4: cola
   y espera suman 62,2 % de las horas a resolución.
3. **Hecho (2026-12-01).** **`extraer_prototipo` suma series** que el canvas sacó de gold con consultas de solo lectura:
   % en SLA, abiertos, mediana, MTTR y reaperturas por semana de D4 (lunes a domingo, recortadas al
   período); abiertos, MTTR y reaperturas por mes; histograma de horas en tramos base 2 desde 15
   minutos; mediana y p90 por prioridad. Las minilíneas usan solo semanas completas (las de los
   bordes tienen 6 y 2 días). Todo cuadra: 23.350 resueltos, 15.462 en SLA, 24.437 abiertos, 234
   reabiertos. En `datos.json`: `porSemana`, `porMes` con abiertos, MTTR y reabiertos,
   `histogramaHoras` por período, mediana y p90 en `slaPorPrioridad`, el reparto por antigüedad de
   cada grupo en `backlogACorte.porGrupo`, `pctTrabajo` por prioridad y mediana y promedio por clase
   en `espera.composicion`. `cuadreSeries` compara 20 sumas (semanas, meses D4, histogramas y
   antigüedad por grupo) y `extraer_prototipo` sale con 1 si una no cuadra; las 20 cuadran y las
   series son iguales a las del canvas.
4. **Variación de las tarjetas**: último mes del período contra el anterior, rotulado ("mayo vs
   abril"); verde si mejora, rojo si empeora y gris si no es bueno ni malo (volumen).
5. **Hecho (2026-12-01).** **`tokens.json` suma derivados** sin cambiar los existentes: `panelAlto` (oscuro #232A34),
   `reja`, `chip` y los tenues de `principal` y del gris; el gris de las series secundarias es
   `filtroBorde`. El radio pasa de 6 a 12 px. En oscuro, `bordePanel` transparente. Los pares nuevos
   de texto se miden con `medir_contraste` antes de firmar el prototipo. Se sumó también
   `sobrePrincipal` (texto sobre el botón, el contador y los marcadores). Los tenues van en
   `#RRGGBBAA` y `medir_contraste` los mide compuestos sobre su fondo: 27 pares por modo, 54 en AA,
   sin ajustar ningún derivado. El radio no cambia el chrome (SVG y `zonas.json` sin diferencias) ni
   el tema de Power BI, que hoy deja los visuales sin fondo ni borde: el radio de 12 px y
   `bordePanel` se aplican al fondo de cada visual en el paso 4.
6. **El aviso D4 no se dibujó**: con el período por defecto no corresponde. Se muestra en el
   prototipo al salir del rango.
7. **Chrome hecho (2026-12-01)** con layout-toolkit 1.4.0: riel de 72 px con un ícono por página,
   hueco de 88x44 para el interruptor antes de "¿Cómo leer?", filtros como chips sobre el lienzo sin
   etiqueta "Filtros", contador y "Limpiar". Tokens: `rielMarca` nuevo (la marca blanca al 10 % del
   canvas, hecha sólida) y `filtroBorde` claro pasa de #868F9C a #848D9A, única excepción a "sin
   cambiar los existentes": contra el lienzo daba 2,97 y el mínimo es 3.
8. **Prototipo de 6 páginas firmado por Jurgen el 2026-12-01, tal cual y con las 4 decisiones de
   abajo**: https://claude.ai/artifact/LBKxse9H3z6k5P1UNyn3Lz (versión 2). Cierra el checkpoint de
   T7 (pasos 1 a 3). `prototipo.html` con los módulos
   `prototipo/comun.js`, `paginas.js`, `paginas-detalle.js` y `principal.js` (ESLint con su
   `eslint.config.mjs` de navegador). Sobre el chrome SVG va solo lo que pinta el BI, en las zonas de
   `zonas.json`. Resumen y SLA siguen el canvas; Backlog, Flujo, Tiempo en espera y Calidad aplican la
   tabla "Historia por página" con cifras de D4. Con "Todo el registro" las curvas pasan a la serie
   mensual y aparece la insignia D4 (corta, "D4", en las tarjetas). Decisiones aprobadas en la firma:
   - **Anatomía en horas promedio, no medianas**: la mediana por incidente es 0 h en espera y en
     resuelto previo (la mayoría nunca espera); el promedio por clase suma el MTTR (24,6 + 34,3 +
     33,1 + 0,8 = 92,7 h) y cuadra con la composición.
   - **Backlog muestra todo el registro** con la banda de D4, porque la página filtra por fecha de
     corte y no por período.
   - **Sankey de las 10 rutas entre grupos con nombre** (sin "Otros grupos"); el rebote más
     frecuente, Group 20 y Group 70 con 1.732 en las dos direcciones, va como anotación.
   - **Calendario de lotes**: el borde marca los días con más reglas en aviso que la mediana por
     lote (3), porque CA01, RE01 y RE02 avisan en casi todos.
9. **Interruptor, riel, contador y "Limpiar" en el PBIP (2026-12-02)**, ADR 0013. Quedan para el
   paso 6 dos diferencias con el prototipo: el contador va sin la píldora del número (llega con HTML
   Content) y el recuadro del desplegable de los segmentadores toma el color del texto (se pule con
   los chips).

## Lenguaje común

| # | Decisión | En Power BI |
|---|---|---|
| 1 | Interruptor claro y oscuro con íconos de sol y luna, sin texto, con indicador deslizante del modo activo | dos botones con ícono SVG y un bookmark cada uno |
| 2 | Leyendas como chips con el glifo de la serie (trazo con punto, cuadro redondeado, área), arriba a la derecha del gráfico y separadas del título; sin subtítulos tipo "Línea: ..., Columnas: ..." | HTML Content o encabezado de Deneb |
| 3 | Dos niveles de título por gráfico: qué es (chico, tinta suave) y qué dice el dato (grande, dinámico) | medida DAX de título |
| 4 | Anotaciones sobre el gráfico con línea guía al punto que importa | Deneb |
| 5 | Navegación en riel lateral con un ícono por página y la página activa marcada | botones de navegación de página con ícono SVG |
| 6 | Filtros como chips compactos, con contador de filtros activos y "Limpiar"; avisos D1 y D4 como insignia junto al dato afectado | segmentadores con formato y HTML Content |
| 7 | Tarjetas KPI con cifra grande, variación contra el mes anterior (flecha y color), minilínea de tendencia y anillo de progreso para el SLA | HTML Content |
| 8 | Grilla tipo bento: un visual protagonista por página (cerca de la mitad del contenido), radio de 12 px y más aire; en oscuro, superficies por niveles de luz y no por bordes | chrome SVG y fondos de visual |
| 9 | Un color protagonista por gráfico, el resto en gris; los colores de estado solo para estado | medidas de color por modo |
| 10 | "¿Cómo leer?" como panel lateral con marcadores numerados sobre los gráficos de la página | bookmarks y botones |
| 11 | Tooltips con mini desglose por mes o por grupo | páginas de tooltip |

## Historia por página

Cifras de referencia de `itsm_dw` con la carga completa (D4 = marzo a mayo de 2016).

| Página | Historia | Visual protagonista | Tecnología |
|---|---|---|---|
| Resumen | Llegó una ola de tickets, el SLA cayó y se recuperó al bajar el backlog: pico de 1.901 abiertos el 16/3/2016; SLA de 46,4 % en marzo a 78,1 % en mayo | curva de % en SLA con el backlog como área tenue detrás, mínimo y máximo anotados; tira de 3 tarjetas-historia que llevan a su página | Deneb y HTML Content |
| SLA y resolución | La paradoja por prioridad: Critical cumple 1,9 % (5 de 270) y Moderate 64,5 % | chupetines por prioridad con el punto escalado por volumen; distribución de horas en escala logarítmica con mediana y p90 marcados ("la mitad se resuelve en menos de 6,7 h" en D4) | Deneb |
| Backlog | El pico y lo viejo que se queda | área con degradado, pico y fecha de corte anotados; backlog por grupo en barras partidas por antigüedad | Deneb y nativo |
| Flujo | Los mismos grupos se pasan los tickets | Sankey de las rutas de rebote más frecuentes; mapa de calor con totales en los márgenes | Deneb |
| Tiempo en espera | Un ticket espera más de lo que se trabaja | "anatomía de un ticket": línea de tiempo cola, trabajo, espera, resuelto en horas medianas; pesas de trabajo contra espera por prioridad | Deneb |
| Calidad de datos | El dato pasó todas las compuertas | 16 mosaicos de reglas en carriles por capa (raw, silver, gold, ctrl); calendario de calor de los 359 lotes; las 7 cifras de control como lista de verificación | HTML Content y Deneb |
