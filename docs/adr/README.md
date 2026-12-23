# Registro de decisiones de arquitectura (ADR)

Cada decisión que cambia cómo se construye el proyecto queda en un ADR con contexto, decisión,
alternativas descartadas y consecuencias. Se escribe en el tramo del [plan](../plan.md) donde se
toma. La decisión no se reescribe: si cambia, se agrega un ADR nuevo que la reemplaza; lo que pasó
después con sus consecuencias se anota al final como seguimiento. La capa
`documentacion` del gate comprueba que cada ADR tenga sus 4 secciones y figure en este índice.

Dónde actúa cada uno en el flujo: [arquitectura](../arquitectura.md#decisiones-por-capa).

| ADR | Decisión | Tramo | Fecha | Estado |
|---|---|---|---|---|
| [0001](0001-python-para-la-ingesta.md) | Python y no C# para la ingesta | T3 | 2026-11-30 | aceptada |
| [0002](0002-incremental-marca-refresco-barrido.md) | Incremental con marca de agua y solape, refresco de no terminales y barrido | T3 | 2026-11-30 | aceptada |
| [0003](0003-api-simulada.md) | API ITSM simulada en vez de leer el CSV directo | T1 | 2026-11-30 | aceptada |
| [0004](0004-snapshot-en-import-para-publish-to-web.md) | Snapshot en import para Publish to Web | T7 | 2026-12-04 | aceptada |
| [0005](0005-api-oculta-el-futuro.md) | La API oculta lo que todavía no ocurrió en cada evento | T1 | 2026-11-30 | aceptada |
| [0006](0006-publicacion-por-lote.md) | Publicación por lote: FRENA retiene lo pendiente y gold queda en el último lote bueno | T3 | 2026-11-30 | aceptada |
| [0007](0007-linters-publicos-y-propios.md) | Linters públicos en el repo y linters propios en el gate local | T6 | 2026-12-01 | aceptada |
| [0008](0008-sql-server-en-contenedor.md) | SQL Server 2022 en contenedor para desarrollo y CI | T0 | 2026-11-30 | aceptada |
| [0009](0009-despliegue-dw-reejecutable.md) | Despliegue del DW con scripts reejecutables y huella del catálogo | T2 | 2026-11-30 | aceptada |
| [0010](0010-reglas-sobre-estado-candidato.md) | Reglas de calidad en SQL sobre el estado candidato, con silver en funciones en línea | T4 | 2026-12-01 | aceptada |
| [0011](0011-gold-en-la-transaccion-de-publicacion.md) | Gold reconstruido en la transacción de publicación, con CC01 como compuerta | T5 | 2026-12-01 | aceptada |
| [0012](0012-gold-para-refresco-incremental.md) | Gold preparado para el refresco incremental de Power BI | ajuste a T5 | 2026-12-01 | aceptada |
| [0013](0013-interruptor-de-modo-con-chrome-en-visuales.md) | Interruptor de modo claro y oscuro con el chrome en visuales de imagen | T7 | 2026-12-02 | reemplazada por 0019 |
| [0014](0014-cuadre-del-modelo-con-evidencia-y-huella.md) | Cuadre del modelo con evidencia versionada y huella del TMDL | T7 | 2026-12-03 | aceptada |
| [0015](0015-bpa-en-el-gate-local.md) | Best Practice Analyzer en el gate local, con excepciones declaradas en el modelo | T7 | 2026-12-03 | aceptada |
| [0016](0016-gold-como-producto-de-datos.md) | Gold como producto de datos versionado, en Parquet con manifiesto | posterior a T7 | 2026-12-07 | aceptada |
| [0017](0017-ci-por-niveles.md) | CI por niveles: lo crucial en cada pull request y la suite completa en el pase a producción | posterior a T7 | 2026-12-07 | aceptada |
| [0018](0018-un-solo-formato-de-cifras.md) | Un solo formato de cifras para cualquier lector: `1,237.6` y meses en español de Perú | posterior a T7 | 2026-12-10 | aceptada |
| [0019](0019-un-solo-modo-claro.md) | Un solo modo, claro | rediseño | 2026-12-23 | aceptada |
| [0020](0020-espera-en-una-vista-de-gold.md) | La espera por grupo a cargo sale de una vista de gold | rediseño | 2026-12-23 | aceptada |
