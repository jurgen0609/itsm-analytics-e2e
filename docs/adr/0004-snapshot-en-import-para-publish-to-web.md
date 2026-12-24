# ADR 0004: snapshot en import para Publish to Web

> **Nota (2026-12-24).** La decisión sigue vigente. Las pruebas de este ADR describen el reporte
> anterior al [rediseño del 2026-12-23](../../reporte/diseno/wireframe.md#rediseño-del-2026-12-23): cambiaron
> los nombres de página y los segmentadores, y salió el interruptor de modo
> ([ADR 0019](0019-un-solo-modo-claro.md)).

- Estado: aceptada
- Fecha: 2026-12-04
- Tramo: T7, paso 9 del [plan](../plan.md)

## Contexto

El reporte tiene que poder abrirse sin cuenta: es la pieza del portafolio que se muestra a quien no
tiene acceso al tenant. Publish to Web da un enlace anónimo, pero con condiciones
([documentación de Microsoft](https://learn.microsoft.com/en-us/power-bi/collaborate-share/service-publish-to-web),
leída el 2026-12-04):

- No admite DirectQuery, conexión en vivo, RLS ni modelos compartidos desde otra área de trabajo.
- El enlace guarda en caché los datos una hora; un refresco del modelo limpia esa caché.
- Cualquiera con el enlace ve el informe y puede llegar a todos los datos del modelo.
- La página no dice nada de bookmarks, de la política de refresco incremental ni de los visuales
  HTML Content y Deneb: el [plan](../plan.md) lo dejó como riesgo para probar en este paso.

Restricciones propias:

- La fuente es histórica (UCI 498, de 2016 a 2017) y el DW vive en un SQL Server en contenedor en la PC
  del autor (ADR 0008), sin gateway.
- El modelo es import con la política incremental del ADR 0012 sobre `Transicion`.
- La cuenta de prueba del tenant de desarrollo es administradora, pero tiene licencia gratuita: no
  puede crear un área de trabajo Pro sin aceptar una evaluación de 60 días.

Estado del tenant, revisado en el portal de administración el 2026-12-04: «Publicar en la web»
habilitado para toda la organización; «Permitir a los usuarios crear nuevos códigos para insertar»
apagado; «Bloqueo del acceso a través de una red de Internet pública» ya deshabilitado. El aviso
amarillo que pide deshabilitar ese bloqueo es texto fijo del ajuste: el interruptor de códigos
respondió sin tocar el bloqueo.

## Decisión

- **Snapshot en import, sin refresco.** Se publica el modelo tal como lo cargó Desktop (141.702
  transiciones y 24.918 incidentes) y el servicio no lo refresca: «Próxima actualización» queda en
  N/D. La política incremental del ADR 0012 viaja con el modelo y no se ejecuta.
- **Tenant:** se habilita «Permitir a los usuarios crear nuevos códigos para insertar», para toda la
  organización (decisión de Jurgen, 2026-12-04). El bloqueo de Internet pública no se toca.
- **Origen:** el informe «Observatorio de servicio TI» de «Mi área de trabajo» de la cuenta de prueba,
  publicado desde Desktop con el PBIP de `main` (aa6fcea). Al guardar antes de publicar, Desktop no
  cambió ningún archivo.
- **Un solo código para insertar, del informe completo**, que abre en Resumen y navega con el riel.
  Enlace: <https://app.powerbi.com/view?r=eyJrIjoiNTU5M2M2MTYtOWZmZC00OTIyLWJiMWEtNTY3OGRlNWQ5YWRiIiwidCI6IjcwMTVkNGQxLTA2YmMtNDg0MS04NmM3LTBhOWQxMmZiYTgyZiIsImMiOjR9>

## Alternativas

| Alternativa | Por qué no |
|---|---|
| Gateway con refresco programado | Obliga a tener la PC y el contenedor encendidos y expone el SQL Server local al servicio, sin beneficio: la fuente no cambia |
| Área de trabajo Pro propia del portafolio | La cuenta no tiene licencia Pro; con la evaluación de 60 días el enlace se cae al vencer |
| Plan B: capturas, GIF y video | Sin enlace en vivo no se puede filtrar ni ver tooltips. Las capturas se hacen igual en T8, como imagen del README |
| Un código por página o por visual | Más enlaces que mantener, y se pierden el riel y el interruptor de modo |

## Consecuencias

Validado el 2026-12-04 con Chrome sin sesión (perfil temporal), en español y en inglés:

| Caso | Resultado |
|---|---|
| Carga de Resumen en frío | en blanco en la primera captura y completo en la siguiente, unos 20 s después de abrir el enlace |
| Navegación por el riel a SLA, Flujo, Tiempo en espera y Calidad | cada página completa antes de 9 s |
| Backlog | todo a los 4 s menos el área diaria (`Backlog Area`), que aparece entre 4 y 17 s y se recalcula en cada visita |
| HTML Content y Deneb | se dibujan en las 6 páginas, en claro y en oscuro, con tooltips de Deneb |
| Interruptor de sol y luna | cambia el modo con un clic, y el modo se conserva al navegar: no se dispara la revisión del ADR 0013 |
| Overlay «¿Cómo leer?» | abre con sus marcadores y cierra con ✕ |
| Segmentadores, contador y «Limpiar» | Prioridad 1 - Critical filtra titulares, tarjetas y barras, el contador pasa a 2 filtros, y «Limpiar» vuelve a los valores por defecto sin cambiar el modo; la lista en oscuro sale con su fondo oscuro |
| Historia de Resumen | lleva a Backlog |
| Cifras | Resumen igual que en Desktop (24.437, 66,2 %, 6,7 h, 92,7 h, 1,0 %) y Calidad con las 7 cifras de control de la spec |
| Navegador en inglés | cifras, títulos, fechas y textos siguen en es-ES (`FORMAT` con `"es-ES"`, Deneb y la fecha de corte en dd/mm/yyyy); solo la interfaz de Power BI cambia: el segmentador sin selección dice «All» y el paginador «1 of 6» |

- **Todo lo que se publique en «Mi área de trabajo» sale al público.** El enlace sigue al informe:
  una publicación de prueba desde Desktop cambia lo que ve cualquiera, hasta una hora después por la
  caché. Desde ahora se publica ahí solo lo que está en `main`; una prueba en el servicio va con otro
  nombre de informe, que no tiene código para insertar.
- **El enlace vive lo que viva la cuenta de prueba y su informe.** Si la cuenta pierde el acceso o el
  informe se borra o se renombra en otra área, el código queda «No admitido» o deja de funcionar.
- **Los datos del modelo son públicos**, no solo lo que se ve. Antes de publicar se corrió el escaneo
  de la lista negra (0 coincidencias) y `gitleaks` (`no leaks found`) sobre el repo; el modelo solo
  tiene datos de UCI 498, con licencia CC BY 4.0.
- **Retirar el enlace:** en el servicio, Configuración y «Administrar códigos para insertar»; o, como
  administrador, «Códigos para insertar» en el portal. Borrar el código desactiva el enlace.
- **Carga pesada:** Microsoft deja de mostrar un informe con muchas consultas en poco tiempo. El área
  diaria de Backlog es la consulta más cara (de 8 a 17 s). Si el enlace se comparte en un sitio con
  tráfico, se revisa primero esa medida.
- Disparador de revisión: si la cuenta de prueba pasa a licencia Pro, el informe se mueve a un área
  de trabajo propia del portafolio, separada de las pruebas, y se genera un código nuevo.

## Seguimiento (2026-12-10)

La fila «Navegador en inglés» describe la publicación del 2026-12-04. Desde el ADR 0018 las cifras salen como
`1,237.6` y los meses en español de Perú, también sin depender del navegador.
