-- Propósito : describe el catálogo de los esquemas del almacén en filas comparables, para que el
--             despliegue sepa qué cambió entre antes y después de aplicar el DDL.
-- Entradas  : las vistas de catálogo sys.* de la base conectada.
-- Salidas   : una fila por esquema, columna, índice, CHECK, FK y módulo de raw, silver, gold,
--             ctrl y cfg, con Tipo, Objeto y Detalle.
-- Ejecución : la corre herramientas/desplegar_dw.py antes y después del DDL; solo lectura.
-- Las columnas *_desc del catálogo traen una collation distinta de la base: van con DATABASE_DEFAULT.
WITH Esquemas AS (
    SELECT
        sch.schema_id AS IdEsquema
        , sch.name AS NombreEsquema
    FROM sys.schemas AS sch
    WHERE sch.name IN (N'raw', N'silver', N'gold', N'ctrl', N'cfg')
)

, Objetos AS (
    SELECT
        obj.object_id AS IdObjeto
        , obj.type AS TipoObjeto
        , obj.type_desc COLLATE DATABASE_DEFAULT AS DescripcionTipo
        , CONCAT(esq.NombreEsquema, N'.', obj.name) AS NombreCompleto
    FROM sys.objects AS obj
    INNER JOIN Esquemas AS esq
        ON obj.schema_id = esq.IdEsquema
)

, ColumnasIndice AS (
    SELECT
        ixc.object_id AS IdObjeto
        , ixc.index_id AS IdIndice
        , STRING_AGG(
            CONCAT(
                col.name
                , IIF(ixc.is_descending_key = 1, N' DESC', N'')
                , IIF(ixc.is_included_column = 1, N' INCLUDE', N'')
            )
            , N', '
        ) WITHIN GROUP (
            ORDER BY ixc.is_included_column, ixc.key_ordinal, col.name
        ) AS ListaColumnas
    FROM sys.index_columns AS ixc
    INNER JOIN sys.columns AS col
        ON
            ixc.object_id = col.object_id
            AND ixc.column_id = col.column_id
    GROUP BY
        ixc.object_id
        , ixc.index_id
)

, ColumnasForanea AS (
    SELECT
        fkc.constraint_object_id AS IdForanea
        , STRING_AGG(CONCAT(cpa.name, N' -> ', cre.name), N', ') WITHIN GROUP (
            ORDER BY fkc.constraint_column_id
        ) AS ListaColumnas
    FROM sys.foreign_key_columns AS fkc
    INNER JOIN sys.columns AS cpa
        ON
            fkc.parent_object_id = cpa.object_id
            AND fkc.parent_column_id = cpa.column_id
    INNER JOIN sys.columns AS cre
        ON
            fkc.referenced_object_id = cre.object_id
            AND fkc.referenced_column_id = cre.column_id
    GROUP BY fkc.constraint_object_id
)

SELECT
    N'esquema' AS Tipo
    , esq.NombreEsquema AS Objeto
    , N'' AS Detalle
FROM Esquemas AS esq

UNION ALL

-- CONCAT con etiquetas en vez de CONCAT_WS: un NULL no se confunde con el valor del atributo siguiente.
-- precision es palabra reservada y definition no la parsea el linter: las dos van entre corchetes.
SELECT
    N'columna' AS Tipo
    , CONCAT(ojt.NombreCompleto, N'.', col.name) AS Objeto
    , CONCAT(
        typ.name, N'(', col.max_length, N',', col.[precision], N',', col.scale, N')'
        , N' orden=', col.column_id
        , N' nulo=', col.is_nullable
        , N' collation=', col.collation_name
        , N' identidad=', col.is_identity
        , N' default=', dfc.name, N' ', dfc.[definition]
        , N' calculada=', cmp.[definition]
    ) AS Detalle
FROM sys.columns AS col
INNER JOIN Objetos AS ojt
    ON col.object_id = ojt.IdObjeto
INNER JOIN sys.types AS typ
    ON col.user_type_id = typ.user_type_id
LEFT JOIN sys.default_constraints AS dfc
    ON col.default_object_id = dfc.object_id
LEFT JOIN sys.computed_columns AS cmp
    ON
        col.object_id = cmp.object_id
        AND col.column_id = cmp.column_id
WHERE ojt.TipoObjeto IN ('U', 'V')

UNION ALL

SELECT
    N'indice' AS Tipo
    , CONCAT(ojt.NombreCompleto, N'.', idx.name) AS Objeto
    , CONCAT(
        idx.type_desc COLLATE DATABASE_DEFAULT
        , N' unico=', idx.is_unique
        , N' pk=', idx.is_primary_key
        , N' restriccion=', idx.is_unique_constraint
        , N' filtro=', idx.filter_definition
        , N' columnas=', cix.ListaColumnas
    ) AS Detalle
FROM sys.indexes AS idx
INNER JOIN Objetos AS ojt
    ON idx.object_id = ojt.IdObjeto
LEFT JOIN ColumnasIndice AS cix
    ON
        idx.object_id = cix.IdObjeto
        AND idx.index_id = cix.IdIndice
WHERE idx.name IS NOT NULL

UNION ALL

SELECT
    N'check' AS Tipo
    , CONCAT(ojt.NombreCompleto, N'.', chk.name) AS Objeto
    , chk.[definition] AS Detalle
FROM sys.check_constraints AS chk
INNER JOIN Objetos AS ojt
    ON chk.parent_object_id = ojt.IdObjeto

UNION ALL

SELECT
    N'fk' AS Tipo
    , CONCAT(ojt.NombreCompleto, N'.', fky.name) AS Objeto
    , CONCAT(
        OBJECT_SCHEMA_NAME(fky.referenced_object_id), N'.', OBJECT_NAME(fky.referenced_object_id)
        , N' (', cfk.ListaColumnas, N')'
        , N' borrar=', fky.delete_referential_action_desc COLLATE DATABASE_DEFAULT
        , N' actualizar=', fky.update_referential_action_desc COLLATE DATABASE_DEFAULT
    ) AS Detalle
FROM sys.foreign_keys AS fky
INNER JOIN Objetos AS ojt
    ON fky.parent_object_id = ojt.IdObjeto
INNER JOIN ColumnasForanea AS cfk
    ON fky.object_id = cfk.IdForanea

UNION ALL

-- La definición de vistas y procedimientos se compara por hash: puede pasar de 4.000 caracteres.
SELECT
    N'modulo' AS Tipo
    , ojt.NombreCompleto AS Objeto
    , CONCAT(
        ojt.DescripcionTipo, N' '
        , CONVERT(CHAR(64), HASHBYTES('SHA2_256', mdl.[definition]), 2)
    ) AS Detalle
FROM sys.sql_modules AS mdl
INNER JOIN Objetos AS ojt
    ON mdl.object_id = ojt.IdObjeto;
