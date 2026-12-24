# Arquitectura

Cómo viaja un evento del log de la mesa de servicio hasta el tablero público, qué protege cada capa
y por dónde crece la solución. El qué y el porqué de cada pieza están en la [spec](spec.md) y en los
[ADR](adr/README.md); el detalle de cada columna, en el [diccionario de datos](diccionario-datos.md).

## Flujo de punta a punta

```mermaid
flowchart TB
    subgraph fuente["Fuente"]
        csv["UCI 498<br/>141.712 eventos, CSV"]
    end
    subgraph api["API simulada, FastAPI"]
        reloj["Reloj simulado<br/>oculta el futuro (H2)"]
        eventos["GET /api/v1/eventos<br/>paginación por cursor"]
    end
    subgraph ingesta["Ingesta (Python)"]
        lote["ejecutar_lote<br/>ventana, refresco, barrido"]
    end
    subgraph dw["SQL Server 2022 en Docker"]
        raw["raw<br/>36 columnas como texto<br/>hash de negocio"]
        silver["silver<br/>vistas tipadas<br/>sin cuarentena"]
        gold["gold<br/>estrella: 7 dimensiones, 2 hechos<br/>vistas de calidad"]
        ctrl["ctrl y cfg<br/>lotes, pasos, 16 reglas,<br/>cuarentena, cifras de control"]
    end
    subgraph bi["Power BI"]
        modelo["Modelo semántico<br/>import, TMDL en git"]
        informe["Informe de 6 páginas<br/>PBIR en git"]
        web["Publish to Web<br/>enlace público"]
    end
    csv -->|"descarga con sha256"| reloj
    reloj --> eventos
    eventos -->|"X-Api-Key, reintentos"| lote
    lote -->|"solo hashes nuevos"| raw
    raw --> silver
    silver -->|"PublicarGold en la<br/>transacción del lote"| gold
    ctrl -.->|"reglas sobre el<br/>estado candidato"| silver
    lote -.->|"auditoría"| ctrl
    gold --> modelo
    ctrl -->|"cifras de control"| modelo
    modelo --> informe
    informe -->|"snapshot"| web
```

La API existe para que la ingesta enfrente lo que enfrentaría con una herramienta ITSM real: un
reloj que avanza, paginación, límites de tasa, caídas y cambios de esquema que se pueden inyectar
([ADR 0003](adr/0003-api-simulada.md)). Cada evento solo muestra lo que ya había ocurrido a su fecha,
así que el pasado nunca conoce el futuro ([ADR 0005](adr/0005-api-oculta-el-futuro.md)).

## Un lote, paso a paso

Cada lote corre completo o no deja nada: RAW se escribe en una transacción después de extraer, y la
publicación de silver y la reconstrucción de gold van en otra, que la cifra de control puede revertir.

```mermaid
sequenceDiagram
    autonumber
    participant L as ejecutar_lote
    participant A as API ITSM
    participant R as raw
    participant Q as ctrl (reglas)
    participant G as gold
    L->>A: ventana desde la marca de agua menos 60 min
    L->>A: refresco de incidentes abiertos quietos más de 24 h
    L->>A: barrido de los últimos 7 días, cada 7 lotes
    A-->>L: eventos visibles al reloj
    L->>R: inserta solo los hashes de negocio nuevos
    L->>Q: EvaluarReglas sobre el estado candidato
    Q-->>R: GR01 y ES01 mandan eventos a cuarentena
    alt alguna regla FRENA
        Q-->>L: lote frenado, lo pendiente espera al siguiente
    else sin FRENA
        L->>G: PublicarLote y PublicarGold en una transacción
        G->>Q: CC01 cuadra la cifra de control entre capas
        alt CC01 descuadra
            Q-->>L: se revierte la publicación entera
        else CC01 en 0
            G-->>L: lote publicado, la marca de agua avanza
        end
    end
```

Reprocesar no duplica: el índice único sobre el hash de negocio descarta lo ya cargado y la marca
de agua solo avanza con un lote publicado ([ADR 0002](adr/0002-incremental-marca-refresco-barrido.md),
[ADR 0006](adr/0006-publicacion-por-lote.md)). La simulación diaria del log completo corre 357 lotes:
todos publican, RAW guarda los 141.712 eventos, 10 van a cuarentena y gold tiene 141.702.

## Capas

| Capa | Qué guarda | Qué protege | Dónde se define |
|---|---|---|---|
| `raw` | Los eventos tal como llegan, 36 columnas como texto, con lote de llegada y de publicación | Que releer no duplique (hash de negocio) y que nada se pierda | `dw/040_raw.sql` a `dw/065_raw_refresco.sql` |
| `silver` | Vistas tipadas sobre lo publicado y fuera de cuarentena, por evento y por incidente | Tipos, fechas y nombres de negocio en un solo lugar | `dw/080_silver.sql` |
| `gold` | Estrella con el grano de la spec y vistas de calidad para el reporte | Que el modelo lea siempre el último lote bueno | `dw/086_gold_modelo.sql` a `dw/088_gold_calidad.sql` |
| `ctrl` | Lotes, pasos, marca de agua, resultados de reglas y cuarentena | Que cada corrida quede auditada y se pueda explicar | `dw/030_ctrl_lote.sql`, `dw/050_ctrl_calidad.sql`, `dw/085_ctrl_reglas.sql`, `dw/089_ctrl_publicacion.sql` |
| `cfg` | Reglas, umbrales, parámetros, estados, periodo y cifras de control | Que un umbral se cambie con un commit, no en el código | `dw/020_cfg.sql`, `dw/090_semilla_cfg.sql` |

## Ingeniería alrededor del flujo

```mermaid
flowchart LR
    push["push o pull request"] --> estilo["estilo<br/>ruff, sqlfluff"]
    push --> unitarias["unitarias<br/>pytest sin base"]
    push --> integracion["integracion<br/>SQL Server en servicio,<br/>simulación y CC01"]
    push --> secretos["seguridad<br/>gitleaks"]
    estilo --> gate{"gate<br/>GO o NO-GO"}
    unitarias --> gate
    integracion --> gate
    secretos --> gate
    gate --> resumen["resumen del run"]
```

El job `gate` suma las capas que no necesitan base: cuadre del modelo contra la evidencia
versionada ([ADR 0014](adr/0014-cuadre-del-modelo-con-evidencia-y-huella.md)), validación del PBIR
contra sus esquemas y la documentación (este archivo incluido: enlaces y secciones). En local, el
mismo gate corre además los linters propios y el Best Practice Analyzer
([ADR 0007](adr/0007-linters-publicos-y-propios.md), [ADR 0015](adr/0015-bpa-en-el-gate-local.md)).

La simulación depende del nivel: semanal en el pase a producción y con paso de 30 días en cada pull
request que toca el pipeline; si no lo toca, `integracion` no corre
([ADR 0017](adr/0017-ci-por-niveles.md)).

## Decisiones por capa

| Capa | ADR |
|---|---|
| Entorno | [0008](adr/0008-sql-server-en-contenedor.md) SQL Server en contenedor, [0009](adr/0009-despliegue-dw-reejecutable.md) despliegue reejecutable |
| Fuente y API | [0003](adr/0003-api-simulada.md) API simulada, [0005](adr/0005-api-oculta-el-futuro.md) la API oculta el futuro |
| Ingesta | [0001](adr/0001-python-para-la-ingesta.md) Python, [0002](adr/0002-incremental-marca-refresco-barrido.md) incremental, [0006](adr/0006-publicacion-por-lote.md) publicación por lote |
| Calidad | [0010](adr/0010-reglas-sobre-estado-candidato.md) reglas sobre el estado candidato |
| Modelado | [0011](adr/0011-gold-en-la-transaccion-de-publicacion.md) gold en la transacción, [0012](adr/0012-gold-para-refresco-incremental.md) refresco incremental, [0014](adr/0014-cuadre-del-modelo-con-evidencia-y-huella.md) cuadre del modelo, [0016](adr/0016-gold-como-producto-de-datos.md) gold como producto de datos, [0020](adr/0020-espera-en-una-vista-de-gold.md) espera por grupo a cargo |
| Reporte | [0013](adr/0013-interruptor-de-modo-con-chrome-en-visuales.md) modo claro y oscuro, reemplazado por [0019](adr/0019-un-solo-modo-claro.md), [0015](adr/0015-bpa-en-el-gate-local.md) BPA, [0004](adr/0004-snapshot-en-import-para-publish-to-web.md) Publish to Web, [0018](adr/0018-un-solo-formato-de-cifras.md) un solo formato de cifras |
| Ingeniería | [0007](adr/0007-linters-publicos-y-propios.md) linters públicos y propios, [0017](adr/0017-ci-por-niveles.md) CI por niveles |

## Camino de crecimiento

Se documenta y no se construye: la versión de hoy es lo mínimo que funciona con una fuente.

| De | A | Qué cambia | Qué ya está listo |
|---|---|---|---|
| 1 fuente ITSM | N fuentes | Un cliente y un contrato de esquema por fuente | `ctrl.marca_agua` tiene una fila por fuente; el contrato y el hash ya son por columnas declaradas |
| Lotes a mano o por simulación | Orquestador (Airflow, Dagster, ADF) | Cada lote es una tarea con reintento | El lote es idempotente, sale con 0, 1 o 2 y bloquea un segundo lote en curso |
| SQL Server en Docker local | Azure SQL o Fabric | Servidor y credenciales | Todo se lee de `.env`; el despliegue es reejecutable y prueba que no cambió nada |
| Gold reconstruido en cada lote | Solo los incidentes tocados | Un segundo camino de carga | Se activa si la publicación pasa de 5 s en p95 ([ADR 0011](adr/0011-gold-en-la-transaccion-de-publicacion.md)) |
| Snapshot en import sin refresco | Refresco incremental programado | Gateway o capacidad en la nube | La política incremental sobre `Transicion` ya viaja con el modelo ([ADR 0012](adr/0012-gold-para-refresco-incremental.md)) |
| Mi área de trabajo y Publish to Web | Área de trabajo propia con acceso por cuenta | Licencia Pro o capacidad | El modelo no tiene RLS ni DirectQuery, que Publish to Web no admite ([ADR 0004](adr/0004-snapshot-en-import-para-publish-to-web.md)) |
