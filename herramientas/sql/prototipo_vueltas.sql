-- Propósito : cuenta los incidentes que vuelven a trabajo desde Resolved en el log, el control de
--             la tasa de reapertura (regla RA01).
-- Entradas  : gold.hecho_transicion, gold.dim_estado (roles anterior y actual) y gold.dim_fecha.
-- Salidas   : una fila con los incidentes con vuelta en todo el registro y en el período
--             representativo (por la fecha del evento de la vuelta).
-- Ejecución : la corre herramientas/extraer_prototipo.py; solo lectura.

SELECT
    COUNT(DISTINCT htr.NumeroIncidente) AS IncidentesConVuelta
    , COUNT(DISTINCT IIF(fev.EsPeriodoRepresentativo = 1, htr.NumeroIncidente, NULL))
        AS IncidentesConVueltaRepresentativo
FROM gold.hecho_transicion AS htr
INNER JOIN gold.dim_estado AS ant
    ON htr.IdEstadoAnterior = ant.IdEstado
INNER JOIN gold.dim_estado AS act
    ON htr.IdEstado = act.IdEstado
INNER JOIN gold.dim_fecha AS fev
    ON htr.IdFechaEvento = fev.IdFecha
WHERE
    ant.NombreEstado = 'Resolved'
    AND act.ClaseEstado NOT IN ('resuelto', 'cerrado');
