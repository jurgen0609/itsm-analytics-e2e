-- Propósito : resume las reglas que no dieron OK en la simulación del gate: FRENA bloquea, AVISA se
--             informa.
-- Entradas  : ctrl.resultado_regla de la base del gate.
-- Salidas   : una fila por resultado y regla distintos de OK, con Resultado, IdRegla y Lotes (los
--             lotes en que la regla dio ese resultado).
-- Ejecución : la corre herramientas/gate_qa.py en la capa reglas_frena; solo lectura.

SELECT
    rre.Resultado
    , rre.IdRegla
    , COUNT(*) AS Lotes
FROM ctrl.resultado_regla AS rre
WHERE rre.Resultado <> 'OK'
GROUP BY rre.Resultado, rre.IdRegla
ORDER BY rre.Resultado, rre.IdRegla;
