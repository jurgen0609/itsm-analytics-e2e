-- Propósito : crea la capa silver: el log tipado y un resumen por incidente con la fecha de
--             resolución derivada (hallazgo H4 con la enmienda E2 de la spec).
-- Entradas  : raw.evento_incidente y ctrl.cuarentena.
-- Salidas   : silver.LeerEventos y silver.LeerIncidentes, funciones en línea; las vistas
--             silver.evento, una fila por evento publicado fuera de cuarentena, y
--             silver.incidente, una fila por incidente con al menos un evento de silver.evento.
-- Ejecución : lo aplica herramientas/desplegar_dw.py; reejecutable (CREATE OR ALTER).

-- @IncluirPendientes = 1 suma lo que todavía no se publicó: es el estado candidato que evalúa
-- ctrl.EvaluarReglas antes de publicar. Las vistas pasan 0 y muestran solo lo publicado (ADR 0006).
-- El faltante de la fuente llega como ? y pasa a NULL; las fechas usan el estilo 103 (d/m/aaaa).
CREATE OR ALTER FUNCTION silver.LeerEventos(@IncluirPendientes BIT)
RETURNS TABLE
AS
RETURN
SELECT
    evi.IdEvento
    , evi.IdLote
    , evi.IdLotePublicacion
    , evi.HashNegocio
    , evi.number AS NumeroIncidente
    , evi.incident_state AS NombreEstado
    , CAST(CASE evi.active WHEN N'true' THEN 1 WHEN N'false' THEN 0 END AS BIT) AS EsActivo
    , CAST(CASE evi.made_sla WHEN N'true' THEN 1 WHEN N'false' THEN 0 END AS BIT) AS CumpleSla
    , CAST(
        CASE evi.knowledge WHEN N'true' THEN 1 WHEN N'false' THEN 0 END AS BIT
    ) AS TieneConocimiento
    , CAST(
        CASE evi.u_priority_confirmation WHEN N'true' THEN 1 WHEN N'false' THEN 0 END AS BIT
    ) AS EsPrioridadConfirmada
    , TRY_CONVERT(INT, evi.sys_mod_count) AS NumeroModificacion
    , TRY_CONVERT(INT, evi.reassignment_count) AS CantidadReasignaciones
    , TRY_CONVERT(INT, evi.reopen_count) AS CantidadReaperturas
    , NULLIF(evi.caller_id, N'?') AS Solicitante
    , NULLIF(evi.opened_by, N'?') AS AbiertoPor
    , TRY_CONVERT(DATETIME2(0), NULLIF(evi.opened_at, N'?'), 103) AS FechaApertura
    , NULLIF(evi.sys_created_by, N'?') AS CreadoPor
    , TRY_CONVERT(DATETIME2(0), NULLIF(evi.sys_created_at, N'?'), 103) AS FechaCreacion
    , NULLIF(evi.sys_updated_by, N'?') AS ActualizadoPor
    , TRY_CONVERT(DATETIME2(0), NULLIF(evi.sys_updated_at, N'?'), 103) AS FechaActualizacion
    , NULLIF(evi.contact_type, N'?') AS Canal
    , NULLIF(evi.location, N'?') AS Ubicacion
    , NULLIF(evi.category, N'?') AS Categoria
    , NULLIF(evi.subcategory, N'?') AS Subcategoria
    , NULLIF(evi.u_symptom, N'?') AS Sintoma
    , NULLIF(evi.impact, N'?') AS Impacto
    , NULLIF(evi.urgency, N'?') AS Urgencia
    , NULLIF(evi.priority, N'?') AS Prioridad
    , NULLIF(evi.assignment_group, N'?') AS GrupoAsignacion
    , NULLIF(evi.assigned_to, N'?') AS AsignadoA
    , NULLIF(evi.notify, N'?') AS Notificacion
    , NULLIF(evi.vendor, N'?') AS Proveedor
    , NULLIF(evi.closed_code, N'?') AS CodigoCierre
    , NULLIF(evi.resolved_by, N'?') AS ResueltoPor
    , TRY_CONVERT(DATETIME2(0), NULLIF(evi.resolved_at, N'?'), 103) AS FechaResolucionFuente
    , TRY_CONVERT(DATETIME2(0), NULLIF(evi.closed_at, N'?'), 103) AS FechaCierre
-- problem_id, rfc, caused_by y cmdb_ci vienen vacíos en más del 98 % de los eventos: quedan en RAW.
FROM raw.evento_incidente AS evi
WHERE
    (@IncluirPendientes = 1 OR evi.IdLotePublicacion IS NOT NULL)
    AND NOT EXISTS (
        SELECT 1
        FROM ctrl.cuarentena AS cua
        WHERE cua.IdEvento = evi.IdEvento
    );
GO

-- El último evento ordena como raw.ListarIncidentesARefrescar: fecha, sys_mod_count e IdEvento.
-- La resolución del log solo vale si el último estado es Resolved o Closed: un incidente
-- reabierto tiene un Resolved en el log y sigue abierto (enmienda E2).
CREATE OR ALTER FUNCTION silver.LeerIncidentes(@IncluirPendientes BIT)
RETURNS TABLE
AS
RETURN
WITH EventosOrdenados AS (
    SELECT
        evt.IdEvento
        , evt.NumeroIncidente
        , evt.NombreEstado
        , evt.EsActivo
        , evt.CantidadReasignaciones
        , evt.CantidadReaperturas
        , evt.CumpleSla
        , evt.FechaApertura
        , evt.FechaActualizacion
        , evt.Canal
        , evt.Ubicacion
        , evt.Categoria
        , evt.Subcategoria
        , evt.Impacto
        , evt.Urgencia
        , evt.Prioridad
        , evt.GrupoAsignacion
        , evt.CodigoCierre
        , evt.ResueltoPor
        , evt.FechaResolucionFuente
        , evt.FechaCierre
        , ROW_NUMBER() OVER (
            PARTITION BY evt.NumeroIncidente
            ORDER BY
                evt.FechaActualizacion DESC
                , evt.NumeroModificacion DESC
                , evt.IdEvento DESC
        ) AS OrdenReciente
        , MIN(evt.FechaActualizacion) OVER (
            PARTITION BY evt.NumeroIncidente
        ) AS FechaPrimerEvento
        , MAX(IIF(evt.NombreEstado = N'Resolved', evt.FechaActualizacion, NULL)) OVER (
            PARTITION BY evt.NumeroIncidente
        ) AS FechaUltimoResuelto
        , COUNT(*) OVER (PARTITION BY evt.NumeroIncidente) AS CantidadEventos
    FROM silver.LeerEventos(@IncluirPendientes) AS evt
)

, UltimoEvento AS (
    SELECT
        evo.IdEvento
        , evo.NumeroIncidente
        , evo.NombreEstado
        , evo.EsActivo
        , evo.CantidadReasignaciones
        , evo.CantidadReaperturas
        , evo.CumpleSla
        , evo.FechaApertura
        , evo.FechaActualizacion
        , evo.Canal
        , evo.Ubicacion
        , evo.Categoria
        , evo.Subcategoria
        , evo.Impacto
        , evo.Urgencia
        , evo.Prioridad
        , evo.GrupoAsignacion
        , evo.CodigoCierre
        , evo.ResueltoPor
        , evo.FechaResolucionFuente
        , evo.FechaCierre
        , evo.FechaPrimerEvento
        , evo.CantidadEventos
        , IIF(
            evo.NombreEstado IN (N'Resolved', N'Closed'), evo.FechaUltimoResuelto, NULL
        ) AS FechaResolucionLog
    FROM EventosOrdenados AS evo
    WHERE evo.OrdenReciente = 1
)

SELECT
    ult.NumeroIncidente
    , ult.IdEvento AS IdEventoUltimo
    , ult.NombreEstado
    , ult.EsActivo
    , ult.FechaApertura
    , ult.FechaPrimerEvento
    , ult.FechaActualizacion AS FechaUltimoEvento
    , ult.FechaResolucionFuente
    , ult.FechaCierre
    , ult.CumpleSla
    , ult.CantidadReaperturas
    , ult.CantidadReasignaciones
    , ult.Prioridad
    , ult.Impacto
    , ult.Urgencia
    , ult.Categoria
    , ult.Subcategoria
    , ult.GrupoAsignacion
    , ult.Ubicacion
    , ult.Canal
    , ult.CodigoCierre
    , ult.ResueltoPor
    , ult.CantidadEventos
    , COALESCE(ult.FechaResolucionFuente, ult.FechaResolucionLog) AS FechaResolucion
    , CASE
        WHEN ult.FechaResolucionFuente IS NOT NULL THEN 'fuente'
        WHEN ult.FechaResolucionLog IS NOT NULL THEN 'log'
        ELSE 'ninguno'
    END AS OrigenResolucion
FROM UltimoEvento AS ult;
GO

CREATE OR ALTER VIEW silver.evento
AS
SELECT
    evt.IdEvento
    , evt.IdLote
    , evt.IdLotePublicacion
    , evt.HashNegocio
    , evt.NumeroIncidente
    , evt.NumeroModificacion
    , evt.NombreEstado
    , evt.EsActivo
    , evt.CantidadReasignaciones
    , evt.CantidadReaperturas
    , evt.CumpleSla
    , evt.Solicitante
    , evt.AbiertoPor
    , evt.FechaApertura
    , evt.CreadoPor
    , evt.FechaCreacion
    , evt.ActualizadoPor
    , evt.FechaActualizacion
    , evt.Canal
    , evt.Ubicacion
    , evt.Categoria
    , evt.Subcategoria
    , evt.Sintoma
    , evt.Impacto
    , evt.Urgencia
    , evt.Prioridad
    , evt.GrupoAsignacion
    , evt.AsignadoA
    , evt.TieneConocimiento
    , evt.EsPrioridadConfirmada
    , evt.Notificacion
    , evt.Proveedor
    , evt.CodigoCierre
    , evt.ResueltoPor
    , evt.FechaResolucionFuente
    , evt.FechaCierre
FROM silver.LeerEventos(0) AS evt;
GO

CREATE OR ALTER VIEW silver.incidente
AS
SELECT
    inc.NumeroIncidente
    , inc.IdEventoUltimo
    , inc.NombreEstado
    , inc.EsActivo
    , inc.FechaApertura
    , inc.FechaPrimerEvento
    , inc.FechaUltimoEvento
    , inc.FechaResolucionFuente
    , inc.FechaResolucion
    , inc.OrigenResolucion
    , inc.FechaCierre
    , inc.CumpleSla
    , inc.CantidadReaperturas
    , inc.CantidadReasignaciones
    , inc.Prioridad
    , inc.Impacto
    , inc.Urgencia
    , inc.Categoria
    , inc.Subcategoria
    , inc.GrupoAsignacion
    , inc.Ubicacion
    , inc.Canal
    , inc.CodigoCierre
    , inc.ResueltoPor
    , inc.CantidadEventos
FROM silver.LeerIncidentes(0) AS inc;
