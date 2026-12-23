-- Propósito : entrega los tramos de cada incidente hasta su resolución, con el estado y el grupo que lo tenía, para
--             medir la espera por grupo a cargo y por duración.
-- Entradas  : gold.hecho_transicion, gold.hecho_incidente, gold.dim_estado y gold.dim_grupo (roles del evento que
--             abre el tramo y del que lo cierra).
-- Salidas   : una fila por evento hasta la resolución, con las horas del tramo que ese evento cierra.
-- Ejecución : la corre herramientas/extraer_estados.py; solo lectura.

SELECT
    htr.NumeroIncidente
    , htr.OrdenEvento
    , htr.HorasDesdeAnterior
    -- El primer evento no tiene anterior: su tramo empieza en la apertura y toma su propio estado y grupo (K10, E7).
    , COALESCE(ean.NombreEstado, eac.NombreEstado) AS NombreEstado
    , COALESCE(ean.ClaseEstado, eac.ClaseEstado) AS ClaseEstado
    , COALESCE(gan.NombreGrupo, gac.NombreGrupo) AS GrupoACargo
FROM gold.hecho_transicion AS htr
INNER JOIN gold.hecho_incidente AS hin
    ON htr.NumeroIncidente = hin.NumeroIncidente
INNER JOIN gold.dim_estado AS eac
    ON htr.IdEstado = eac.IdEstado
INNER JOIN gold.dim_grupo AS gac
    ON htr.IdGrupo = gac.IdGrupo
LEFT JOIN gold.dim_estado AS ean
    ON htr.IdEstadoAnterior = ean.IdEstado
LEFT JOIN gold.dim_grupo AS gan
    ON htr.IdGrupoAnterior = gan.IdGrupo
WHERE htr.FechaEvento <= hin.FechaResolucion
ORDER BY htr.NumeroIncidente, htr.OrdenEvento;
