# Wireframe del reporte: Observatorio de servicio TI

Estado: **aprobado** (2026-12-01, con el pitch de T7). Paso 1 de T7 en el [plan](../../docs/plan.md).
Cada página responde una pregunta de la sección 3 de la [spec](../../docs/spec.md) y cada KPI de la
sección 6 tiene una casa. Las cifras de referencia salen de `itsm_dw` con la carga completa y
cuadran con la sección 8 de la spec.

Este es el diseño publicado. El que lo reemplaza está al final, en
[Rediseño del 2026-12-23](#rediseño-del-2026-12-23), y rige cuando se reconstruya el PBIP.

## Lienzo y chrome comunes

Lienzo de 1920x1080 con grilla de 12 px. El chrome sale del design system
([tokens.json](tokens.json)) y es igual en las 6 páginas:

| Zona | Alto | Contenido | Estático en el SVG | Lo pinta Power BI |
|---|---|---|---|---|
| Cabecera | 96 px | marca, título, subtítulo, titular dinámico, interruptor claro y oscuro, botón "¿Cómo leer?" | marca, título, subtítulo, filete | titular, interruptor, botón |
| Filtros | 60 px | etiqueta de la fila y una caja por filtro | caja y etiqueta | el segmentador sobre la caja |
| Contenido | 876 px (12 px de canaleta bajo los filtros) | los visuales de la página, sobre la grilla de `chrome/<modo>/zonas.json` | nada | todo |
| Pie | 36 px | fuente con su licencia, página n de 6, fecha del dato | fuente y número de página | fecha del dato (reloj del último lote publicado) |

Reglas comunes:

- **Período** filtra cada KPI por su fecha de rol: volumen por apertura (relación activa); SLA y
  tiempos por resolución (`USERELATIONSHIP` en la medida). Por defecto, marzo a mayo de 2016 (D4).
  Si el período sale de ese tramo, aparece el aviso D4.
- **Aviso D1** en toda página que muestre SLA: la meta de SLA de la fuente no es pública; el dato es
  `made_sla` del último evento.
- **Titular dinámico**: una medida por página que resume el período en una frase con su cifra.
- **"¿Cómo leer?"**: overlay por bookmarks con la definición exacta de cada KPI de la página.
- **Interruptor claro y oscuro**: bookmarks que cambian el fondo SVG y la selección de la tabla
  "Modo"; los colores de los visuales salen de medidas por modo.

## Páginas

### 1. Resumen (P1)

Pregunta: ¿cumplimos el SLA? ¿En qué prioridades y grupos fallamos?
Filtros: Período, Prioridad, Grupo, Canal.

| Bloque | Visual | Tecnología | KPI | Referencia con la carga completa |
|---|---|---|---|---|
| Tarjetas | incidentes, % en SLA, mediana de horas a resolución, MTTR, tasa de reapertura | HTML Content | K11, K1, K3, K4, K9 | 24.918; 63,4 %; 16,08 h; 167,28 h; 1,1 % |
| Principal | % en SLA por mes de resolución, con el volumen resuelto | nativo, línea y columnas | K1, K11 | marzo 46,4 %, abril 73,8 %, mayo 78,1 % |
| Lateral | incidentes fuera de SLA por prioridad | nativo, barras | K2 | Moderate 8.321 |
| Avisos | D1 y D4 | HTML Content | | |

### 2. SLA y resolución (P1, P2)

Pregunta: ¿cuánto tardamos en resolver y dónde fallamos?
Filtros: Período, Prioridad, Grupo, Categoría.

| Bloque | Visual | Tecnología | KPI | Referencia |
|---|---|---|---|---|
| Principal | fuera de SLA: prioridad por grupo, con % en SLA | nativo, matriz con formato condicional | K1, K2 | Critical 5 de 270 en SLA; High 2 de 408 |
| Tendencia | mediana y p90 de horas a resolución por mes | nativo, líneas | K3 | mediana total 16,08 h |
| Distribución | horas a resolución en escala logarítmica | Deneb | K3, K4 | bimodal: el promedio es 10 veces la mediana (D5) |

### 3. Backlog (P3)

Pregunta: ¿dónde se acumula el backlog y desde hace cuánto?
Filtros: Fecha de corte (en lugar de Período), Prioridad, Grupo.

| Bloque | Visual | Tecnología | KPI | Referencia |
|---|---|---|---|---|
| Principal | backlog diario a cada fecha, con la fecha de corte marcada | nativo, área | K5 | 1.828 al 15/3/2016; 1.198 al 30/4/2016; 1.246 al 31/5/2016 |
| Antigüedad | backlog a la fecha de corte en tramos 0 a 1, 2 a 7, 8 a 30 y más de 30 días | nativo, barras apiladas | K6 | |
| Por grupo | backlog a la fecha de corte por grupo | nativo, barras | K5 | |

### 4. Flujo (P4)

Pregunta: ¿qué tickets rebotan entre grupos y cuáles se reabren?
Filtros: Período, Prioridad, Grupo.

| Bloque | Visual | Tecnología | KPI | Referencia |
|---|---|---|---|---|
| Principal | matriz de traspasos, grupo origen por grupo destino | Deneb, mapa de calor | K8 | 17.911 traspasos |
| Tarjeta | reasignaciones promedio | HTML Content | K7 | 0,94 |
| Tarjeta | reapertura con su control RA01 | HTML Content | K9 | 275 reabiertos (1,1 %) contra 265 vueltas desde `Resolved` |
| Lateral | grupos que más traspasos reciben | nativo, barras | K8 | |

### 5. Tiempo en espera (P5)

Pregunta: ¿qué parte del tiempo de un ticket es espera y no trabajo?
Filtros: Período, Prioridad, Grupo, Categoría.

| Bloque | Visual | Tecnología | KPI | Referencia |
|---|---|---|---|---|
| Principal | composición de las horas a resolución: cola, trabajo, espera y resuelto previo | nativo, barra 100 % | K10 | espera 38,6 %; trabajo 34,0 %; cola 26,1 %; resuelto previo 1,4 % |
| Por prioridad | % del tiempo en espera por prioridad | nativo, barras | K10 | |
| Por grupo | % del tiempo en espera por grupo | nativo, barras | K10 | |
| Nota | aproximación por eventos observados (H7) | HTML Content | | |

### 6. Calidad de datos (P6)

Pregunta: ¿puedo confiar en el dato de hoy?
Filtros: Capa, Severidad, Regla.

| Bloque | Visual | Tecnología | Origen | Referencia |
|---|---|---|---|---|
| Estado | último lote: estado, reloj de la API, frescura (FR01) y volumen (VO01) | HTML Content | `vw_calidad_lote` | |
| Cuadre | CC01: las 9 cifras de la sección 8 | HTML Content | `vw_calidad_regla` | diferencia 0 |
| Cuarentena | filas en cuarentena por regla | nativo, barras | `vw_calidad_cuarentena` | 10 (5 GR01, 5 ES01) |
| Reglas | las 16 reglas con capa, severidad, valor y resultado del último lote | nativo, tabla con íconos | `vw_calidad_regla` | RE01 13; RE02 1.543 |
| Historial | filas nuevas y reglas en aviso por lote | nativo, columnas | `vw_calidad_lote` | |

## Cobertura

| KPI | Página |
|---|---|
| K1 % en SLA | Resumen; SLA y resolución |
| K2 Incidentes fuera de SLA | Resumen; SLA y resolución |
| K3 Tiempo de resolución (mediana y p90) | Resumen; SLA y resolución |
| K4 MTTR | Resumen; SLA y resolución |
| K5 Backlog a una fecha | Backlog |
| K6 Antigüedad del backlog | Backlog |
| K7 Reasignaciones promedio | Flujo |
| K8 Traspasos entre grupos | Flujo |
| K9 Tasa de reapertura | Resumen; Flujo |
| K10 % del tiempo en espera | Tiempo en espera |
| K11 Volumen | Resumen |
| Reglas de la sección 7 | Calidad de datos |

Ningún KPI queda sin página y ninguna página tiene un visual sin pregunta.

## Rediseño del 2026-12-23

Estado: **aprobado** (2026-12-23), por construir. Prototipo en [propuesta/prototipo.html](propuesta/prototipo.html), con las cifras de
marzo a mayo de 2016 en [propuesta/prototipo/datos.json](propuesta/prototipo/datos.json). Las definiciones que
cambian están en la enmienda E9 de la [spec](../../docs/spec.md).

Lo lee un gerente de TI en su escritorio, con mouse. La pregunta que ordena las 6 páginas es qué espera
conviene atacar primero.

### Marco común

| Zona | Contenido |
|---|---|
| Riel | marca de Andelia, la empresa ficticia, y un ícono con nombre por página; la activa, en un bloque de color |
| Cabecera | página y nombre del reporte a la izquierda; filete; titular que cambia con los filtros, de 90 caracteres como máximo; "Restablecer filtros" y "¿Cómo leer?" |
| Filtros | Año, Mes, Prioridad y Grupo; Categoría y Canal en "Más filtros"; a la derecha, período, base y unidad |
| Pie | página y fecha de la información |

- **Mes** abre en "Marzo a mayo" y ofrece los 3 meses sueltos. Sale "Todo el registro": de los 24,918 incidentes,
  274 se abrieron desde junio. En Backlog, el corte es el último día del período elegido.
- **Salen de la vista** los códigos (D1, K8, RA01), los lotes, las reglas y las cifras de control. Van en el README
  y en `docs/qa/`.
- **Sale el interruptor claro y oscuro.** Queda un solo modo, claro. Un ADR nuevo reemplaza al 0013.
- **Español en los nombres:** "Grupo 70" y prioridad crítica, alta, moderada y baja. Gold no cambia: la etiqueta se
  traduce en el modelo.
- **Cifras:** coma de miles y punto decimal (ADR 0018), con un decimal bajo 100 y ninguno desde 100.

### Páginas

| Página | Titular al abrir | Bloques | KPI |
|---|---|---|---|
| Resumen del servicio | 7,888 de 23,350 incidentes incumplieron el SLA, aunque mayo ya cumple 78.1 % | Cumplimiento de SLA y backlog, en 2 franjas; tiempo medio de resolución, con sus fases al reverso; espera por respuesta de usuarios; incumplimientos por grupo | K1, K2, K3, K4, K5, K10, K11 |
| Cumplimiento de SLA | Entre el Grupo 70 y los casos sin grupo suman 31.2 % de los 7,888 incumplimientos | Incumplimientos por grupo y mes; por prioridad; tiempo de resolución según SLA | K1, K2, K3 |
| Backlog | Al 31 de mayo, 412 de los 1,246 incidentes abiertos llevan más de 30 días | Backlog por antigüedad; por grupo a cargo; abiertos y resueltos por semana | K5, K6, K11 |
| Traspasos entre grupos | El cumplimiento cae de 80.0 % sin cambios de grupo a 48.8 % con al menos uno | Cumplimiento de SLA por cambios de grupo; traspasos entre pares de grupos; cambios y reaperturas | K1, K3, K7, K8, K9 |
| Tiempo de espera | Sin grupo a cargo, los incidentes esperaron 141,903 horas, más que con cualquier grupo | Horas de espera por grupo a cargo; esperas de usuarios por duración; tiempo medio por fase; motivo de la espera | K10 |
| Confianza de la información | Los 3 meses están completos, aunque los tiempos por fase son aproximados | Estado por tema; registros excluidos; correcciones en el sistema de origen | Reglas de la sección 7 |

Los 11 KPI conservan una página. La tasa de reapertura (K9) pasa del Resumen a Traspasos entre grupos.

### Acciones que recomienda

Una acción aparece solo si hay algo que corregir y al menos 10 casos detrás.

| Página | Acción al abrir | Tamaño |
|---|---|---|
| Resumen del servicio y Tiempo de espera | Recordar al usuario y cerrar a los 5 días sin respuesta | hasta 369,563 horas menos de espera |
| Resumen del servicio y Cumplimiento de SLA | Asignar un grupo al abrir el incidente | 1,108 incumplimientos sin grupo |
| Cumplimiento de SLA | Revisar si el plazo de los críticos y altos es alcanzable | 609 de 615 incumplieron |
| Backlog | Revisar los casos de más de 30 días del Grupo 9 | 179 de 412 |
| Traspasos entre grupos | Acordar qué casos atienden los grupos 20 y 70 | 1,539 de 15,377 traspasos |

### Límites del prototipo

- No cruza prioridad con grupo: elegir una quita el otro. En Power BI sí se cruzan.
- "Más filtros" se abre, pero Categoría y Canal todavía no filtran.
