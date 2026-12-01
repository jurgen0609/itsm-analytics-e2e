-- Propósito : crea la capa RAW: cada versión de un evento del log ITSM tal como la sirvió la API,
--             versionada por hash de negocio y solo de agregado.
-- Entradas  : ninguna; las filas las escribe la ingesta.
-- Salidas   : raw.evento_incidente; una fila por versión distinta de un evento (HashNegocio).
-- Ejecución : lo aplica herramientas/desplegar_dw.py; reejecutable, cada objeto tiene su guarda.

-- Las 36 columnas conservan el nombre y el orden de la fuente (regla CS01) y llegan como texto:
-- el tipado es de silver. 100 caracteres son 5 veces el valor más largo medido en la fuente (18);
-- un valor mayor falla la carga en vez de truncarse.
-- HashNegocio es el sha256 de las 36 columnas, sin campos de reloj: lo calcula la ingesta.
-- IdLote es el lote de llegada; IdLotePublicacion, el que la publicó, NULL mientras esté pendiente.
IF OBJECT_ID(N'raw.evento_incidente', N'U') IS NULL
    BEGIN
        CREATE TABLE raw.evento_incidente (
            IdEvento BIGINT IDENTITY (1, 1) NOT NULL
            , number NVARCHAR(100) NOT NULL
            , incident_state NVARCHAR(100) NOT NULL
            , active NVARCHAR(100) NOT NULL
            , reassignment_count NVARCHAR(100) NOT NULL
            , reopen_count NVARCHAR(100) NOT NULL
            , sys_mod_count NVARCHAR(100) NOT NULL
            , made_sla NVARCHAR(100) NOT NULL
            , caller_id NVARCHAR(100) NOT NULL
            , opened_by NVARCHAR(100) NOT NULL
            , opened_at NVARCHAR(100) NOT NULL
            , sys_created_by NVARCHAR(100) NOT NULL
            , sys_created_at NVARCHAR(100) NOT NULL
            , sys_updated_by NVARCHAR(100) NOT NULL
            , sys_updated_at NVARCHAR(100) NOT NULL
            , contact_type NVARCHAR(100) NOT NULL
            -- CS01 exige el nombre real de la columna, aunque sea palabra clave.
            , location NVARCHAR(100) NOT NULL  -- noqa: RF04
            , category NVARCHAR(100) NOT NULL
            , subcategory NVARCHAR(100) NOT NULL
            , u_symptom NVARCHAR(100) NOT NULL
            , cmdb_ci NVARCHAR(100) NOT NULL
            , impact NVARCHAR(100) NOT NULL
            , urgency NVARCHAR(100) NOT NULL
            , priority NVARCHAR(100) NOT NULL
            , assignment_group NVARCHAR(100) NOT NULL
            , assigned_to NVARCHAR(100) NOT NULL
            , knowledge NVARCHAR(100) NOT NULL
            , u_priority_confirmation NVARCHAR(100) NOT NULL
            , notify NVARCHAR(100) NOT NULL
            , problem_id NVARCHAR(100) NOT NULL
            , rfc NVARCHAR(100) NOT NULL
            , vendor NVARCHAR(100) NOT NULL
            , caused_by NVARCHAR(100) NOT NULL
            , closed_code NVARCHAR(100) NOT NULL
            , resolved_by NVARCHAR(100) NOT NULL
            , resolved_at NVARCHAR(100) NOT NULL
            , closed_at NVARCHAR(100) NOT NULL
            , HashNegocio BINARY(32) NOT NULL
            , IdLote INT NOT NULL
            , IdLotePublicacion INT NULL
            , FechaCargaUtc DATETIME2(3) NOT NULL
            CONSTRAINT DF_raw_evento_incidente_FechaCargaUtc DEFAULT (SYSUTCDATETIME())
            , CONSTRAINT PK_raw_evento_incidente PRIMARY KEY CLUSTERED (IdEvento)
            , CONSTRAINT FK_raw_evento_incidente_lote FOREIGN KEY (IdLote)
            REFERENCES ctrl.lote (IdLote)
            , CONSTRAINT FK_raw_evento_incidente_lote_publicacion FOREIGN KEY (IdLotePublicacion)
            REFERENCES ctrl.lote (IdLote)
            , CONSTRAINT CK_raw_evento_incidente_Publicacion CHECK (IdLotePublicacion >= IdLote)
        );
    END;

-- La versión de un evento entra una sola vez: el reproceso de una ventana no duplica.
IF
    INDEXPROPERTY(
        OBJECT_ID(N'raw.evento_incidente'), N'UX_raw_evento_incidente_HashNegocio', 'IndexId'
    ) IS NULL
    BEGIN
        CREATE UNIQUE NONCLUSTERED INDEX UX_raw_evento_incidente_HashNegocio
            ON raw.evento_incidente (HashNegocio);
    END;

-- Lo pendiente de publicar es poco frente al total: el índice filtrado lo encuentra sin barrer RAW.
-- El linter no ve el terminador de un IF que cierra el archivo: el ; queda dentro del IF.
IF  -- noqa: CV06
    INDEXPROPERTY(
        OBJECT_ID(N'raw.evento_incidente'), N'IX_raw_evento_incidente_Pendiente', 'IndexId'
    ) IS NULL
    BEGIN
        CREATE NONCLUSTERED INDEX IX_raw_evento_incidente_Pendiente
            ON raw.evento_incidente (IdLote)
            WHERE IdLotePublicacion IS NULL;
    END;
