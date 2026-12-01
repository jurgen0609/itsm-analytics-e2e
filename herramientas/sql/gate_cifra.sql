-- Propósito : lee la regla CC01 del último lote publicado y la fecha desde la que valen las cifras de
--             la sección 8, para exigir que el gate las haya cuadrado con el log completo.
-- Entradas  : ctrl.lote, ctrl.resultado_regla y cfg.cifra_control de la base del gate.
-- Salidas   : una fila, o ninguna si no hay lotes publicados, con IdLote, RelojApi, RelojCifras,
--             Resultado, Valor y Detalle de CC01 (NULL si el lote no la registró).
-- Ejecución : la corre herramientas/gate_qa.py en la capa cifra_control; solo lectura.

WITH UltimoLote AS (
    SELECT TOP (1)
        lot.IdLote
        , lot.RelojApi
    FROM ctrl.lote AS lot
    WHERE lot.Estado = 'publicado'
    ORDER BY lot.IdLote DESC
)

, Cifras AS (
    SELECT MAX(cif.RelojDesde) AS RelojCifras
    FROM cfg.cifra_control AS cif
)

SELECT
    ult.IdLote
    , ult.RelojApi
    , cfr.RelojCifras
    , rre.Resultado
    , rre.Valor
    , rre.Detalle
FROM UltimoLote AS ult
CROSS JOIN Cifras AS cfr
LEFT JOIN ctrl.resultado_regla AS rre
    ON
        ult.IdLote = rre.IdLote
        AND rre.IdRegla = 'CC01';
