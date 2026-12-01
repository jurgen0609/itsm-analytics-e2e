-- Propósito : crea la configuración declarativa del pipeline: las reglas de calidad de la sección 7
--             de la spec y los parámetros de la ingesta.
-- Entradas  : ninguna; los valores los carga dw/090_semilla_cfg.sql.
-- Salidas   : cfg.regla, una fila por regla de calidad; cfg.parametro, una fila por parámetro.
-- Ejecución : lo aplica herramientas/desplegar_dw.py; reejecutable, cada tabla tiene su guarda.

-- Severidad es la máxima que la regla puede dar: FRENA si el valor supera UmbralFreno; si no,
-- AVISA si supera UmbralAviso; si no, OK. Los CHECK amarran la severidad a los umbrales.
IF OBJECT_ID(N'cfg.regla', N'U') IS NULL
    BEGIN
        CREATE TABLE cfg.regla (
            IdRegla CHAR(4) NOT NULL
            , NombreRegla NVARCHAR(100) NOT NULL
            , Descripcion NVARCHAR(400) NOT NULL
            , Capa VARCHAR(10) NOT NULL
            , Severidad VARCHAR(5) NOT NULL
            , Medida NVARCHAR(200) NOT NULL
            , Unidad VARCHAR(20) NOT NULL
            , UmbralAviso DECIMAL(18, 4) NULL
            , UmbralFreno DECIMAL(18, 4) NULL
            , EnviaACuarentena BIT NOT NULL
            , EsActiva BIT NOT NULL
            , OrigenUmbral NVARCHAR(200) NOT NULL
            , CONSTRAINT PK_cfg_regla PRIMARY KEY CLUSTERED (IdRegla)
            , CONSTRAINT CK_cfg_regla_IdRegla CHECK (IdRegla LIKE '[A-Z][A-Z][0-9][0-9]')
            , CONSTRAINT CK_cfg_regla_Capa CHECK (Capa IN ('raw', 'silver', 'gold', 'ctrl'))
            , CONSTRAINT CK_cfg_regla_Unidad CHECK (
                Unidad IN (
                    'columnas', 'eventos', 'incidentes', 'subcategorias', 'porcentaje', 'horas'
                    , 'cifras'
                )
            )
            , CONSTRAINT CK_cfg_regla_Severidad CHECK (
                (Severidad = 'FRENA' AND UmbralFreno IS NOT NULL)
                OR (Severidad = 'AVISA' AND UmbralFreno IS NULL AND UmbralAviso IS NOT NULL)
            )
            , CONSTRAINT CK_cfg_regla_OrdenUmbrales CHECK (
                UmbralAviso IS NULL OR UmbralFreno IS NULL OR UmbralAviso < UmbralFreno
            )
        );
    END;

-- El linter no ve el terminador de un IF que cierra el archivo: el ; queda dentro del IF.
IF OBJECT_ID(N'cfg.parametro', N'U') IS NULL  -- noqa: CV06
    BEGIN
        CREATE TABLE cfg.parametro (
            CodigoParametro VARCHAR(60) NOT NULL
            , Valor DECIMAL(18, 4) NOT NULL
            , Unidad VARCHAR(20) NOT NULL
            , Descripcion NVARCHAR(300) NOT NULL
            , CONSTRAINT PK_cfg_parametro PRIMARY KEY CLUSTERED (CodigoParametro)
            , CONSTRAINT CK_cfg_parametro_Valor CHECK (Valor >= 0)
            , CONSTRAINT CK_cfg_parametro_Unidad CHECK (
                Unidad IN ('minutos', 'horas', 'dias', 'incidentes', 'lotes', 'corridas')
            )
        );
    END;
