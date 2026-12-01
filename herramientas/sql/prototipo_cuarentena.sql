-- Propósito : cuenta los eventos en cuarentena por regla para la página de Calidad del prototipo.
-- Entradas  : gold.vw_calidad_cuarentena.
-- Salidas   : una fila por regla con eventos en cuarentena, con la cantidad de eventos y de
--             incidentes afectados.
-- Ejecución : la corre herramientas/extraer_prototipo.py; solo lectura.

SELECT
    vcc.IdRegla
    , vcc.NombreRegla
    , COUNT(*) AS Eventos
    , COUNT(DISTINCT vcc.NumeroIncidente) AS Incidentes
FROM gold.vw_calidad_cuarentena AS vcc
GROUP BY vcc.IdRegla, vcc.NombreRegla
ORDER BY vcc.IdRegla;
