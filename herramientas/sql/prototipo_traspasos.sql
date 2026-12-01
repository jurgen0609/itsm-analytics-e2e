-- Propósito : cuenta los traspasos entre grupos conocidos para la matriz del prototipo (K8).
-- Entradas  : gold.hecho_transicion, gold.dim_grupo (roles origen y destino) y gold.dim_fecha.
-- Salidas   : una fila por grupo origen, grupo destino y marca de período representativo del
--             evento, con la cantidad de traspasos.
-- Ejecución : la corre herramientas/extraer_prototipo.py; solo lectura.

SELECT
    gor.NombreGrupo AS GrupoOrigen
    , gde.NombreGrupo AS GrupoDestino
    , fev.EsPeriodoRepresentativo
    , COUNT(*) AS Traspasos
FROM gold.hecho_transicion AS htr
INNER JOIN gold.dim_grupo AS gor
    ON htr.IdGrupoAnterior = gor.IdGrupo
INNER JOIN gold.dim_grupo AS gde
    ON htr.IdGrupo = gde.IdGrupo
INNER JOIN gold.dim_fecha AS fev
    ON htr.IdFechaEvento = fev.IdFecha
WHERE htr.EsTraspasoGrupo = 1
GROUP BY gor.NombreGrupo, gde.NombreGrupo, fev.EsPeriodoRepresentativo
ORDER BY gor.NombreGrupo, gde.NombreGrupo, fev.EsPeriodoRepresentativo;
