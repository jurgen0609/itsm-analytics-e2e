# ADR 0005: la API oculta lo que todavía no ocurrió en cada evento

- Estado: aceptada
- Fecha: 2026-11-30
- Tramo: T1 del [plan](../plan.md)

## Contexto

En el log UCI 498, cuatro columnas son la foto final del incidente, repetida igual en todos sus
eventos: `resolved_at`, `closed_at` (H2 de la spec), `resolved_by` y `closed_code` (enmienda E5).
Cambian en 0 incidentes, y el primer evento `New` de unos 16.300 incidentes ya trae las cuatro. Si
la API las sirve tal cual, un evento del pasado conoce su propio futuro: la ingesta vería la fecha
de resolución de un ticket recién abierto y el backlog a una fecha saldría mal.

## Decisión

Cada evento se sirve como era en su `sys_updated_at`:

- `resolved_at` sale como `?` si es posterior al `sys_updated_at` del evento; `closed_at`, igual.
- `resolved_by` y `closed_code` salen como `?` mientras la resolución sea posterior al evento. Se
  conocen al resolver, así que su límite es `resolved_at`; si la fuente no lo trae, el límite es
  `closed_at`.
- El ocultamiento depende solo del evento, no del reloj (enmienda E3): un evento entregado hoy es
  igual al mismo evento entregado mañana, y su hash de negocio en RAW es estable.
- Se calcula una vez al cargar el CSV, en `api_itsm/ocultamiento.py`.

Sobre el log completo, `resolved_at` queda oculto en 87.471 eventos y `closed_at` en 116.726. En el
último evento de cada incidente no se oculta nada: la prueba de integración lo comprueba sobre los
24.918 incidentes.

## Alternativas

| Alternativa | Por qué no |
|---|---|
| Servir el log tal cual | El dato del pasado conoce el futuro: el backlog y los tiempos a una fecha serían falsos |
| Ocultar según el reloj de la API y no según el evento | El mismo evento cambia entre extracciones, su hash cambia y RAW lo duplicaría |
| Ocultar solo las fechas, como decía H2 | `closed_code` y `resolved_by` seguirían revelando la resolución desde el primer evento |
| Ocultar `resolved_by` y `closed_code` hasta el cierre | Nunca filtra, pero los muestra unos 5 días después de la resolución, menos fiel a la herramienta de origen, donde el código de cierre se registra al resolver |

## Consecuencias

- La ingesta y silver reconstruyen la fecha de resolución con la regla H4 y la enmienda E2, igual
  que si leyeran una herramienta real.
- `opened_at` no se oculta: es conocido desde la apertura. Los 5 incidentes con `opened_at`
  posterior a su primer evento (H12) se tratan en K10 y FE02, no aquí.
- Las cifras de control de la sección 8 de la spec no cambian: se calculan sobre el último evento.
