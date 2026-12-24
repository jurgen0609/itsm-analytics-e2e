-- Propósito : cuenta lo que falta en los datos del período representativo, para la página de Confianza del prototipo.
-- Entradas  : gold.hecho_incidente, gold.hecho_transicion, gold.dim_grupo y gold.dim_fecha.
-- Salidas   : una fila con los días del período y los que tienen eventos, los eventos válidos de todo el registro y,
--             de los incidentes resueltos en el período, cuántos no traen fecha de resolución en su campo, grupo o
--             todos los pasos de su historial.
-- Ejecución : la corre herramientas/extraer_estados.py; solo lectura.

WITH Resuelto AS (
    SELECT
        hin.NumeroIncidente
        , hin.OrigenResolucion
        , gru.NombreGrupo
    FROM gold.hecho_incidente AS hin
    INNER JOIN gold.dim_grupo AS gru
        ON hin.IdGrupo = gru.IdGrupo
    INNER JOIN gold.dim_fecha AS fre
        ON hin.IdFechaResolucion = fre.IdFecha
    WHERE fre.EsPeriodoRepresentativo = 1
)

, Historial AS (
    -- El sistema numera las actualizaciones desde 0: si faltan números, faltan pasos (H7).
    SELECT
        htr.NumeroIncidente
        , IIF(MAX(htr.NumeroModificacion) + 1 = COUNT(*), 0, 1) AS TieneHuecos
    FROM gold.hecho_transicion AS htr
    GROUP BY htr.NumeroIncidente
)

, Dia AS (
    SELECT
        COUNT(DISTINCT fev.IdFecha) AS Dias
        , COUNT(DISTINCT htr.IdFechaEvento) AS DiasConEventos
    FROM gold.dim_fecha AS fev
    LEFT JOIN gold.hecho_transicion AS htr
        ON fev.IdFecha = htr.IdFechaEvento
    WHERE fev.EsPeriodoRepresentativo = 1
)

SELECT
    dia.Dias
    , dia.DiasConEventos
    , (SELECT COUNT(*) FROM gold.hecho_transicion) AS EventosValidos
    , COUNT(*) AS Resueltos
    , SUM(IIF(res.OrigenResolucion = 'fuente', 0, 1)) AS FechasDelHistorial
    , SUM(IIF(res.NombreGrupo = 'Sin grupo', 1, 0)) AS SinGrupo
    , SUM(his.TieneHuecos) AS ConHuecos
FROM Resuelto AS res
INNER JOIN Historial AS his
    ON res.NumeroIncidente = his.NumeroIncidente
CROSS JOIN Dia AS dia
GROUP BY dia.Dias, dia.DiasConEventos;
