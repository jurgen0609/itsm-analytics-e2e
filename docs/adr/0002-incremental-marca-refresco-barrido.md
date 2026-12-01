# ADR 0002: incremental con marca de agua y solape, refresco de no terminales y barrido

- Estado: aceptada
- Fecha: 2026-11-30
- Tramo: T3 del [plan](../plan.md)

## Contexto

La API ITSM simulada entrega eventos por `sys_updated_at` con un reloj propio (ADR 0003). Una
herramienta ITSM real no garantiza que un evento sea visible en el instante de su fecha: puede
aparecer horas después (la falla de retraso de visibilidad lo simula). Una ventana que solo pide
lo posterior a la última fecha cargada pierde esos eventos para siempre. A la vez, la ingesta
tiene que ser idempotente: releer una ventana no puede duplicar filas en RAW (fila Ingesta de la
sección 9 de la spec).

## Decisión

Cada lote extrae en tres pasadas y carga una sola vez:

1. **Ventana**: desde la marca de agua menos `solape_minutos` (60) hasta el reloj de la API. Sin
   marca, la ventana es completa.
2. **Refresco**: los incidentes cuyo último estado cargado no es `Closed` y que llevan más de
   `refresco_horas_sin_eventos` (24) sin eventos se vuelven a pedir por número, en grupos de
   `refresco_numeros_por_pedido` (100), con tope de `refresco_tope_incidentes` (1.000). Van
   primero los que se quedaron quietos hace menos tiempo. Recupera lo atrasado de incidentes que
   el almacén ya conoce.
3. **Barrido**: cada `barrido_cada_lotes` (7) lotes desde el último barrido o la última carga
   completa, relee los últimos `barrido_dias` (7). Recupera lo atrasado de incidentes que el
   almacén todavía no vio, que el refresco no puede pedir.

RAW se versiona por **hash de negocio**: sha256 del arreglo JSON de las 36 columnas en el orden
del contrato, sin datos de la extracción. Un índice único sobre el hash hace que releer no
duplique. La **marca de agua** es el mayor `sys_updated_at` publicado y nunca retrocede.

Los parámetros viven en `cfg.parametro` y se calibran con un commit (ADR 0009). La política de
reintentos (5 intentos, 1 a 30 s, `Retry-After` en 429) vive en el cliente HTTP: es una propiedad
del cliente, no un umbral de negocio.

## Alternativas

| Alternativa | Por qué no |
|---|---|
| Carga completa en cada corrida | Simple e idempotente, pero relee 141.712 eventos por lote y no escala a una fuente real con años de historia |
| Marca de agua sin solape ni pasadas extra | Pierde para siempre los eventos visibles tarde: la prueba de retraso lo muestra |
| Marca de agua igual al reloj de la API | Salta los eventos con fecha anterior al reloj que todavía no eran visibles |
| Solape grande (días) en vez de refresco y barrido | Cubre el atraso a costa de releer días en cada lote; el barrido lo hace una vez cada K lotes |
| Refresco de los más antiguos primero | Los incidentes estancados por semanas llenan el tope en cada corrida y lo atrasado reciente nunca se pide |
| Clave de evento (`number`, `sys_mod_count`) en vez de hash | La fuente repite esa clave con contenido distinto (GR01, 5 casos): una clave única perdería versiones que silver tiene que ver |

## Consecuencias

- Idempotencia probada: el reproceso de una ventana publicada y el reintento tras una caída dejan
  0 filas nuevas; la carga completa y la simulación diaria dejan los mismos 141.712 eventos.
- Cada pasada anota en `ctrl.paso` cuántas filas nuevas aportó: el atraso recuperado por refresco
  o barrido queda medido, no supuesto. Si el refresco califica más incidentes que el tope, lo
  avisa en el log y el resto queda al barrido.
- Medido en la simulación diaria del log completo (357 lotes, 4 minutos): RAW queda con 141.712
  eventos y 141.712 hashes distintos, todos publicados. El refresco califica más incidentes que el
  tope en 97 lotes, de 1.049 a 6.127. La mayor parte son incidentes resueltos que esperan el
  cierre automático (H5, mediana de 5 días), quietos por naturaleza: 66 %, 57 % y 49 % de los
  calificados con el reloj en 2016-03-20, 2016-04-15 y 2016-05-10. Se mantiene el tope de 1.000: van
  primero los quietos hace menos tiempo, que es donde aparece el atraso reciente, y el resto lo
  cubre el barrido de 7 días; subir el tope a 7.000 multiplica por 7 los pedidos de cada lote sin
  recuperar nada en una corrida sin atraso.
- El hash depende del orden y del nombre de las 36 columnas: un cambio de esquema lo frena CS01
  antes de calcularlo. Una prueba fija el hash de una fila para detectar un cambio de serialización.
- Camino de crecimiento: con N fuentes, `ctrl.marca_agua` ya tiene una fila por fuente y el
  contrato pasa a ser uno por fuente; con un orquestador, cada lote es una tarea que reintenta sola.
