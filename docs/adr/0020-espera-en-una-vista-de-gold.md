# ADR 0020: la espera por grupo a cargo sale de una vista de gold

- Estado: aceptada
- Fecha: 2026-12-23
- Tramo: rediseño del reporte, posterior a T7

## Contexto

La enmienda E9 de la [spec](../spec.md) cambia cómo se cuenta la espera: va al grupo que tenía el
incidente en ese momento, no al último, y las actualizaciones seguidas de un mismo estado son una sola
espera. `gold.hecho_transicion` tiene un intervalo por evento, así que hay que unir intervalos por
incidente y recortarlos a la ventana de apertura a resolución (enmienda E7).

## Decisión

La vista `gold.vw_tramo_incidente` (`dw/087_gold_publicar.sql`) entrega una fila por tramo continuo
de un incidente en un mismo estado con un mismo grupo, hasta su resolución:

- `Horas` es la duración del tramo y `IdGrupoACargo`, el grupo que lo tenía.
- `HorasDelEstado` suma el estado continuo aunque cambie el grupo.
- `EsInicioDeEstado` marca la fila con la que ese estado se cuenta, así una espera que pasa por dos
  grupos es una sola y se atribuye al que la abrió.

El modelo semántico la lee como una tabla más. No entra al producto gold que consume el agente de
preguntas ([ADR 0016](0016-gold-como-producto-de-datos.md)).

## Alternativas

| Alternativa | Por qué no |
|---|---|
| Medidas DAX sobre `Transicion` | La unión de intervalos se recalcula en cada consulta y sus casos de borde no se pueden probar contra SQL |
| Columnas nuevas en `hecho_transicion` | `HorasDelEstado` cambia cuando llegan eventos posteriores y rompe el hecho de solo inserción ([ADR 0012](0012-gold-para-refresco-incremental.md)) |
| Una tabla que llene `gold.PublicarGold` | Un segundo camino de carga para algo que la vista resuelve en 0.3 s sobre el log completo |

## Consecuencias

- `pruebas/integracion/test_gold.py` prueba la unión, el cambio de grupo y el recorte con el fixture, y
  las cifras sobre el log completo: 61,858 tramos y, de marzo a mayo de 2016, 772,296.4698 horas de
  espera.
- Cada intervalo se redondea a 4 decimales antes de sumar, como `HorasDesdeAnterior`. La suma difiere
  en centésimas de hora de `hecho_incidente.HorasEnEspera`, que redondea por incidente.
- Un incidente sin fecha de resolución no tiene tramos.
- La tabla del modelo se carga completa, sin refresco incremental.
