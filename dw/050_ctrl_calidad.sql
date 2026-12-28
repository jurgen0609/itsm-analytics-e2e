-- Propósito : crea el registro de calidad de cada lote: el resultado de cada regla y los eventos
--             que una regla manda a cuarentena.
-- Entradas  : ninguna; las filas las escribe la evaluación de reglas.
-- Salidas   : ctrl.resultado_regla, una fila por lote y regla; ctrl.cuarentena, una fila por evento
--             y regla.
-- Ejecución : lo aplica herramientas/desplegar_dw.py; reejecutable, cada tabla tiene su guarda.

-- Los umbrales se copian de cfg.regla al evaluar: recalibrar después no reescribe la auditoría.
IF OBJECT_ID(N'ctrl.resultado_regla', N'U') IS NULL
    BEGIN
        CREATE TABLE ctrl.resultado_regla (
            IdLote INT NOT NULL
            , IdRegla CHAR(4) NOT NULL
            , Valor DECIMAL(18, 4) NOT NULL
            , FilasAfectadas INT NULL
            , Resultado VARCHAR(5) NOT NULL
            , UmbralAviso DECIMAL(18, 4) NULL
            , UmbralFreno DECIMAL(18, 4) NULL
            , Detalle NVARCHAR(4000) NULL
            , FechaEvaluacionUtc DATETIME2(3) NOT NULL
            CONSTRAINT DF_ctrl_resultado_regla_FechaEvaluacionUtc DEFAULT (SYSUTCDATETIME())
            , CONSTRAINT PK_ctrl_resultado_regla PRIMARY KEY CLUSTERED (IdLote, IdRegla)
            , CONSTRAINT FK_ctrl_resultado_regla_lote FOREIGN KEY (IdLote)
            REFERENCES ctrl.lote (IdLote)
            , CONSTRAINT FK_ctrl_resultado_regla_regla FOREIGN KEY (IdRegla)
            REFERENCES cfg.regla (IdRegla)
            , CONSTRAINT CK_ctrl_resultado_regla_Resultado CHECK (
                Resultado IN ('OK', 'AVISA', 'FRENA')
            )
            , CONSTRAINT CK_ctrl_resultado_regla_Filas CHECK (FilasAfectadas >= 0)
        );
    END;

-- Un evento queda en cuarentena una vez por regla: reevaluar un lote frenado no duplica.
-- El linter no ve el terminador de un IF que cierra el archivo: el ; queda dentro del IF.
IF OBJECT_ID(N'ctrl.cuarentena', N'U') IS NULL  -- noqa: CV06
    BEGIN
        CREATE TABLE ctrl.cuarentena (
            IdCuarentena BIGINT IDENTITY (1, 1) NOT NULL
            , IdEvento BIGINT NOT NULL
            , IdRegla CHAR(4) NOT NULL
            , IdLote INT NOT NULL
            , Motivo NVARCHAR(400) NOT NULL
            , FechaRegistroUtc DATETIME2(3) NOT NULL
            CONSTRAINT DF_ctrl_cuarentena_FechaRegistroUtc DEFAULT (SYSUTCDATETIME())
            , CONSTRAINT PK_ctrl_cuarentena PRIMARY KEY CLUSTERED (IdCuarentena)
            , CONSTRAINT FK_ctrl_cuarentena_evento FOREIGN KEY (IdEvento)
            REFERENCES raw.evento_incidente (IdEvento)
            , CONSTRAINT FK_ctrl_cuarentena_regla FOREIGN KEY (IdRegla)
            REFERENCES cfg.regla (IdRegla)
            , CONSTRAINT FK_ctrl_cuarentena_lote FOREIGN KEY (IdLote)
            REFERENCES ctrl.lote (IdLote)
            , CONSTRAINT UQ_ctrl_cuarentena_EventoRegla UNIQUE (IdEvento, IdRegla)
        );
    END;
