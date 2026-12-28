-- Propósito : crea la estrella de gold que lee el modelo semántico: siete dimensiones y dos hechos
--             con el grano de la sección 4 de la spec.
-- Entradas  : ninguna; las filas las escribe gold.PublicarGold al publicar cada lote.
-- Salidas   : gold.dim_fecha, una fila por día; gold.dim_prioridad, una por prioridad;
--             gold.dim_categoria, una por par de categoría y subcategoría; gold.dim_grupo, una por
--             grupo de asignación; gold.dim_ubicacion, una por ubicación; gold.dim_canal, una por
--             canal; gold.dim_estado, una por estado; gold.hecho_incidente, una por incidente;
--             gold.hecho_transicion, una por evento del log fuera de cuarentena.
-- Ejecución : lo aplica herramientas/desplegar_dw.py; reejecutable, cada tabla tiene su guarda.

-- La clave aaaammdd se lee sin tabla de traducción y ordena igual que la fecha.
IF OBJECT_ID(N'gold.dim_fecha', N'U') IS NULL
    BEGIN
        CREATE TABLE gold.dim_fecha (
            IdFecha INT NOT NULL
            , Fecha DATE NOT NULL
            , Anio SMALLINT NOT NULL
            , Trimestre TINYINT NOT NULL
            , Mes TINYINT NOT NULL
            , NombreMes NVARCHAR(10) NOT NULL
            , PrimerDiaMes DATE NOT NULL
            , AnioMes CHAR(7) NOT NULL
            , DiaSemana TINYINT NOT NULL
            , NombreDia NVARCHAR(10) NOT NULL
            , EsFinDeSemana BIT NOT NULL
            , EsPeriodoRepresentativo BIT NOT NULL
            , CONSTRAINT PK_gold_dim_fecha PRIMARY KEY CLUSTERED (IdFecha)
            , CONSTRAINT UQ_gold_dim_fecha_Fecha UNIQUE (Fecha)
            , CONSTRAINT CK_gold_dim_fecha_DiaSemana CHECK (DiaSemana BETWEEN 1 AND 7)
        );
    END;

-- Las dimensiones de texto llevan clave sustituta estable: gold.PublicarGold las mantiene por MERGE
-- y nunca borra un miembro, así una clave no cambia entre lotes.
IF OBJECT_ID(N'gold.dim_prioridad', N'U') IS NULL
    BEGIN
        CREATE TABLE gold.dim_prioridad (
            IdPrioridad INT IDENTITY (1, 1) NOT NULL
            , NombrePrioridad NVARCHAR(100) NOT NULL
            , NivelPrioridad TINYINT NULL
            , CONSTRAINT PK_gold_dim_prioridad PRIMARY KEY CLUSTERED (IdPrioridad)
            , CONSTRAINT UQ_gold_dim_prioridad_Nombre UNIQUE (NombrePrioridad)
        );
    END;

-- El grano es el par: 48 subcategorías aparecen en más de una categoría (regla CA01).
IF OBJECT_ID(N'gold.dim_categoria', N'U') IS NULL
    BEGIN
        CREATE TABLE gold.dim_categoria (
            IdCategoria INT IDENTITY (1, 1) NOT NULL
            , NombreCategoria NVARCHAR(100) NOT NULL
            , NombreSubcategoria NVARCHAR(100) NOT NULL
            , EsSinDato BIT NOT NULL
            , CONSTRAINT PK_gold_dim_categoria PRIMARY KEY CLUSTERED (IdCategoria)
            , CONSTRAINT UQ_gold_dim_categoria_Par UNIQUE (NombreCategoria, NombreSubcategoria)
        );
    END;

IF OBJECT_ID(N'gold.dim_grupo', N'U') IS NULL
    BEGIN
        CREATE TABLE gold.dim_grupo (
            IdGrupo INT IDENTITY (1, 1) NOT NULL
            , NombreGrupo NVARCHAR(100) NOT NULL
            , EsSinDato BIT NOT NULL
            , CONSTRAINT PK_gold_dim_grupo PRIMARY KEY CLUSTERED (IdGrupo)
            , CONSTRAINT UQ_gold_dim_grupo_Nombre UNIQUE (NombreGrupo)
        );
    END;

IF OBJECT_ID(N'gold.dim_ubicacion', N'U') IS NULL
    BEGIN
        CREATE TABLE gold.dim_ubicacion (
            IdUbicacion INT IDENTITY (1, 1) NOT NULL
            , NombreUbicacion NVARCHAR(100) NOT NULL
            , EsSinDato BIT NOT NULL
            , CONSTRAINT PK_gold_dim_ubicacion PRIMARY KEY CLUSTERED (IdUbicacion)
            , CONSTRAINT UQ_gold_dim_ubicacion_Nombre UNIQUE (NombreUbicacion)
        );
    END;

IF OBJECT_ID(N'gold.dim_canal', N'U') IS NULL
    BEGIN
        CREATE TABLE gold.dim_canal (
            IdCanal INT IDENTITY (1, 1) NOT NULL
            , NombreCanal NVARCHAR(100) NOT NULL
            , CONSTRAINT PK_gold_dim_canal PRIMARY KEY CLUSTERED (IdCanal)
            , CONSTRAINT UQ_gold_dim_canal_Nombre UNIQUE (NombreCanal)
        );
    END;

-- Los estados salen de cfg.estado, el mismo dominio que usa la regla ES01.
IF OBJECT_ID(N'gold.dim_estado', N'U') IS NULL
    BEGIN
        CREATE TABLE gold.dim_estado (
            IdEstado INT IDENTITY (1, 1) NOT NULL
            , NombreEstado NVARCHAR(100) NOT NULL
            , ClaseEstado VARCHAR(10) NOT NULL
            , Orden TINYINT NOT NULL
            , CONSTRAINT PK_gold_dim_estado PRIMARY KEY CLUSTERED (IdEstado)
            , CONSTRAINT UQ_gold_dim_estado_Nombre UNIQUE (NombreEstado)
        );
    END;

-- Grano: un incidente, con el estado de su último evento publicado. Las horas en cola, trabajo,
-- espera y resuelto previo suman las horas a resolución (E7 de la spec) y son NULL sin resolución.
-- FechaPublicacion es el reloj del último lote que publicó un evento del incidente (ADR 0012).
IF OBJECT_ID(N'gold.hecho_incidente', N'U') IS NULL
    BEGIN
        CREATE TABLE gold.hecho_incidente (
            NumeroIncidente NVARCHAR(100) NOT NULL
            , FechaApertura DATETIME2(0) NULL
            , IdFechaApertura INT NULL
            , FechaResolucion DATETIME2(0) NULL
            , IdFechaResolucion INT NULL
            , FechaCierre DATETIME2(0) NULL
            , IdFechaCierre INT NULL
            , OrigenResolucion VARCHAR(7) NOT NULL
            , IdPrioridad INT NOT NULL
            , Impacto NVARCHAR(100) NULL
            , Urgencia NVARCHAR(100) NULL
            , IdCategoria INT NOT NULL
            , IdGrupo INT NOT NULL
            , IdUbicacion INT NOT NULL
            , IdCanal INT NOT NULL
            , IdEstado INT NOT NULL
            , CumpleSla BIT NULL
            , CantidadReaperturas INT NULL
            , CantidadReasignaciones INT NULL
            , CantidadEventos INT NOT NULL
            , HorasAResolucion DECIMAL(12, 4) NULL
            , HorasEnCola DECIMAL(12, 4) NULL
            , HorasEnTrabajo DECIMAL(12, 4) NULL
            , HorasEnEspera DECIMAL(12, 4) NULL
            , HorasEnResueltoPrevio DECIMAL(12, 4) NULL
            , FechaPublicacion DATETIME2(0) NOT NULL
            , CONSTRAINT PK_gold_hecho_incidente PRIMARY KEY CLUSTERED (NumeroIncidente)
            , CONSTRAINT CK_gold_hecho_incidente_Origen CHECK (
                OrigenResolucion IN ('fuente', 'log', 'ninguno')
            )
            , CONSTRAINT FK_gold_hecho_incidente_apertura FOREIGN KEY (IdFechaApertura)
            REFERENCES gold.dim_fecha (IdFecha)
            , CONSTRAINT FK_gold_hecho_incidente_resolucion FOREIGN KEY (IdFechaResolucion)
            REFERENCES gold.dim_fecha (IdFecha)
            , CONSTRAINT FK_gold_hecho_incidente_cierre FOREIGN KEY (IdFechaCierre)
            REFERENCES gold.dim_fecha (IdFecha)
            , CONSTRAINT FK_gold_hecho_incidente_prioridad FOREIGN KEY (IdPrioridad)
            REFERENCES gold.dim_prioridad (IdPrioridad)
            , CONSTRAINT FK_gold_hecho_incidente_categoria FOREIGN KEY (IdCategoria)
            REFERENCES gold.dim_categoria (IdCategoria)
            , CONSTRAINT FK_gold_hecho_incidente_grupo FOREIGN KEY (IdGrupo)
            REFERENCES gold.dim_grupo (IdGrupo)
            , CONSTRAINT FK_gold_hecho_incidente_ubicacion FOREIGN KEY (IdUbicacion)
            REFERENCES gold.dim_ubicacion (IdUbicacion)
            , CONSTRAINT FK_gold_hecho_incidente_canal FOREIGN KEY (IdCanal)
            REFERENCES gold.dim_canal (IdCanal)
            , CONSTRAINT FK_gold_hecho_incidente_estado FOREIGN KEY (IdEstado)
            REFERENCES gold.dim_estado (IdEstado)
        );
    END;

-- Grano: un evento del log después de la cuarentena; el índice único sobre la clave del evento
-- hace cumplir el grano. El estado y el grupo anteriores son NULL en el primer evento.
-- La fila no cambia cuando llegan eventos posteriores: HorasDesdeAnterior es el intervalo que se
-- cierra en este evento y FechaPublicacion el reloj del lote que lo publicó (E8 de la spec).
IF OBJECT_ID(N'gold.hecho_transicion', N'U') IS NULL
    BEGIN
        CREATE TABLE gold.hecho_transicion (
            IdEvento BIGINT NOT NULL
            , NumeroIncidente NVARCHAR(100) NOT NULL
            , NumeroModificacion INT NOT NULL
            , OrdenEvento INT NOT NULL
            , FechaEvento DATETIME2(0) NOT NULL
            , IdFechaEvento INT NOT NULL
            , IdEstado INT NOT NULL
            , IdEstadoAnterior INT NULL
            , IdGrupo INT NOT NULL
            , IdGrupoAnterior INT NULL
            , CumpleSla BIT NULL
            , HorasDesdeAnterior DECIMAL(12, 4) NULL
            , EsCambioEstado BIT NOT NULL
            , EsTraspasoGrupo BIT NOT NULL
            , IdLotePublicacion INT NOT NULL
            , FechaPublicacion DATETIME2(0) NOT NULL
            , CONSTRAINT PK_gold_hecho_transicion PRIMARY KEY CLUSTERED (IdEvento)
            , CONSTRAINT UQ_gold_hecho_transicion_Clave UNIQUE (
                NumeroIncidente, NumeroModificacion
            )
            , CONSTRAINT FK_gold_hecho_transicion_fecha FOREIGN KEY (IdFechaEvento)
            REFERENCES gold.dim_fecha (IdFecha)
            , CONSTRAINT FK_gold_hecho_transicion_estado FOREIGN KEY (IdEstado)
            REFERENCES gold.dim_estado (IdEstado)
            , CONSTRAINT FK_gold_hecho_transicion_estado_anterior FOREIGN KEY (IdEstadoAnterior)
            REFERENCES gold.dim_estado (IdEstado)
            , CONSTRAINT FK_gold_hecho_transicion_grupo FOREIGN KEY (IdGrupo)
            REFERENCES gold.dim_grupo (IdGrupo)
            , CONSTRAINT FK_gold_hecho_transicion_grupo_anterior FOREIGN KEY (IdGrupoAnterior)
            REFERENCES gold.dim_grupo (IdGrupo)
        );
    END;

-- Un hecho con HorasHastaSiguiente tiene la forma previa a E8 de la spec. Los hechos se
-- reconstruyen en cada publicación (ADR 0011): se vacían para sumar las columnas NOT NULL y la
-- siguiente publicación los vuelve a llenar.
IF COL_LENGTH(N'gold.hecho_transicion', N'HorasHastaSiguiente') IS NOT NULL
    BEGIN
        TRUNCATE TABLE gold.hecho_transicion;
        TRUNCATE TABLE gold.hecho_incidente;
        ALTER TABLE gold.hecho_transicion DROP COLUMN HorasHastaSiguiente;
        ALTER TABLE gold.hecho_transicion ADD
        HorasDesdeAnterior DECIMAL(12, 4) NULL
        , FechaPublicacion DATETIME2(0) NOT NULL;
        ALTER TABLE gold.hecho_incidente ADD FechaPublicacion DATETIME2(0) NOT NULL;
    END;

-- El refresco incremental del modelo semántico lee hecho_transicion por rangos de FechaEvento.
-- El linter no ve el terminador de un IF que cierra el archivo: el ; queda dentro del IF.
IF  -- noqa: CV06
    INDEXPROPERTY(
        OBJECT_ID(N'gold.hecho_transicion'), N'IX_gold_hecho_transicion_FechaEvento', 'IndexId'
    ) IS NULL
    BEGIN
        CREATE NONCLUSTERED INDEX IX_gold_hecho_transicion_FechaEvento
            ON gold.hecho_transicion (FechaEvento);
    END;
