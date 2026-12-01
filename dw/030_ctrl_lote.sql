-- Propósito : crea la auditoría de cada corrida de la ingesta: el lote, sus pasos y la marca de agua
--             de cada fuente.
-- Entradas  : ninguna; las filas las escribe la ingesta.
-- Salidas   : ctrl.lote, una fila por corrida; ctrl.paso, una fila por lote y paso;
--             ctrl.marca_agua, una fila por fuente.
-- Ejecución : lo aplica herramientas/desplegar_dw.py; reejecutable, cada objeto tiene su guarda.

-- Las fechas de ejecución van en UTC; RelojApi y la ventana son fechas de la fuente, sin zona.
IF OBJECT_ID(N'ctrl.lote', N'U') IS NULL
    BEGIN
        CREATE TABLE ctrl.lote (
            IdLote INT IDENTITY (1, 1) NOT NULL
            , Estado VARCHAR(10) NOT NULL
            CONSTRAINT DF_ctrl_lote_Estado DEFAULT ('en_curso')
            , FechaInicioUtc DATETIME2(3) NOT NULL
            CONSTRAINT DF_ctrl_lote_FechaInicioUtc DEFAULT (SYSUTCDATETIME())
            , FechaFinUtc DATETIME2(3) NULL
            , RelojApi DATETIME2(0) NULL
            , VentanaDesde DATETIME2(0) NULL
            , VentanaHasta DATETIME2(0) NULL
            , Mensaje NVARCHAR(4000) NULL
            , CONSTRAINT PK_ctrl_lote PRIMARY KEY CLUSTERED (IdLote)
            , CONSTRAINT CK_ctrl_lote_Estado CHECK (
                Estado IN ('en_curso', 'publicado', 'frenado', 'fallido')
            )
            , CONSTRAINT CK_ctrl_lote_Fin CHECK (
                (Estado = 'en_curso' AND FechaFinUtc IS NULL)
                OR (Estado <> 'en_curso' AND FechaFinUtc IS NOT NULL)
            )
            , CONSTRAINT CK_ctrl_lote_Ventana CHECK (VentanaDesde <= VentanaHasta)
        );
    END;

-- Dos corridas a la vez no pueden abrir lote: el índice admite una sola fila en curso.
IF INDEXPROPERTY(OBJECT_ID(N'ctrl.lote'), N'UX_ctrl_lote_EnCurso', 'IndexId') IS NULL
    BEGIN
        CREATE UNIQUE NONCLUSTERED INDEX UX_ctrl_lote_EnCurso
            ON ctrl.lote (Estado)
            WHERE Estado = 'en_curso';
    END;

IF OBJECT_ID(N'ctrl.paso', N'U') IS NULL
    BEGIN
        CREATE TABLE ctrl.paso (
            IdPaso INT IDENTITY (1, 1) NOT NULL
            , IdLote INT NOT NULL
            , NombrePaso VARCHAR(20) NOT NULL
            , Estado VARCHAR(10) NOT NULL
            CONSTRAINT DF_ctrl_paso_Estado DEFAULT ('en_curso')
            , FechaInicioUtc DATETIME2(3) NOT NULL
            CONSTRAINT DF_ctrl_paso_FechaInicioUtc DEFAULT (SYSUTCDATETIME())
            , FechaFinUtc DATETIME2(3) NULL
            , FilasLeidas INT NULL
            , FilasEscritas INT NULL
            , Mensaje NVARCHAR(4000) NULL
            , CONSTRAINT PK_ctrl_paso PRIMARY KEY CLUSTERED (IdPaso)
            , CONSTRAINT FK_ctrl_paso_lote FOREIGN KEY (IdLote) REFERENCES ctrl.lote (IdLote)
            , CONSTRAINT UQ_ctrl_paso_LotePaso UNIQUE (IdLote, NombrePaso)
            , CONSTRAINT CK_ctrl_paso_NombrePaso CHECK (
                NombrePaso IN (
                    'ventana', 'refresco', 'barrido', 'carga_raw', 'calidad', 'publicacion'
                )
            )
            , CONSTRAINT CK_ctrl_paso_Estado CHECK (
                Estado IN ('en_curso', 'ok', 'fallido', 'omitido')
            )
            , CONSTRAINT CK_ctrl_paso_Filas CHECK (FilasLeidas >= 0 AND FilasEscritas >= 0)
        );
    END;

-- Una fila por fuente: sumar una fuente ITSM es sumar una fila, no una tabla.
-- El linter no ve el terminador de un IF que cierra el archivo: el ; queda dentro del IF.
IF OBJECT_ID(N'ctrl.marca_agua', N'U') IS NULL  -- noqa: CV06
    BEGIN
        CREATE TABLE ctrl.marca_agua (
            NombreFuente VARCHAR(50) NOT NULL
            , MarcaAgua DATETIME2(0) NOT NULL
            , IdLote INT NOT NULL
            , FechaActualizacionUtc DATETIME2(3) NOT NULL
            CONSTRAINT DF_ctrl_marca_agua_FechaActualizacionUtc DEFAULT (SYSUTCDATETIME())
            , CONSTRAINT PK_ctrl_marca_agua PRIMARY KEY CLUSTERED (NombreFuente)
            , CONSTRAINT FK_ctrl_marca_agua_lote FOREIGN KEY (IdLote)
            REFERENCES ctrl.lote (IdLote)
        );
    END;
