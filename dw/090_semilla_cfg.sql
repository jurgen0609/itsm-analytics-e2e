-- Propósito : carga las 16 reglas de calidad de la sección 7 de la spec y los parámetros de la
--             ingesta; el repo es la fuente de verdad y calibrar un umbral es un commit.
-- Entradas  : los valores de este archivo.
-- Salidas   : cfg.regla, una fila por regla; cfg.parametro, una fila por parámetro.
-- Ejecución : lo aplica herramientas/desplegar_dw.py; reejecutable: el MERGE solo inserta lo que
--             falta y solo actualiza las filas que difieren del archivo.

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
        , 'silver', 'FRENA', N'porcentaje de eventos del lote que sobran por clave repetida'
        , 'porcentaje', 0, 0.1, 1, 1, N'Perfil de la fuente, sección 4: 5 de 141.712 (0,004 %)'
    )
    , (
        'ES01', N'Estado dentro del dominio'
        , N'El estado está entre los 8 del dominio; el resto va a cuarentena.'
        , 'silver', 'FRENA', N'porcentaje de eventos del lote con estado fuera del dominio'
        , 'porcentaje', 0, 0.1, 1, 1, N'Perfil de la fuente, sección 14: 5 eventos'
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
        , N'Incidente sin fecha de resolución ni en la fuente ni en el log.'
        , 'gold', 'AVISA', N'incidentes sin fecha de resolución', 'incidentes'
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
        , 'subcategorias', 0, NULL, 0, 1, N'Se mide en la construcción de silver (T4)'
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
        , 24, 72, 0, 1, N'Corrida diaria prevista; se calibra en T4'
    )
    , (
        'VO01', N'Volumen'
        , N'Los eventos del lote se comparan con la mediana de las últimas 7 corridas.'
        , 'ctrl', 'AVISA', N'porcentaje de caída del lote frente a la mediana', 'porcentaje'
        , 50, NULL, 0, 1, N'Se calibra con la API simulada (T4)'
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

-- Los valores de refresco, barrido y volumen son iniciales: se calibran con la simulación (T3, T4).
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
