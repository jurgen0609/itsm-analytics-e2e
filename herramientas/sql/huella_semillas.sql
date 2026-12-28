-- Propósito : resume cada fila de configuración de cfg en un hash, para que el despliegue detecte
--             una semilla que cambió.
-- Entradas  : cfg.regla, cfg.estado, cfg.matriz_prioridad, cfg.parametro, cfg.cifra_control y
--             cfg.periodo; tienen que existir antes de correr la consulta.
-- Salidas   : una fila por regla, estado, par de la matriz, parámetro, cifra y período, con Tipo,
--             Objeto y Detalle (sha256 de la fila).
-- Ejecución : la corre herramientas/desplegar_dw.py antes y después del DDL; solo lectura.

-- INCLUDE_NULL_VALUES: un umbral que pasa a NULL cambia el hash.
SELECT
    N'semilla' AS Tipo
    , CONCAT(N'cfg.regla.', reg.IdRegla) AS Objeto
    , CONVERT(
        CHAR(64)
        , HASHBYTES(
            'SHA2_256'
            , (
                SELECT
                    reg.NombreRegla
                    , reg.Descripcion
                    , reg.Capa
                    , reg.Severidad
                    , reg.Medida
                    , reg.Unidad
                    , reg.UmbralAviso
                    , reg.UmbralFreno
                    , reg.EnviaACuarentena
                    , reg.EsActiva
                    , reg.OrigenUmbral
                FOR JSON PATH, WITHOUT_ARRAY_WRAPPER, INCLUDE_NULL_VALUES
            )
        )
        , 2
    ) AS Detalle
FROM cfg.regla AS reg

UNION ALL

SELECT
    N'semilla' AS Tipo
    , CONCAT(N'cfg.estado.', est.NombreEstado) AS Objeto
    , CONVERT(
        CHAR(64)
        , HASHBYTES(
            'SHA2_256'
            , (
                SELECT
                    est.ClaseEstado
                    , est.Orden
                FOR JSON PATH, WITHOUT_ARRAY_WRAPPER, INCLUDE_NULL_VALUES
            )
        )
        , 2
    ) AS Detalle
FROM cfg.estado AS est

UNION ALL

SELECT
    N'semilla' AS Tipo
    , CONCAT(N'cfg.matriz_prioridad.', mat.Impacto, N'|', mat.Urgencia) AS Objeto
    , CONVERT(CHAR(64), HASHBYTES('SHA2_256', mat.Prioridad), 2) AS Detalle
FROM cfg.matriz_prioridad AS mat

UNION ALL

SELECT
    N'semilla' AS Tipo
    , CONCAT(N'cfg.parametro.', par.CodigoParametro) AS Objeto
    , CONVERT(
        CHAR(64)
        , HASHBYTES(
            'SHA2_256'
            , (
                SELECT
                    par.Valor
                    , par.Unidad
                    , par.Descripcion
                FOR JSON PATH, WITHOUT_ARRAY_WRAPPER, INCLUDE_NULL_VALUES
            )
        )
        , 2
    ) AS Detalle
FROM cfg.parametro AS par

UNION ALL

SELECT
    N'semilla' AS Tipo
    , CONCAT(N'cfg.cifra_control.', cif.CodigoCifra) AS Objeto
    , CONVERT(
        CHAR(64)
        , HASHBYTES(
            'SHA2_256'
            , (
                SELECT
                    cif.NombreCifra
                    , cif.ValorEsperado
                    , cif.RelojDesde
                    , cif.Origen
                FOR JSON PATH, WITHOUT_ARRAY_WRAPPER, INCLUDE_NULL_VALUES
            )
        )
        , 2
    ) AS Detalle
FROM cfg.cifra_control AS cif

UNION ALL

SELECT
    N'semilla' AS Tipo
    , CONCAT(N'cfg.periodo.', per.CodigoPeriodo) AS Objeto
    , CONVERT(
        CHAR(64)
        , HASHBYTES(
            'SHA2_256'
            , (
                SELECT
                    per.FechaDesde
                    , per.FechaHasta
                    , per.Descripcion
                FOR JSON PATH, WITHOUT_ARRAY_WRAPPER, INCLUDE_NULL_VALUES
            )
        )
        , 2
    ) AS Detalle
FROM cfg.periodo AS per;
