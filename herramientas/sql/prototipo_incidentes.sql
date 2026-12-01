-- Propósito : entrega los incidentes de gold con sus atributos de dimensión para armar las cifras
--             del prototipo del reporte.
-- Entradas  : gold.hecho_incidente, gold.dim_fecha (roles apertura y resolución),
--             gold.dim_prioridad, gold.dim_grupo, gold.dim_categoria y gold.dim_canal.
-- Salidas   : una fila por incidente, con sus fechas, el mes y la marca de período representativo
--             de apertura y de resolución, sus atributos y sus horas por clase de estado.
-- Ejecución : la corre herramientas/extraer_prototipo.py; solo lectura.

SELECT
    hin.NumeroIncidente
    , hin.FechaApertura
    , hin.FechaResolucion
    , hin.FechaCierre
    , fap.AnioMes AS AnioMesApertura
    , fap.EsPeriodoRepresentativo AS EsAperturaRepresentativa
    , fre.AnioMes AS AnioMesResolucion
    , fre.EsPeriodoRepresentativo AS EsResolucionRepresentativa
    , pri.NombrePrioridad
    , gru.NombreGrupo
    , cat.NombreCategoria
    , can.NombreCanal
    , hin.CumpleSla
    , hin.CantidadReaperturas
    , hin.CantidadReasignaciones
    , hin.HorasAResolucion
    , hin.HorasEnCola
    , hin.HorasEnTrabajo
    , hin.HorasEnEspera
    , hin.HorasEnResueltoPrevio
FROM gold.hecho_incidente AS hin
INNER JOIN gold.dim_prioridad AS pri
    ON hin.IdPrioridad = pri.IdPrioridad
INNER JOIN gold.dim_grupo AS gru
    ON hin.IdGrupo = gru.IdGrupo
INNER JOIN gold.dim_categoria AS cat
    ON hin.IdCategoria = cat.IdCategoria
INNER JOIN gold.dim_canal AS can
    ON hin.IdCanal = can.IdCanal
LEFT JOIN gold.dim_fecha AS fap
    ON hin.IdFechaApertura = fap.IdFecha
LEFT JOIN gold.dim_fecha AS fre
    ON hin.IdFechaResolucion = fre.IdFecha
ORDER BY hin.NumeroIncidente;
