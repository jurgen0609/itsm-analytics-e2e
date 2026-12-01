# ADR 0011: gold reconstruido en la transacción de publicación, con CC01 como compuerta

- Estado: aceptada
- Fecha: 2026-12-01
- Tramo: T5 del [plan](../plan.md)

## Contexto

El reporte lee la estrella de `gold`, no silver. Con la publicación por lote (ADR 0006), gold
tiene que mostrar el último lote bueno y nunca un estado a medias. La regla CC01 (enmienda E4 de
la spec) exige que gold cuadre con las capas de abajo en cada lote y, con el log completo, con las
9 cifras de la sección 8; es FRENA, así que un gold que no cuadra no puede llegar al reporte. Silver
vive en funciones en línea (ADR 0010) y ya da exactas las 9 cifras: gold solo tiene que
conservarlas.

## Decisión

- **Gold se reconstruye entero en cada publicación**, dentro de la transacción de
  `ctrl.PublicarLote`: marcar lo pendiente, `gold.PublicarGold`, `ctrl.MedirCifraControl` y la
  compuerta. `gold.PublicarGold` no abre transacción propia y falla si la llaman fuera de una.
- **Dimensiones con clave sustituta estable**: se mantienen por MERGE o por inserción de lo que
  falta y nunca se borra un miembro. **Hechos con TRUNCATE e INSERT**: nada los referencia, así
  que el TRUNCATE es válido con sus FK hacia las dimensiones declaradas.
- **CC01 es compuerta antes del COMMIT**. Si un cuadre falla, ROLLBACK de toda la publicación:
  RAW sigue pendiente, la marca no avanza y gold vuelve al último lote bueno. El resultado de CC01
  se escribe después de cerrar la transacción, en los dos casos, para que el FRENA sobreviva al
  ROLLBACK; la ingesta deja el lote frenado como con CS01.
- **Por lote, 3 cuadres entre capas**: RAW publicado fuera de cuarentena igual a
  `hecho_transicion`; incidentes de silver igual a `hecho_incidente`; suma de eventos por
  incidente igual a `hecho_transicion`.
- **La cifra de control es dato**: `cfg.cifra_control` guarda las 9 cifras, su valor esperado y
  el reloj de la API desde el que valen (el final del log), con semilla y huella (ADR 0009). Se
  comparan con 2 decimales; una cifra de la semilla que nadie mide cuenta como diferencia.

## Alternativas

| Alternativa | Por qué no |
|---|---|
| Reconstruir solo los incidentes tocados desde ya | Más código y dos caminos de carga antes de saber si hace falta. Es el camino de crecimiento: se activa si la publicación pasa de 5 s en p95 o la simulación diaria de 30 min |
| Reconstruir también las dimensiones | Las claves cambiarían en cada lote y sus FK impedirían el TRUNCATE de los hechos |
| Medir CC01 después del COMMIT | Deja publicado un gold que no cuadra hasta el lote siguiente |
| Escribir CC01 dentro de la transacción | Un FRENA se llevaría su propio registro en el ROLLBACK y la página de Calidad no vería por qué se frenó |
| Cifras fijas en el procedimiento | Se esconden del despliegue y de la huella, y el FRENA no se puede probar con un fixture sintético |
| FK entre los dos hechos | Impediría el TRUNCATE; la relación por `NumeroIncidente` vive en el modelo semántico (T7) |

## Consecuencias

- El reporte ve siempre una estrella que cuadra: o se publica lote, marca y gold juntos, o nada.
- El índice único de `hecho_transicion` sobre (`number`, `sys_mod_count`) defiende el grano: una
  publicación que no pasó por `ctrl.EvaluarReglas` y trae una clave repetida falla entera y el
  lote queda fallido.
- Probado con el fixture sintético: horas por clase exactas, que suman las horas a resolución;
  republicar no cambia gold ni sus claves; una versión posterior (GR01) saca de gold el evento
  publicado; CC01 frena y revierte cuando una cifra no cuadra.
- Carga completa del CSV real: las 9 cifras exactas en gold y CC01 en 0.
- Simulación diaria del log completo: 357 lotes publicados, ningún FRENA y CC01 en 0 en todos; el
  último cuadra los 12 cuadres. El paso `publicacion` da mediana 3,45 s, p95 3,99 s y máximo
  5,56 s; la simulación pasa de 11,6 a 30,9 minutos. Supera por 52 s el umbral de 30 minutos y
  queda bajo el de 5 s en p95: se mantiene la reconstrucción completa (decisión de Jurgen, 2026-12-01),
  porque la simulación de un año es un ejercicio local y la semanal del CI es de unos 52 lotes.
  Disparador del camino incremental: p95 del paso `publicacion` sobre 5 s.
