# Rediseño del reporte: lenguaje visual y storytelling

Estado: **aprobado** (2026-12-01). Reemplaza el lenguaje visual del primer prototipo
([prototipo.html](prototipo.html)), que quedó correcto en cifras pero genérico en diseño. Se
mantienen el [wireframe](wireframe.md) (qué pregunta responde cada página y qué KPI va en cada una),
los [tokens](tokens.json), el contraste medido y las cifras de [prototipo/datos.json](prototipo/datos.json).

## Cómo se trabaja

1. Canvas de Claude Design con dos páginas, Resumen y SLA y resolución, en modo claro y oscuro.
   Jurgen las firma.
2. Ese lenguaje se lleva a las 6 páginas de `prototipo.html` y se vuelve a firmar (checkpoint de T7).
3. Con el prototipo firmado, el PBIP (T7, paso 4 en adelante).

Cada pieza tiene que poder construirse en Power BI con un visual nativo, Deneb o HTML Content,
alimentado por medidas. Fuente: Segoe UI, porque es la que Power BI garantiza en el servicio.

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
