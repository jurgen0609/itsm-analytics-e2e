-- Propósito : reconstruye la estrella de gold desde silver: mantiene las dimensiones con clave
--             estable y vuelve a cargar los dos hechos con todo lo publicado. Sobre ellos, la
--             vista de tramos reparte cada incidente resuelto por estado y grupo a cargo (ADR 0020).
-- Entradas  : silver.LeerEventos y silver.LeerIncidentes, solo lo publicado; ctrl.lote, cfg.estado y
--             cfg.periodo.
-- Salidas   : las tablas de gold de dw/086_gold_modelo.sql; @FilasIncidente y @FilasTransicion,
--             las filas cargadas en cada hecho. FechaPublicacion sale de ctrl.lote.RelojApi.
--             gold.vw_tramo_incidente, una fila por tramo continuo de un incidente en un mismo
--             estado con un mismo grupo, hasta su resolución.
-- Ejecución : EXEC gold.PublicarGold @FilasIncidente OUTPUT, @FilasTransicion OUTPUT; solo dentro
--             de la transacción de ctrl.PublicarLote (ADR 0011). Reejecutable: con el mismo silver
--             deja el mismo gold y las mismas claves.
CREATE OR ALTER PROCEDURE gold.PublicarGold
    @FilasIncidente INT OUTPUT
    , @FilasTransicion INT OUTPUT
AS
BEGIN
    SET NOCOUNT ON;
    -- Si falla un paso, la transacción del llamador se revierte entera.
    SET XACT_ABORT ON;

    DECLARE @SinGrupo NVARCHAR(100) = N'Sin grupo';
    DECLARE @SinUbicacion NVARCHAR(100) = N'Sin ubicación';
    DECLARE @SinCategoria NVARCHAR(100) = N'Sin categoría';
    DECLARE @SinSubcategoria NVARCHAR(100) = N'Sin subcategoría';
    DECLARE @SinPrioridad NVARCHAR(100) = N'Sin prioridad';
    DECLARE @SinCanal NVARCHAR(100) = N'Sin canal';
    DECLARE @CodigoPeriodoRepresentativo VARCHAR(40) = 'representativo';
    DECLARE @MinutosPorHora DECIMAL(4, 1) = 60.0;
    DECLARE @FechaMinima DATETIME2(0);
    DECLARE @FechaMaxima DATETIME2(0);
    DECLARE @PrimerDia DATE;
    DECLARE @UltimoDia DATE;

    -- Las tablas en memoria declaran la collation de la base: si no, toman la de tempdb.
    DECLARE @ValorDimension TABLE (
        Dimension VARCHAR(10) COLLATE DATABASE_DEFAULT NOT NULL
        , Valor NVARCHAR(100) COLLATE DATABASE_DEFAULT NOT NULL
        , Detalle NVARCHAR(100) COLLATE DATABASE_DEFAULT NOT NULL
        , PRIMARY KEY (Dimension, Valor, Detalle)
    );

    -- Un gold a medias nunca debe quedar visible: la reconstrucción vive en la transacción que
    -- publica el lote.
    IF @@TRANCOUNT = 0
        BEGIN
            THROW 50003
            , N'No se pudo publicar gold: corre solo dentro de la transacción de ctrl.PublicarLote'
            , 1;
        END;

    -- Valores de las dimensiones de texto, más los miembros sin dato que el reporte muestra siempre.
    INSERT INTO @ValorDimension (Dimension, Valor, Detalle)
    SELECT
        dim.Dimension
        , dim.Valor
        , dim.Detalle
    FROM silver.LeerEventos(0) AS evt
    CROSS APPLY (
        VALUES
        ('prioridad', COALESCE(evt.Prioridad, @SinPrioridad), N'')
        , (
            'categoria', COALESCE(evt.Categoria, @SinCategoria)
            , COALESCE(evt.Subcategoria, @SinSubcategoria)
        )
        , ('grupo', COALESCE(evt.GrupoAsignacion, @SinGrupo), N'')
        , ('ubicacion', COALESCE(evt.Ubicacion, @SinUbicacion), N'')
        , ('canal', COALESCE(evt.Canal, @SinCanal), N'')
    ) AS dim(Dimension, Valor, Detalle)
    UNION
    SELECT
        fij.Dimension
        , fij.Valor
        , fij.Detalle
    FROM (
        VALUES
        ('grupo', @SinGrupo, N'')
        , ('ubicacion', @SinUbicacion, N'')
        , ('categoria', @SinCategoria, @SinSubcategoria)
    ) AS fij(Dimension, Valor, Detalle);

    MERGE gold.dim_prioridad AS dst
    USING (
        SELECT
            vdi.Valor AS NombrePrioridad
            -- La prioridad trae su nivel como prefijo: 1 - Critical a 4 - Low.
            , TRY_CONVERT(TINYINT, LEFT(vdi.Valor, CHARINDEX(N' ', vdi.Valor + N' ') - 1))
                AS NivelPrioridad
        FROM @ValorDimension AS vdi
        WHERE vdi.Dimension = 'prioridad'
    ) AS src
        ON dst.NombrePrioridad = src.NombrePrioridad
    WHEN MATCHED AND EXISTS (
        SELECT src.NivelPrioridad
        EXCEPT
        SELECT dst.NivelPrioridad
    )
        THEN UPDATE SET dst.NivelPrioridad = src.NivelPrioridad
    WHEN NOT MATCHED BY TARGET
        THEN INSERT (NombrePrioridad, NivelPrioridad)
        VALUES (src.NombrePrioridad, src.NivelPrioridad);

    INSERT INTO gold.dim_categoria (NombreCategoria, NombreSubcategoria, EsSinDato)
    SELECT
        vdi.Valor
        , vdi.Detalle
        , IIF(vdi.Valor = @SinCategoria OR vdi.Detalle = @SinSubcategoria, 1, 0) AS EsSinDato
    FROM @ValorDimension AS vdi
    WHERE
        vdi.Dimension = 'categoria'
        AND NOT EXISTS (
            SELECT 1
            FROM gold.dim_categoria AS cat
            WHERE
                cat.NombreCategoria = vdi.Valor
                AND cat.NombreSubcategoria = vdi.Detalle
        );

    INSERT INTO gold.dim_grupo (NombreGrupo, EsSinDato)
    SELECT
        vdi.Valor
        , IIF(vdi.Valor = @SinGrupo, 1, 0) AS EsSinDato
    FROM @ValorDimension AS vdi
    WHERE
        vdi.Dimension = 'grupo'
        AND NOT EXISTS (
            SELECT 1
            FROM gold.dim_grupo AS gru
            WHERE gru.NombreGrupo = vdi.Valor
        );

    INSERT INTO gold.dim_ubicacion (NombreUbicacion, EsSinDato)
    SELECT
        vdi.Valor
        , IIF(vdi.Valor = @SinUbicacion, 1, 0) AS EsSinDato
    FROM @ValorDimension AS vdi
    WHERE
        vdi.Dimension = 'ubicacion'
        AND NOT EXISTS (
            SELECT 1
            FROM gold.dim_ubicacion AS ubi
            WHERE ubi.NombreUbicacion = vdi.Valor
        );

    INSERT INTO gold.dim_canal (NombreCanal)
    SELECT vdi.Valor
    FROM @ValorDimension AS vdi
    WHERE
        vdi.Dimension = 'canal'
        AND NOT EXISTS (
            SELECT 1
            FROM gold.dim_canal AS can
            WHERE can.NombreCanal = vdi.Valor
        );

    -- Un estado que sale de cfg.estado no se borra: lo pueden referenciar transiciones viejas.
    MERGE gold.dim_estado AS dst
    USING cfg.estado AS src
        ON dst.NombreEstado = src.NombreEstado
    WHEN MATCHED AND EXISTS (
        SELECT
            src.ClaseEstado
            , src.Orden
        EXCEPT
        SELECT
            dst.ClaseEstado
            , dst.Orden
    )
        THEN UPDATE
            SET
                dst.ClaseEstado = src.ClaseEstado
                , dst.Orden = src.Orden
    WHEN NOT MATCHED BY TARGET
        THEN INSERT (NombreEstado, ClaseEstado, Orden)
        VALUES (src.NombreEstado, src.ClaseEstado, src.Orden);

    -- El calendario cubre años completos alrededor de todas las fechas del log.
    SELECT
        @FechaMinima = MIN(LEAST(evt.FechaApertura, evt.FechaActualizacion))
        , @FechaMaxima = MAX(
            GREATEST(evt.FechaActualizacion, evt.FechaResolucionFuente, evt.FechaCierre)
        )
    FROM silver.LeerEventos(0) AS evt;

    IF @FechaMinima IS NOT NULL
        BEGIN
            SET @PrimerDia = DATEFROMPARTS(YEAR(@FechaMinima), 1, 1);
            SET @UltimoDia = DATEFROMPARTS(YEAR(@FechaMaxima), 12, 31);

            WITH Dias AS (
                SELECT
                    DATEADD(DAY, ser.value, @PrimerDia) AS Fecha
                    -- El 1/1/1900 fue lunes: el día 1 es lunes sin depender de SET DATEFIRST.
                    , DATEDIFF(DAY, '19000101', DATEADD(DAY, ser.value, @PrimerDia)) % 7 + 1
                        AS DiaSemana
                FROM GENERATE_SERIES(0, DATEDIFF(DAY, @PrimerDia, @UltimoDia)) AS ser
            )

            , Calendario AS (
                SELECT
                    dia.Fecha
                    , dia.DiaSemana
                    , CONVERT(INT, CONVERT(CHAR(8), dia.Fecha, 112)) AS IdFecha
                    , YEAR(dia.Fecha) AS Anio
                    , DATEPART(QUARTER, dia.Fecha) AS Trimestre
                    , MONTH(dia.Fecha) AS Mes
                    , CHOOSE(
                        MONTH(dia.Fecha), N'Enero', N'Febrero', N'Marzo', N'Abril', N'Mayo'
                        , N'Junio', N'Julio', N'Agosto', N'Septiembre', N'Octubre', N'Noviembre'
                        , N'Diciembre'
                    ) AS NombreMes
                    , DATEFROMPARTS(YEAR(dia.Fecha), MONTH(dia.Fecha), 1) AS PrimerDiaMes
                    , CONVERT(CHAR(7), dia.Fecha, 126) AS AnioMes
                    , CHOOSE(
                        dia.DiaSemana, N'Lunes', N'Martes', N'Miércoles', N'Jueves', N'Viernes'
                        , N'Sábado', N'Domingo'
                    ) AS NombreDia
                    , IIF(dia.DiaSemana >= 6, 1, 0) AS EsFinDeSemana
                    , CASE
                        WHEN EXISTS (
                            SELECT 1
                            FROM cfg.periodo AS per
                            WHERE
                                per.CodigoPeriodo = @CodigoPeriodoRepresentativo
                                AND dia.Fecha BETWEEN per.FechaDesde AND per.FechaHasta
                        ) THEN 1
                        ELSE 0
                    END AS EsPeriodoRepresentativo
                FROM Dias AS dia
            )

            MERGE gold.dim_fecha AS dst
            USING Calendario AS src
                ON dst.IdFecha = src.IdFecha
            WHEN MATCHED AND dst.EsPeriodoRepresentativo <> src.EsPeriodoRepresentativo
                THEN UPDATE SET dst.EsPeriodoRepresentativo = src.EsPeriodoRepresentativo
            WHEN NOT MATCHED BY TARGET
                THEN INSERT (
                    IdFecha, Fecha, Anio, Trimestre, Mes, NombreMes, PrimerDiaMes, AnioMes
                    , DiaSemana, NombreDia, EsFinDeSemana, EsPeriodoRepresentativo
                )
                VALUES (
                    src.IdFecha, src.Fecha, src.Anio, src.Trimestre, src.Mes, src.NombreMes
                    , src.PrimerDiaMes, src.AnioMes, src.DiaSemana, src.NombreDia
                    , src.EsFinDeSemana, src.EsPeriodoRepresentativo
                );
        END;

    -- Los hechos se recargan enteros: nada los referencia, así que TRUNCATE es válido aunque
    -- tengan FK hacia las dimensiones.
    TRUNCATE TABLE gold.hecho_transicion;
    TRUNCATE TABLE gold.hecho_incidente;

    -- El orden del log es el de silver.LeerIncidentes: fecha, sys_mod_count e IdEvento. Un
    -- traspaso pide los dos grupos conocidos y distintos (K8).
    WITH EventosOrdenados AS (
        SELECT
            evt.IdEvento
            , evt.IdLotePublicacion
            , evt.NumeroIncidente
            , evt.NumeroModificacion
            , evt.FechaActualizacion
            , evt.FechaApertura
            , evt.NombreEstado
            , evt.CumpleSla
            , evt.GrupoAsignacion
            , ROW_NUMBER() OVER (
                PARTITION BY evt.NumeroIncidente
                ORDER BY evt.FechaActualizacion, evt.NumeroModificacion, evt.IdEvento
            ) AS OrdenEvento
            , LAG(evt.NombreEstado) OVER (
                PARTITION BY evt.NumeroIncidente
                ORDER BY evt.FechaActualizacion, evt.NumeroModificacion, evt.IdEvento
            ) AS EstadoAnterior
            , LAG(evt.GrupoAsignacion) OVER (
                PARTITION BY evt.NumeroIncidente
                ORDER BY evt.FechaActualizacion, evt.NumeroModificacion, evt.IdEvento
            ) AS GrupoAnterior
            , LAG(evt.FechaActualizacion) OVER (
                PARTITION BY evt.NumeroIncidente
                ORDER BY evt.FechaActualizacion, evt.NumeroModificacion, evt.IdEvento
            ) AS FechaAnterior
        FROM silver.LeerEventos(0) AS evt
    )

    -- Cada fila mira solo hacia atrás, así un evento posterior no la reescribe (E8 de la spec). El
    -- primer intervalo va de la apertura al primer evento y se recorta a 0 si la apertura es
    -- posterior, como en K10. La apertura no varía entre los eventos de un incidente.
    -- FechaPublicacion nunca es NULL: ctrl.PublicarLote rechaza un lote sin RelojApi.
    INSERT INTO gold.hecho_transicion (
        IdEvento, NumeroIncidente, NumeroModificacion, OrdenEvento, FechaEvento, IdFechaEvento
        , IdEstado, IdEstadoAnterior, IdGrupo, IdGrupoAnterior, CumpleSla, HorasDesdeAnterior
        , EsCambioEstado, EsTraspasoGrupo, IdLotePublicacion, FechaPublicacion
    )
    SELECT
        evo.IdEvento
        , evo.NumeroIncidente
        , evo.NumeroModificacion
        , evo.OrdenEvento
        , evo.FechaActualizacion
        , CONVERT(INT, CONVERT(CHAR(8), evo.FechaActualizacion, 112)) AS IdFechaEvento
        , est.IdEstado
        , esa.IdEstado AS IdEstadoAnterior
        , gru.IdGrupo
        , gra.IdGrupo AS IdGrupoAnterior
        , evo.CumpleSla
        , IIF(
            evo.OrdenEvento = 1
            , GREATEST(0, DATEDIFF(MINUTE, evo.FechaApertura, evo.FechaActualizacion))
            , DATEDIFF(MINUTE, evo.FechaAnterior, evo.FechaActualizacion)
        ) / @MinutosPorHora AS HorasDesdeAnterior
        , IIF(evo.NombreEstado <> evo.EstadoAnterior, 1, 0) AS EsCambioEstado
        , IIF(evo.GrupoAsignacion <> evo.GrupoAnterior, 1, 0) AS EsTraspasoGrupo
        , evo.IdLotePublicacion
        , lot.RelojApi AS FechaPublicacion
    FROM EventosOrdenados AS evo
    INNER JOIN ctrl.lote AS lot
        ON evo.IdLotePublicacion = lot.IdLote
    INNER JOIN gold.dim_estado AS est
        ON evo.NombreEstado = est.NombreEstado
    LEFT JOIN gold.dim_estado AS esa
        ON evo.EstadoAnterior = esa.NombreEstado
    INNER JOIN gold.dim_grupo AS gru
        ON COALESCE(evo.GrupoAsignacion, @SinGrupo) = gru.NombreGrupo
    -- El primer evento no tiene grupo anterior; uno sin grupo después del primero es "Sin grupo".
    LEFT JOIN gold.dim_grupo AS gra
        ON
            evo.OrdenEvento > 1
            AND COALESCE(evo.GrupoAnterior, @SinGrupo) = gra.NombreGrupo;

    SET @FilasTransicion = @@ROWCOUNT;

    -- Un incidente cambia cada vez que se publica uno de sus eventos: su FechaPublicacion es la
    -- mayor de sus transiciones.
    WITH PublicacionPorIncidente AS (
        SELECT
            tra.NumeroIncidente
            , MAX(tra.FechaPublicacion) AS FechaPublicacion
        FROM gold.hecho_transicion AS tra
        GROUP BY tra.NumeroIncidente
    )

    INSERT INTO gold.hecho_incidente (
        NumeroIncidente, FechaApertura, IdFechaApertura, FechaResolucion, IdFechaResolucion
        , FechaCierre, IdFechaCierre, OrigenResolucion, IdPrioridad, Impacto, Urgencia
        , IdCategoria, IdGrupo, IdUbicacion, IdCanal, IdEstado, CumpleSla, CantidadReaperturas
        , CantidadReasignaciones, CantidadEventos, HorasAResolucion, FechaPublicacion
    )
    SELECT
        inc.NumeroIncidente
        , inc.FechaApertura
        , CONVERT(INT, CONVERT(CHAR(8), inc.FechaApertura, 112)) AS IdFechaApertura
        , inc.FechaResolucion
        , CONVERT(INT, CONVERT(CHAR(8), inc.FechaResolucion, 112)) AS IdFechaResolucion
        , inc.FechaCierre
        , CONVERT(INT, CONVERT(CHAR(8), inc.FechaCierre, 112)) AS IdFechaCierre
        , inc.OrigenResolucion
        , pri.IdPrioridad
        , inc.Impacto
        , inc.Urgencia
        , cat.IdCategoria
        , gru.IdGrupo
        , ubi.IdUbicacion
        , can.IdCanal
        , est.IdEstado
        , inc.CumpleSla
        , inc.CantidadReaperturas
        , inc.CantidadReasignaciones
        , inc.CantidadEventos
        , DATEDIFF(MINUTE, inc.FechaApertura, inc.FechaResolucion) / @MinutosPorHora
            AS HorasAResolucion
        , ppi.FechaPublicacion
    FROM silver.LeerIncidentes(0) AS inc
    INNER JOIN PublicacionPorIncidente AS ppi
        ON inc.NumeroIncidente = ppi.NumeroIncidente
    INNER JOIN gold.dim_prioridad AS pri
        ON COALESCE(inc.Prioridad, @SinPrioridad) = pri.NombrePrioridad
    INNER JOIN gold.dim_categoria AS cat
        ON
            COALESCE(inc.Categoria, @SinCategoria) = cat.NombreCategoria
            AND COALESCE(inc.Subcategoria, @SinSubcategoria) = cat.NombreSubcategoria
    INNER JOIN gold.dim_grupo AS gru
        ON COALESCE(inc.GrupoAsignacion, @SinGrupo) = gru.NombreGrupo
    INNER JOIN gold.dim_ubicacion AS ubi
        ON COALESCE(inc.Ubicacion, @SinUbicacion) = ubi.NombreUbicacion
    INNER JOIN gold.dim_canal AS can
        ON COALESCE(inc.Canal, @SinCanal) = can.NombreCanal
    INNER JOIN gold.dim_estado AS est
        ON inc.NombreEstado = est.NombreEstado;

    SET @FilasIncidente = @@ROWCOUNT;

    -- K10: cada intervalo va de un evento al siguiente y se atribuye al estado del que lo abre; el
    -- primero va de la apertura al primer evento, con el estado de ese evento. Todos se recortan a
    -- la ventana de apertura a resolución (E1 y E7 de la spec), así las cuatro clases suman las
    -- horas a resolución.
    WITH Intervalos AS (
        SELECT
            tra.NumeroIncidente
            , tra.IdEstado
            , tra.FechaEvento AS Inicio
            , LEAD(tra.FechaEvento) OVER (
                PARTITION BY tra.NumeroIncidente
                ORDER BY tra.OrdenEvento
            ) AS Fin
        FROM gold.hecho_transicion AS tra
        UNION ALL
        SELECT
            tra.NumeroIncidente
            , tra.IdEstado
            , hin.FechaApertura AS Inicio
            , tra.FechaEvento AS Fin
        FROM gold.hecho_transicion AS tra
        INNER JOIN gold.hecho_incidente AS hin
            ON tra.NumeroIncidente = hin.NumeroIncidente
        WHERE tra.OrdenEvento = 1
    )

    , IntervalosRecortados AS (
        SELECT
            itv.NumeroIncidente
            , est.ClaseEstado
            , GREATEST(
                0
                , DATEDIFF(
                    MINUTE
                    , GREATEST(itv.Inicio, hin.FechaApertura)
                    , LEAST(COALESCE(itv.Fin, hin.FechaResolucion), hin.FechaResolucion)
                )
            ) AS Minutos
        FROM Intervalos AS itv
        INNER JOIN gold.hecho_incidente AS hin
            ON itv.NumeroIncidente = hin.NumeroIncidente
        INNER JOIN gold.dim_estado AS est
            ON itv.IdEstado = est.IdEstado
        WHERE
            hin.FechaApertura IS NOT NULL
            AND hin.FechaResolucion IS NOT NULL
    )

    , MinutosPorClase AS (
        SELECT
            itr.NumeroIncidente
            , SUM(IIF(itr.ClaseEstado = 'cola', itr.Minutos, 0)) AS MinutosEnCola
            , SUM(IIF(itr.ClaseEstado = 'trabajo', itr.Minutos, 0)) AS MinutosEnTrabajo
            , SUM(IIF(itr.ClaseEstado = 'espera', itr.Minutos, 0)) AS MinutosEnEspera
            -- Resolved o Closed antes de la resolución final: solo pasa con reaperturas.
            , SUM(IIF(itr.ClaseEstado IN ('resuelto', 'cerrado'), itr.Minutos, 0))
                AS MinutosEnResueltoPrevio
        FROM IntervalosRecortados AS itr
        GROUP BY itr.NumeroIncidente
    )

    UPDATE hin
    SET
        HorasEnCola = mpc.MinutosEnCola / @MinutosPorHora
        , HorasEnTrabajo = mpc.MinutosEnTrabajo / @MinutosPorHora
        , HorasEnEspera = mpc.MinutosEnEspera / @MinutosPorHora
        , HorasEnResueltoPrevio = mpc.MinutosEnResueltoPrevio / @MinutosPorHora
    FROM gold.hecho_incidente AS hin
    INNER JOIN MinutosPorClase AS mpc
        ON hin.NumeroIncidente = mpc.NumeroIncidente;
END;
GO

-- HorasDelEstado suma el estado continuo aunque cambie el grupo, y EsInicioDeEstado marca la única
-- fila con la que ese estado se cuenta.
CREATE OR ALTER VIEW gold.vw_tramo_incidente
AS
WITH Intervalos AS (
    -- Cada evento abre un intervalo hasta el siguiente, con su estado y su grupo.
    SELECT
        htr.NumeroIncidente
        , htr.OrdenEvento AS Orden
        , htr.IdEstado
        , htr.IdGrupo
        , htr.FechaEvento AS Inicio
        , LEAD(htr.FechaEvento) OVER (
            PARTITION BY htr.NumeroIncidente
            ORDER BY htr.OrdenEvento
        ) AS Fin
    FROM gold.hecho_transicion AS htr
    UNION ALL
    -- El primer intervalo va de la apertura al primer evento, con el estado y el grupo de ese
    -- evento (E7 de la spec).
    SELECT
        htr.NumeroIncidente
        , 0 AS Orden
        , htr.IdEstado
        , htr.IdGrupo
        , hin.FechaApertura AS Inicio
        , htr.FechaEvento AS Fin
    FROM gold.hecho_transicion AS htr
    INNER JOIN gold.hecho_incidente AS hin
        ON htr.NumeroIncidente = hin.NumeroIncidente
    WHERE htr.OrdenEvento = 1
)

, Recortados AS (
    SELECT
        itv.NumeroIncidente
        , itv.Orden
        , itv.IdEstado
        , itv.IdGrupo
        -- Se redondea por intervalo, como HorasDesdeAnterior en gold.hecho_transicion.
        , CONVERT(
            DECIMAL(12, 4)
            , GREATEST(
                0
                , DATEDIFF(
                    MINUTE
                    , GREATEST(itv.Inicio, hin.FechaApertura)
                    , LEAST(COALESCE(itv.Fin, hin.FechaResolucion), hin.FechaResolucion)
                )
            ) / 60.0
        ) AS Horas
    FROM Intervalos AS itv
    INNER JOIN gold.hecho_incidente AS hin
        ON itv.NumeroIncidente = hin.NumeroIncidente
    -- Sin fecha de resolución las dos comparaciones son desconocidas y el incidente no entra.
    WHERE
        hin.FechaApertura IS NOT NULL
        AND (itv.Inicio < hin.FechaResolucion OR itv.Fin <= hin.FechaResolucion)
)

, Anteriores AS (
    SELECT
        rec.NumeroIncidente
        , rec.Orden
        , rec.IdEstado
        , rec.IdGrupo
        , rec.Horas
        , LAG(rec.IdEstado) OVER (
            PARTITION BY rec.NumeroIncidente
            ORDER BY rec.Orden
        ) AS IdEstadoPrevio
        , LAG(rec.IdGrupo) OVER (
            PARTITION BY rec.NumeroIncidente
            ORDER BY rec.Orden
        ) AS IdGrupoPrevio
    FROM Recortados AS rec
)

, Marcas AS (
    SELECT
        ant.NumeroIncidente
        , ant.Orden
        , ant.IdEstado
        , ant.IdGrupo
        , ant.Horas
        -- El primer intervalo no tiene previo: la comparación es desconocida y abre estado y tramo.
        , IIF(ant.IdEstado = ant.IdEstadoPrevio, 0, 1) AS EsNuevoEstado
        , IIF(
            ant.IdEstado = ant.IdEstadoPrevio AND ant.IdGrupo = ant.IdGrupoPrevio, 0, 1
        ) AS EsNuevoTramo
    FROM Anteriores AS ant
)

, Numerados AS (
    SELECT
        mar.NumeroIncidente
        , mar.IdEstado
        , mar.IdGrupo
        , mar.Horas
        , mar.EsNuevoEstado
        , SUM(mar.EsNuevoEstado) OVER (
            PARTITION BY mar.NumeroIncidente
            ORDER BY mar.Orden
            ROWS UNBOUNDED PRECEDING
        ) AS NumeroEstado
        , SUM(mar.EsNuevoTramo) OVER (
            PARTITION BY mar.NumeroIncidente
            ORDER BY mar.Orden
            ROWS UNBOUNDED PRECEDING
        ) AS NumeroTramo
    FROM Marcas AS mar
)

, Tramos AS (
    SELECT
        num.NumeroIncidente
        , num.NumeroTramo
        , num.NumeroEstado
        , num.IdEstado
        , num.IdGrupo
        , SUM(num.Horas) AS Horas
        , MAX(num.EsNuevoEstado) AS EsInicioDeEstado
    FROM Numerados AS num
    GROUP BY
        num.NumeroIncidente
        , num.NumeroTramo
        , num.NumeroEstado
        , num.IdEstado
        , num.IdGrupo
)

SELECT
    trm.NumeroIncidente
    , trm.NumeroTramo
    , trm.IdGrupo AS IdGrupoACargo
    , est.NombreEstado
    , est.ClaseEstado
    , CONVERT(DECIMAL(12, 4), trm.Horas) AS Horas
    , CONVERT(
        DECIMAL(12, 4)
        , SUM(trm.Horas) OVER (
            PARTITION BY trm.NumeroIncidente, trm.NumeroEstado
        )
    ) AS HorasDelEstado
    , CONVERT(BIT, trm.EsInicioDeEstado) AS EsInicioDeEstado
FROM Tramos AS trm
INNER JOIN gold.dim_estado AS est
    ON trm.IdEstado = est.IdEstado;
