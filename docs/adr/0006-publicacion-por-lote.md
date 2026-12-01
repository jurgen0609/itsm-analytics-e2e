# ADR 0006: publicación por lote; FRENA retiene lo pendiente y gold queda en el último lote bueno

- Estado: aceptada
- Fecha: 2026-11-30
- Tramo: T3 del [plan](../plan.md)

## Contexto

Las reglas de calidad de la sección 7 de la spec tienen severidad FRENA o AVISA. Un lote que
rompe una regla FRENA no puede llegar al reporte, pero sus filas tampoco se pueden perder: la
fuente no las vuelve a mandar si la marca de agua avanza. RAW es solo de agregado (ADR 0002), y
silver y gold (T4 y T5) tienen que leer un estado coherente aunque un lote haya quedado a medias.

## Decisión

- Cada fila de `raw.evento_incidente` lleva `IdLote` (el de llegada) e `IdLotePublicacion` (el
  que la publicó, NULL mientras esté pendiente). Silver lee solo filas publicadas.
- Un lote termina en uno de tres estados:
  - **publicado**: `ctrl.PublicarLote` marca todo lo pendiente con su `IdLotePublicacion`, sube la
    marca de agua al mayor `sys_updated_at` publicado y cierra el lote y su paso, en una sola
    transacción. T5 suma en esa misma transacción la reconstrucción de gold.
  - **frenado**: una regla FRENA (en T3, CS01). Las filas que ya entraron quedan pendientes y el
    lote siguiente las reevalúa junto con las nuevas; la marca no avanza y gold queda en el
    último lote bueno.
  - **fallido**: la API o el almacén fallan. RAW se escribe solo después de extraer las tres
    pasadas, en una transacción, así que un lote fallido no deja filas; la marca no avanza.
- `ctrl.paso` registra siempre los 6 pasos: los que no corren quedan `omitido` con su motivo.
- Un índice único filtrado admite un solo lote en curso. Si un proceso muere, el lote queda en
  curso y bloquea al siguiente hasta cerrarlo con `--cerrar-lote-abandonado`.

## Alternativas

| Alternativa | Por qué no |
|---|---|
| Borrar las filas de un lote frenado | Se pierden: la ventana siguiente empieza en la marca y no las vuelve a pedir si llegaron por refresco o barrido |
| Publicar siempre y marcar el problema en el reporte | El reporte mostraría un dato que la regla dice que no es confiable |
| Escribir RAW página a página | Un lote fallido deja filas sueltas que el siguiente tendría que adoptar sin que nadie las haya evaluado |
| Publicación desde Python en varias sentencias | La reconstrucción de gold de T5 tendría que repartir la transacción entre el cliente y el servidor |
| Cerrar solo por antigüedad un lote en curso | Podría pisar una corrida viva y lenta |

## Consecuencias

- La marca de agua solo avanza sobre datos publicados: un lote malo nunca hace perder eventos.
- Probado: la API caída a mitad de lote deja el lote fallido sin filas y el reintento publica sin
  duplicar; el cambio de esquema frena por CS01 y el lote siguiente publica; un lote publica lo
  pendiente de un lote frenado anterior.
- Lo pendiente se reevalúa entero en cada lote: si una regla FRENA persiste, lo pendiente crece
  hasta que alguien corrige la fuente o la regla. La página de Calidad (T7) lo muestra.
