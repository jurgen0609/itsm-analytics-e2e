-- Propósito : resume cada regla de calidad con su resultado en el último lote y cuántos lotes avisó
--             o frenó, para la tabla de la página de Calidad del prototipo.
-- Entradas  : cfg.regla y gold.vw_calidad_regla.
-- Salidas   : una fila por regla declarada, con su capa, severidad, valor y resultado del último
--             lote y la cantidad de lotes en aviso y en freno.
-- Ejecución : la corre herramientas/extraer_prototipo.py; solo lectura.

WITH UltimoLote AS (
    SELECT MAX(vcr.IdLote) AS IdLote
    FROM gold.vw_calidad_regla AS vcr
)

, LotesPorResultado AS (
    SELECT
        vcr.IdRegla
        , SUM(IIF(vcr.Resultado = 'AVISA', 1, 0)) AS LotesAvisa
        , SUM(IIF(vcr.Resultado = 'FRENA', 1, 0)) AS LotesFrena
    FROM gold.vw_calidad_regla AS vcr
    GROUP BY vcr.IdRegla
)

SELECT
    reg.IdRegla
    , reg.NombreRegla
    , reg.Capa
    , reg.Severidad
    , reg.Unidad
    , ult.Valor
    , ult.Resultado
    , COALESCE(lpr.LotesAvisa, 0) AS LotesAvisa
    , COALESCE(lpr.LotesFrena, 0) AS LotesFrena
FROM cfg.regla AS reg
LEFT JOIN gold.vw_calidad_regla AS ult
    ON
        reg.IdRegla = ult.IdRegla
        AND ult.IdLote = (SELECT ulo.IdLote FROM UltimoLote AS ulo)
LEFT JOIN LotesPorResultado AS lpr
    ON reg.IdRegla = lpr.IdRegla
ORDER BY reg.IdRegla;
