# ADR 0012: gold preparado para el refresco incremental de Power BI

- Estado: aceptada
- Fecha: 2026-12-01
- Tramo: ajuste a T5 del [plan](../plan.md), antes de T6; la política se aplica en T7

## Contexto

La ingesta ya es incremental (ADR 0002) y gold se reconstruye en cada publicación (ADR 0011). El
modelo semántico de T7 lee gold en modo import. Con una fuente real de años, refrescar el modelo
entero en cada corrida no escala. El refresco incremental de Power BI parte una tabla por rangos de
una columna de fecha (`RangeStart` y `RangeEnd`), refresca solo las particiones de la ventana
reciente y deja el resto como archivo. Eso solo es correcto si una fila no cambia después de que su
partición pasa al archivo.

Medido el 2026-12-01 sobre `itsm_dw`, con los 358 lotes de la simulación diaria:

| Medida | Valor |
|---|---|
| Atraso máximo de un evento, entre su fecha y el reloj del lote que lo publica | 1,0 días |
| Días desde la apertura hasta el último cambio de un incidente: p50, p95, p99 y máximo | 6,5; 36,5; 122,4 y 341,5 |
| Incidentes que cambian más de 30, 60 y 90 días después de abiertos | 1.597, 714 y 379 de 24.918 |
| Versiones que retira GR01 en el log completo | 5, todas con fecha distinta a la versión que reemplazan, hasta 6 días |
| Incidentes con `opened_at` distinto entre sus eventos | 0 |

Hechos de la plataforma, según Microsoft Learn ("Incremental refresh and real-time data for
semantic models" e "Advanced incremental refresh with the XMLA endpoint", leídos el 2026-12-01):

- El refresco incremental funciona con Pro, Premium por usuario, Premium y Embedded. Las tablas
  híbridas con DirectQuery en tiempo real son solo de Premium.
- Las ventanas se miden contra la fecha UTC del momento del refresco. El parámetro `effectiveDate`
  la reemplaza, pero va en un comando TMSL por el endpoint XMLA, que pide capacidad Premium.
- "Detectar cambios en los datos" toma el máximo de una columna de fecha distinta de la de
  partición en cada período de la ventana, y refresca solo los períodos donde cambió.
- Una fila cuya fecha queda fuera de la ventana pasa al archivo y no se vuelve a refrescar.

## Decisión

**En gold (enmienda E8 de la spec):**

- `hecho_transicion` cambia `HorasHastaSiguiente` por `HorasDesdeAnterior`, el intervalo que se
  cierra en el evento y que se atribuye a `IdEstadoAnterior`. En el primer evento va de la apertura
  al evento, con su propio estado, recortado a 0 como en K10. Cada fila mira solo hacia atrás, así
  que un evento posterior no la reescribe.
- Los dos hechos suman `FechaPublicacion`, el `RelojApi` del lote que publicó el evento. En
  `hecho_incidente` es el del último lote que publicó un evento del incidente. Sale de
  `ctrl.lote`, así que la reconstrucción de cada lote la deja igual. `ctrl.PublicarLote` rechaza un
  lote sin `RelojApi` (error 50004).
- Índice no agrupado sobre `hecho_transicion (FechaEvento)`, que es la columna que filtra cada
  partición.
- La carga de gold en el almacén sigue siendo una reconstrucción completa (ADR 0011).

**Política de refresco del modelo semántico (se declara en el TMDL de T7):**

| Tabla | Modo | Partición | Ventanas | Detectar cambios |
|---|---|---|---|---|
| `hecho_transicion` | incremental | `FechaEvento`, con `>= RangeStart` y `< RangeEnd` y plegado de consulta | archivo de 12 años, refresco de los últimos 14 días, solo días completos | no |
| `hecho_incidente` | completo | no aplica | no aplica | no |
| Dimensiones | completo | no aplica | no aplica | no |

- Los 14 días cubren el barrido de 7 días más el solape (ADR 0002), con margen sobre el atraso
  medido de 1 día.
- "Detectar cambios" queda apagado. Una versión que retira GR01 tiene otra fecha que la que
  reemplaza. La partición de la fecha vieja pierde una fila, pero su máximo de `FechaPublicacion`
  no cambia, así que Power BI la saltaría y la fila retirada seguiría en el modelo. Con 14
  particiones diarias, refrescar toda la ventana cuesta poco y es correcto.
- `hecho_incidente` va completo porque cambia durante meses. Particionarlo por `FechaApertura`
  dejaría desactualizado el 1 % de los incidentes, que cambian después de 122 días, y una ventana
  de 341 días equivale a refrescarlo entero. Además son 24.918 filas.
- Con los datos congelados de 2016 y 2017, la ventana móvil de 14 días queda vacía en el servicio
  después del primer refresco: todo queda en el archivo. La política se declara igual, porque es la
  que correría sobre una fuente viva. Si hay capacidad Premium o Fabric, se prueba con
  `effectiveDate` en una fecha del log. El snapshot de Publish to Web (ADR 0004) no cambia.

## Alternativas

| Alternativa | Por qué no |
|---|---|
| Mantener `HorasHastaSiguiente` y ampliar la ventana | La fila de un evento cambia cuando llega el siguiente, que puede tardar meses: la ventana tendría que cubrir casi un año, que en la práctica es un refresco completo |
| Particionar `hecho_incidente` por `FechaApertura` | El 1 % de los incidentes cambia después de 122 días y quedaría desactualizado en el archivo |
| Particionar `hecho_incidente` por su fecha de último cambio | Una fila que cambia de partición queda duplicada: la vieja copia sigue en la partición archivada |
| `FechaPublicacion` con `SYSUTCDATETIME()` | La reconstrucción de cada lote la movería en todas las filas y "detectar cambios" refrescaría todas las particiones |
| `sys_updated_at` como columna de cambios | No ve el evento que llega tarde: su fecha es anterior a la del lote que lo publica |
| Detectar cambios con `FechaPublicacion` en `hecho_transicion` | Salta la partición de la que GR01 retiró una fila (ver Decisión) |
| Una expresión de sondeo propia (`pollingExpression`) con conteo y máximo | Ve el retiro de GR01, pero se configura por XMLA, que pide Premium; queda como camino de crecimiento |
| Mover las fechas del log al presente | La ventana funcionaría en vivo, pero el reporte mostraría fechas que no están en el dataset público. Además obliga a cambiar el reloj de la API, `cfg.periodo` y las pruebas |
| Particionar la tabla en SQL Server | Demasiado para 141.702 filas; el índice sobre `FechaEvento` alcanza |

## Consecuencias

- `hecho_transicion` es solo de inserción, salvo la versión que retira GR01. Lo prueba
  `test_un_evento_posterior_no_reescribe_las_transiciones_publicadas`: un lote nuevo agrega su fila
  y deja iguales las anteriores, con su `FechaPublicacion` incluida.
- Medido sobre `itsm_dw` después de migrar y publicar un lote: las 141.702 transiciones conservan
  su `IdEvento`; con `OrdenEvento` mayor que 1, `HorasDesdeAnterior` es igual a las horas hasta el
  siguiente del evento anterior en todas las filas; CC01 queda en 0 con los 12 cuadres. Ningún
  evento tiene `FechaPublicacion` anterior a su fecha, y `FechaPublicacion` toma 350 valores en
  `hecho_transicion` y 272 en `hecho_incidente`.
- Las medidas de tiempo por estado de T7 agrupan `HorasDesdeAnterior` por `IdEstadoAnterior`, o
  por `IdEstado` en el primer evento. K10 en `hecho_incidente` no cambia: se calcula con su propio
  orden de intervalos.
- La migración de `dw/086_gold_modelo.sql` vacía los hechos cuando encuentra la forma previa: gold
  queda vacío hasta la siguiente publicación, que lo reconstruye. En una base nueva no corre.
- `FechaPublicacion` también da la frescura del dato en la página de Calidad (T7).
- Disparadores de revisión: si el barrido recupera eventos con más de 7 días de atraso (se ve en
  `ctrl.paso`), se amplía la ventana; con capacidad Premium, se evalúa una `pollingExpression`
  que detecte también los retiros de GR01; si `hecho_incidente` pasa del millón de filas, se
  evalúa partirlo por `FechaApertura` con una ventana de 6 meses y un refresco completo periódico.
