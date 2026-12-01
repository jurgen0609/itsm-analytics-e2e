-- Propósito : publica un lote con la cifra de control como compuerta: mide el cuadre entre capas
--             (regla CC01) y publica lo pendiente, la marca de agua y la estrella de gold juntos,
--             o nada.
-- Entradas  : raw.evento_incidente, ctrl.cuarentena, ctrl.lote, ctrl.paso, ctrl.marca_agua,
--             cfg.regla, cfg.cifra_control, silver.incidente y las tablas de gold.
-- Salidas   : ctrl.MedirCifraControl y ctrl.PublicarLote, procedimientos.
-- Ejecución : lo aplica herramientas/desplegar_dw.py; reejecutable (CREATE OR ALTER). Va después
--             de gold porque ctrl.PublicarLote llama a gold.PublicarGold.

-- Propósito : mide la regla CC01: el cuadre entre capas de cada lote y, cuando el reloj de la API
--             llegó al final del log, las cifras de la sección 8 de la spec (enmienda E4).
-- Entradas  : raw.evento_incidente, ctrl.cuarentena, ctrl.lote, cfg.cifra_control,
--             silver.incidente, gold.hecho_incidente y gold.hecho_transicion; @IdLote, el lote
--             que publica.
-- Salidas   : @Valor, la cantidad de cuadres con diferencia; @Detalle, esos cuadres con el valor
--             medido y el esperado, o el total de cuadres sin diferencia.
-- Ejecución : la llama ctrl.PublicarLote dentro de su transacción, después de gold.PublicarGold;
--             solo lectura.
CREATE OR ALTER PROCEDURE ctrl.MedirCifraControl
    @IdLote INT
    , @Valor INT OUTPUT
    , @Detalle NVARCHAR(4000) OUTPUT
AS
BEGIN
    SET NOCOUNT ON;

    DECLARE @RelojApi DATETIME2(0);
    DECLARE @EventosRaw INT;
    DECLARE @EventosPublicadosFueraDeCuarentena INT;
    DECLARE @IncidentesSilver INT;
    DECLARE @EventosTransicion INT;
    DECLARE @Incidentes INT;
    DECLARE @IncidentesResueltos INT;
    DECLARE @IncidentesEnSla INT;
    DECLARE @IncidentesReabiertos INT;
    DECLARE @SumaReasignaciones INT;
    DECLARE @SumaEventosIncidente INT;
    DECLARE @PromedioHoras DECIMAL(18, 4);
    DECLARE @MedianaHoras DECIMAL(18, 4);

    -- La tabla en memoria declara la collation de la base: si no, toma la de tempdb.
    DECLARE @Cuadre TABLE (
        CodigoCifra VARCHAR(40) COLLATE DATABASE_DEFAULT NOT NULL PRIMARY KEY
        , ValorMedido DECIMAL(18, 4) NULL
        , ValorEsperado DECIMAL(18, 4) NOT NULL
    );

    SELECT @RelojApi = lot.RelojApi
    FROM ctrl.lote AS lot
    WHERE lot.IdLote = @IdLote;

    SELECT @EventosRaw = COUNT(*)
    FROM raw.evento_incidente;

    SELECT @EventosPublicadosFueraDeCuarentena = COUNT(*)
    FROM raw.evento_incidente AS evi
    WHERE
        evi.IdLotePublicacion IS NOT NULL
        AND NOT EXISTS (
            SELECT 1
            FROM ctrl.cuarentena AS cua
            WHERE cua.IdEvento = evi.IdEvento
        );

    SELECT @IncidentesSilver = COUNT(*)
    FROM silver.incidente;

    SELECT @EventosTransicion = COUNT(*)
    FROM gold.hecho_transicion;

    SELECT
        @Incidentes = COUNT(*)
        , @IncidentesResueltos = COUNT(hin.FechaResolucion)
        , @IncidentesEnSla = COALESCE(SUM(IIF(hin.CumpleSla = 1, 1, 0)), 0)
        , @IncidentesReabiertos = COALESCE(SUM(IIF(hin.CantidadReaperturas > 0, 1, 0)), 0)
        , @SumaReasignaciones = COALESCE(SUM(hin.CantidadReasignaciones), 0)
        , @SumaEventosIncidente = COALESCE(SUM(hin.CantidadEventos), 0)
        , @PromedioHoras = AVG(hin.HorasAResolucion)
    FROM gold.hecho_incidente AS hin;

    -- La mediana es el promedio de las posiciones centrales: una si la cantidad es impar, dos si
    -- es par.
    WITH HorasOrdenadas AS (
        SELECT
            hin.HorasAResolucion
            , ROW_NUMBER() OVER (ORDER BY hin.HorasAResolucion) AS Posicion
            , COUNT(*) OVER () AS Cantidad
        FROM gold.hecho_incidente AS hin
        WHERE hin.HorasAResolucion IS NOT NULL
    )

    SELECT @MedianaHoras = AVG(hor.HorasAResolucion)
    FROM HorasOrdenadas AS hor
    WHERE hor.Posicion IN ((hor.Cantidad + 1) / 2, (hor.Cantidad + 2) / 2);

    -- Cuadre entre capas, en cada lote: RAW publicado fuera de cuarentena es hecho_transicion, y
    -- los incidentes de silver son hecho_incidente.
    INSERT INTO @Cuadre (CodigoCifra, ValorMedido, ValorEsperado)
    VALUES
    ('capas_eventos', @EventosTransicion, @EventosPublicadosFueraDeCuarentena)
    , ('capas_incidentes', @Incidentes, @IncidentesSilver)
    , ('capas_eventos_por_incidente', @SumaEventosIncidente, @EventosTransicion);

    -- Las cifras de la sección 8 describen el log completo: valen desde su RelojDesde.
    INSERT INTO @Cuadre (CodigoCifra, ValorMedido, ValorEsperado)
    SELECT
        cif.CodigoCifra
        , med.ValorMedido
        , cif.ValorEsperado
    FROM cfg.cifra_control AS cif
    LEFT JOIN (
        VALUES
        ('eventos_raw', CAST(@EventosRaw AS DECIMAL(18, 4)))
        , ('eventos_transicion', @EventosTransicion)
        , ('incidentes', @Incidentes)
        , ('incidentes_resueltos', @IncidentesResueltos)
        , ('incidentes_en_sla', @IncidentesEnSla)
        , ('mediana_horas_resolucion', @MedianaHoras)
        , ('promedio_horas_resolucion', @PromedioHoras)
        , ('incidentes_reabiertos', @IncidentesReabiertos)
        , ('suma_reasignaciones', @SumaReasignaciones)
    ) AS med(CodigoCifra, ValorMedido)
        ON cif.CodigoCifra = med.CodigoCifra
    WHERE @RelojApi >= cif.RelojDesde;

    -- Una cifra sin medida también es una diferencia: la semilla nombra una cifra que nadie mide.
    SELECT
        @Valor = COUNT(*)
        , @Detalle = LEFT(
            STRING_AGG(
                CONCAT(
                    cua.CodigoCifra, N': '
                    , COALESCE(
                        CAST(CAST(cua.ValorMedido AS DECIMAL(18, 2)) AS NVARCHAR(30))
                        , N'sin medida'
                    )
                    , N' contra '
                    , CAST(CAST(cua.ValorEsperado AS DECIMAL(18, 2)) AS NVARCHAR(30))
                )
                , N'; '
            ) WITHIN GROUP (ORDER BY cua.CodigoCifra)
            , 4000
        )
    FROM @Cuadre AS cua
    WHERE
        cua.ValorMedido IS NULL
        OR ROUND(cua.ValorMedido, 2) <> cua.ValorEsperado;

    IF @Valor = 0
        BEGIN
            SELECT @Detalle = CONCAT(COUNT(*), N' cuadres sin diferencia')
            FROM @Cuadre;
        END;
END;
GO

-- Propósito : publica un lote: lo pendiente de RAW pasa a publicado, gold se reconstruye, la regla
--             CC01 cuadra las capas y, si cuadran, la marca de agua sube al mayor sys_updated_at
--             publicado y el lote y su paso de publicación quedan cerrados.
-- Entradas  : raw.evento_incidente, ctrl.marca_agua, ctrl.lote, ctrl.paso y cfg.regla; @IdLote,
--             el lote en curso; @NombreFuente, la fuente de la marca de agua.
-- Salidas   : las mismas tablas, gold y ctrl.resultado_regla (CC01) actualizados; un resultado de
--             una fila (Estado, FilasPublicadas, MarcaAgua, FilasIncidente, FilasTransicion,
--             ResultadoCc01, DetalleCc01).
-- Ejecución : EXEC ctrl.PublicarLote @IdLote, @NombreFuente; todo en una transacción (ADR 0006 y
--             0011). Falla si el lote no está en curso o no tiene RelojApi. Si CC01 FRENA, revierte
--             todo y devuelve Estado frenado: el lote queda en curso para que la ingesta lo cierre.
CREATE OR ALTER PROCEDURE ctrl.PublicarLote
    @IdLote INT
    , @NombreFuente VARCHAR(50)
AS
BEGIN
    SET NOCOUNT ON;
    -- Si falla un paso, la transacción entera se revierte en vez de quedar a medias.
    SET XACT_ABORT ON;

    DECLARE @ReglaCifraControl CHAR(4) = 'CC01';
    DECLARE @ResultadoFrena VARCHAR(5) = 'FRENA';
    DECLARE @Estado VARCHAR(10) = 'publicado';
    DECLARE @FilasPublicadas INT;
    DECLARE @RelojApi DATETIME2(0);
    DECLARE @MarcaPublicada DATETIME2(0);
    DECLARE @FilasIncidente INT;
    DECLARE @FilasTransicion INT;
    DECLARE @EsActivaCc01 BIT = 0;
    DECLARE @UmbralAvisoCc01 DECIMAL(18, 4);
    DECLARE @UmbralFrenoCc01 DECIMAL(18, 4);
    DECLARE @ValorCc01 INT;
    DECLARE @DetalleCc01 NVARCHAR(4000);
    DECLARE @ResultadoCc01 VARCHAR(5);

    SELECT
        @EsActivaCc01 = 1
        , @UmbralAvisoCc01 = reg.UmbralAviso
        , @UmbralFrenoCc01 = reg.UmbralFreno
    FROM cfg.regla AS reg
    WHERE
        reg.IdRegla = @ReglaCifraControl
        AND reg.EsActiva = 1;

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

        -- Gold fecha cada evento con el reloj del lote que lo publica (ADR 0012).
        SELECT @RelojApi = lot.RelojApi
        FROM ctrl.lote AS lot
        WHERE lot.IdLote = @IdLote;

        IF @RelojApi IS NULL
            BEGIN
                THROW 50004, N'No se pudo publicar el lote: no tiene RelojApi', 1;
            END;

        -- Lo pendiente incluye lo que dejó un lote frenado: se publica junto con lo nuevo.
        UPDATE raw.evento_incidente
        SET IdLotePublicacion = @IdLote
        WHERE IdLotePublicacion IS NULL;

        SET @FilasPublicadas = @@ROWCOUNT;

        EXEC gold.PublicarGold
            @FilasIncidente = @FilasIncidente OUTPUT
            , @FilasTransicion = @FilasTransicion OUTPUT;

        -- El resultado sale de los umbrales de cfg.regla, como en ctrl.EvaluarReglas.
        IF @EsActivaCc01 = 1
            BEGIN
                EXEC ctrl.MedirCifraControl
                    @IdLote = @IdLote
                    , @Valor = @ValorCc01 OUTPUT
                    , @Detalle = @DetalleCc01 OUTPUT;

                SET @ResultadoCc01 = CASE
                    WHEN @UmbralFrenoCc01 IS NOT NULL AND @ValorCc01 > @UmbralFrenoCc01
                        THEN @ResultadoFrena
                    WHEN @UmbralAvisoCc01 IS NOT NULL AND @ValorCc01 > @UmbralAvisoCc01
                        THEN 'AVISA'
                    ELSE 'OK'
                END;
            END;

        -- Un FRENA revierte la publicación entera: RAW sigue pendiente, la marca no avanza y gold
        -- vuelve al último lote bueno.
        IF @ResultadoCc01 = @ResultadoFrena
            BEGIN
                ROLLBACK TRANSACTION;

                SET @Estado = 'frenado';
                SET @FilasPublicadas = 0;
            END
        ELSE
            BEGIN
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
                    , Mensaje = CONCAT(
                        N'Gold: ', @FilasIncidente, N' incidentes y ', @FilasTransicion
                        , N' transiciones; CC01 ', COALESCE(@ResultadoCc01, N'inactiva')
                    )
                WHERE
                    IdLote = @IdLote
                    AND NombrePaso = 'publicacion'
                    AND Estado = 'en_curso';

                COMMIT TRANSACTION;
            END;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH;

    -- CC01 se registra después de cerrar la transacción, así su FRENA sobrevive al ROLLBACK; los
    -- umbrales se copian para que la auditoría no cambie si la regla se recalibra.
    IF @ResultadoCc01 IS NOT NULL
        BEGIN
            DELETE FROM ctrl.resultado_regla
            WHERE
                IdLote = @IdLote
                AND IdRegla = @ReglaCifraControl;

            INSERT INTO ctrl.resultado_regla (
                IdLote, IdRegla, Valor, Resultado, UmbralAviso, UmbralFreno, Detalle
            )
            VALUES (
                @IdLote, @ReglaCifraControl, @ValorCc01, @ResultadoCc01, @UmbralAvisoCc01
                , @UmbralFrenoCc01, @DetalleCc01
            );
        END;

    DECLARE @MarcaAgua DATETIME2(0);

    SELECT @MarcaAgua = mag.MarcaAgua
    FROM ctrl.marca_agua AS mag
    WHERE mag.NombreFuente = @NombreFuente;

    SELECT
        @Estado AS Estado
        , @FilasPublicadas AS FilasPublicadas
        , @MarcaAgua AS MarcaAgua
        , @FilasIncidente AS FilasIncidente
        , @FilasTransicion AS FilasTransicion
        , @ResultadoCc01 AS ResultadoCc01
        , @DetalleCc01 AS DetalleCc01;
END;
