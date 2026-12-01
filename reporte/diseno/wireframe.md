# Wireframe del reporte: Observatorio de servicio TI

Estado: **aprobado** (2026-12-01, con el pitch de T7). Paso 1 de T7 en el [plan](../../docs/plan.md).
Cada página responde una pregunta de la sección 3 de la [spec](../../docs/spec.md) y cada KPI de la
sección 6 tiene una casa. Las cifras de referencia salen de `itsm_dw` con la carga completa y
cuadran con la sección 8 de la spec.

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
