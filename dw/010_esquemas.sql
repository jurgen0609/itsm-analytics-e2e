-- Propósito : crea los esquemas del almacén: raw, silver y gold para las capas del dato, ctrl para
--             la auditoría de cada corrida y cfg para la configuración declarativa.
-- Entradas  : ninguna.
-- Salidas   : los esquemas raw, silver, gold, ctrl y cfg, de dbo.
-- Ejecución : lo aplica herramientas/desplegar_dw.py; reejecutable, cada esquema tiene su guarda.

-- CREATE SCHEMA tiene que ser la única sentencia de su lote: por eso va dentro de EXEC.
IF SCHEMA_ID(N'raw') IS NULL EXEC (N'CREATE SCHEMA raw AUTHORIZATION dbo;');
IF SCHEMA_ID(N'silver') IS NULL EXEC (N'CREATE SCHEMA silver AUTHORIZATION dbo;');
IF SCHEMA_ID(N'gold') IS NULL EXEC (N'CREATE SCHEMA gold AUTHORIZATION dbo;');
IF SCHEMA_ID(N'ctrl') IS NULL EXEC (N'CREATE SCHEMA ctrl AUTHORIZATION dbo;');
-- El linter no ve el terminador de un IF que cierra el archivo: el ; queda dentro del IF.
IF SCHEMA_ID(N'cfg') IS NULL EXEC (N'CREATE SCHEMA cfg AUTHORIZATION dbo;');  -- noqa: CV06
