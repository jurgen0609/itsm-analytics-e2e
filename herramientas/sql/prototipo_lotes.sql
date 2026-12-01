-- Propósito : entrega el historial de lotes para la página de Calidad del prototipo.
-- Entradas  : gold.vw_calidad_lote.
-- Salidas   : una fila por lote, en el orden del reloj de la API, con su estado, filas nuevas y
--             publicadas y reglas en aviso y en freno.
-- Ejecución : la corre herramientas/extraer_prototipo.py; solo lectura.

SELECT
    vcl.IdLote
    , vcl.Estado
    , vcl.RelojApi
    , vcl.FilasNuevas
    , vcl.FilasPublicadas
    , vcl.ReglasAvisa
    , vcl.ReglasFrena
FROM gold.vw_calidad_lote AS vcl
ORDER BY vcl.RelojApi, vcl.IdLote;
