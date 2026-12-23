# ADR 0013: interruptor de modo claro y oscuro con el chrome en visuales de imagen

- Estado: reemplazada por [0019](0019-un-solo-modo-claro.md), que rige cuando se reconstruya el reporte
- Fecha: 2026-12-02
- Tramo: T7, paso 4 del [plan](../plan.md), parte B

## Contexto

El design system tiene dos paletas, clara y oscura, y el prototipo firmado las alterna con un
interruptor de sol y luna en la cabecera ([rediseno.md](../../reporte/diseno/rediseno.md), decisión 1).
Cada página tiene su chrome SVG por modo (cabecera, riel, chips de filtro y pie) en
`reporte/diseno/chrome/<modo>/svg/`. Restricciones de Power BI:

- Un informe tiene un solo tema activo y el lector no lo puede cambiar.
- Un bookmark no cambia la imagen de fondo de la página: guarda el estado de los visuales y los
  filtros, no el formato de la página.
- El modo tiene que mantenerse al navegar entre las 6 páginas.

Medido el 2026-12-02 en Power BI Desktop 2.160, con capturas del Bridge y el modo oscuro como estado
inicial (los colores se leyeron por píxel):

| Caso | Resultado |
|---|---|
| Texto de los ítems de un segmentador con color por medida, sin selector | `#E8ECF1` exacto, el valor de la medida |
| El mismo color con el selector `dataViewWildcard` que pide la regla R1 de `pbir-lint` | `#59616E`, el color por defecto: la medida se ignora |
| Texto de un botón con color por medida, selector `{ "id": "default" }` | `#9AA3B0` exacto |
| El mismo botón con `dataViewWildcard` en el selector | el texto no se dibuja |
| Fondo de los ítems de un segmentador (`items.background`) con color por medida, sin selector (medido el 2026-12-03) | la lista desplegable sale con el valor de la medida, `#11151B` en oscuro y `#FFFFFF` en claro; sin él, Power BI la pinta blanca en los dos modos |

Además, ningún tono de texto pasa AA (4,5) sobre los dos fondos de chip, `#FFFFFF` y `#11151B`: haría
falta una luminancia de 0,183 o menos contra el blanco y de 0,208 o más contra el oscuro.

## Decisión

- **Chrome:** por página, dos visuales de imagen a 1920x1080 en el fondo (`FON Chrome claro` en
  z 0 y `FON Chrome oscuro` en z 1), con los SVG registrados en `RegisteredResources`, `padding` en
  0 y ajuste "Rellenar": con el relleno por defecto, la imagen se encogía y los íconos del riel no
  caían bajo sus botones (pbi-toolkit#17). Llevan además "Mantener el orden de las capas"
  (`keepLayerOrder`): sin él, un clic en una zona vacía del lienzo trae el chrome al frente y tapa
  los controles, en el servicio y en Desktop (pbi-toolkit#18). La página queda sin imagen de fondo.
  Abre en claro: el oscuro va con `isHidden`.
- **Interruptor:** en `huecoCabecera`, dos botones superpuestos, cada uno con un SVG completo como
  relleno (`reporte/diseno/controles/interruptor-<modo>.svg`, perilla sobre el modo activo). El
  visible lleva al otro modo.
- **Modo:** la tabla desconectada `Modo` y, en cada página, su segmentador motor fuera del lienzo
  (x = -400, sin `isHidden`), sincronizado entre páginas por `syncGroup` y con "Claro" por defecto.
  `PA Modo` lee la selección y las medidas `CO` dan el color de cada modo (carpeta Diseño).
- **Que el modo se mantenga al navegar:** dos bookmarks, `ModoClaro` y `ModoOscuro`, con las 6
  páginas en `sections`, `suppressActiveSection` (no navegan), `applyOnlyToTargetVisuals` y los 30
  visuales de destino explícitos: en cada página, los dos chrome, los dos botones del interruptor y
  el segmentador motor. El riel navega con botones transparentes de navegación de página sobre sus
  íconos.
- **"Limpiar":** un bookmark por página que lleva solo sus segmentadores al valor con que abre la
  página: Período a "Marzo a mayo de 2016" (D4), Fecha de corte al 31/05/2016 y el resto a "Todas".
  No toca `Modo`. Período y Fecha de corte pasan a selección única con ese valor por defecto.
- **Contador:** un HTML Content con `HTML Contador Filtros` ("Sin filtros", "1 filtro activo", "N
  filtros activos"), que cuenta los segmentadores filtrados con `ISFILTERED`. Período y Fecha de
  corte cuentan siempre que tengan valor, como en el prototipo. Nació como botón con el texto de
  una medida `LA`; pasó a HTML Content con cada página del paso 6 de T7.
- **Color por modo:** el tema base es el claro, con fondo `panel`, borde `bordePanel` y radio de
  12 px para todos los visuales (`herramientas/generar_tema_pbi.py`; en oscuro el borde es
  transparente y el tema toma el color del panel). El color que cambia con el modo va por medida
  `CO`, también en el texto de los segmentadores, sin `dataViewWildcard`.

## Alternativas

| Alternativa | Por qué no |
|---|---|
| Imagen de fondo de la página alternada por bookmark | Un bookmark no guarda ni aplica el formato de la página |
| Un tema por modo | Solo hay un tema activo y el lector no puede cambiarlo |
| Un tono de texto que pase AA en los dos modos | No existe para los fondos de chip (ver Contexto) |
| Duplicar cada segmentador por modo, sincronizados | Dobla los segmentadores y los bookmarks de "Limpiar"; el color por medida ya funciona |
| Color por medida con `dataViewWildcard`, como pide R1 | Medido: la medida se ignora. pbi-toolkit#14 corrige la regla |
| Un bookmark por página y modo que navega, con el riel por medida según `Modo` | Doce bookmarks y el riel atado a ellos. Es el camino si la validación muestra que un bookmark no aplica las páginas que no están activas |
| Botones del riel por modo, generados por script | Último recurso del mismo caso: dobla los botones del riel |

## Consecuencias

- Validado a mano en Desktop el 2026-12-02: el interruptor alterna el modo, las 6 páginas abren en
  el modo elegido al navegar por el riel, y "Limpiar" devuelve los segmentadores de la página a su
  valor por defecto sin cambiar el modo.
- Validado en la vista de lectura del servicio el 2026-12-02, publicado en "Mi área de trabajo": el
  interruptor alterna el modo con un clic, el riel navega conservándolo y un clic en el lienzo vacío
  ya no tapa nada, en los dos modos. El servicio muestra la fecha de corte con el idioma del
  navegador (`5/31/2016`), no con la cultura del modelo; se revisa en el paso 6.
- El valor por defecto de Período y de Fecha de corte vive en dos lugares: el filtro del
  segmentador (que no puede leer una medida) y `PA Periodo Por Defecto` y `PA Fecha Corte Por
  Defecto`, que usa `CO Limpiar`. Cambiar uno obliga a cambiar el otro.
- Los colores de las medidas `CO` repiten los de `tokens.json`. Un cambio de token obliga a
  cambiarlos; `medir_contraste` no los ve.
- Si se guarda en Desktop con un bookmark aplicado, el estado por defecto cambia: Desktop persiste
  la visibilidad y la selección de `Modo` de ese momento. Tras probar el interruptor se cierra sin
  guardar, o se vuelve a dejar el reporte en claro antes de guardar.
- En oscuro, los visuales de contenido muestran el fondo del tema claro hasta que cada uno tome su
  fondo por medida (paso 6). El contador no tiene la píldora del prototipo: un botón no compone
  número y texto con fondos distintos; va con HTML Content en el paso 6. El recuadro del desplegable
  de los segmentadores toma el color del texto; se pule con los chips en el paso 6.
- Disparador de revisión: si Publish to Web (paso 9) no conserva el modo al navegar, se pasa a la
  alternativa de un bookmark por página y modo.
- Seguimiento: el modo oscuro de los visuales de cada página, el contador en HTML Content y la fecha
  de corte en `dd/mm/yyyy` se resolvieron en el paso 6. En Publish to Web el modo se conserva al navegar,
  así que el disparador no se activó ([ADR 0004](0004-snapshot-en-import-para-publish-to-web.md)).
