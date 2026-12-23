-- Propósito : entrega el grupo que tuvo cada incidente en el tiempo, para contar el backlog por grupo a cargo a una
--             fecha y los traspasos entre grupos (K8).
-- Entradas  : gold.hecho_transicion y gold.dim_grupo (roles anterior y actual).
-- Salidas   : una fila por evento que abre el incidente o cambia su grupo, en orden de incidente y evento.
-- Ejecución : la corre herramientas/extraer_estados.py; solo lectura.

SELECT
    htr.NumeroIncidente
    , htr.OrdenEvento
    , htr.FechaEvento
    , htr.EsTraspasoGrupo
    , gan.NombreGrupo AS GrupoAnterior
    , gac.NombreGrupo AS Grupo
FROM gold.hecho_transicion AS htr
INNER JOIN gold.dim_grupo AS gac
    ON htr.IdGrupo = gac.IdGrupo
LEFT JOIN gold.dim_grupo AS gan
    ON htr.IdGrupoAnterior = gan.IdGrupo
WHERE
    htr.IdGrupoAnterior IS NULL
    OR htr.IdGrupoAnterior <> htr.IdGrupo
ORDER BY htr.NumeroIncidente, htr.OrdenEvento;
