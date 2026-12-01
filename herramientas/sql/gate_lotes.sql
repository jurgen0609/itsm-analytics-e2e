-- Propósito : cuenta los lotes de la simulación del gate por estado, para exigir que todos publiquen.
-- Entradas  : ctrl.lote de la base del gate.
-- Salidas   : una fila por estado de lote, con Estado y Lotes.
-- Ejecución : la corre herramientas/gate_qa.py en la capa reglas_frena; solo lectura.

SELECT
    lot.Estado
    , COUNT(*) AS Lotes
FROM ctrl.lote AS lot
GROUP BY lot.Estado
ORDER BY lot.Estado;
