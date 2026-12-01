-- Propósito : entrega las cifras de control acordadas en la spec, para cuadrar el prototipo.
-- Entradas  : cfg.cifra_control.
-- Salidas   : una fila por cifra, con su código, nombre y valor esperado.
-- Ejecución : la corre herramientas/extraer_prototipo.py; solo lectura.

SELECT
    cco.CodigoCifra
    , cco.NombreCifra
    , cco.ValorEsperado
FROM cfg.cifra_control AS cco
ORDER BY cco.CodigoCifra;
