-- Propósito : carga las 16 reglas de calidad de la sección 7 de la spec, sus dominios, los
--             parámetros de la ingesta, la cifra de control de la sección 8 y los períodos; el
--             repo es la fuente de verdad y calibrar un umbral es un commit.
-- Entradas  : los valores de este archivo.
-- Salidas   : cfg.regla, una fila por regla; cfg.estado, una fila por estado; cfg.matriz_prioridad,
--             una fila por par de impacto y urgencia; cfg.parametro, una fila por parámetro;
--             cfg.cifra_control, una fila por cifra; cfg.periodo, una fila por período.
-- Ejecución : lo aplica herramientas/desplegar_dw.py; reejecutable: el MERGE solo inserta lo que
--             falta y solo actualiza las filas que difieren del archivo; en los dominios, la cifra
--             de control y los períodos, además borra lo que no está en él.

-- Una regla que sale de este archivo no se borra: su historia en ctrl.resultado_regla la referencia.
MERGE cfg.regla AS dst
USING (
    VALUES
    (
        'CS01', N'Contrato de esquema', N'Las 36 columnas de la fuente llegan con su nombre real.'
        , 'raw', 'FRENA', N'columnas faltantes o sobrantes frente al contrato', 'columnas'
        , NULL, 0, 0, 1, N'Perfil de la fuente, sección 1, y hallazgo H1'
    )
    , (
        'CS02', N'Formato de fecha', N'Las 5 columnas de fecha parsean con d/m/aaaa HH:MM.'
        , 'silver', 'FRENA', N'eventos con una fecha que no parsea', 'eventos'
        , NULL, 0, 0, 1, N'Perfil de la fuente, sección 3: 0 fallas'
    )
    , (
        'GR01', N'Clave de evento única'
        , N'La clave (number, sys_mod_count) es única; las filas sobrantes van a cuarentena.'
        , 'silver', 'FRENA', N'eventos del lote que sobran por clave repetida', 'eventos'
        , 0, 10, 1, 1, N'Perfil, sección 4: 5 en el log; simulación diaria (T4): hasta 2 por lote'
    )
    , (
        'ES01', N'Estado dentro del dominio'
        , N'El estado está entre los 8 del dominio; el resto va a cuarentena.'
        , 'silver', 'FRENA', N'eventos del lote con estado fuera del dominio', 'eventos'
        , 0, 10, 1, 1, N'Perfil, sección 14: 5 en el log; simulación diaria (T4): hasta 2 por lote'
    )
    , (
        'FE01', N'Orden de fechas'
        , N'La resolución no es anterior a opened_at y closed_at no es anterior a la resolución.'
        , 'silver', 'FRENA', N'incidentes con fechas invertidas', 'incidentes'
        , NULL, 0, 0, 1, N'Perfil de la fuente, sección 6: 0 casos'
    )
    , (
        'FE02', N'Secuencia del log'
        , N'sys_updated_at no retrocede al avanzar sys_mod_count y opened_at no es posterior '
        + N'al primer evento.'
        , 'silver', 'AVISA', N'incidentes con retroceso o con apertura posterior al primer evento'
        , 'incidentes', 0, NULL, 0, 1
        , N'Perfil de la fuente, sección 4: 5 incidentes; H12: 5 incidentes (E1)'
    )
    , (
        'RE01', N'Incidente sin resolución'
        , N'Incidente cerrado sin fecha de resolución ni en la fuente ni en el log (E6).'
        , 'gold', 'AVISA', N'incidentes cerrados sin fecha de resolución', 'incidentes'
        , 0, NULL, 0, 1, N'Perfil de la fuente, sección 13: 13'
    )
    , (
        'RE02', N'Resolución tomada del log'
        , N'La fecha de resolución sale del último evento Resolved porque falta resolved_at.'
        , 'gold', 'AVISA', N'incidentes con la resolución tomada del log', 'incidentes'
        , 0, NULL, 0, 1, N'Perfil de la fuente, sección 13: 1.543'
    )
    , (
        'PR01', N'Matriz de prioridad', N'priority cumple la matriz de impact y urgency.'
        , 'silver', 'FRENA', N'eventos con priority fuera de la matriz', 'eventos'
        , NULL, 0, 0, 1, N'Perfil de la fuente, sección 9: 0 desvíos'
    )
    , (
        'SL01', N'Sentido de made_sla', N'made_sla solo cambia de true a false.'
        , 'silver', 'AVISA', N'incidentes con made_sla de false a true', 'incidentes'
        , 0, NULL, 0, 1, N'Perfil de la fuente, sección 14: solo de true a false'
    )
    , (
        'RA01', N'Reaperturas contra el log'
        , N'Las reaperturas por reopen_count se comparan con las vueltas desde Resolved en el log.'
        , 'gold', 'AVISA', N'diferencia relativa entre las dos cuentas', 'porcentaje'
        , 5, NULL, 0, 1, N'Perfil de la fuente, sección 11: 275 contra 265'
    )
    , (
        'CA01', N'Subcategoría con una categoría'
        , N'Cada subcategoría pertenece a una sola categoría.'
        , 'silver', 'AVISA', N'subcategorías que aparecen en más de una categoría'
        , 'subcategorias', 0, NULL, 0, 1, N'Medido en T4: 48 de 254 subcategorías'
    )
    , (
        'CI01', N'Cierre masivo', N'Más de 500 incidentes cerrados en un mismo día.'
        , 'gold', 'AVISA', N'mayor cantidad de incidentes cerrados en un día', 'incidentes'
        , 500, NULL, 0, 1, N'Perfil de la fuente, sección 13: 3.114 el 24/3/2016'
    )
    , (
        'FR01', N'Frescura'
        , N'El último sys_updated_at cargado se compara con el reloj de la API.'
        , 'ctrl', 'FRENA', N'horas entre el último evento cargado y el reloj de la API', 'horas'
        , 24, 72, 0, 1, N'Simulación diaria (T4): 6 avisos y 0 frenos en 357 lotes, máximo 57,1 h'
    )
    , (
        'VO01', N'Volumen'
        , N'Los eventos del lote se comparan con la mediana de las últimas 7 corridas.'
        , 'ctrl', 'AVISA', N'porcentaje de caída del lote frente a la mediana', 'porcentaje'
        , 80, NULL, 0, 1, N'Simulación diaria (T4): 9 avisos en 357 lotes con piso de 100 eventos'
    )
    , (
        'CC01', N'Cifra de control'
        , N'Por lote, cuadre entre capas; con el log completo, las cifras de la sección 8 de la '
        + N'spec.'
        , 'gold', 'FRENA', N'cifras de control que no cuadran', 'cifras'
        , NULL, 0, 0, 1, N'Sección 8 de la spec (E4)'
    )
)
    AS src(
        IdRegla, NombreRegla, Descripcion, Capa, Severidad, Medida, Unidad, UmbralAviso, UmbralFreno
        , EnviaACuarentena, EsActiva, OrigenUmbral
    )
    ON dst.IdRegla = src.IdRegla
-- EXCEPT compara también los NULL: solo se actualiza la fila que de verdad difiere.
WHEN MATCHED AND EXISTS (
    SELECT
        src.NombreRegla
        , src.Descripcion
        , src.Capa
        , src.Severidad
        , src.Medida
        , src.Unidad
        , src.UmbralAviso
        , src.UmbralFreno
        , src.EnviaACuarentena
        , src.EsActiva
        , src.OrigenUmbral
    EXCEPT
    SELECT
        dst.NombreRegla
        , dst.Descripcion
        , dst.Capa
        , dst.Severidad
        , dst.Medida
        , dst.Unidad
        , dst.UmbralAviso
        , dst.UmbralFreno
        , dst.EnviaACuarentena
        , dst.EsActiva
        , dst.OrigenUmbral
)
    THEN UPDATE
        SET
            dst.NombreRegla = src.NombreRegla
            , dst.Descripcion = src.Descripcion
            , dst.Capa = src.Capa
            , dst.Severidad = src.Severidad
            , dst.Medida = src.Medida
            , dst.Unidad = src.Unidad
            , dst.UmbralAviso = src.UmbralAviso
            , dst.UmbralFreno = src.UmbralFreno
            , dst.EnviaACuarentena = src.EnviaACuarentena
            , dst.EsActiva = src.EsActiva
            , dst.OrigenUmbral = src.OrigenUmbral
WHEN NOT MATCHED BY TARGET THEN INSERT (
    IdRegla, NombreRegla, Descripcion, Capa, Severidad, Medida, Unidad, UmbralAviso, UmbralFreno
    , EnviaACuarentena, EsActiva, OrigenUmbral
) VALUES (
    src.IdRegla, src.NombreRegla, src.Descripcion, src.Capa, src.Severidad, src.Medida
    , src.Unidad, src.UmbralAviso, src.UmbralFreno, src.EnviaACuarentena, src.EsActiva
    , src.OrigenUmbral
);

-- Los 8 estados del dominio (perfil de la fuente, sección 7). Un dominio es exactamente este
-- archivo: lo que sale de aquí se borra.
MERGE cfg.estado AS dst
USING (
    VALUES
    (N'New', 'cola', 1)
    , (N'Active', 'trabajo', 2)
    , (N'Awaiting User Info', 'espera', 3)
    , (N'Awaiting Evidence', 'espera', 4)
    , (N'Awaiting Problem', 'espera', 5)
    , (N'Awaiting Vendor', 'espera', 6)
    , (N'Resolved', 'resuelto', 7)
    , (N'Closed', 'cerrado', 8)
) AS src(NombreEstado, ClaseEstado, Orden)
    ON dst.NombreEstado = src.NombreEstado
WHEN MATCHED AND EXISTS (
    SELECT
        src.ClaseEstado
        , src.Orden
    EXCEPT
    SELECT
        dst.ClaseEstado
        , dst.Orden
)
    THEN UPDATE
        SET
            dst.ClaseEstado = src.ClaseEstado
            , dst.Orden = src.Orden
WHEN NOT MATCHED BY TARGET
    THEN INSERT (NombreEstado, ClaseEstado, Orden)
    VALUES (src.NombreEstado, src.ClaseEstado, src.Orden)
WHEN NOT MATCHED BY SOURCE
    THEN DELETE;

-- Las 8 combinaciones observadas en el log (perfil de la fuente, sección 9). Una combinación que
-- no está aquí frena PR01: la fuente cambió su matriz.
MERGE cfg.matriz_prioridad AS dst
USING (
    VALUES
    (N'1 - High', N'1 - High', N'1 - Critical')
    , (N'1 - High', N'2 - Medium', N'2 - High')
    , (N'2 - Medium', N'1 - High', N'2 - High')
    , (N'2 - Medium', N'2 - Medium', N'3 - Moderate')
    , (N'2 - Medium', N'3 - Low', N'4 - Low')
    , (N'3 - Low', N'1 - High', N'3 - Moderate')
    , (N'3 - Low', N'2 - Medium', N'4 - Low')
    , (N'3 - Low', N'3 - Low', N'4 - Low')
) AS src(Impacto, Urgencia, Prioridad)
    ON
        dst.Impacto = src.Impacto
        AND dst.Urgencia = src.Urgencia
WHEN MATCHED AND dst.Prioridad <> src.Prioridad
    THEN UPDATE SET dst.Prioridad = src.Prioridad
WHEN NOT MATCHED BY TARGET
    THEN INSERT (Impacto, Urgencia, Prioridad)
    VALUES (src.Impacto, src.Urgencia, src.Prioridad)
WHEN NOT MATCHED BY SOURCE
    THEN DELETE;

-- Refresco y barrido se calibraron en T3 (ADR 0002); el volumen, en T4.
MERGE cfg.parametro AS dst
USING (
    VALUES
    (
        'solape_minutos', 60, 'minutos'
        , N'La ventana incremental relee desde la marca de agua menos este margen.'
    )
    , (
        'refresco_horas_sin_eventos', 24, 'horas'
        , N'Un incidente no terminal sin eventos por más de estas horas se vuelve a pedir.'
    )
    , (
        'refresco_tope_incidentes', 1000, 'incidentes'
        , N'Máximo de incidentes que el refresco pide en una corrida.'
    )
    , (
        'refresco_numeros_por_pedido', 100, 'incidentes'
        , N'Incidentes por pedido al refrescar: el máximo que admite la API.'
    )
    , (
        'barrido_cada_lotes', 7, 'lotes'
        , N'El barrido de respaldo corre una vez cada este número de lotes.'
    )
    , (
        'barrido_dias', 7, 'dias'
        , N'Días hacia atrás que relee el barrido de respaldo.'
    )
    , (
        'volumen_corridas_referencia', 7, 'corridas'
        , N'Corridas previas cuya mediana de eventos usa la regla VO01.'
    )
    , (
        'volumen_minimo_referencia', 100, 'eventos'
        , N'Mediana mínima de referencia para que VO01 mida la caída del lote.'
    )
) AS src(CodigoParametro, Valor, Unidad, Descripcion)
    ON dst.CodigoParametro = src.CodigoParametro
WHEN MATCHED AND EXISTS (
    SELECT
        src.Valor
        , src.Unidad
        , src.Descripcion
    EXCEPT
    SELECT
        dst.Valor
        , dst.Unidad
        , dst.Descripcion
)
    THEN UPDATE
        SET
            dst.Valor = src.Valor
            , dst.Unidad = src.Unidad
            , dst.Descripcion = src.Descripcion
WHEN NOT MATCHED BY TARGET
    THEN INSERT (CodigoParametro, Valor, Unidad, Descripcion)
    VALUES (src.CodigoParametro, src.Valor, src.Unidad, src.Descripcion);

-- Cifra de control de la sección 8 de la spec, sobre la carga completa del log: vale desde que el
-- reloj de la API llega al último sys_updated_at de la fuente.
MERGE cfg.cifra_control AS dst
USING (
    VALUES
    (
        'eventos_raw', N'Eventos en RAW', 141712, '2017-02-18T15:00:00'
        , N'Perfil de la fuente, sección 15'
    )
    , (
        'eventos_transicion', N'Eventos en hecho_transicion', 141702, '2017-02-18T15:00:00'
        , N'141.712 menos 5 sobrantes (GR01) y 5 fuera de dominio (ES01)'
    )
    , (
        'incidentes', N'Incidentes en hecho_incidente', 24918, '2017-02-18T15:00:00'
        , N'Perfil de la fuente, sección 15'
    )
    , (
        'incidentes_resueltos', N'Incidentes con fecha de resolución', 24905
        , '2017-02-18T15:00:00', N'Perfil de la fuente, secciones 13 y 15'
    )
    , (
        'incidentes_en_sla', N'Incidentes con made_sla true', 15803, '2017-02-18T15:00:00'
        , N'Perfil de la fuente, sección 15'
    )
    , (
        'mediana_horas_resolucion', N'Mediana de horas a resolución', 16.08
        , '2017-02-18T15:00:00', N'Perfil de la fuente, sección 15'
    )
    , (
        'promedio_horas_resolucion', N'Promedio de horas a resolución', 167.28
        , '2017-02-18T15:00:00', N'Perfil de la fuente, sección 15'
    )
    , (
        'incidentes_reabiertos', N'Incidentes con reopen_count mayor que 0', 275
        , '2017-02-18T15:00:00', N'Perfil de la fuente, sección 15'
    )
    , (
        'suma_reasignaciones', N'Suma de reassignment_count', 23414, '2017-02-18T15:00:00'
        , N'Perfil de la fuente, sección 15'
    )
) AS src(CodigoCifra, NombreCifra, ValorEsperado, RelojDesde, Origen)
    ON dst.CodigoCifra = src.CodigoCifra
WHEN MATCHED AND EXISTS (
    SELECT
        src.NombreCifra
        , CAST(src.ValorEsperado AS DECIMAL(18, 2)) AS ValorEsperado
        , CAST(src.RelojDesde AS DATETIME2(0)) AS RelojDesde
        , src.Origen
    EXCEPT
    SELECT
        dst.NombreCifra
        , dst.ValorEsperado
        , dst.RelojDesde
        , dst.Origen
)
    THEN UPDATE
        SET
            dst.NombreCifra = src.NombreCifra
            , dst.ValorEsperado = src.ValorEsperado
            , dst.RelojDesde = src.RelojDesde
            , dst.Origen = src.Origen
WHEN NOT MATCHED BY TARGET
    THEN INSERT (CodigoCifra, NombreCifra, ValorEsperado, RelojDesde, Origen)
    VALUES (src.CodigoCifra, src.NombreCifra, src.ValorEsperado, src.RelojDesde, src.Origen)
WHEN NOT MATCHED BY SOURCE
    THEN DELETE;

-- Período representativo de la evolución mensual: marzo a mayo de 2016 (decisión D4 de la spec).
MERGE cfg.periodo AS dst
USING (
    VALUES
    (
        'representativo', '2016-03-01', '2016-05-31'
        , N'Concentra el 98,1 % de las aperturas; fuera de él hay entre 5 y 94 por mes (D4)'
    )
) AS src(CodigoPeriodo, FechaDesde, FechaHasta, Descripcion)
    ON dst.CodigoPeriodo = src.CodigoPeriodo
WHEN MATCHED AND EXISTS (
    SELECT
        CAST(src.FechaDesde AS DATE) AS FechaDesde
        , CAST(src.FechaHasta AS DATE) AS FechaHasta
        , src.Descripcion
    EXCEPT
    SELECT
        dst.FechaDesde
        , dst.FechaHasta
        , dst.Descripcion
)
    THEN UPDATE
        SET
            dst.FechaDesde = src.FechaDesde
            , dst.FechaHasta = src.FechaHasta
            , dst.Descripcion = src.Descripcion
WHEN NOT MATCHED BY TARGET
    THEN INSERT (CodigoPeriodo, FechaDesde, FechaHasta, Descripcion)
    VALUES (src.CodigoPeriodo, src.FechaDesde, src.FechaHasta, src.Descripcion)
WHEN NOT MATCHED BY SOURCE
    THEN DELETE;
