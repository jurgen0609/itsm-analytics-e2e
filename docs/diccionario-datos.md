# Diccionario de datos

Qué significa cada columna que llega al reporte y de dónde sale. Cubre la fuente (UCI 498), la capa
gold que lee el modelo semántico, las tablas de configuración que también lee y el mapa de cada KPI
de la [spec](spec.md#6-kpis) a su medida DAX.

La sección de gold se comprueba sola: `pruebas/integracion/test_diccionario.py` despliega el DW en
una base de prueba, lee `INFORMATION_SCHEMA.COLUMNS` del esquema `gold` y falla si una columna falta
aquí o si aquí se nombra una que no existe. Las estadísticas de la fuente (faltantes, distintos, más
frecuentes) están en el [perfil de la fuente](fuente-uci-498.md#2-columnas) y no se repiten.

## Fuente: UCI 498

*Incident management process enriched event log*, UCI Machine Learning Repository. Amaral, C.,
Fantinato, M., & Peres, S. (2018). <https://doi.org/10.24432/C57S4H>. Licencia CC BY 4.0.

Una fila por evento del log de auditoría de una instancia ServiceNow: 141.712 eventos de 24.918
incidentes, 36 columnas, faltante codificado como `?`, fechas `d/m/aaaa HH:MM`. RAW
(`raw.evento_incidente`) guarda las 36 columnas como texto, sin cambios; silver (`silver.evento`)
las tipa, cambia `?` por NULL y les da nombre de negocio. Las columnas que no llegan a gold quedan en
silver para consulta.

| Columna | Qué es | En silver | En gold |
|---|---|---|---|
| `number` | Número del incidente | `NumeroIncidente` | `hecho_incidente.NumeroIncidente`, `hecho_transicion.NumeroIncidente` |
| `incident_state` | Estado en el evento | `NombreEstado` | `dim_estado` por `IdEstado` en los dos hechos |
| `active` | El incidente sigue abierto | `EsActivo` | no llega: el estado ya lo dice |
| `reassignment_count` | Reasignaciones acumuladas | `CantidadReasignaciones` | `hecho_incidente.CantidadReasignaciones` (último evento) |
| `reopen_count` | Reaperturas acumuladas | `CantidadReaperturas` | `hecho_incidente.CantidadReaperturas` (último evento) |
| `sys_mod_count` | Número de modificación del registro | `NumeroModificacion` | `hecho_transicion.NumeroModificacion` |
| `made_sla` | SLA cumplido en ese momento | `CumpleSla` | `CumpleSla` en los dos hechos (en el incidente, el del último evento: H6 de la spec) |
| `caller_id` | Solicitante, anonimizado | `Solicitante` | no llega: no responde ninguna pregunta de negocio |
| `opened_by` | Quién abrió el incidente | `AbiertoPor` | no llega |
| `opened_at` | Apertura | `FechaApertura` | `hecho_incidente.FechaApertura` |
| `sys_created_by` | Quién creó el registro | `CreadoPor` | no llega: falta en el 37,5 % |
| `sys_created_at` | Creación del registro | `FechaCreacion` | no llega: falta en el 37,5 % |
| `sys_updated_by` | Autor del evento | `ActualizadoPor` | no llega |
| `sys_updated_at` | Fecha del evento | `FechaActualizacion` | `hecho_transicion.FechaEvento`; marca de agua de la ingesta |
| `contact_type` | Canal de contacto | `Canal` | `dim_canal` |
| `location` | Ubicación | `Ubicacion` | `dim_ubicacion` |
| `category` | Categoría | `Categoria` | `dim_categoria` |
| `subcategory` | Subcategoría | `Subcategoria` | `dim_categoria` |
| `u_symptom` | Síntoma | `Sintoma` | no llega: falta en el 23,3 % |
| `cmdb_ci` | Elemento de configuración | no llega | no llega: falta en el 99,7 % (fuera de alcance, spec §1) |
| `impact` | Impacto | `Impacto` | `hecho_incidente.Impacto` |
| `urgency` | Urgencia | `Urgencia` | `hecho_incidente.Urgencia` |
| `priority` | Prioridad | `Prioridad` | `dim_prioridad` |
| `assignment_group` | Grupo de asignación | `GrupoAsignacion` | `dim_grupo`; grupo y grupo anterior en `hecho_transicion` |
| `assigned_to` | Persona asignada | `AsignadoA` | no llega: el análisis es por grupo |
| `knowledge` | Se usó la base de conocimiento | `TieneConocimiento` | no llega |
| `u_priority_confirmation` | Prioridad confirmada | `EsPrioridadConfirmada` | no llega |
| `notify` | Forma de notificación | `Notificacion` | no llega |
| `problem_id` | Problema relacionado | no llega | no llega: falta en el 98,4 % |
| `rfc` | Cambio relacionado | no llega | no llega: falta en el 99,3 % |
| `vendor` | Proveedor | `Proveedor` | no llega: falta en el 99,8 % |
| `caused_by` | Cambio causante | no llega | no llega: falta en el 100 % |
| `closed_code` | Código de cierre | `CodigoCierre` | no llega |
| `resolved_by` | Quién resolvió | `ResueltoPor` | no llega |
| `resolved_at` | Resolución según la fuente | `FechaResolucionFuente` | base de `hecho_incidente.FechaResolucion` (H4) |
| `closed_at` | Cierre | `FechaCierre` | `hecho_incidente.FechaCierre` |

La API simulada oculta `resolved_at`, `closed_at`, `resolved_by` y `closed_code` en cada evento
mientras sean posteriores a ese evento ([ADR 0005](adr/0005-api-oculta-el-futuro.md)): en silver
llegan como NULL hasta que ocurren.

## Gold

Estrella que lee el modelo semántico en import. `gold.PublicarGold` la reconstruye en la misma
transacción que publica cada lote ([ADR 0011](adr/0011-gold-en-la-transaccion-de-publicacion.md)).
Las dimensiones de texto tienen clave sustituta estable: se mantienen por `MERGE` y nunca se borra un
miembro. Un valor faltante en la fuente va al miembro explícito «Sin grupo», «Sin ubicación», «Sin
categoría», «Sin subcategoría», «Sin prioridad» o «Sin canal».

### gold.dim_fecha

Grano: un día. Calendario generado de años completos; roles de apertura, resolución, cierre y evento.

| Columna | Tipo | Descripción |
|---|---|---|
| `IdFecha` | int | Clave `aaaammdd`: ordena igual que la fecha. |
| `Fecha` | date | El día. |
| `Anio` | smallint | Año. |
| `Trimestre` | tinyint | Trimestre, de 1 a 4. |
| `Mes` | tinyint | Mes, de 1 a 12. |
| `NombreMes` | nvarchar(10) | Nombre del mes en español. |
| `PrimerDiaMes` | date | Primer día del mes, para ejes mensuales. |
| `AnioMes` | char(7) | Año y mes como `aaaa-mm`. |
| `DiaSemana` | tinyint | Día de la semana, de 1 (lunes) a 7 (domingo), sin depender de `SET DATEFIRST`. |
| `NombreDia` | nvarchar(10) | Nombre del día en español. |
| `EsFinDeSemana` | bit | 1 en sábado y domingo. |
| `EsPeriodoRepresentativo` | bit | 1 dentro del periodo de `cfg.periodo` donde se concentra el 98,1 % de los incidentes (decisión D4, H8). |

### gold.dim_prioridad

Grano: una prioridad. Origen: `priority`.

| Columna | Tipo | Descripción |
|---|---|---|
| `IdPrioridad` | int | Clave sustituta. |
| `NombrePrioridad` | nvarchar(100) | Valor de la fuente, como `1 - Critical`. |
| `NivelPrioridad` | tinyint | Número inicial del nombre (1 es la más alta); NULL en «Sin prioridad». |

### gold.dim_categoria

Grano: un par de categoría y subcategoría, porque 48 subcategorías aparecen en más de una categoría
(regla CA01).

| Columna | Tipo | Descripción |
|---|---|---|
| `IdCategoria` | int | Clave sustituta. |
| `NombreCategoria` | nvarchar(100) | Valor de `category`, o «Sin categoría». |
| `NombreSubcategoria` | nvarchar(100) | Valor de `subcategory`, o «Sin subcategoría». |
| `EsSinDato` | bit | 1 en el miembro sin categoría o sin subcategoría. |

### gold.dim_grupo

Grano: un grupo de asignación. Origen: `assignment_group`, que falta en el 10,0 % de los eventos.

| Columna | Tipo | Descripción |
|---|---|---|
| `IdGrupo` | int | Clave sustituta. |
| `NombreGrupo` | nvarchar(100) | Valor de la fuente, o «Sin grupo». |
| `EsSinDato` | bit | 1 en «Sin grupo». |

### gold.dim_ubicacion

Grano: una ubicación. Origen: `location`.

| Columna | Tipo | Descripción |
|---|---|---|
| `IdUbicacion` | int | Clave sustituta. |
| `NombreUbicacion` | nvarchar(100) | Valor de la fuente, o «Sin ubicación». |
| `EsSinDato` | bit | 1 en «Sin ubicación». |

### gold.dim_canal

Grano: un canal de contacto. Origen: `contact_type` (`Phone` en el 99,1 % de los eventos).

| Columna | Tipo | Descripción |
|---|---|---|
| `IdCanal` | int | Clave sustituta. |
| `NombreCanal` | nvarchar(100) | Valor de la fuente, o «Sin canal». |

### gold.dim_estado

Grano: un estado. Origen: `cfg.estado`, el mismo dominio de 8 estados que usa la regla ES01.

| Columna | Tipo | Descripción |
|---|---|---|
| `IdEstado` | int | Clave sustituta. |
| `NombreEstado` | nvarchar(100) | Estado de la fuente, como `Awaiting User Info`. |
| `ClaseEstado` | varchar(10) | `cola` (New), `trabajo` (Active), `espera` (Awaiting), `resuelto` o `cerrado`. |
| `Orden` | tinyint | Orden de presentación en el reporte. |

### gold.hecho_incidente

Grano: un incidente, con el estado de su último evento publicado. Los atributos que cambian en la
vida del ticket (categoría, prioridad, grupo) toman el valor del último evento; la historia queda en
`hecho_transicion`. Horas calendario: la fuente no trae calendario laboral.

| Columna | Tipo | Descripción |
|---|---|---|
| `NumeroIncidente` | nvarchar(100) | Número del incidente (`number`). Clave. |
| `FechaApertura` | datetime2(0) | `opened_at`. |
| `IdFechaApertura` | int | Día de apertura en `dim_fecha`. |
| `FechaResolucion` | datetime2(0) | Resolución derivada: `resolved_at` y, si falta, el último evento `Resolved` del log (H4). NULL en los 13 sin resolución. |
| `IdFechaResolucion` | int | Día de resolución en `dim_fecha`. |
| `FechaCierre` | datetime2(0) | `closed_at`. No mide trabajo: el cierre llega en mediana 5 días después (H5). |
| `IdFechaCierre` | int | Día de cierre en `dim_fecha`. |
| `OrigenResolucion` | varchar(7) | `fuente`, `log` o `ninguno`: de dónde salió `FechaResolucion`. |
| `IdPrioridad` | int | Prioridad final. |
| `Impacto` | nvarchar(100) | `impact` final; atributo del hecho porque la prioridad no lo determina. |
| `Urgencia` | nvarchar(100) | `urgency` final. |
| `IdCategoria` | int | Par de categoría y subcategoría final. |
| `IdGrupo` | int | Grupo final. |
| `IdUbicacion` | int | Ubicación final. |
| `IdCanal` | int | Canal. |
| `IdEstado` | int | Estado del último evento publicado. |
| `CumpleSla` | bit | `made_sla` del último evento: 1 es SLA cumplido (H6). |
| `CantidadReaperturas` | int | `reopen_count` del último evento. |
| `CantidadReasignaciones` | int | `reassignment_count` del último evento. |
| `CantidadEventos` | int | Eventos publicados del incidente. |
| `HorasAResolucion` | decimal(12,4) | Horas de la apertura a la resolución derivada; NULL sin resolución. |
| `HorasEnCola` | decimal(12,4) | Horas en estados de clase cola. |
| `HorasEnTrabajo` | decimal(12,4) | Horas en estados de clase trabajo. |
| `HorasEnEspera` | decimal(12,4) | Horas en estados de clase espera (K10). |
| `HorasEnResueltoPrevio` | decimal(12,4) | Horas en `Resolved` o `Closed` antes de la resolución final. Las 4 clases suman `HorasAResolucion`. |
| `FechaPublicacion` | datetime2(0) | Reloj del último lote que publicó un evento del incidente ([ADR 0012](adr/0012-gold-para-refresco-incremental.md)). |

### gold.hecho_transicion

Grano: un evento del log después de la cuarentena; un índice único sobre (`NumeroIncidente`,
`NumeroModificacion`) lo hace cumplir. Solo de inserción: una fila no cambia cuando llegan eventos
posteriores. Las duraciones son entre eventos observados, porque el log no trae todas las
actualizaciones (H7).

| Columna | Tipo | Descripción |
|---|---|---|
| `IdEvento` | bigint | Clave del evento en RAW. |
| `NumeroIncidente` | nvarchar(100) | Incidente del evento. |
| `NumeroModificacion` | int | `sys_mod_count`. |
| `OrdenEvento` | int | Posición del evento en el log del incidente. |
| `FechaEvento` | datetime2(0) | `sys_updated_at`; el refresco incremental del modelo filtra por esta columna. |
| `IdFechaEvento` | int | Día del evento en `dim_fecha`. |
| `IdEstado` | int | Estado en el evento. |
| `IdEstadoAnterior` | int | Estado del evento anterior; NULL en el primero. |
| `IdGrupo` | int | Grupo en el evento. |
| `IdGrupoAnterior` | int | Grupo del evento anterior; NULL en el primero. |
| `CumpleSla` | bit | `made_sla` vigente en el evento. |
| `HorasDesdeAnterior` | decimal(12,4) | Horas desde el evento anterior; en el primero, desde la apertura. |
| `EsCambioEstado` | bit | 1 si el estado cambió respecto del evento anterior. |
| `EsTraspasoGrupo` | bit | 1 si el grupo cambió y los dos grupos son conocidos (K8). |
| `IdLotePublicacion` | int | Lote que publicó el evento. |
| `FechaPublicacion` | datetime2(0) | Reloj de la API en ese lote. |

### gold.vw_tramo_incidente

Grano: un tramo continuo de un incidente en un mismo estado con un mismo grupo, hasta su resolución
([ADR 0020](adr/0020-espera-en-una-vista-de-gold.md)). El primer intervalo va de la apertura al primer
evento, con su estado y su grupo (E7 de la spec). Los incidentes sin fecha de resolución no entran.
Origen: `hecho_transicion`, `hecho_incidente` y `dim_estado`. No forma parte del producto gold.

| Columna | Tipo | Descripción |
|---|---|---|
| `NumeroIncidente` | nvarchar(100) | Incidente del tramo. |
| `NumeroTramo` | int | Posición del tramo dentro del incidente, desde 1. |
| `IdGrupoACargo` | int | Grupo que tenía el incidente durante el tramo (`dim_grupo`). |
| `NombreEstado` | nvarchar(100) | Estado durante el tramo. |
| `ClaseEstado` | varchar(10) | `cola`, `trabajo`, `espera`, `resuelto` o `cerrado`. |
| `Horas` | decimal(12,4) | Duración del tramo, recortada a la ventana de apertura a resolución. |
| `HorasDelEstado` | decimal(12,4) | Horas del estado continuo al que pertenece el tramo, aunque cambie el grupo. |
| `EsInicioDeEstado` | bit | 1 en el primer tramo de cada estado continuo: la fila con la que ese estado se cuenta. |

### gold.vw_calidad_lote

Grano: un lote de ingesta. El modelo semántico no la lee: queda en gold para consulta. Origen:
`ctrl.lote`, `ctrl.paso` y `ctrl.resultado_regla`.

| Columna | Tipo | Descripción |
|---|---|---|
| `IdLote` | int | Lote. |
| `Estado` | varchar(10) | `en_curso`, `publicado`, `frenado` o `fallido`. |
| `RelojApi` | datetime2(0) | Hora simulada de la API al correr el lote. |
| `VentanaDesde` | datetime2(0) | Inicio de la ventana leída (marca de agua menos el solape). |
| `VentanaHasta` | datetime2(0) | Fin de la ventana leída. |
| `FechaInicioUtc` | datetime2(3) | Inicio de la corrida, en UTC. |
| `FechaFinUtc` | datetime2(3) | Fin de la corrida, en UTC. |
| `Mensaje` | nvarchar(4000) | Causa de un freno o una falla. |
| `FilasNuevas` | int | Eventos nuevos escritos en RAW (paso `carga_raw`). |
| `FilasPublicadas` | int | Eventos publicados (paso `publicacion`). |
| `DuracionSegundos` | numeric | Duración de la corrida. |
| `ReglasAvisa` | int | Reglas con resultado AVISA en el lote. |
| `ReglasFrena` | int | Reglas con resultado FRENA en el lote. |

### gold.vw_calidad_regla

Grano: un lote y una regla evaluada. El modelo semántico no la lee: queda en gold para consulta.
Origen: `ctrl.resultado_regla` y `cfg.regla`.

| Columna | Tipo | Descripción |
|---|---|---|
| `IdLote` | int | Lote. |
| `IdRegla` | char(4) | Regla, como `GR01` (spec §7). |
| `NombreRegla` | nvarchar(100) | Nombre corto de la regla. |
| `Capa` | varchar(10) | Capa donde se mide: `raw`, `silver`, `gold` o `ctrl`. |
| `Severidad` | varchar(5) | Severidad declarada: AVISA o FRENA. |
| `Unidad` | varchar(20) | Unidad de `Valor`: columnas, eventos, incidentes, subcategorías, porcentaje u horas. |
| `Valor` | decimal | Lo medido en el lote. |
| `Resultado` | varchar | OK, AVISA o FRENA. |
| `UmbralAviso` | decimal | Umbral que dispara AVISA. |
| `UmbralFreno` | decimal | Umbral que dispara FRENA. |
| `FilasAfectadas` | int | Eventos o incidentes que tocó la regla. |
| `Detalle` | nvarchar | Explicación del resultado. |
| `FechaEvaluacionUtc` | datetime2 | Momento de la evaluación, en UTC. |

### gold.vw_calidad_cuarentena

Grano: un evento y la regla que lo mandó a cuarentena. Alimenta la página «Confianza de la
información». Origen: `ctrl.cuarentena`, `cfg.regla` y `raw.evento_incidente`.

| Columna | Tipo | Descripción |
|---|---|---|
| `IdEvento` | bigint | Evento en RAW. |
| `IdRegla` | char(4) | Regla que lo apartó (GR01 o ES01). |
| `NombreRegla` | nvarchar(100) | Nombre corto de la regla. |
| `IdLote` | int | Lote que lo mandó a cuarentena. |
| `IdLoteLlegada` | int | Lote que lo trajo a RAW. |
| `NumeroIncidente` | nvarchar | `number` del evento. |
| `NumeroModificacion` | nvarchar | `sys_mod_count`, como texto de la fuente. |
| `NombreEstado` | nvarchar | `incident_state`, como texto de la fuente. |
| `Motivo` | nvarchar | Por qué se apartó. |
| `FechaRegistroUtc` | datetime2 | Momento en que entró a cuarentena, en UTC. |
| `FechaActualizacion` | datetime2 | `sys_updated_at` del evento. |

## Configuración que lee el modelo

El modelo semántico lee una tabla de `cfg`, que se siembra en el despliegue
(`dw/090_semilla_cfg.sql`):

- `cfg.cifra_control`: las 9 cifras de la [sección 8](spec.md#8-cifra-de-control) con su valor
  esperado y el reloj desde el que se exigen. Tabla `CifraControl`.

Las 16 reglas de calidad de `cfg.regla` ([spec](spec.md#7-reglas-de-calidad)) no llegan al modelo como
tabla: se evalúan en el DW.

La tabla `Tramo` del modelo es `gold.vw_tramo_incidente`. Las tablas `Periodo` y `TramoEspera` son
calculadas en DAX: el segmentador de periodo y los tramos de duración de una espera, sin dato de la
fuente. El Power Query de `Prioridad`, `Grupo` y `GrupoOrigen` traduce los nombres al español; gold los
guarda como vienen de la fuente.

## Mapa de KPI a medida

Las definiciones exactas, con nulos y exclusiones, están en la [spec](spec.md#6-kpis). Las medidas
viven en la tabla `Medidas` del modelo. Cuando un KPI no tiene medida propia, se nombra la medida base
y el visual que hace el cálculo.

| KPI | Nombre | Medida DAX | Página |
|---|---|---|---|
| K1 | % en SLA | `% En Sla` | Resumen; Cumplimiento de SLA; Traspasos entre grupos |
| K2 | Incidentes fuera de SLA | `Incidentes Fuera De Sla` | Resumen; Cumplimiento de SLA |
| K3 | Tiempo de resolución (mediana y p90) | `Mediana Horas A Resolucion`, `P90 Horas A Resolucion` | Resumen; Cumplimiento de SLA; Traspasos entre grupos |
| K4 | MTTR | `MTTR Horas` | Resumen |
| K5 | Backlog a una fecha | `Backlog` | Resumen; Backlog |
| K6 | Antigüedad del backlog | `Backlog`, repartido por antigüedad en `HTML Panel Antiguedad` | Backlog |
| K7 | Reasignaciones promedio | `Suma Reasignaciones` sobre `Incidentes`; la página muestra `Cambios De Grupo Resueltos` sobre `Incidentes Resueltos` | Traspasos entre grupos |
| K8 | Traspasos entre grupos | Sin medida propia: `HTML Panel Pares De Grupos` cuenta las filas de `Transicion` con `EsTraspasoGrupo` | Traspasos entre grupos |
| K9 | Tasa de reapertura | `Incidentes Reabiertos` sobre `Incidentes Resueltos`, en `HTML Panel Indicadores Traspasos` | Traspasos entre grupos |
| K10 | % del tiempo en espera | `Horas En Espera` sobre las horas de las 4 fases, en `HTML Panel Tiempo Por Fase`; por grupo a cargo, `Horas De Espera A Cargo` | Resumen; Tiempo de espera |
| K11 | Volumen | `Incidentes` | Resumen; Backlog |

K7 en la página cuenta solo los incidentes resueltos en el periodo. La definición de la spec, sobre
todos los incidentes, es la que se comprueba en la cifra de control.
