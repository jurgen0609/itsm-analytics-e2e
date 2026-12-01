-- Propósito : expone la auditoría de ctrl a la página de Calidad del reporte: cada lote, el
--             resultado de cada regla y los eventos en cuarentena.
-- Entradas  : ctrl.lote, ctrl.paso, ctrl.resultado_regla, ctrl.cuarentena, cfg.regla y
--             raw.evento_incidente.
-- Salidas   : gold.vw_calidad_lote, una fila por lote; gold.vw_calidad_regla, una fila por lote y
--             regla evaluada; gold.vw_calidad_cuarentena, una fila por evento y regla.
-- Ejecución : lo aplica herramientas/desplegar_dw.py; reejecutable (CREATE OR ALTER).

-- Las filas nuevas salen del paso carga_raw y las publicadas, del paso publicacion.
CREATE OR ALTER VIEW gold.vw_calidad_lote
AS
WITH FilasPorPaso AS (
    SELECT
        pas.IdLote
        , MAX(IIF(pas.NombrePaso = 'carga_raw', pas.FilasEscritas, NULL)) AS FilasNuevas
        , MAX(IIF(pas.NombrePaso = 'publicacion', pas.FilasEscritas, NULL)) AS FilasPublicadas
    FROM ctrl.paso AS pas
    GROUP BY pas.IdLote
)

, ResultadosPorLote AS (
    SELECT
        res.IdLote
        , SUM(IIF(res.Resultado = 'AVISA', 1, 0)) AS ReglasAvisa
        , SUM(IIF(res.Resultado = 'FRENA', 1, 0)) AS ReglasFrena
    FROM ctrl.resultado_regla AS res
    GROUP BY res.IdLote
)

SELECT
    lot.IdLote
    , lot.Estado
    , lot.RelojApi
    , lot.VentanaDesde
    , lot.VentanaHasta
    , lot.FechaInicioUtc
    , lot.FechaFinUtc
    , lot.Mensaje
    , fpp.FilasNuevas
    , fpp.FilasPublicadas
    , DATEDIFF(MILLISECOND, lot.FechaInicioUtc, lot.FechaFinUtc) / 1000.0 AS DuracionSegundos
    , COALESCE(rpl.ReglasAvisa, 0) AS ReglasAvisa
    , COALESCE(rpl.ReglasFrena, 0) AS ReglasFrena
FROM ctrl.lote AS lot
LEFT JOIN FilasPorPaso AS fpp
    ON lot.IdLote = fpp.IdLote
LEFT JOIN ResultadosPorLote AS rpl
    ON lot.IdLote = rpl.IdLote;
GO

CREATE OR ALTER VIEW gold.vw_calidad_regla
AS
SELECT
    res.IdLote
    , res.IdRegla
    , reg.NombreRegla
    , reg.Capa
    , reg.Severidad
    , reg.Unidad
    , res.Valor
    , res.Resultado
    , res.UmbralAviso
    , res.UmbralFreno
    , res.FilasAfectadas
    , res.Detalle
    , res.FechaEvaluacionUtc
FROM ctrl.resultado_regla AS res
INNER JOIN cfg.regla AS reg
    ON res.IdRegla = reg.IdRegla;
GO

-- IdLote es el lote que mandó el evento a cuarentena; IdLoteLlegada, el que lo trajo a RAW.
CREATE OR ALTER VIEW gold.vw_calidad_cuarentena
AS
SELECT
    cua.IdEvento
    , cua.IdRegla
    , reg.NombreRegla
    , cua.IdLote
    , evi.IdLote AS IdLoteLlegada
    , evi.number AS NumeroIncidente
    , evi.sys_mod_count AS NumeroModificacion
    , evi.incident_state AS NombreEstado
    , cua.Motivo
    , cua.FechaRegistroUtc
    , TRY_CONVERT(DATETIME2(0), NULLIF(evi.sys_updated_at, N'?'), 103) AS FechaActualizacion
FROM ctrl.cuarentena AS cua
INNER JOIN cfg.regla AS reg
    ON cua.IdRegla = reg.IdRegla
INNER JOIN raw.evento_incidente AS evi
    ON cua.IdEvento = evi.IdEvento;
