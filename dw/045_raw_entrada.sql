-- Propósito : crea la tabla de entrada de la carga RAW: los eventos que extrajo el lote en curso,
--             con su hash, antes de decidir cuáles son nuevos.
-- Entradas  : ninguna; las filas las escribe la ingesta (ingesta/carga_raw.py).
-- Salidas   : raw.evento_incidente_entrada; una fila por hash distinto del lote en curso. Entre lotes
--             queda vacía.
-- Ejecución : lo aplica herramientas/desplegar_dw.py; reejecutable, la tabla tiene su guarda.

-- Sin clave ni FK: la llena la ingesta y raw.CargarEventosNuevos la vacía en la misma transacción.
-- Origen es la pasada que trajo el evento primero; sirve para medir qué recupera cada pasada.
-- El linter no ve el terminador de un IF que cierra el archivo: el ; queda dentro del IF.
IF OBJECT_ID(N'raw.evento_incidente_entrada', N'U') IS NULL  -- noqa: CV06
    BEGIN
        CREATE TABLE raw.evento_incidente_entrada (
            number NVARCHAR(100) NOT NULL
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
            , Origen VARCHAR(10) NOT NULL
            , IdLote INT NOT NULL
            , CONSTRAINT CK_raw_evento_incidente_entrada_Origen CHECK (
                Origen IN ('ventana', 'refresco', 'barrido')
            )
        );
    END;
