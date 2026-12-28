-- Propósito : pasa a raw.evento_incidente solo los eventos del lote cuyo hash todavía no existe y
--             cuenta cuántos aportó cada pasada de la extracción.
-- Entradas  : raw.evento_incidente_entrada, llena por la ingesta; @IdLote, el lote en curso.
-- Salidas   : raw.evento_incidente, una fila por hash nuevo; un resultado con una fila por pasada
--             (Origen, FilasNuevas). La entrada del lote queda vacía.
-- Ejecución : EXEC raw.CargarEventosNuevos @IdLote; reejecutable: un hash que ya está no se
--             vuelve a insertar.
CREATE OR ALTER PROCEDURE raw.CargarEventosNuevos
    @IdLote INT
AS
BEGIN
    SET NOCOUNT ON;
    -- Si falla un paso, la transacción entera se revierte en vez de quedar a medias.
    SET XACT_ABORT ON;

    DECLARE @NuevasPorOrigen TABLE (
        Origen VARCHAR(10) NOT NULL
        , FilasNuevas INT NOT NULL
    );

    BEGIN TRY
        BEGIN TRANSACTION;

        -- La cuenta va antes del INSERT: después, todo hash ya existe y lo nuevo no se distingue.
        INSERT INTO @NuevasPorOrigen (Origen, FilasNuevas)
        SELECT
            ent.Origen
            , COUNT(*) AS FilasNuevas
        FROM raw.evento_incidente_entrada AS ent
        WHERE
            ent.IdLote = @IdLote
            AND NOT EXISTS (
                SELECT 1
                FROM raw.evento_incidente AS evi
                WHERE evi.HashNegocio = ent.HashNegocio
            )
        GROUP BY ent.Origen;

        INSERT INTO raw.evento_incidente (
            number, incident_state, active, reassignment_count, reopen_count, sys_mod_count
            , made_sla, caller_id, opened_by, opened_at, sys_created_by, sys_created_at
            , sys_updated_by, sys_updated_at, contact_type, location, category, subcategory
            , u_symptom, cmdb_ci, impact, urgency, priority, assignment_group, assigned_to
            , knowledge, u_priority_confirmation, notify, problem_id, rfc, vendor, caused_by
            , closed_code, resolved_by, resolved_at, closed_at, HashNegocio, IdLote
        )
        SELECT
            ent.number
            , ent.incident_state
            , ent.active
            , ent.reassignment_count
            , ent.reopen_count
            , ent.sys_mod_count
            , ent.made_sla
            , ent.caller_id
            , ent.opened_by
            , ent.opened_at
            , ent.sys_created_by
            , ent.sys_created_at
            , ent.sys_updated_by
            , ent.sys_updated_at
            , ent.contact_type
            , ent.location
            , ent.category
            , ent.subcategory
            , ent.u_symptom
            , ent.cmdb_ci
            , ent.impact
            , ent.urgency
            , ent.priority
            , ent.assignment_group
            , ent.assigned_to
            , ent.knowledge
            , ent.u_priority_confirmation
            , ent.notify
            , ent.problem_id
            , ent.rfc
            , ent.vendor
            , ent.caused_by
            , ent.closed_code
            , ent.resolved_by
            , ent.resolved_at
            , ent.closed_at
            , ent.HashNegocio
            , ent.IdLote
        FROM raw.evento_incidente_entrada AS ent
        WHERE
            ent.IdLote = @IdLote
            AND NOT EXISTS (
                SELECT 1
                FROM raw.evento_incidente AS evi
                WHERE evi.HashNegocio = ent.HashNegocio
            );

        DELETE FROM raw.evento_incidente_entrada
        WHERE IdLote = @IdLote;

        COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH;

    SELECT
        npo.Origen
        , npo.FilasNuevas
    FROM @NuevasPorOrigen AS npo;
END;
