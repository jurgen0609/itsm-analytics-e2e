-- Propósito : entrega el tipo de cada columna de gold, para que el producto de datos fije su esquema
--             desde el almacén y no desde los valores que trae cada fila.
-- Entradas  : INFORMATION_SCHEMA.COLUMNS del esquema gold, tablas y vistas.
-- Salidas   : una fila por columna, en el orden de su objeto, con su tipo, precisión, escala y si
--             admite nulos; solo lectura.
-- Ejecución : la corre herramientas/exportar_gold.py.

SELECT
    col.TABLE_NAME AS NombreObjeto
    , col.COLUMN_NAME AS NombreColumna
    , col.DATA_TYPE AS TipoDato
    , col.NUMERIC_PRECISION AS PrecisionNumerica
    , col.NUMERIC_SCALE AS EscalaNumerica
    , col.DATETIME_PRECISION AS PrecisionFecha
    , CAST(CASE WHEN col.IS_NULLABLE = 'YES' THEN 1 ELSE 0 END AS BIT) AS EsNulable
FROM INFORMATION_SCHEMA.COLUMNS AS col
WHERE col.TABLE_SCHEMA = 'gold'
ORDER BY
    col.TABLE_NAME
    , col.ORDINAL_POSITION;
