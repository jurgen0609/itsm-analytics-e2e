# ADR 0003: API ITSM simulada en vez de leer el CSV directo

- Estado: aceptada
- Fecha: 2026-11-30
- Tramo: T1 del [plan](../plan.md)

## Contexto

La fuente es un archivo estático: el log UCI 498, con 141.712 eventos de 24.918 incidentes. Una
mesa de servicio real no entrega un archivo: expone una API que crece en el tiempo, pagina, se cae,
limita la tasa de pedidos y a veces cambia de esquema. La vara de calidad de la ingesta pide
idempotencia, marca de agua y pruebas de fuente caída y de reproceso (spec, sección 9). Nada de eso
se puede probar leyendo un CSV completo de una vez.

## Decisión

Una API propia, en `api_itsm/` (FastAPI), sirve el log como lo haría una herramienta ITSM:

- **Reloj simulado.** Un evento existe solo si su `sys_updated_at` ya pasó para el reloj. El reloj
  arranca en `API_ITSM_RELOJ_INICIAL` o, si falta, en el último evento (log completo), y solo lo
  mueve `PUT /admin/reloj`. El simulador de T3 lo avanza día a día.
- **Contrato.** `GET /api/v1/eventos` filtra por `actualizado_desde` (inclusivo) y por `numeros`,
  pagina por cursor y devuelve las 36 columnas como texto, en el formato de la fuente.
  `GET /api/v1/reloj` informa la hora simulada y el último evento visible. `GET /salud` no pide
  clave y sirve al healthcheck.
- **Orden total y cursor.** Los eventos se ordenan por (`sys_updated_at`, `number`,
  `sys_mod_count`, posición en el CSV): hasta 420 eventos comparten un minuto y hay claves
  duplicadas. El cursor es opaco, lleva la última clave entregada, los filtros, el número de página
  y el reloj de la primera página. Así una recorrida completa ve el log como estaba al empezar,
  aunque el reloj se mueva en medio.
- **Seguridad.** Clave en `X-Api-Key`, comparada en tiempo constante. Sin `API_ITSM_KEY` la API no
  arranca. Las rutas de administración solo existen con `API_ITSM_ADMIN=1`.
- **Fallas inyectables** por `PUT /admin/fallas`: caída (503), error en la página n durante k
  intentos (500), límite de tasa con `Retry-After` (429), página parcial (menos eventos que el
  límite con un cursor válido), retraso de visibilidad de un subconjunto estable de incidentes
  (`crc32` del número) y cambio de esquema (`closed_code` pasa a `close_code`, el nombre de la ficha).
- **Memoria.** El CSV se carga una vez, con los textos repetidos internados (unos 50 MB en lugar de
  243 MB), y el ocultamiento de fechas del ADR 0005 se precalcula al cargar.

## Alternativas

| Alternativa | Por qué no |
|---|---|
| Leer el CSV directo desde la ingesta | No hay incremento, ni paginación, ni fallas: la ingesta incremental no se ejercita |
| Partir el CSV en archivos por día | Simula la llegada, pero no la paginación, la tasa, los errores HTTP ni los eventos tardíos |
| Un mock genérico (WireMock, Prism) desde un OpenAPI | Responde ejemplos fijos: no reproduce el reloj ni el estado de 141.712 eventos |
| Paginación por offset | Con eventos que entran mientras se pagina, el offset deja huecos o repite filas |

## Consecuencias

- La ingesta de T3 se prueba contra un servidor HTTP real, con las mismas fallas que una fuente
  en producción, y se puede reproducir en el CI con docker compose.
- La API es código propio que mantener y probar: 85 pruebas unitarias con un fixture sintético y 6
  sobre el CSV real.
- El reloj vive en memoria: un reinicio del contenedor lo devuelve al valor inicial. La ingesta no
  depende del reloj para ser idempotente, porque la deduplicación es por hash en RAW.
- Camino de crecimiento: para N fuentes, cada una tiene su cliente y el mismo contrato de esquema;
  esta API queda como el doble de pruebas del cliente.
