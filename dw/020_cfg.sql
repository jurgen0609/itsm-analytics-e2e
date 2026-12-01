-- Propósito : crea la configuración declarativa del pipeline: las reglas de calidad de la sección 7
--             de la spec, los dominios que usan las reglas y los parámetros de la ingesta.
-- Entradas  : ninguna; los valores los carga dw/090_semilla_cfg.sql.
-- Salidas   : cfg.regla, una fila por regla de calidad; cfg.estado, una fila por estado del
--             dominio; cfg.matriz_prioridad, una fila por par de impacto y urgencia;
--             cfg.parametro, una fila por parámetro.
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

-- Dominio de incident_state para la regla ES01; la clase agrupa los estados para el tiempo en
-- cola, trabajo y espera (decisión D2 de la spec).
IF OBJECT_ID(N'cfg.estado', N'U') IS NULL
    BEGIN
        CREATE TABLE cfg.estado (
            NombreEstado NVARCHAR(100) NOT NULL
            , ClaseEstado VARCHAR(10) NOT NULL
            , Orden TINYINT NOT NULL
            , CONSTRAINT PK_cfg_estado PRIMARY KEY CLUSTERED (NombreEstado)
            , CONSTRAINT UQ_cfg_estado_Orden UNIQUE (Orden)
            , CONSTRAINT CK_cfg_estado_ClaseEstado CHECK (
                ClaseEstado IN ('cola', 'trabajo', 'espera', 'resuelto', 'cerrado')
            )
        );
    END;

-- Matriz de impact y urgency que fija priority, para la regla PR01.
IF OBJECT_ID(N'cfg.matriz_prioridad', N'U') IS NULL
    BEGIN
        CREATE TABLE cfg.matriz_prioridad (
            Impacto NVARCHAR(100) NOT NULL
            , Urgencia NVARCHAR(100) NOT NULL
            , Prioridad NVARCHAR(100) NOT NULL
            , CONSTRAINT PK_cfg_matriz_prioridad PRIMARY KEY CLUSTERED (Impacto, Urgencia)
        );
    END;

IF OBJECT_ID(N'cfg.parametro', N'U') IS NULL
    BEGIN
        CREATE TABLE cfg.parametro (
            CodigoParametro VARCHAR(60) NOT NULL
            , Valor DECIMAL(18, 4) NOT NULL
            , Unidad VARCHAR(20) NOT NULL
            , Descripcion NVARCHAR(300) NOT NULL
            , CONSTRAINT PK_cfg_parametro PRIMARY KEY CLUSTERED (CodigoParametro)
            , CONSTRAINT CK_cfg_parametro_Valor CHECK (Valor >= 0)
            , CONSTRAINT CK_cfg_parametro_Unidad CHECK (
                Unidad IN (
                    'minutos', 'horas', 'dias', 'incidentes', 'lotes', 'corridas', 'eventos'
                )
            )
        );
    END;

-- Una base desplegada antes de que existiera la unidad eventos recibe la restricción nueva, con la
-- misma lista que el CREATE para que la huella del catálogo coincida.
-- El linter no ve el terminador de un IF que cierra el archivo: el ; queda dentro del IF.
IF  -- noqa: CV06
    EXISTS (
        SELECT 1
        FROM sys.check_constraints AS chk
        WHERE
            chk.parent_object_id = OBJECT_ID(N'cfg.parametro')
            AND chk.name = N'CK_cfg_parametro_Unidad'
            AND chk.[definition] NOT LIKE N'%''eventos''%'
    )
    BEGIN
        ALTER TABLE cfg.parametro DROP CONSTRAINT CK_cfg_parametro_Unidad;
        ALTER TABLE cfg.parametro ADD CONSTRAINT CK_cfg_parametro_Unidad CHECK (
            Unidad IN (
                'minutos', 'horas', 'dias', 'incidentes', 'lotes', 'corridas', 'eventos'
            )
        );
    END;
