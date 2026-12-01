# ADR 0010: reglas de calidad en SQL sobre el estado candidato, con silver en funciones en línea

- Estado: aceptada
- Fecha: 2026-12-01
- Tramo: T4 del [plan](../plan.md)

## Contexto

El paso 5 del lote (ADR 0006) tiene que decidir si lo pendiente se publica. Para eso las reglas
de la sección 7 de la spec necesitan ver el dato como quedaría publicado: lo ya publicado más lo
pendiente, sin lo que va a cuarentena. Silver, en cambio, muestra solo lo publicado. Las dos
lecturas comparten la misma derivación: el tipado del log, el último evento de cada incidente y
la fecha de resolución derivada (H4 con E2). La simulación diaria mostró además que 4 de los 5
duplicados de GR01 llegan en lotes distintos: la versión que gana puede llegar después de que la
otra ya se publicó.

## Decisión

- **Silver en dos funciones en línea con un parámetro**: `silver.LeerEventos(@IncluirPendientes)`
  y `silver.LeerIncidentes(@IncluirPendientes)`. Las vistas `silver.evento` y `silver.incidente`
  pasan 0 (solo publicado); `ctrl.EvaluarReglas` pasa 1 (estado candidato). Las dos excluyen lo
  que está en `ctrl.cuarentena`.
- **Un procedimiento evalúa todas las reglas** en una transacción: primero la cuarentena (ES01 y
  GR01), después las reglas por evento pendiente, por incidente tocado, sobre todo el estado y de
  la operación. Deja una fila por regla en `ctrl.resultado_regla` y devuelve el resultado; Python
  solo lo lee y frena el lote si alguna regla FRENA.
- **GR01 compara contra todo el estado**: gana la versión de mayor `sys_updated_at` (a igual
  fecha, la de mayor hash); si la que pierde ya estaba publicada, pasa a cuarentena en el lote que
  trae la nueva y silver cambia.
- **La cuarentena sobrevive a un FRENA**: el valor de GR01 y ES01 cuenta lo pendiente que ya está
  en cuarentena, así un lote frenado por ellas vuelve a frenar hasta que se corrija la fuente o el
  umbral.
- **Los dominios son datos**: `cfg.estado` y `cfg.matriz_prioridad`, con su semilla y su huella
  (ADR 0009). `dim_estado` reusa `cfg.estado` en T5.
- **FR01 mide el último evento en los datos**, no en la marca de agua: un reproceso puede
  retroceder la marca sin que el dato envejezca.

## Alternativas

| Alternativa | Por qué no |
|---|---|
| Repetir la derivación de silver dentro del procedimiento | Dos definiciones de la fecha de resolución derivada terminan divergiendo |
| Silver materializado en tablas | El plan fija silver en vistas; gold materializa en T5 y la reconstrucción es una sola |
| Una consulta por regla desde Python | 14 viajes por lote y la lógica repartida entre dos lenguajes |
| GR01 solo dentro del lote | Pierde 4 de los 5 duplicados en la operación diaria |
| Revertir la cuarentena de un lote frenado | La página de Calidad no podría mostrar por qué se frenó |
| Listas de dominio en el código del procedimiento | `dim_estado` tendría que repetirlas |
| FR01 contra la marca de agua | Frena un reproceso legítimo: la prueba de reproceso lo mostró |

## Consecuencias

- Una sola derivación: lo que evalúan las reglas es lo que verá silver al publicar.
- Medido con la carga completa del log: 10 eventos en cuarentena (5 GR01, 5 ES01), 141.702 en
  silver y las cifras de incidentes de la sección 8 de la spec (24.918, 24.905, 15.803, 275 y
  23.414) ya cuadran en silver.
- Simulación diaria del log completo: 357 lotes publicados, ningún FRENA, la misma cuarentena y
  las mismas cifras que la carga completa. Avisos en el año: GR01 en 4 lotes y ES01 en 3 (hasta 2
  eventos), FR01 en 6, VO01 en 9, CI01 en 2 y RA01 en 9 lotes de marzo de 2016.
- Cada lote relee todo el estado candidato para las reglas que lo describen (RE01, RE02, RA01,
  CA01): la simulación pasó de unos 4 a 11,6 minutos. Camino de crecimiento: con más historia,
  esas reglas pasan a los incidentes tocados y el total se mantiene por diferencia.
- Las tablas en memoria del procedimiento declaran `COLLATE DATABASE_DEFAULT`, para no depender
  de la collation de tempdb.
