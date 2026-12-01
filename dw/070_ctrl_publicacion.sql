-- Propósito : publica un lote: lo pendiente de RAW pasa a publicado, la marca de agua sube al mayor
--             sys_updated_at publicado y el lote y su paso de publicación quedan cerrados.
-- Entradas  : raw.evento_incidente, ctrl.marca_agua, ctrl.lote y ctrl.paso; @IdLote, el lote en
--             curso; @NombreFuente, la fuente de la marca de agua.
-- Salidas   : las mismas tablas actualizadas; un resultado de una fila (FilasPublicadas, MarcaAgua).
-- Ejecución : EXEC ctrl.PublicarLote @IdLote, @NombreFuente; todo en una transacción. Falla si el
--             lote no está en curso.
CREATE OR ALTER PROCEDURE ctrl.PublicarLote
    @IdLote INT
    , @NombreFuente VARCHAR(50)
AS
BEGIN
    SET NOCOUNT ON;
    -- Si falla un paso, la transacción entera se revierte en vez de quedar a medias.
    SET XACT_ABORT ON;

    DECLARE @FilasPublicadas INT;
    DECLARE @MarcaPublicada DATETIME2(0);

    BEGIN TRY
        BEGIN TRANSACTION;

        UPDATE ctrl.lote
        SET
            Estado = 'publicado'
            , FechaFinUtc = SYSUTCDATETIME()
        WHERE
            IdLote = @IdLote
            AND Estado = 'en_curso';

        IF @@ROWCOUNT = 0
            BEGIN
                THROW 50001, N'No se pudo publicar el lote: no existe o no está en curso', 1;
            END;

        -- Lo pendiente incluye lo que dejó un lote frenado: se publica junto con lo nuevo.
        UPDATE raw.evento_incidente
        SET IdLotePublicacion = @IdLote
        WHERE IdLotePublicacion IS NULL;

        SET @FilasPublicadas = @@ROWCOUNT;

        SELECT @MarcaPublicada = MAX(TRY_CONVERT(DATETIME2(0), evi.sys_updated_at, 103))
        FROM raw.evento_incidente AS evi
        WHERE evi.IdLotePublicacion = @IdLote;

        -- La marca nunca retrocede: un evento atrasado que trae el refresco o el barrido es
        -- anterior a ella y no la mueve.
        IF @MarcaPublicada IS NOT NULL
            BEGIN
                MERGE ctrl.marca_agua AS dst
                USING (
                    SELECT
                        @NombreFuente AS NombreFuente
                        , @MarcaPublicada AS MarcaAgua
                        , @IdLote AS IdLote
                ) AS src
                    ON dst.NombreFuente = src.NombreFuente
                WHEN MATCHED AND src.MarcaAgua > dst.MarcaAgua
                    THEN UPDATE
                        SET
                            dst.MarcaAgua = src.MarcaAgua
                            , dst.IdLote = src.IdLote
                            , dst.FechaActualizacionUtc = SYSUTCDATETIME()
                WHEN NOT MATCHED BY TARGET
                    THEN INSERT (NombreFuente, MarcaAgua, IdLote)
                    VALUES (src.NombreFuente, src.MarcaAgua, src.IdLote);
            END;

        UPDATE ctrl.paso
        SET
            Estado = 'ok'
            , FechaFinUtc = SYSUTCDATETIME()
            , FilasLeidas = @FilasPublicadas
            , FilasEscritas = @FilasPublicadas
        WHERE
            IdLote = @IdLote
            AND NombrePaso = 'publicacion'
            AND Estado = 'en_curso';

        COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH;

    DECLARE @MarcaAgua DATETIME2(0);

    SELECT @MarcaAgua = mag.MarcaAgua
    FROM ctrl.marca_agua AS mag
    WHERE mag.NombreFuente = @NombreFuente;

    SELECT
        @FilasPublicadas AS FilasPublicadas
        , @MarcaAgua AS MarcaAgua;
END;
