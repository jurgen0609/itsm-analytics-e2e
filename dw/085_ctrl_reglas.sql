-- Propósito : evalúa las reglas de calidad de cfg.regla sobre lo pendiente de un lote: manda a
--             cuarentena los eventos que no entran a silver y deja el resultado de cada regla.
-- Entradas  : raw.evento_incidente, silver.LeerEventos y silver.LeerIncidentes con pendientes,
--             cfg.regla, cfg.estado, cfg.matriz_prioridad, cfg.parametro, ctrl.lote, ctrl.paso y
--             ctrl.cuarentena; @IdLote, el lote en curso.
-- Salidas   : ctrl.cuarentena, una fila por evento y regla; ctrl.resultado_regla, una fila por
--             regla activa; un resultado con una fila por regla evaluada (IdRegla, Valor,
--             Resultado, FilasAfectadas).
-- Ejecución : EXEC ctrl.EvaluarReglas @IdLote; todo en una transacción. Reejecutable:
--             reevaluar el mismo lote reemplaza sus resultados y no duplica la cuarentena.
--             CS01 la evalúa la ingesta al cargar RAW y CC01, la publicación de gold.
CREATE OR ALTER PROCEDURE ctrl.EvaluarReglas
    @IdLote INT
AS
BEGIN
    SET NOCOUNT ON;
    -- Si falla un paso, la transacción entera se revierte en vez de quedar a medias.
    SET XACT_ABORT ON;

    DECLARE @RelojApi DATETIME2(0);
    DECLARE @NuevasEs01 INT;
    DECLARE @NuevasGr01 INT;
    DECLARE @UltimoEvento DATETIME2(0);
    DECLARE @CierresDiaMaximo INT;
    DECLARE @DiaCierreMaximo DATE;
    DECLARE @FilasLote INT;
    DECLARE @CorridasReferencia INT;
    DECLARE @PisoReferencia DECIMAL(18, 4);
    DECLARE @CantidadReferencia INT;
    DECLARE @MedianaReferencia DECIMAL(18, 4);

    -- Las tablas en memoria declaran la collation de la base: si no, toman la de tempdb.
    DECLARE @Medicion TABLE (
        IdRegla CHAR(4) COLLATE DATABASE_DEFAULT NOT NULL PRIMARY KEY
        , Valor DECIMAL(18, 4) NOT NULL
        , FilasAfectadas INT NULL
        , Detalle NVARCHAR(4000) COLLATE DATABASE_DEFAULT NULL
    );
    DECLARE @IncidenteTocado TABLE (
        NumeroIncidente NVARCHAR(100) COLLATE DATABASE_DEFAULT NOT NULL PRIMARY KEY
    );
    DECLARE @Incidente TABLE (
        NumeroIncidente NVARCHAR(100) COLLATE DATABASE_DEFAULT NOT NULL PRIMARY KEY
        , NombreEstado NVARCHAR(100) COLLATE DATABASE_DEFAULT NOT NULL
        , OrigenResolucion VARCHAR(7) COLLATE DATABASE_DEFAULT NOT NULL
        , FechaApertura DATETIME2(0) NULL
        , FechaPrimerEvento DATETIME2(0) NULL
        , FechaResolucion DATETIME2(0) NULL
        , FechaCierre DATETIME2(0) NULL
        , CantidadReaperturas INT NULL
        , EsTocado BIT NOT NULL
    );
    DECLARE @Secuencia TABLE (
        NumeroIncidente NVARCHAR(100) COLLATE DATABASE_DEFAULT NOT NULL PRIMARY KEY
        , TieneRetroceso BIT NOT NULL
        , TieneSlaRecuperado BIT NOT NULL
        , TieneVueltaDesdeResuelto BIT NOT NULL
    );

    BEGIN TRY
        BEGIN TRANSACTION;

        SELECT @RelojApi = lot.RelojApi
        FROM ctrl.lote AS lot
        WHERE
            lot.IdLote = @IdLote
            AND lot.Estado = 'en_curso';

        IF @@ROWCOUNT = 0
            BEGIN
                THROW 50002, N'No se pudo evaluar el lote: no existe o no está en curso', 1;
            END;

        -- Cuarentena. Un evento entra una vez por regla y solo si la regla está activa y lo pide.
        INSERT INTO ctrl.cuarentena (IdEvento, IdRegla, IdLote, Motivo)
        SELECT
            evi.IdEvento
            , reg.IdRegla
            , @IdLote AS IdLote
            , CONCAT(N'Estado fuera del dominio: ', evi.incident_state) AS Motivo
        FROM raw.evento_incidente AS evi
        INNER JOIN cfg.regla AS reg
            ON
                reg.IdRegla = 'ES01'
                AND reg.EsActiva = 1
                AND reg.EnviaACuarentena = 1
        WHERE
            evi.IdLotePublicacion IS NULL
            AND NOT EXISTS (
                SELECT 1
                FROM cfg.estado AS est
                WHERE est.NombreEstado = evi.incident_state
            )
            AND NOT EXISTS (
                SELECT 1
                FROM ctrl.cuarentena AS cua
                WHERE
                    cua.IdEvento = evi.IdEvento
                    AND cua.IdRegla = reg.IdRegla
            );

        SET @NuevasEs01 = @@ROWCOUNT;

        -- GR01 compara contra todo el estado: si llega una versión posterior de una clave ya
        -- publicada, la publicada pasa a cuarentena y silver cambia. Gana la de mayor
        -- sys_updated_at y, a igual fecha, la de mayor hash, para que el resultado no dependa del
        -- orden de llegada.
        WITH ClavesTocadas AS (
            SELECT DISTINCT
                pen.number
                , pen.sys_mod_count
            FROM raw.evento_incidente AS pen
            WHERE pen.IdLotePublicacion IS NULL
        )

        , VersionesClave AS (
            SELECT
                evi.IdEvento
                , evi.number
                , evi.sys_mod_count
                , ROW_NUMBER() OVER (
                    PARTITION BY evi.number, evi.sys_mod_count
                    ORDER BY
                        TRY_CONVERT(DATETIME2(0), evi.sys_updated_at, 103) DESC
                        , evi.HashNegocio DESC
                ) AS OrdenVersion
            FROM raw.evento_incidente AS evi
            INNER JOIN ClavesTocadas AS clt
                ON
                    evi.number = clt.number
                    AND evi.sys_mod_count = clt.sys_mod_count
            WHERE NOT EXISTS (
                SELECT 1
                FROM ctrl.cuarentena AS cua
                WHERE cua.IdEvento = evi.IdEvento
            )
        )

        INSERT INTO ctrl.cuarentena (IdEvento, IdRegla, IdLote, Motivo)
        SELECT
            ver.IdEvento
            , reg.IdRegla
            , @IdLote AS IdLote
            , CONCAT(
                N'Clave (', ver.number, N', ', ver.sys_mod_count
                , N') repetida: queda la versión más reciente'
            ) AS Motivo
        FROM VersionesClave AS ver
        INNER JOIN cfg.regla AS reg
            ON
                reg.IdRegla = 'GR01'
                AND reg.EsActiva = 1
                AND reg.EnviaACuarentena = 1
        WHERE ver.OrdenVersion > 1;

        SET @NuevasGr01 = @@ROWCOUNT;

        -- El valor cuenta también lo pendiente que ya estaba en cuarentena: si un lote frenó por
        -- esta regla, el siguiente vuelve a frenar hasta que se corrija la fuente o el umbral.
        WITH CuarentenaVigente AS (
            SELECT
                cua.IdRegla
                , cua.IdEvento
            FROM ctrl.cuarentena AS cua
            INNER JOIN raw.evento_incidente AS evi
                ON cua.IdEvento = evi.IdEvento
            WHERE
                cua.IdLote = @IdLote
                OR evi.IdLotePublicacion IS NULL
        )

        INSERT INTO @Medicion (IdRegla, Valor, FilasAfectadas, Detalle)
        SELECT
            nue.IdRegla
            , COUNT(cvi.IdEvento) AS Valor
            , nue.Nuevas AS FilasAfectadas
            , CONCAT(
                COUNT(cvi.IdEvento), N' eventos en cuarentena en el lote, ', nue.Nuevas
                , N' nuevos'
            ) AS Detalle
        FROM (VALUES ('ES01', @NuevasEs01), ('GR01', @NuevasGr01)) AS nue(IdRegla, Nuevas)
        LEFT JOIN CuarentenaVigente AS cvi
            ON nue.IdRegla = cvi.IdRegla
        GROUP BY
            nue.IdRegla
            , nue.Nuevas;

        -- Reglas por evento, sobre lo pendiente fuera de cuarentena.
        INSERT INTO @Medicion (IdRegla, Valor, Detalle)
        SELECT
            'CS02' AS IdRegla
            , COUNT(DISTINCT evi.IdEvento) AS Valor
            , CONCAT(
                COUNT(DISTINCT evi.IdEvento), N' eventos con una fecha que no sigue d/m/aaaa HH:MM'
            ) AS Detalle
        FROM raw.evento_incidente AS evi
        CROSS APPLY (
            VALUES
            (evi.opened_at), (evi.sys_created_at), (evi.sys_updated_at), (evi.resolved_at)
            , (evi.closed_at)
        ) AS fec(Valor)
        WHERE
            evi.IdLotePublicacion IS NULL
            AND fec.Valor <> N'?'
            -- El patrón descarta un formato distinto que el estilo 103 igual aceptaría (ISO).
            AND (
                fec.Valor NOT LIKE N'[0-9]%/[0-9]%/[0-9][0-9][0-9][0-9] [0-9][0-9]:[0-9][0-9]'
                OR TRY_CONVERT(DATETIME2(0), fec.Valor, 103) IS NULL
            )
            AND NOT EXISTS (
                SELECT 1
                FROM ctrl.cuarentena AS cua
                WHERE cua.IdEvento = evi.IdEvento
            );

        INSERT INTO @Medicion (IdRegla, Valor, Detalle)
        SELECT
            'PR01' AS IdRegla
            , COUNT(*) AS Valor
            , CONCAT(COUNT(*), N' eventos con priority fuera de la matriz') AS Detalle
        FROM raw.evento_incidente AS evi
        WHERE
            evi.IdLotePublicacion IS NULL
            AND NOT EXISTS (
                SELECT 1
                FROM cfg.matriz_prioridad AS mat
                WHERE
                    mat.Impacto = evi.impact
                    AND mat.Urgencia = evi.urgency
                    AND mat.Prioridad = evi.priority
            )
            AND NOT EXISTS (
                SELECT 1
                FROM ctrl.cuarentena AS cua
                WHERE cua.IdEvento = evi.IdEvento
            );

        -- Estado candidato por incidente: lo publicado más lo pendiente, fuera de cuarentena.
        INSERT INTO @IncidenteTocado (NumeroIncidente)
        SELECT DISTINCT pen.number
        FROM raw.evento_incidente AS pen
        WHERE pen.IdLotePublicacion IS NULL;

        INSERT INTO @Incidente (
            NumeroIncidente, NombreEstado, OrigenResolucion, FechaApertura, FechaPrimerEvento
            , FechaResolucion, FechaCierre, CantidadReaperturas, EsTocado
        )
        SELECT
            inc.NumeroIncidente
            , inc.NombreEstado
            , inc.OrigenResolucion
            , inc.FechaApertura
            , inc.FechaPrimerEvento
            , inc.FechaResolucion
            , inc.FechaCierre
            , inc.CantidadReaperturas
            , IIF(toc.NumeroIncidente IS NULL, 0, 1) AS EsTocado
        FROM silver.LeerIncidentes(1) AS inc
        LEFT JOIN @IncidenteTocado AS toc
            ON inc.NumeroIncidente = toc.NumeroIncidente;

        -- El retroceso se mide en el orden de sys_mod_count; el sentido de made_sla y la vuelta
        -- desde Resolved, en el orden del tiempo.
        WITH EventosConAnterior AS (
            SELECT
                evt.NumeroIncidente
                , evt.NombreEstado
                , evt.CumpleSla
                , evt.FechaActualizacion
                , LAG(evt.FechaActualizacion) OVER (
                    PARTITION BY evt.NumeroIncidente
                    ORDER BY evt.NumeroModificacion, evt.IdEvento
                ) AS FechaAnteriorPorModificacion
                , LAG(evt.NombreEstado) OVER (
                    PARTITION BY evt.NumeroIncidente
                    ORDER BY evt.FechaActualizacion, evt.NumeroModificacion, evt.IdEvento
                ) AS EstadoAnterior
                , LAG(evt.CumpleSla) OVER (
                    PARTITION BY evt.NumeroIncidente
                    ORDER BY evt.FechaActualizacion, evt.NumeroModificacion, evt.IdEvento
                ) AS CumpleSlaAnterior
            FROM silver.LeerEventos(1) AS evt
        )

        , MarcasPorIncidente AS (
            SELECT
                eca.NumeroIncidente
                , MAX(
                    IIF(eca.FechaActualizacion < eca.FechaAnteriorPorModificacion, 1, 0)
                ) AS TieneRetroceso
                , MAX(IIF(eca.CumpleSlaAnterior = 0 AND eca.CumpleSla = 1, 1, 0))
                    AS TieneSlaRecuperado
                , MAX(
                    IIF(
                        eca.EstadoAnterior = N'Resolved'
                        AND eca.NombreEstado NOT IN (N'Resolved', N'Closed')
                        , 1
                        , 0
                    )
                ) AS TieneVueltaDesdeResuelto
            FROM EventosConAnterior AS eca
            GROUP BY eca.NumeroIncidente
        )

        INSERT INTO @Secuencia (
            NumeroIncidente, TieneRetroceso, TieneSlaRecuperado, TieneVueltaDesdeResuelto
        )
        SELECT
            mpi.NumeroIncidente
            , mpi.TieneRetroceso
            , mpi.TieneSlaRecuperado
            , mpi.TieneVueltaDesdeResuelto
        FROM MarcasPorIncidente AS mpi
        WHERE
            mpi.TieneRetroceso = 1
            OR mpi.TieneSlaRecuperado = 1
            OR mpi.TieneVueltaDesdeResuelto = 1;

        -- Reglas por incidente tocado por lo pendiente.
        INSERT INTO @Medicion (IdRegla, Valor, Detalle)
        SELECT
            'FE01' AS IdRegla
            , COUNT(*) AS Valor
            , CONCAT(COUNT(*), N' incidentes con la resolución o el cierre fuera de orden')
                AS Detalle
        FROM @Incidente AS inc
        WHERE
            inc.EsTocado = 1
            AND (
                inc.FechaResolucion < inc.FechaApertura
                OR inc.FechaCierre < inc.FechaResolucion
            );

        INSERT INTO @Medicion (IdRegla, Valor, Detalle)
        SELECT
            'FE02' AS IdRegla
            , COUNT(*) AS Valor
            , CONCAT(
                COUNT(*), N' incidentes: ', COALESCE(SUM(IIF(sec.TieneRetroceso = 1, 1, 0)), 0)
                , N' con retroceso de sys_updated_at, '
                , COALESCE(SUM(IIF(inc.FechaApertura > inc.FechaPrimerEvento, 1, 0)), 0)
                , N' con apertura posterior al primer evento'
            ) AS Detalle
        FROM @Incidente AS inc
        LEFT JOIN @Secuencia AS sec
            ON inc.NumeroIncidente = sec.NumeroIncidente
        WHERE
            inc.EsTocado = 1
            AND (
                sec.TieneRetroceso = 1
                OR inc.FechaApertura > inc.FechaPrimerEvento
            );

        INSERT INTO @Medicion (IdRegla, Valor, Detalle)
        SELECT
            'SL01' AS IdRegla
            , COUNT(*) AS Valor
            , CONCAT(COUNT(*), N' incidentes con made_sla de false a true') AS Detalle
        FROM @Incidente AS inc
        INNER JOIN @Secuencia AS sec
            ON inc.NumeroIncidente = sec.NumeroIncidente
        WHERE
            inc.EsTocado = 1
            AND sec.TieneSlaRecuperado = 1;

        -- Reglas sobre todo el estado candidato: describen el dato que vería el reporte.
        -- RE01 cuenta solo cerrados: un incidente abierto no tiene resolución y no es un error (E6).
        INSERT INTO @Medicion (IdRegla, Valor, Detalle)
        SELECT
            'RE01' AS IdRegla
            , COUNT(*) AS Valor
            , CONCAT(COUNT(*), N' incidentes cerrados sin fecha de resolución') AS Detalle
        FROM @Incidente AS inc
        WHERE
            inc.NombreEstado = N'Closed'
            AND inc.OrigenResolucion = 'ninguno';

        INSERT INTO @Medicion (IdRegla, Valor, Detalle)
        SELECT
            'RE02' AS IdRegla
            , COUNT(*) AS Valor
            , CONCAT(COUNT(*), N' incidentes con la resolución tomada del log') AS Detalle
        FROM @Incidente AS inc
        WHERE inc.OrigenResolucion = 'log';

        WITH CuentasReapertura AS (
            SELECT
                SUM(IIF(inc.CantidadReaperturas > 0, 1, 0)) AS PorContador
                , SUM(IIF(sec.TieneVueltaDesdeResuelto = 1, 1, 0)) AS PorLog
            FROM @Incidente AS inc
            LEFT JOIN @Secuencia AS sec
                ON inc.NumeroIncidente = sec.NumeroIncidente
        )

        INSERT INTO @Medicion (IdRegla, Valor, Detalle)
        SELECT
            'RA01' AS IdRegla
            , CASE
                WHEN COALESCE(cre.PorContador, 0) = 0 AND COALESCE(cre.PorLog, 0) = 0 THEN 0
                WHEN COALESCE(cre.PorContador, 0) = 0 THEN 100
                ELSE ABS(cre.PorContador - cre.PorLog) * 100.0 / cre.PorContador
            END AS Valor
            , CONCAT(
                COALESCE(cre.PorContador, 0), N' por reopen_count contra '
                , COALESCE(cre.PorLog, 0), N' con vuelta desde Resolved en el log'
            ) AS Detalle
        FROM CuentasReapertura AS cre;

        WITH CategoriasPorSubcategoria AS (
            SELECT
                evt.Subcategoria
                , COUNT(DISTINCT evt.Categoria) AS CantidadCategorias
            FROM silver.LeerEventos(1) AS evt
            WHERE
                evt.Subcategoria IS NOT NULL
                AND evt.Categoria IS NOT NULL
            GROUP BY evt.Subcategoria
        )

        INSERT INTO @Medicion (IdRegla, Valor, Detalle)
        SELECT
            'CA01' AS IdRegla
            , SUM(IIF(cps.CantidadCategorias > 1, 1, 0)) AS Valor
            , CONCAT(
                SUM(IIF(cps.CantidadCategorias > 1, 1, 0)), N' de ', COUNT(*)
                , N' subcategorías aparecen en más de una categoría'
            ) AS Detalle
        FROM CategoriasPorSubcategoria AS cps
        HAVING COUNT(*) > 0;

        IF
            NOT EXISTS (
                SELECT 1 FROM @Medicion AS med
                WHERE med.IdRegla = 'CA01'
            )
            BEGIN
                INSERT INTO @Medicion (IdRegla, Valor, Detalle)
                VALUES ('CA01', 0, N'Sin subcategorías en el estado');
            END;

        -- CI01 mira solo los días de cierre de los incidentes tocados: un cierre masivo ya
        -- informado no vuelve a avisar en cada lote.
        WITH CierresPorDia AS (
            SELECT
                CAST(inc.FechaCierre AS DATE) AS DiaCierre
                , COUNT(*) AS Cierres
                , MAX(CAST(inc.EsTocado AS INT)) AS EsTocado
            FROM @Incidente AS inc
            WHERE inc.FechaCierre IS NOT NULL
            GROUP BY CAST(inc.FechaCierre AS DATE)
        )

        SELECT TOP (1)
            @CierresDiaMaximo = cpd.Cierres
            , @DiaCierreMaximo = cpd.DiaCierre
        FROM CierresPorDia AS cpd
        WHERE cpd.EsTocado = 1
        ORDER BY
            cpd.Cierres DESC
            , cpd.DiaCierre ASC;

        INSERT INTO @Medicion (IdRegla, Valor, Detalle)
        VALUES (
            'CI01'
            , COALESCE(@CierresDiaMaximo, 0)
            , IIF(
                @DiaCierreMaximo IS NULL
                , N'Sin cierres en los incidentes del lote'
                , CONCAT(
                    @CierresDiaMaximo, N' incidentes cerrados el '
                    , CONVERT(CHAR(10), @DiaCierreMaximo, 23)
                )
            )
        );

        -- Reglas de la operación. FR01 mide el último evento en los datos y no en la marca de
        -- agua: un reproceso puede retroceder la marca sin que el dato envejezca.
        SELECT @UltimoEvento = MAX(TRY_CONVERT(DATETIME2(0), evi.sys_updated_at, 103))
        FROM raw.evento_incidente AS evi
        WHERE NOT EXISTS (
            SELECT 1
            FROM ctrl.cuarentena AS cua
            WHERE cua.IdEvento = evi.IdEvento
        );

        INSERT INTO @Medicion (IdRegla, Valor, Detalle)
        VALUES (
            'FR01'
            , IIF(
                @RelojApi IS NULL OR @UltimoEvento IS NULL
                , 0
                , DATEDIFF(MINUTE, @UltimoEvento, @RelojApi) / 60.0
            )
            , IIF(
                @RelojApi IS NULL OR @UltimoEvento IS NULL
                , N'Sin reloj de la API o sin eventos cargados'
                , CONCAT(
                    N'Último evento ', CONVERT(CHAR(16), @UltimoEvento, 120)
                    , N' contra el reloj ', CONVERT(CHAR(16), @RelojApi, 120)
                )
            )
        );

        -- VO01: filas nuevas del lote contra la mediana de las corridas previas que cargaron RAW.
        -- Con pocas corridas o una mediana bajo el piso, la caída porcentual es ruido y no se mide.
        SELECT @FilasLote = pas.FilasEscritas
        FROM ctrl.paso AS pas
        WHERE
            pas.IdLote = @IdLote
            AND pas.NombrePaso = 'carga_raw'
            AND pas.Estado = 'ok';

        SELECT @CorridasReferencia = CAST(par.Valor AS INT)
        FROM cfg.parametro AS par
        WHERE par.CodigoParametro = 'volumen_corridas_referencia';

        SELECT @PisoReferencia = par.Valor
        FROM cfg.parametro AS par
        WHERE par.CodigoParametro = 'volumen_minimo_referencia';

        WITH CorridasPrevias AS (
            SELECT TOP (@CorridasReferencia) pas.FilasEscritas
            FROM ctrl.paso AS pas
            WHERE
                pas.IdLote < @IdLote
                AND pas.NombrePaso = 'carga_raw'
                AND pas.Estado = 'ok'
            ORDER BY pas.IdLote DESC
        )

        , CorridasOrdenadas AS (
            SELECT
                cpr.FilasEscritas
                , ROW_NUMBER() OVER (ORDER BY cpr.FilasEscritas) AS Posicion
                , COUNT(*) OVER () AS Corridas
            FROM CorridasPrevias AS cpr
        )

        -- La mediana es el promedio de las posiciones centrales: una si la cantidad es impar,
        -- dos si es par.
        SELECT
            @MedianaReferencia = AVG(CAST(cor.FilasEscritas AS DECIMAL(18, 4)))
            , @CantidadReferencia = MAX(cor.Corridas)
        FROM CorridasOrdenadas AS cor
        WHERE cor.Posicion IN ((cor.Corridas + 1) / 2, (cor.Corridas + 2) / 2);

        SET @CantidadReferencia = COALESCE(@CantidadReferencia, 0);

        INSERT INTO @Medicion (IdRegla, Valor, Detalle)
        VALUES (
            'VO01'
            , CASE
                WHEN
                    @FilasLote IS NULL
                    OR @CantidadReferencia < @CorridasReferencia
                    OR @MedianaReferencia < @PisoReferencia
                    OR @MedianaReferencia = 0
                    THEN 0
                ELSE
                    GREATEST(0, (@MedianaReferencia - @FilasLote) * 100.0 / @MedianaReferencia)
            END
            , CASE
                WHEN @FilasLote IS NULL THEN N'Sin carga a RAW en el lote'
                WHEN @CantidadReferencia < @CorridasReferencia
                    THEN CONCAT(
                        N'Solo ', @CantidadReferencia, N' corridas de referencia de '
                        , @CorridasReferencia
                    )
                WHEN @MedianaReferencia < @PisoReferencia OR @MedianaReferencia = 0
                    THEN CONCAT(
                        @FilasLote, N' eventos; la mediana de referencia, '
                        , CAST(@MedianaReferencia AS DECIMAL(18, 1)), N', no llega al piso de '
                        , CAST(@PisoReferencia AS INT)
                    )
                ELSE CONCAT(
                    @FilasLote, N' eventos contra una mediana de '
                    , CAST(@MedianaReferencia AS DECIMAL(18, 1)), N' en las últimas '
                    , @CorridasReferencia, N' corridas'
                )
            END
        );

        -- El resultado sale de los umbrales de cfg.regla, que se copian para que la auditoría no
        -- cambie si la regla se recalibra después; la misma lógica aplica la ingesta a CS01.
        DELETE res
        FROM ctrl.resultado_regla AS res
        INNER JOIN @Medicion AS med
            ON res.IdRegla = med.IdRegla
        WHERE res.IdLote = @IdLote;

        INSERT INTO ctrl.resultado_regla (
            IdLote, IdRegla, Valor, FilasAfectadas, Resultado, UmbralAviso, UmbralFreno, Detalle
        )
        SELECT
            @IdLote AS IdLote
            , reg.IdRegla
            , med.Valor
            , med.FilasAfectadas
            , CASE
                WHEN reg.UmbralFreno IS NOT NULL AND med.Valor > reg.UmbralFreno THEN 'FRENA'
                WHEN reg.UmbralAviso IS NOT NULL AND med.Valor > reg.UmbralAviso THEN 'AVISA'
                ELSE 'OK'
            END AS Resultado
            , reg.UmbralAviso
            , reg.UmbralFreno
            , med.Detalle
        FROM @Medicion AS med
        INNER JOIN cfg.regla AS reg
            ON med.IdRegla = reg.IdRegla
        WHERE reg.EsActiva = 1;

        COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH;

    SELECT
        res.IdRegla
        , res.Valor
        , res.Resultado
        , res.FilasAfectadas
    FROM ctrl.resultado_regla AS res
    INNER JOIN @Medicion AS med
        ON res.IdRegla = med.IdRegla
    WHERE res.IdLote = @IdLote
    ORDER BY res.IdRegla;
END;
