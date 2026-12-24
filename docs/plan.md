# Plan P1: Observatorio de servicio TI

> **Nota (2026-12-24).** Este plan es el registro de la construcción y conserva su texto. El
> [rediseño del 2026-12-23](../reporte/diseno/wireframe.md#rediseño-del-2026-12-23) cambió las páginas y
> retiró del modelo las medidas sin uso, las tablas de segmentadores y tramos que dejaron de usarse, las
> de lotes y reglas, y el interruptor de modo. La relación inactiva de la fecha de cierre ya no existe:
> la única inactiva es la de resolución. Lo vigente está en el wireframe, en el
> [diccionario de datos](diccionario-datos.md) y en los `.tmdl` del modelo.

Estado: **aprobado** (2026-11-30). Construye lo que define [spec.md](spec.md) por tramos; cada
tramo cierra con su fila de la sección 9 de la spec y no se avanza sin cumplirla. Todo el código
se escribe desde cero para este repo.

## 1. Arquitectura

Flujo: CSV UCI 498, API ITSM simulada con reloj propio, ingesta en Python (lote, tres pasadas,
RAW versionada por hash), SQL Server 2022 (`raw`, `silver` en vistas, `gold` en estrella, más
`ctrl` y `cfg`), modelo semántico en import y reporte PBIP de 6 páginas. CI en GitHub Actions.

```
api_itsm/       API simulada (FastAPI) y su Dockerfile
ingesta/        cliente de la API, hash de negocio, lote, carga a RAW, CLI
dw/             DDL numerado por esquema (base, esquemas, ctrl, cfg, raw, silver, gold) y semillas
herramientas/   descargar_fuente, perfilar_fuente, desplegar_dw, simular_operacion, gate_qa
pruebas/        unitarias/, integracion/, datos/ (fixtures sintéticos hechos a mano)
reporte/        diseno/ (wireframe, tokens, tema.json, chrome SVG, prototipo HTML) y el PBIP
docs/           spec, plan, fuente, arquitectura, diccionario-datos, adr/, qa/
raíz            .github/workflows/ci.yml, docker-compose.yml, .env.example, .gitattributes,
                pyproject.toml, ruff.toml, .sqlfluff
```

## 2. Convenciones

- SQL: esquemas `raw`, `silver`, `gold`, `ctrl` y `cfg`. Tablas con los nombres de la spec
  (`gold.hecho_incidente`, `gold.dim_fecha`, `ctrl.lote`), columnas en PascalCase en español
  (`FechaApertura`, `CumpleSla`) y procedimientos `esquema.VerboObjeto`. RAW conserva los 36
  nombres de la fuente (regla CS01). La base `itsm_dw` declara su collation, igual a la del
  contenedor; no se usan tablas `#temporales` (o llevan `COLLATE DATABASE_DEFAULT`).
- Python 3.13, dependencias fijadas en `pyproject.toml` y configuración por `.env`
  (`API_ITSM_*`, `DWH_*`); solo se versiona `.env.example`. El driver ODBC se elige por `.env`.
- SQL Server 2022 corre en contenedor, publicado en el puerto 14330 del host para no chocar con
  una instancia local en el 1433.
- `.gitattributes` fija LF (`* text=auto eol=lf`) y marca los binarios.
- Cada tramo con código cierra con los linters en verde sobre lo tocado y un commit.

## 3. Tramos

Orden: T0 a T8. El CI (T6) va antes del reporte (T7) para proteger el pipeline antes de invertir
en visuales; la validación del reporte se suma al gate en T7.

### T0. Base del repo y entorno

- Entrega: `.gitattributes`, `.gitignore` ampliado, `pyproject.toml`, `ruff.toml`, `.sqlfluff`,
  `.env.example`, entorno virtual, `docker-compose.yml` (servicios `sqlserver` y `api`) y la
  sección de desarrollo del README. ADR 0008.
- Verifica: `git ls-files --eol` muestra todo en `i/lf`; ruff y sqlfluff leen la config del
  repo; `docker compose up -d sqlserver` responde `SELECT @@VERSION` por el puerto 14330.

### T1. API ITSM simulada

- `GET /api/v1/reloj`: hora simulada y último evento visible.
- `GET /api/v1/eventos?actualizado_desde=&numeros=&limite=&cursor=`: paginación por cursor sobre
  (`sys_updated_at`, `number`, `sys_mod_count`, posición en el log). `numeros` sirve al
  refresco de incidentes.
- Clave en el header `X-Api-Key` (401 sin ella). Administración (`PUT /admin/reloj`,
  `PUT /admin/fallas`) solo con `API_ITSM_ADMIN=1`, para pruebas y simulación.
- Reloj: un evento existe solo si `sys_updated_at <= reloj`. H2: `resolved_at` y `closed_at`
  salen como `?` si son posteriores al `sys_updated_at` del evento; `resolved_by` y
  `closed_code`, mientras lo sea la resolución (E5). Los valores conservan el formato de la
  fuente. `GET /salud` sin clave para el healthcheck.
- Dependencias del grupo `ejecucion` fijadas con al menos dos semanas en PyPI (fastapi 0.163.1,
  starlette 1.10.0, uvicorn 0.54.0); la imagen parte de `python:3.13.18-slim-trixie`.
- Fallas inyectables: caída (503), error en la página n (500), límite de tasa (429 con
  `Retry-After`), página parcial, retraso de visibilidad de un subconjunto determinista y cambio
  de esquema.
- Verifica: pytest con `TestClient` sobre fixtures sintéticos (reloj, H2, paginación sin huecos
  ni repetidos, cada falla) y una prueba sobre el CSV real: con el reloj al final, 141.712
  eventos y ninguna fecha posterior a su evento. ADR 0003 y 0005.

### T2. DW base

- `ctrl.lote`, `ctrl.paso`, `ctrl.marca_agua`, `ctrl.resultado_regla` y `ctrl.cuarentena`.
- `cfg.regla` con las 16 reglas de la sección 7 de la spec (capa, severidad, umbral de aviso y
  de freno) y `cfg.parametro` (solape, refresco, barrido).
- `raw.evento_incidente`: las 36 columnas como texto, `HashNegocio` (sha256 de las 36), `IdLote`
  de llegada, `IdLotePublicacion` e índice único por hash.
- `herramientas/desplegar_dw.py` aplica el DDL en orden y es reejecutable; compara la huella del
  catálogo y de las semillas de `cfg` antes y después (`--exigir-sin-cambios`).
- Verifica: dos despliegues seguidos sin error ni cambios; sqlfluff en verde. ADR 0009.

### T3. Ingesta (cierra la fila Ingesta)

- Cada lote abre `ctrl.lote` y audita cada paso en `ctrl.paso`:
  1. ventana: desde la marca de agua menos el solape (inicial: 60 minutos);
  2. refresco de no terminales: incidentes cuyo último estado cargado no es `Closed` y que
     llevan más de N horas sin eventos, por grupos de `numeros` y con tope por corrida;
  3. barrido de respaldo cada K lotes sobre los últimos D días;
  4. carga RAW: contrato de esquema (CS01) e `INSERT` solo de hashes nuevos;
  5. calidad (T4);
  6. publicación: sin regla FRENA, gold se reconstruye, los lotes pendientes quedan publicados y
     la marca de agua avanza al mayor `sys_updated_at` publicado.
- Reintentos con espera exponencial ante 5xx y 429. Si se agotan, el lote queda `fallido` y la
  marca de agua no avanza.
- Publicación por lote: RAW es solo de agregado y silver lee solo filas publicadas. Un lote con
  FRENA deja sus filas pendientes; el siguiente las reevalúa junto con las nuevas, y gold sigue
  en el último lote bueno.
- `herramientas/simular_operacion.py --desde --hasta --paso` mueve el reloj y corre un lote por
  paso: diario en local, semanal en el CI.
- Verifica: API caída a mitad de lote (lote fallido, marca intacta, reintento sin duplicados);
  reproceso de una ventana ya publicada (0 filas nuevas en RAW, silver y gold); retraso de
  visibilidad (lo recupera el refresco o el barrido); cambio de esquema (CS01 frena).
  ADR 0001, 0002 y 0006.

### T4. Silver y calidad (cierra la fila Calidad, salvo la página, que llega en T7)

- `silver.evento`: tipado (`?` a NULL, fechas con `TRY_CONVERT` estilo 103, a confirmar con
  CS02; booleanos) y sin filas en cuarentena. `silver.incidente`: último evento y fecha de
  resolución derivada (H4 con la enmienda E2 de la spec).
- `ctrl.EvaluarReglas @IdLote` evalúa `cfg.regla` sobre lo pendiente. GR01 conserva la fila de
  mayor `sys_updated_at` (empate por hash) y manda las sobrantes a cuarentena; ES01 manda los
  estados fuera de dominio.
- CA01 se mide aquí; FR01 y VO01 se calibran con la simulación diaria. Los resultados se anotan
  en la spec.
- Verifica, con la carga completa: 10 filas en cuarentena (5 de GR01 y 5 de ES01); CS02, PR01 y
  FE01 en 0; RE01 en 13; RE02 en 1.543; RA01 contra la sección 11 del perfil. Cada regla tiene
  una prueba con un fixture sintético que la dispara.
- Construido el 2026-12-01: `dw/080_silver.sql` (funciones en línea y vistas), `dw/085_ctrl_reglas.sql`
  (`ctrl.EvaluarReglas`), dominios `cfg.estado` y `cfg.matriz_prioridad`, paso `calidad` en
  `ingesta/lote.py`. Umbrales calibrados y enmienda E6 en la spec. ADR 0010.

### T5. Gold y cifra de control (cierra la fila Modelado en el DW)

- Dimensiones de la sección 5 de la spec, con los miembros "Sin grupo" y "Sin ubicación";
  `dim_fecha` marca el período representativo (D4) y `dim_estado` trae su clase.
- `gold.hecho_incidente` y `gold.hecho_transicion` con el grano de la sección 4. Las horas en
  cola, trabajo y espera salen de los intervalos entre eventos, cortados en la fecha de
  resolución y con el primer intervalo recortado a 0 (enmienda E1).
- Vistas `gold.vw_calidad_*` sobre `ctrl` para la página de Calidad.
- `gold.PublicarGold` reconstruye todo en una transacción. Camino de crecimiento: reconstruir
  solo los incidentes tocados.
- CC01 (enmienda E4): por lote, cuadre entre capas; con el log completo, las 9 cifras de la
  sección 8.
- Verifica: prueba de integración con las 9 cifras exactas y una corrida diaria completa sin
  FRENA.
- Construido el 2026-12-01: `dw/086_gold_modelo.sql` (7 dimensiones y 2 hechos con FK),
  `dw/087_gold_publicar.sql` (`gold.PublicarGold`), `dw/088_gold_calidad.sql` (3 vistas
  `vw_calidad_*`), `dw/089_ctrl_publicacion.sql` (`ctrl.MedirCifraControl` y la compuerta CC01 en
  `ctrl.PublicarLote`, que pasa de `070` a `089` para quedar después de gold), `cfg.cifra_control`
  y `cfg.periodo`. Enmienda E7 en la spec. ADR 0011.

### T6. CI y gate QA (cierra la fila Ingeniería para el pipeline)

- `.github/workflows/ci.yml` con `permissions: contents: read` y acciones fijadas:
  - estilo: ruff (check y format), sqlfluff con la config del repo y, desde T7, el JSON del PBIR
    contra sus `$schema` públicos;
  - unitarias: pytest sin base de datos;
  - integración: SQL Server 2022 por `docker run` con contraseña aleatoria enmascarada, la API
    por docker compose, la fuente con caché por sha256, despliegue del DW, simulación semanal,
    pruebas de integración y cifra de control;
  - secretos: gitleaks.
- `herramientas/gate_qa.py` da un veredicto GO o NO-GO por capas: estilo, unitarias,
  integración, reglas FRENA, cifra de control, reporte, seguridad y documentación. En el CI va al
  resumen del job. En local suma los linters propios del autor (verificar.py y pbir-lint, que no
  se publican) y deja el resultado en `docs/qa/`.
- Verifica: CI en verde y gate GO. ADR 0007.
- Construido el 2026-12-01: `herramientas/gate_qa.py` (9 capas, `--capa` y `--modo ci` por job,
  `--consolidar` en el job `gate`; las capas con almacén recrean `itsm_dw_gate`) y sus consultas
  `herramientas/sql/gate_*.sql`; `.github/workflows/ci.yml` con 5 jobs y la acción compuesta
  `.github/actions/preparar-entorno`. Ajustes al plan: SQL Server y la API por
  `docker compose up --wait` (misma definición que en local, en vez de `docker run`); gitleaks
  como binario fijado por sha256; `httpx2` reemplaza a `httpx` en todo el proyecto, porque el
  `TestClient` de starlette 1.10 hereda de `httpx2.Client` cuando está instalado. ADR 0007.

### T7. Modelo semántico y reporte (cierra la fila Dashboard UI/UX)

1. Wireframe de las 6 páginas a partir de la sección 3: Resumen; SLA y resolución; Backlog;
   Flujo; Tiempo en espera; Calidad de datos.
2. Design system propio: tokens, `tema.json`, chrome SVG (cabecera, filtros y pie) y grilla de
   12 px en 1920x1080, con identidad neutra.
3. Prototipo HTML con el chrome y cifras reales de gold, validado antes de construir el PBIP.
4. PBIP (PBIR y TMDL) en import, con parámetros `Servidor` y `Base`. Fechas por rol: apertura
   activa; resolución y cierre inactivas, con `USERELATIONSHIP`. Una copia de `dim_grupo` hace de
   origen en la matriz de traspasos (K8). Política de refresco del ADR 0012: `hecho_transicion`
   incremental por `FechaEvento` (archivo de 12 años, refresco de 14 días, sin detectar cambios);
   `hecho_incidente` y dimensiones, completo. Comprobar que el filtro de `RangeStart` y `RangeEnd`
   se pliega a SQL (Ver consulta nativa).
   **Modelo hecho (2026-12-01)** en `reporte/pbip/`, generado con pbi-toolkit desde
   `reporte/modelo/spec-pbip.json` y `columnas.json`: 15 tablas de gold y `cfg` (con `GrupoOrigen` y
   las vistas `gold.vw_calidad_*`), 18 relaciones, y las calculadas `FechaCorte`, `Periodo` y `Modo`.
   El refresco carga lo mismo que gold (141.702 transiciones, 24.918 incidentes) y la consulta de
   `Transicion` llega a SQL Server con el `WHERE` de `FechaEvento`, leído en `sys.dm_exec_query_stats`.
   La capa `reporte` del gate valida el PBIP contra sus `$schema` y `propios` corre `pbir-lint`
   (`GATE_PBIR_LINT_RUTA`). El BPA (194 hallazgos: descripciones, columnas redundantes de las vistas,
   relaciones inactivas sin medida todavía) queda para el paso 8.
   **Chrome por modo y controles hechos (2026-12-02):** el chrome de cada modo como visual de imagen,
   el interruptor de sol y luna con dos bookmarks que alternan las 6 páginas sin navegar, el riel con
   navegación de página, "Limpiar" por página, el contador de filtros activos y el tema con fondo
   `panel`, borde `bordePanel` y radio de 12 px. Medidas de la carpeta Diseño. ADR 0013.
5. Medidas base reutilizadas y ordenadas por carpetas (K1 a K11), backlog a una fecha (K5 y K6)
   y títulos dinámicos.
   **Medidas hechas (2026-12-02)**, con el pitch aprobado (https://claude.ai/artifact/HqEoS9NyfiSSRx8RBC1ox1):
   65 medidas en `Medidas.tmdl`, en las carpetas `Parámetros`, `Base\<tema>` (Periodo, Volumen, SLA,
   Tiempos, Backlog, Flujo, Espera, Calidad) y `Titular <Página>`, y la tabla calculada
   `TramoAntiguedad` (K6). Cada medida base aplica D4 por su fecha de rol: apertura (volumen, K7),
   resolución con `USERELATIONSHIP` (SLA, tiempos, K9, K10) o evento (K8, RA01). El backlog (K5) se
   reconstruye a la fecha D: el día del eje en una serie diaria, o la fecha de corte. Los 6 titulares y
   sus contextos reproducen el texto del prototipo firmado. `LA Cuadre Cifras De Control` compara las
   7 cifras del reporte con `cfg.cifra_control` (CC01), y el paso 7 la reutiliza. Verificado por ADOMD
   contra Desktop: todas las cifras de `prototipo/datos.json` cuadran en D4 y en todo el registro (las
   de la sección 8, exactas), y también el backlog al 15/3, 30/4 y 31/5, la antigüedad, el pico (1.901
   el 16/03/2016) y el SLA por mes. Los textos usan `FORMAT` con `"es-ES"`. En la PC del autor salen
   con los separadores invertidos por su región personalizada de Windows (pbi-toolkit#19); en el
   servicio, estándar. `pbir-lint` con 0 errores y gate GO en las capas estilo, reporte, propios y
   documentación. Los títulos de cada gráfico van al paso 6, con su visual.
6. HTML Content y Deneb alimentados por medidas, overlays "¿Cómo leer?", aviso de D4 fuera del
   período representativo y advertencia de D1 (la meta de SLA de la fuente no es pública).
   Se construye una página por commit: primero la base y Resumen, después p2 a p6 con el mismo patrón.
   - **Base y Resumen: hechos (2026-12-02).** Registro de HTML Content y Deneb en `report.json`, tabla
     calculada `BaldeSla` (semanas de lunes a domingo recortadas a D4 y meses del registro), 56 medidas
     (colores CO por modo, avisos D1 y D4, tarjetas, curva, fuera de SLA, historias, titular, pie,
     contador y ayuda) y 28 visuales en p1. Patrón de panel: cabecera HTML con "qué es", "qué dice el
     dato" e insignias, y el Deneb encima con solo las marcas; tooltip nativo de Deneb con campos;
     colores del modo en el dataset del spec. Overlay "¿Cómo leer?" con los bookmarks
     `ComoLeerAbrirP1` y `ComoLeerCerrarP1`. Verificado: cifras y textos por ADOMD contra
     `prototipo/datos.json` en D4 y todo el registro, el spec compilado en Node, capturas en Desktop
     y validación en el servicio (separadores es-ES, overlay con ✕ y clic en el fondo, interruptor en
     vivo, tooltip, insignias D4, Limpiar, navegación de las historias y "Ver SLA"). En el servicio se
     corrigieron el tooltip "Resueltos" (pbi-toolkit#24) y la fecha de corte de p3, que salía
     `5/31/2016` con `Short Date` y ahora va con `dd/mm/yyyy` (pbi-toolkit#25).
   - **p2 SLA y resolución: hecha (2026-12-02).** Tabla calculada `TramoHoras` (15 tramos de horas en
     escala base 2, desde 15 minutos), 21 medidas (prioridad, histograma, tendencia, matriz del top 10
     de grupos, cabeceras, titular y ayuda) y 19 visuales nuevos en p2, con el mismo patrón de panel
     de Resumen; `p2_txt_filtros` pasa al contador HTML. Overlay con los bookmarks `ComoLeerAbrirP2` y
     `ComoLeerCerrarP2`. Verificado: cifras por ADOMD contra `prototipo/datos.json` en D4 y todo el
     registro (4 prioridades, 15 tramos, mediana y p90 por mes, 38 celdas de la matriz y su orden),
     specs compilados en Node en claro y oscuro, captura en Desktop, `pbir-lint` con 0 errores, gate
     GO y pruebas funcionales en el servicio sobre p2 y Resumen (tooltips de los 4 gráficos,
     overlay con ✕ y fondo, capas, modo oscuro, insignia D4 con "Todo el registro", Limpiar y
     navegación).
   - **p3 Backlog: hecha (2026-12-02).** 20 medidas (área del backlog diario, tarjetas al corte,
     barras partidas por antigüedad del top 10 de grupos, aviso D4 del corte, titular y ayuda) y 17
     visuales nuevos en p3, con el patrón de panel de Resumen; `p3_txt_filtros` pasa al contador HTML.
     Overlay con los bookmarks `ComoLeerAbrirP3` y `ComoLeerCerrarP3`. `Fecha Pico Backlog` arma la
     serie diaria en una sola consulta y `Pico Backlog` lee el backlog de ese día: bajaron de 8 y 17 s a
     0,15 s cada una, y las medidas HTML que las usan, de 25 s a 0,25 s (también la historia de Backlog
     en Resumen). El titular y las frases de los paneles concuerdan en singular y plural, y el tope del
     eje es un múltiplo par de la potencia de 10 del máximo. Verificado: cifras por ADOMD contra
     `prototipo/datos.json` (357 días día por día, máximo y cierre de 13 meses, 40 celdas del top 10 y su
     orden, pico en 10 contextos de prioridad y canal igual al cálculo anterior, corte fuera de D4),
     specs compilados en Node en claro y oscuro, `pbir-lint` con 0 errores, gate GO y pruebas
     funcionales en el servicio (tooltips de los 2 gráficos, overlay con ✕ y fondo, capas, modo oscuro,
     corte al 31/12/2016 con insignias D4, segmentadores de prioridad y grupo, Limpiar y navegación).
     Aparte: la serie diaria del área (`Backlog Area`) tarda 9 s en Desktop y ~20 s en el servicio.
   - **p4 Flujo: hecha (2026-12-02).** `Traspasos` e `Incidentes Con Vuelta Desde Resuelto` llevan
     los filtros de `Incidente` a `Transicion` con `TREATAS` por número de incidente, así que
     Prioridad, Canal y Categoría filtran los traspasos (también la historia de Flujo en Resumen); sin
     filtro, las cifras no cambian. Grupo filtra el grupo que recibe y se dice en la cabecera y en el
     overlay. 9 medidas nuevas (cabecera del Sankey, tarjetas K7 y K9 con RA01, cabecera del mapa de
     calor, colores, 2 parámetros y ayuda), titular y contexto reescritos, y 16 visuales nuevos en p4
     con el patrón de panel de Resumen: un Sankey de las 10 rutas más frecuentes y una matriz de los 10
     grupos con más movimiento más "Otros", los dos sobre un solo dataset de pares origen y destino;
     `p4_txt_filtros` pasa al contador HTML. Overlay con los bookmarks `ComoLeerAbrirP4` y
     `ComoLeerCerrarP4`. Verificado: cifras por ADOMD contra `prototipo/datos.json` en D4 y todo el
     registro (total, el que más recibe, 10 rutas y su orden, rebote, celdas de la matriz, K7, K9 y
     RA01), Prioridad 1 - Critical contra SQL de gold, medidas en frío con 158 ms como máximo, specs
     compilados en Node en claro y oscuro, `pbir-lint` con 0 errores, gate GO y pruebas funcionales en
     el servicio (tooltips de cintas, nodos y celdas, overlay con ✕ y fondo, capas, modo oscuro,
     "Todo el registro" con insignias D4, Prioridad, Grupo, Limpiar, navegación y la historia de Flujo
     en Resumen con Prioridad y Canal). En el servicio se corrigió el tooltip de la celda, que no salía
     sobre el número (pbi-toolkit#30); el `nativeQueryRef` repetido de las dos columnas de grupo
     rompía la consulta de los Deneb (pbi-toolkit#29).
   - **p5 Tiempo en espera: hecha (2026-12-02).** 10 medidas nuevas (paneles HTML de anatomía,
     pesas y grupos, titular, ayuda, insignias H7 corta y larga, explicación H7, colores y el
     parámetro de 10 grupos visibles) y estado vacío en `LA Titular Espera` y `LA Contexto Espera`.
     16 visuales nuevos en p5 con el patrón de panel: barra apilada de las 4 clases de estado
     (anatomía), pesas de trabajo contra espera por prioridad y barras del % en espera de los 10 grupos
     con más horas a resolución, todos con tooltip en una zona transparente encima; `p5_txt_filtros`
     pasa al contador HTML. Overlay con los bookmarks `ComoLeerAbrirP5` y `ComoLeerCerrarP5` (H7 con
     el 37,2 % de la fuente, D4 en dd/mm/yyyy, sin D1 porque la página no muestra SLA). Verificado:
     70 cifras por ADOMD contra `prototipo/datos.json` en D4 y todo el registro (4 clases, MTTR,
     mediana, 4 prioridades, 10 grupos y su orden), textos en singular, plural y vacío, medidas en frío
     con 255 ms como máximo, specs en Node en claro y oscuro, `pbir-lint` con 0 errores, gate GO y
     pruebas funcionales en el servicio (tooltips sobre marca y rótulo, overlay con ✕ y fondo, en claro
     y oscuro, capas, modo oscuro, "Todo el registro" con la insignia D4, Prioridad, Grupo, Limpiar,
     riel e historia de Espera en Resumen). En el servicio se corrigió el rótulo izquierdo de las pesas,
     que pisaba el nombre de la fila con un valor cerca de 0 % (Group 10, High): ahora va fuera si
     cabe, entre los puntos si no, y después del otro rótulo como último recurso.
   - **p6 Calidad de datos: hecha (2026-12-02).** 19 medidas nuevas y 3 reescritas (`LA Cuadre` lee
     `Valor Cifra De Control`; titular y contexto con singular y plural). 15 visuales nuevos en p6 con
     el patrón de panel: mosaicos de las 16 reglas por capa y calendario de lotes por día (Deneb), y
     paneles HTML de reglas, cifras de control con la cuarentena y calendario; `p6_txt_filtros` pasa
     al contador HTML. Overlay con los bookmarks `ComoLeerAbrirP6` y `ComoLeerCerrarP6`. Verificado:
     cifras por ADOMD en frío con 0 diferencias contra `prototipo/datos.json` (16 reglas, 357 días,
     mediana 3, 26 días con borde, 7 de 7 cifras, cuarentena 10; FR01 sola: 6 días), specs compilados
     en Node (20 casos), `pbir-lint` con 0 errores, captura en claro y oscuro, gate GO y pruebas
     funcionales en el servicio (tooltips de mosaico y de día, overlay con ✕ y fondo en claro y
     oscuro, capas, modo oscuro, Capa, Severidad y Regla sobre mosaicos y calendario, Limpiar, riel
     y estado por defecto).
   - **Pendientes:** en Resumen, con Prioridad
     1 - Critical en D4, la tarjeta de tasa de reapertura muestra "s/d %" (la unidad queda después de
     "s/d") y la historia de la curva de SLA conserva la plantilla de la ola ("se hundió a 5,0 % con la
     ola de tickets"), que con tan pocos resueltos por semana no describe el dato.
7. Cuadre: consultas DAX sobre el modelo contra la sección 8.
   **Hecho (2026-12-03)**, con el pitch aprobado (https://claude.ai/artifact/2nJMQZHJb1TersUTCrtVjK).
   `herramientas/cuadrar_modelo.ps1` corre `herramientas/dax/cuadre_seccion8.dax` por ADOMD contra
   Desktop, con las medidas del reporte, todo el registro y sin filtros. `herramientas/cuadre_modelo.py`
   escribe la evidencia en `docs/qa/cuadre-modelo.json`, con la huella del TMDL. Las 9 cifras que el
   modelo puede calcular cuadran sin tolerancia, a la precisión de la spec: 141.702 transiciones,
   24.918 incidentes, 24.905 resueltos, 15.803 con `made_sla`, 63,4 % (K1: 15.790 / 24.905), mediana
   16,08 h, promedio 167,28 h, 275 reabiertos y 23.414 reasignaciones. Además, `cfg.cifra_control`
   importada coincide con la spec. «Eventos en RAW» no aplica y la cuadra CC01. La capa `cuadre_modelo`
   del gate, en local y en el CI, reevalúa la evidencia contra la spec y el TMDL del momento; un cambio
   al TMDL sin medir de nuevo da NO-GO. ADR 0014.
8. pbir-lint limpio, Best Practice Analyzer y contraste AA; pbir-lint entra al gate.
   **Hecho (2026-12-03)**, con el pitch aprobado (https://claude.ai/artifact/7tyUiV75vWx5TravMyiHqw).
   - pbir-lint: de 13 avisos T4 a 0 errores y 0 avisos. Las 144 medidas de soporte (`CO`, `HTML`,
     `LA` y `PA`) van ocultas, y T4 dejó de revisar las ocultas, como decía su documentación
     (pbi-toolkit#32). Mientras ese arreglo no se publique, `GATE_PBIR_LINT_RUTA` apunta al clon de
     `sistema/`. La lista de campos muestra solo las 65 medidas base.
   - BPA: de 555 hallazgos a 0 efectivos. Se corrigen 345 y se aceptan 210, cada uno con su anotación
     `BestPracticeAnalyzer_IgnoreRules` en el TMDL y su motivo en `docs/qa/bpa.md`. Al ocultar
     apareció «Remove unnecessary measures» con 72 medidas: 2 no las usaba nadie y salen; las 70 que
     usan los visuales las cruza la capa nueva `bpa` del gate local con el JSON del reporte. En el CI
     no aplica. ADR 0015.
   - Contraste: los 54 pares cumplen AA. Dos pruebas nuevas en `test_diseno.py`, que corren también
     en el CI: los 36 colores del PBIP son tokens, salvo el transparente y la sombra; y
     `docs/qa/contraste.md` está al día. El reporte suma la cobertura y los límites de la medición.
   - Cuadre: las 9 cifras siguen exactas con el modelo nuevo, con la huella nueva en
     `docs/qa/cuadre-modelo.json`.
   - Ajuste al paso 4: sale el rol de cierre del modelo (la relación inactiva de
     `Incidente[IdFechaCierre]`, que ninguna medida activaba, con su columna) y la relación inactiva
     de `Transicion[IdEstadoAnterior]`, cuya columna se queda porque la usa una medida. Quedan 16
     relaciones. En gold, `hecho_incidente` conserva `IdFechaCierre`: el modelo la quita en M.
   - Desplegable en oscuro, **arreglado (2026-12-03)**: la lista de los segmentadores salía con el
     fondo blanco que pinta Power BI y la tinta clara del modo oscuro. Los 21 segmentadores
     visibles llevan ahora `items.background` con la medida `CO Filtro Caja` (token `filtroCaja`,
     igual al relleno del chip), sin selector, como su `fontColor` (ADR 0013). Medido por píxel en
     Desktop: fondo `#11151B` en oscuro y `#FFFFFF` en claro, la caja cerrada sin pisar el borde
     del chip, y Prioridad sin el cambio reproducía el defecto. El par `tinta` sobre `filtroCaja`
     ya lo cubre `docs/qa/contraste.md`. Las 9 cifras del cuadre siguen exactas.
     **Validado en el servicio (2026-12-04)**, publicado en «Mi área de trabajo» de la cuenta de
     prueba: con cada lista abierta, el color dominante salió `#FFFFFF` en claro y `#11151B` en
     oscuro en los 21 segmentadores visibles de las 6 páginas (42 de 42, entre 78,8 % y 95,7 % de
     los píxeles de la lista; el resto es texto y casillas). Al publicar, Guardar no cambió ningún
     archivo. Observación para el juicio de UX: en oscuro, la caja cerrada lleva el contorno de 1 px
     que pinta Power BI, `#949598`; en claro casi no se ve. `contraste.md` ya lo deja fuera de la
     medición. El servicio quedó con los valores predeterminados restablecidos, en claro.
   - Tema base contra `reportThemeSchema`, **hecho (2026-12-04)**. El tema del PBIP y sus orígenes
     `reporte/diseno/tema-claro.json` y `tema-oscuro.json` cumplen el esquema 2.160 (el de Desktop
     instalado) y el 2.159, sin ninguna diferencia. El esquema acepta `visualStyles["*"]` con un
     comodín sin tipos: un `radius` de texto pasa. Por eso `generar_tema_pbi.py` escribe ahora
     `$schema` en los dos temas, y la capa `reporte` del gate valida cada tema dos veces: tal cual y
     con el bloque `"*"` copiado en cada tipo de visual del reporte (`tipar_temas`), donde el esquema
     sí tipa cada propiedad. Con un `radius` de texto, la validación tipada frena en `slicer`,
     `actionButton` e `image`. Desktop abrió el PBIP con el tema nuevo, y al guardar conservó
     `$schema`. La capa pasa de 253 a 256 archivos y 12 esquemas.
9. Publicación con Publish to Web sobre un snapshot en import. Plan B: capturas, GIF y video.
   ADR 0004.
   **Hecho (2026-12-04)**, con el pitch aprobado (https://claude.ai/artifact/PWr7nqb1FiRF5onfqz1J9u).
   Enlace público: <https://app.powerbi.com/view?r=eyJrIjoiNTU5M2M2MTYtOWZmZC00OTIyLWJiMWEtNTY3OGRlNWQ5YWRiIiwidCI6IjcwMTVkNGQxLTA2YmMtNDg0MS04NmM3LTBhOWQxMmZiYTgyZiIsImMiOjR9>.
   - Tenant: se habilitó «Permitir a los usuarios crear nuevos códigos para insertar». El «Bloqueo del
     acceso a través de una red de Internet pública» ya estaba deshabilitado; el aviso que lo pide es
     texto fijo del ajuste.
   - Origen: «Mi área de trabajo» de la cuenta de prueba, porque su licencia gratuita no crea un área
     Pro. Publicado desde Desktop con el PBIP de aa6fcea; guardar no cambió archivos. Sin refresco
     programado: el servicio conserva el snapshot de Desktop.
   - Antes de crear el código: lista negra con 0 coincidencias y `gitleaks` sin hallazgos.
   - Validado con Chrome sin sesión, en español y en inglés: las 6 páginas con HTML Content y Deneb en
     claro y oscuro, el modo se conserva al navegar, overlay, tooltips, Prioridad, contador, Limpiar,
     historia de Resumen, y las cifras de Resumen y de Calidad iguales a Desktop y a la spec. Las páginas
     cargan antes de 9 s salvo el área diaria de Backlog (de 8 a 17 s). En inglés solo cambian los
     textos propios de Power BI («All», «1 of 6»). ADR 0004.

### T8. Documentación (cierra la fila Documentación)

- README como caso de negocio (inglés principal, resumen en español), con la atribución CC BY 4.0
  y un quickstart con docker compose.
- `docs/arquitectura.md` con diagrama Mermaid y `docs/diccionario-datos.md` (fuente y gold).
- ADR completos.
- Checklist de publicación segura antes de abrir el repo.

**Hecho (2026-12-04)**, con el pitch aprobado (https://claude.ai/artifact/89DqkuHzVMZWZHx1XBu7cu):

- README como caso de negocio: problema, enlace público y captura, preguntas por página, hallazgos del
  reporte, cómo está construido, ingeniería, quickstart, fuente con CC BY 4.0 y resumen en español.
  Los 11 pasos de desarrollo pasan sin cambios de fondo a `docs/development.md`.
- `docs/arquitectura.md`: flujo de punta a punta, secuencia de un lote y CI en Mermaid (renderizados sin
  error en Chrome headless), capas, decisiones por capa y camino de crecimiento.
- `docs/diccionario-datos.md`: las 36 columnas de la fuente con su linaje, las 9 tablas y 3 vistas de
  gold, las tablas de `cfg` que lee el modelo y el mapa de K1 a K11 a sus medidas.
  `pruebas/integracion/test_diccionario.py` lo compara en los dos sentidos con `INFORMATION_SCHEMA` de
  un DW recién desplegado.
- `docs/adr/README.md`: índice de los 15 ADR; el ADR 0013 suma su seguimiento.
- La capa `documentacion` del gate exige además la arquitectura y el diccionario, que el índice nombre
  cada ADR y que todo enlace relativo de los Markdown versionados llegue a algo versionado.
- Capturas de Resumen, Flujo y Calidad en oscuro, tomadas del enlace público en el asiento.
- Checklist de publicación segura con evidencia en `docs/qa/publicacion.md`: lista negra en 0 sobre
  el árbol y toda la historia, `gitleaks` sin hallazgos en la historia.

**Seguimiento (2026-12-10).** Las cifras del reporte pasan a `1,237.6` y los meses a español de Perú, en lugar de
`es-ES` (ADR 0018). Las menciones de `es-ES` en este tramo describen el reporte de su fecha.

## 4. ADR previstos

En `docs/adr/`, con contexto, decisión, alternativas y consecuencias. Cada uno se escribe en el
tramo donde se toma la decisión.

| # | Decisión | Tramo |
|---|---|---|
| 0001 | Python y no C# para la ingesta | T3 |
| 0002 | Incremental: marca de agua con solape, refresco de no terminales y barrido | T3 |
| 0003 | API simulada en vez de leer el CSV directo | T1 |
| 0004 | Snapshot en import para Publish to Web | T7 |
| 0005 | La API oculta fechas futuras según la fecha del evento (H2) | T1 |
| 0006 | Publicación por lote: FRENA retiene lo pendiente y gold queda en el último lote bueno | T3 |
| 0007 | Linters: config pública en el repo y linters propios en el gate local | T6 |
| 0008 | SQL Server 2022 en contenedor para desarrollo y CI | T0 |
| 0009 | Despliegue del DW con scripts reejecutables y huella del catálogo | T2 |
| 0010 | Reglas de calidad en SQL sobre el estado candidato, con silver en funciones en línea | T4 |
| 0011 | Gold reconstruido en la transacción de publicación, con CC01 como compuerta | T5 |
| 0012 | Gold preparado para el refresco incremental de Power BI | ajuste a T5 |
| 0013 | Interruptor de modo claro y oscuro con el chrome en visuales de imagen | T7 |
| 0014 | Cuadre del modelo con evidencia versionada y huella del TMDL | T7 |
| 0015 | Best Practice Analyzer en el gate local, con excepciones declaradas en el modelo | T7 |

## 5. Prerrequisitos

| Prerrequisito | Lo necesita | Sin él se puede avanzar |
|---|---|---|
| Docker Desktop | T0 en adelante (base de datos) | T1 completo; en T3, cliente, hash y marca de agua con pruebas unitarias; el DDL de T2 escrito y lintado, sin desplegar |
| gitleaks | primer push | todo el trabajo local |
| Publish to Web habilitado en el tenant | T7, paso 9 | todo el reporte |

## 6. Riesgos

| Riesgo | Mitigación |
|---|---|
| FR01 contra el reloj: en el tramo disperso (H8) pasan días sin eventos y la regla frenaría sin que haya falla | Cerrado en T4: la simulación diaria da como máximo 57,1 h, por debajo del freno de 72 h; se mantiene contra el reloj |
| VO01 avisa en fines de semana y en el tramo disperso | Cerrado en T4: caída sobre 80 % y piso de referencia de 100 eventos (E6) |
| Reconstruir gold en unos 360 lotes diarios | Medido en T5: publicación con p95 de 3,99 s y simulación diaria de 30,9 minutos. Se mantiene la reconstrucción completa; si el p95 pasa de 5 s, se reconstruyen solo los incidentes tocados (ADR 0011) |
| `TRY_CONVERT` estilo 103 con día o mes de un dígito y hora | Cerrado en T4: CS02 da 0 fallas sobre los 141.712 eventos |
| HTML Content y Deneb en Publish to Web | Cerrado en T7, paso 9: se dibujan en las 6 páginas, con tooltips, bookmarks e interruptor de modo (ADR 0004) |
| Power BI Desktop reescribe los fines de línea del PBIP | `.gitattributes` y revisar `git diff` tras el primer guardado |
