# Spec P1: Observatorio de servicio TI

Estado: **aprobada** (2026-11-30). Las cifras citan su sección del perfil de la
fuente, [fuente-uci-498.md](fuente-uci-498.md) (§n), generado por script sobre el archivo real.
Las 5 decisiones de la sección 10 están cerradas (2026-11-30). Las enmiendas E1 a E4 de la
sección 11 se aprobaron con el [plan](plan.md) (2026-11-30), E5 con el plan de T1 (2026-11-30), E6
con el plan de T4 (2026-12-01), que también calibró los umbrales de la sección 7, y E7 con el plan
de T5 (2026-12-01).

## 1. Problema y alcance

Una mesa de servicio de TI atiende miles de incidentes y la gerencia no sabe con certeza si
cumple los acuerdos de nivel de servicio, dónde se atasca el trabajo ni qué equipos se pasan los
tickets. El dato existe en la herramienta ITSM, pero se consulta ticket por ticket.

**Dentro del alcance**

- API ITSM simulada que reproduce el log en el tiempo, ingesta incremental idempotente, almacén
  en capas (RAW, silver, gold) con auditoría y reglas de calidad, modelo semántico y reporte
  Power BI de 6 páginas, CI.
- Una sola fuente: el log UCI 498.

**Fuera del alcance (camino de crecimiento, se documenta y no se construye)**

- N fuentes ITSM con un contrato común, orquestador real, despliegue en Fabric o Azure SQL.
- Calendario laboral y metas de SLA por contrato: la fuente no los trae.
- Problemas, cambios y CMDB: `problem_id`, `rfc`, `caused_by` y `cmdb_ci` vienen vacíos en más
  del 98 % de los eventos (§2).

## 2. Fuente

*Incident management process enriched event log*, UCI Machine Learning Repository, id 498.
Amaral, C., Fantinato, M., & Peres, S. (2018). https://doi.org/10.24432/C57S4H. Licencia
CC BY 4.0: se cita en el README; el archivo no se versiona, lo baja `herramientas/descargar_fuente.py`
y valida su sha256.

Forma real (§1 a §3): 141.712 eventos, 24.918 incidentes, 36 columnas. Faltante codificado como
`?`. Fechas `d/m/aaaa HH:MM`, sin segundos ni zona horaria; 0 fallas de parseo. Rango de
`sys_updated_at`: 2016-02-29 01:23 a 2017-02-18 15:00.

Hallazgos que condicionan el diseño:

| # | Hallazgo | Evidencia | Consecuencia |
|---|---|---|---|
| H1 | La columna de cierre se llama `closed_code`, no `close_code` como dice la ficha | §1 | El contrato de esquema usa el nombre real |
| H2 | `opened_at`, `resolved_at` y `closed_at` son la foto final, repetida igual en todos los eventos del incidente; `resolved_by` y `closed_code` también (E5) | §5: cambian en 0 incidentes | La API simulada oculta `resolved_at` y `closed_at` en cada evento mientras sean posteriores a su `sys_updated_at`, y `resolved_by` y `closed_code` mientras lo sea la resolución (E5); como un evento solo existe cuando el reloj de la API lo alcanza, también quedan ocultas hasta que el reloj las alcanza. Si no, el dato "del pasado" conoce el futuro (E3) |
| H3 | Todos los incidentes terminan en `Closed` | §7: 24.918 de 24.918 | El backlog se reconstruye a una fecha (as-of), no se lee de un estado actual |
| H4 | `resolved_at` falta en 1.556 incidentes, pero 1.543 tienen un evento `Resolved` en el log, que coincide al minuto con `resolved_at` en el 100 % de los casos comparables | §6, §13 | Fecha de resolución derivada: `resolved_at`, y si falta, el último evento `Resolved`. Quedan 13 sin resolución. Durante la carga, el evento `Resolved` solo cuenta si el último estado cargado es `Resolved` o `Closed` (E2) |
| H5 | 3.114 incidentes se cierran el 24/3/2016; el cierre ocurre en mediana 5,02 días después de la resolución | §13 | `closed_at` no mide trabajo: los tiempos se calculan contra la resolución |
| H6 | `made_sla` cambia en 9.114 incidentes, siempre de `true` a `false`; con `false` la mediana de horas a resolución es mucho mayor (p. ej. Moderate: 212,9 h contra 1,1 h) | §10, §14 | `made_sla=true` significa SLA cumplido; el valor del último evento es el definitivo |
| H7 | 37,2 % de los incidentes tiene huecos en `sys_mod_count` | §4: 15.659 sin huecos de 24.918 | El log no trae todas las actualizaciones: las duraciones por estado son entre eventos observados |
| H8 | El 98,1 % de los incidentes (24.437) se abre entre marzo y mayo de 2016; de junio 2016 a febrero 2017 hay 274 | §12 | La evolución mensual solo es representativa en ese tramo (decisión D4) |
| H9 | 5 filas sobrantes por clave repetida (5 incidentes) y 5 eventos con estado `-100` (2 incidentes) | §4, §14 | Cuarentena por regla de calidad, sin frenar el lote |
| H10 | `priority` cumple siempre la matriz de `impact` y `urgency` | §9 | Regla FRENA: si un lote la rompe, la fuente cambió |
| H11 | `contact_type` es `Phone` en el 99,1 % de los eventos; `assignment_group` falta en el 10,0 % | §2 | El volumen por canal se muestra pero no lidera; "Sin grupo" es un miembro explícito |
| H12 | 5 incidentes tienen `opened_at` posterior a su primer evento, entre 18 y 147 minutos, todos del 29/2/2016 (INC0000130, INC0000131, INC0000134, INC0000135, INC0000164); 4 también están en GR01 y FE02 | Medición del 2026-11-30 sobre el CSV | K10 recorta a 0 el primer intervalo y FE02 los cuenta (E1) |

## 3. Preguntas de negocio

| # | Pregunta | KPIs (sección 6) | Página |
|---|---|---|---|
| P1 | ¿Cumplimos el SLA? ¿En qué prioridades y grupos fallamos? | K1, K2 | Resumen; Cumplimiento de SLA |
| P2 | ¿Cuánto tardamos en resolver y cómo evoluciona mes a mes? | K3, K4 | Resumen; Cumplimiento de SLA |
| P3 | ¿Dónde se acumula el backlog y desde hace cuánto? | K5, K6 | Backlog |
| P4 | ¿Qué tickets rebotan entre grupos y cuáles se reabren? | K7, K8, K9 | Traspasos entre grupos |
| P5 | ¿Qué parte del tiempo de un ticket es espera y no trabajo? | K10 | Tiempo de espera |
| P6 | ¿Puedo confiar en el dato de hoy? | reglas de la sección 7 | Confianza de la información |

## 4. Hechos y grano

**`hecho_incidente`**. Grano: **un incidente** (`number`), con su estado al último evento
cargado. Columnas: fechas de apertura, resolución derivada y cierre; origen de la fecha de
resolución (`fuente`, `log`, `ninguno`); claves de prioridad, categoría, grupo final, ubicación,
canal y estado final; impacto y urgencia como atributos del hecho (E7); `CumpleSla`,
`reopen_count`, `reassignment_count`; horas a resolución, horas en cola, en trabajo, en espera y
en `Resolved` o `Closed` antes de la resolución final (`HorasEnResueltoPrevio`, E7), que suman
las horas a resolución; cantidad de eventos; `FechaPublicacion`, el reloj del último lote que
publicó un evento del incidente (E8). Atributos que cambian en la vida del ticket
(categoría, prioridad, grupo) toman el valor del último evento: cambian en el 4,9 %, 1,5 % y
45,5 % de los incidentes (§5), y la historia queda en `hecho_transicion`.

**`hecho_transicion`**. Grano: **un evento del log** (`number`, `sys_mod_count`), después de
cuarentena; un índice único sobre la clave lo hace cumplir. Columnas: fecha del evento
(`sys_updated_at`), posición en el log del incidente, estado y estado anterior, grupo y grupo
anterior (NULL en el primer evento, E7), `made_sla` vigente en el evento, horas desde el evento
anterior (`HorasDesdeAnterior`; en el primero, desde la apertura, E8), marcas `EsCambioEstado` y
`EsTraspasoGrupo`, y el lote que publicó el evento con su reloj (`FechaPublicacion`, E8). Una
fila no cambia cuando llegan eventos posteriores: el hecho es solo de inserción, salvo la versión
que retira GR01.

## 5. Dimensiones

| Dimensión | Grano | Origen | Nota |
|---|---|---|---|
| `dim_fecha` | un día | calendario generado | Roles: apertura, resolución, cierre, evento. Años completos; `EsPeriodoRepresentativo` sale de `cfg.periodo` (D4, E7) |
| `dim_prioridad` | una prioridad | `priority` | 4 miembros (§9) con su nivel; `impact` y `urgency` van al hecho, porque la prioridad no los determina (E7) |
| `dim_categoria` | un par categoría y subcategoría | `category`, `subcategory` | Que cada subcategoría pertenezca a una sola categoría se mide en la construcción (regla CA01). Miembros "Sin categoría" y "Sin subcategoría" (E7) |
| `dim_grupo` | un grupo de asignación | `assignment_group` | Miembro "Sin grupo" para `?` |
| `dim_ubicacion` | una ubicación | `location` | Miembro "Sin ubicación" |
| `dim_canal` | un canal | `contact_type` | 5 miembros (§2) |
| `dim_estado` | un estado | `incident_state` | Clase: cola (`New`), trabajo (`Active`), espera (`Awaiting *`), resuelto, cerrado |

## 6. KPIs

Población por defecto: incidentes de `hecho_incidente`. Horas calendario (la fuente no trae
calendario laboral). Fecha de resolución: la derivada de H4.

| Id | KPI | Definición exacta | Nulos y exclusiones |
|---|---|---|---|
| K1 | % en SLA | incidentes con `CumpleSla = 1` / incidentes con fecha de resolución, por mes de resolución | `CumpleSla` = `made_sla` del último evento (H6). Excluye los 13 sin resolución. Decisión D1 |
| K2 | Incidentes fuera de SLA | conteo de `CumpleSla = 0`, por prioridad y grupo final | igual que K1 |
| K3 | Tiempo de resolución | horas de `opened_at` a la fecha de resolución derivada; se informa mediana y p90 por mes de resolución | excluye los 13 sin resolución. Decisión D5 sobre promedio o mediana |
| K4 | MTTR | promedio de K3 | igual que K3 |
| K5 | Backlog a una fecha D | incidentes con `opened_at <= D` y (fecha de resolución > D o sin resolución y `closed_at` > D); por grupo, cada uno cuenta en el que lo tenía en D (E9) | as-of sobre `dim_fecha` (H3) |
| K6 | Antigüedad del backlog | días de `opened_at` a D de cada incidente de K5, en tramos 0 a 1, 2 a 7, 8 a 30, más de 30 | igual que K5 |
| K7 | Reasignaciones promedio | suma de `reassignment_count` del último evento / incidentes | sin nulos (§2) |
| K8 | Traspasos entre grupos | eventos con `EsTraspasoGrupo = 1` (grupo anterior y grupo actual distintos y ambos conocidos) de los incidentes resueltos en el período (E9); se muestra por par de grupos, con los dos sentidos | pares con "Sin grupo" se cuentan aparte |
| K9 | Tasa de reapertura | incidentes con `reopen_count > 0` / incidentes con fecha de resolución | Decisión D3; la vuelta desde `Resolved` en el log se usa como control (regla RA01) |
| K10 | % del tiempo en espera | horas en estados de espera / horas de apertura a resolución. Cada intervalo va de un evento al siguiente y se atribuye al estado del evento que lo abre; el primero va desde `opened_at` y toma el estado del primer evento. Todos se recortan a la ventana de `opened_at` a la fecha de resolución, así que el primero queda en 0 si `opened_at` es posterior al primer evento (H12, E1 y E7). Por grupo, las horas van al que tenía el incidente en ese momento, y las actualizaciones seguidas de un mismo estado son una sola espera (E9) | solo incidentes con resolución. Aproximación por H7. Decisión D2 |
| K11 | Volumen | incidentes por mes de apertura, canal y categoría | ninguno |

## 7. Reglas de calidad

Severidad: **FRENA** (el lote no publica en gold y el reporte muestra el último lote bueno) o
**AVISA** (el lote publica y el resultado queda en `ctrl.resultado_regla`). Las filas en cuarentena se
guardan con su motivo y se cuentan.

| Id | Regla | Capa | Severidad | Umbral | Origen del umbral |
|---|---|---|---|---|---|
| CS01 | Contrato de esquema: las 36 columnas con su nombre real | RAW | FRENA | cualquier diferencia | §1, H1 |
| CS02 | Las 5 columnas de fecha parsean con `d/m/aaaa HH:MM` | silver | FRENA | 1 falla | §3: 0 fallas |
| GR01 | Clave de evento (`number`, `sys_mod_count`) única; queda la versión de mayor `sys_updated_at` y las sobrantes van a cuarentena, aunque ya estén publicadas | silver | AVISA; FRENA si supera el umbral | AVISA desde 1 evento; FRENA sobre 10 en un lote (E6) | §4: 5 en el log; simulación diaria: hasta 2 por lote |
| ES01 | Estado dentro de los 8 del dominio; el resto a cuarentena | silver | AVISA; FRENA si supera el umbral | AVISA desde 1 evento; FRENA sobre 10 en un lote (E6) | §14: 5 en el log; simulación diaria: hasta 2 por lote |
| FE01 | Fecha de resolución >= `opened_at` y `closed_at` >= fecha de resolución | silver | FRENA | 1 incidente | §6: 0 casos |
| FE02 | `sys_updated_at` no retrocede al avanzar `sys_mod_count`, y `opened_at` no es posterior al primer evento | silver | AVISA | informativo | §4: 5 incidentes; H12: 5 incidentes (E1). Medido en silver, después de la cuarentena: 2 (E6) |
| RE01 | Incidente cerrado sin fecha de resolución ni en fuente ni en log | gold | AVISA | informativo | §13: 13 (E6) |
| RE02 | Fecha de resolución tomada del log | gold | AVISA | informativo | §13: 1.543 |
| PR01 | `priority` cumple la matriz de `impact` y `urgency` | silver | FRENA | 1 evento | §9: 0 desvíos |
| SL01 | `made_sla` solo cambia de `true` a `false` | silver | AVISA | 1 incidente | §14: solo `true` a `false` |
| RA01 | Reaperturas por `reopen_count` contra vueltas desde `Resolved` en el log | gold | AVISA | diferencia mayor que 5 % | §11: 275 contra 265 (3,6 %). En la simulación diaria avisa en 9 lotes de marzo de 2016, con 1 o 2 incidentes por cuenta |
| CA01 | Cada subcategoría pertenece a una sola categoría | silver | AVISA | informativo | medido en T4: 48 de 254 subcategorías en más de una categoría (41 en el último evento); `dim_categoria` ya tiene grano de par |
| CI01 | Cierre masivo: más de 500 incidentes cerrados en un día | gold | AVISA | 500 | §13: 3.114 el 24/3/2016 |
| FR01 | Frescura: el último `sys_updated_at` cargado contra el reloj de la API | ctrl | AVISA a 24 h, FRENA a 72 h | 24 h y 72 h | simulación diaria (T4): 6 avisos y 0 frenos en 357 lotes, máximo 57,1 h |
| VO01 | Volumen: eventos nuevos del lote contra la mediana de las últimas 7 corridas, solo si esa mediana llega a 100 eventos | ctrl | AVISA | caída mayor que 80 % (E6) | simulación diaria (T4): 9 avisos en 357 lotes (fines de semana de marzo de 2016, 21/4, 26/5 y 12 y 13/6) |
| CC01 | Cuadre de la cifra de control: por lote, entre capas; con el log completo, la sección 8 | gold | FRENA | cualquier diferencia | sección 8 (E4). Por lote, 3 cuadres entre capas; desde que el reloj de la API llega al final del log, también las 9 cifras de `cfg.cifra_control`, con 2 decimales. Un FRENA revierte la publicación entera (ADR 0011) |

## 8. Cifra de control

Valores sobre la carga completa del archivo, calculados por el perfil (§15) y por las
reglas de cuarentena. Se acuerdan antes de construir; al final, el pipeline y el reporte
tienen que cuadrar exacto.

| Cifra | Valor | Dónde cuadra | Origen |
|---|---|---|---|
| Eventos en RAW | 141.712 | RAW | §15 |
| Eventos en `hecho_transicion` | 141.702 | gold | 141.712 menos 5 sobrantes (GR01) y 5 fuera de dominio (ES01) |
| Incidentes en `hecho_incidente` | 24.918 | gold, reporte | §15 |
| Incidentes con fecha de resolución | 24.905 | gold | §13, §15 |
| Incidentes con `made_sla=true` | 15.803 (63,4 %) | gold, reporte | §15 |
| Mediana de horas a resolución | 16,08 | reporte | §15 |
| Promedio de horas a resolución | 167,28 | reporte | §15 |
| Incidentes con `reopen_count` > 0 | 275 | gold, reporte | §15 |
| Suma de `reassignment_count` | 23.414 | gold, reporte | §15 |

Con D1, D3 y D5 decididas, todas las cifras de la tabla quedan firmes.

## 9. Criterio de hecho

La vara de calidad por tramo del ROADMAP del portafolio, aplicada a P1. No se avanza de tramo
sin cumplir su fila.

| Tramo | Hecho cuando, en P1 |
|---|---|
| Ingesta | Idempotente: el reproceso de una ventana no duplica. Marca de agua por `sys_updated_at`, RAW versionada por hash de negocio (sin campos de reloj). Pruebas de API caída y de reproceso en verde. Cada corrida auditada en `ctrl` (lote y paso). |
| Calidad | Las reglas de la sección 7 declaradas en `cfg` con su severidad; contrato de esquema, frescura y volumen activos. El resultado de cada regla queda en `ctrl.resultado_regla`; el reporte lo resume en «Confianza de la información» (E9). |
| Modelado | Grano escrito por hecho (sección 4), estrella limpia, medidas base reutilizadas. Cifra de control de la sección 8 cuadrada al final. |
| Dashboard UI/UX | Preguntas de la sección 3, wireframe y prototipo HTML antes del PBIP. Design system propio desde `tema.json` (tokens, chrome SVG, grilla de 12 px en 1920x1080). HTML Content y Deneb alimentados por medidas, overlays "¿Cómo leer?", títulos dinámicos, página «Confianza de la información». Contraste AA y `pbir-lint` limpio. |
| Ingeniería | `verificar.py`, `sqlfluff` y `pbir-lint` en verde, CI en GitHub Actions, gate QA con veredicto GO o NO-GO. |
| Documentación | README como caso de negocio con la atribución CC BY 4.0, diagrama de arquitectura, ADR por decisión, diccionario de datos (fuente y gold). |

## 10. Decisiones

| Id | Decisión | Opciones | Recomendación | Estado |
|---|---|---|---|---|
| D1 | Qué es "en SLA" | a) `made_sla` de la fuente; b) metas propias por prioridad sobre K3 | a): es el dato del sistema de registro y su sentido está probado (H6). Se muestra con la advertencia de que la meta no es pública: Critical cumple 5 de 270 (§10) | decidida: a) (2026-11-30) |
| D2 | Qué estados son espera y qué ventana mide K10 | a) los 4 `Awaiting *`, ventana de apertura a resolución; b) sumar `New` como espera | a): `New` es cola, se muestra aparte; el tiempo en `Resolved` (47,4 % de las horas, §8) es espera de cierre automático y queda fuera | decidida: a) (2026-11-30) |
| D3 | Qué es reapertura | a) `reopen_count > 0`; b) vuelta desde `Resolved` en el log | a), con b) como control RA01 | decidida: a) (2026-11-30) |
| D4 | Período de la evolución mensual | a) todo el rango; b) marzo a mayo de 2016 por defecto, el resto visible con aviso | b): fuera de ese tramo hay entre 5 y 94 incidentes por mes (§12) | decidida: b) (2026-11-30) |
| D5 | Cifra principal de tiempo de resolución | a) mediana con p90; b) promedio (MTTR) | a) como cifra principal y MTTR como secundaria: la distribución es bimodal y el promedio (167,28 h) es 10 veces la mediana (16,08 h) | decidida: a) (2026-11-30) |

## 11. Enmiendas

E1 a E4 se aprobaron con el [plan](plan.md) el 2026-11-30; E5, con el plan de T1 el mismo día; E6,
con el plan de T4 el 2026-12-01; E7, con el plan de T5 el mismo día; E8, con el ajuste de gold para
el refresco incremental, también el 2026-12-01; E9, con el rediseño del reporte, el 2026-12-23,
y rige en el reporte reconstruido. Salen de mediciones sobre el CSV, sobre la simulación diaria y sobre gold; ninguna cambia las
cifras de la sección 8.

| Id | Enmienda | Evidencia | Dónde aplica |
|---|---|---|---|
| E1 | Nuevo hallazgo H12: `opened_at` posterior al primer evento en 5 incidentes. K10 recorta a 0 ese primer intervalo y FE02 los cuenta | 5 incidentes, de 18 a 147 minutos | H12, K10, FE02 |
| E2 | La fecha de resolución tomada del log solo vale si el último estado cargado es `Resolved` o `Closed`: un incidente reabierto tiene un `Resolved` en el log y sigue abierto | 729 eventos `Resolved` con `resolved_at` posterior al evento | H4 |
| E3 | H2 se precisa: la API oculta las fechas según la fecha de cada evento, que implica la del reloj. El evento no cambia entre extracciones y su hash es estable | En el último evento, `resolved_at` y `closed_at` nunca son posteriores a su `sys_updated_at` (0 de 24.918) | H2 |
| E4 | CC01 cuadra por lote entre capas (RAW publicado igual a `hecho_transicion` más cuarentena; incidentes de silver igual a `hecho_incidente`) y exige las cifras de la sección 8 cuando la API ya sirvió el log completo | La sección 8 describe la carga completa | CC01 |
| E5 | `resolved_by` y `closed_code` también son foto final: la API los oculta mientras la resolución sea posterior al evento; si falta `resolved_at`, el límite es `closed_at`. ADR 0005 | Cambian en 0 incidentes y el primer evento `New` de unos 16.300 incidentes ya los trae | H2 |
| E6 | Calibración con la operación diaria: GR01 y ES01 frenan sobre 10 eventos en un lote, no sobre 0,1 %; VO01 avisa con caída mayor que 80 % y solo si la mediana de referencia llega a 100 eventos; RE01 cuenta solo incidentes cerrados; FE02 se mide en silver, después de la cuarentena. ADR 0010 | Simulación diaria de 357 lotes: con 0,1 %, un solo evento sobrante frenaba 6 lotes de 65 a 767 eventos; VO01 al 50 % avisaba en 97 lotes; un incidente abierto no tiene resolución y no es un error; las filas que retira GR01 causaban 8 de los 10 casos de FE02 | GR01, ES01, VO01, RE01, FE02 |
| E7 | Modelado de gold: los intervalos de K10 se recortan todos a la ventana de apertura a resolución y el primero toma el estado del primer evento; `hecho_incidente` suma `HorasEnResueltoPrevio`, para que las cuatro clases sumen las horas a resolución; impacto y urgencia pasan al hecho y `dim_prioridad` queda en 4 miembros; miembros "Sin categoría" y "Sin subcategoría"; el estado y el grupo anteriores del primer evento son NULL; el período de D4 va como dato en `cfg.periodo` | El primer intervalo suma 2.161 h en todo el log; con la carga completa, cola 26,1 %, trabajo 34,0 %, espera 38,6 % y resuelto previo 1,4 % de 4.166.110 h; `2 - High` sale de 2 combinaciones de la matriz y `4 - Low` de 3; 8 incidentes y 111 eventos sin categoría o subcategoría | H12, secciones 4 y 5, K10 |
| E8 | Gold listo para el refresco incremental: `hecho_transicion` cambia las horas hasta el evento siguiente por `HorasDesdeAnterior`, el intervalo que se cierra en el evento (el primero, desde la apertura y recortado a 0, como K10), así una fila no cambia al llegar eventos posteriores; los dos hechos suman `FechaPublicacion`, el `RelojApi` del lote que publicó el evento o el último evento del incidente; índice sobre `FechaEvento`. ADR 0012 | Simulación diaria de 358 lotes: un evento llega con 1 día de atraso como máximo y un incidente cambia hasta 341 días después de abierto (p99 de 122 días); las 141.702 transiciones dan `HorasDesdeAnterior` igual a las horas hasta el siguiente del evento anterior, y CC01 queda en 0 | sección 4, K10 |
| E9 | Rediseño del reporte. La espera (K10) y el backlog (K5 y K6) por grupo se cuentan al grupo que tenía el incidente en ese momento, no al último. Las actualizaciones seguidas de un mismo estado son una sola espera. Los traspasos (K8) se cuentan sobre los incidentes resueltos en el período, como el SLA, y no por la fecha del traspaso. El reporte muestra solo marzo a mayo (D4), sin «Todo el registro», y retira los avisos D1, D4 y H7: su sentido se dice en lenguaje llano en «Confianza de la información» y en «¿Cómo leer?». Los lotes, las reglas y las cifras de control salen de la vista del reporte. El tope de 5 días de espera al usuario es un supuesto del reporte, no un dato de la fuente. Las cifras de la sección 8 no cambian | El 16 % de las horas de espera ocurrió con otro grupo o sin grupo. Al 31/5/2016, 445 de los 1.246 abiertos los tenía un grupo distinto del último: Group 9 tenía 179 con más de 30 días, y como último grupo suma 60. Contadas por actualización salen 12.672 esperas de usuario; unidas son 5.185, y las 1.979 de más de 5 días suman el 83,3 % de sus horas. Entre Group 20 y Group 70 hay 1.539 traspasos por incidente resuelto y 1.732 por fecha del traspaso | K5, K6, K8, K10, D1, D4, H7 |
