-- Propósito : lista los incidentes no terminales que llevan más de @HorasSinEventos sin eventos, para
--             que la ingesta los vuelva a pedir y recupere lo que llegó tarde.
-- Entradas  : raw.evento_incidente; @Reloj, hora simulada de la API; @HorasSinEventos, horas sin
--             eventos para calificar; @Tope, máximo de incidentes que se devuelven.
-- Salidas   : una fila por incidente elegido (NumeroIncidente, FechaUltimoEvento,
--             IncidentesCalificados); los que se quedaron quietos hace menos tiempo, primero.
-- Ejecución : EXEC raw.ListarIncidentesARefrescar @Reloj, @HorasSinEventos, @Tope; solo lectura.
CREATE OR ALTER PROCEDURE raw.ListarIncidentesARefrescar
    @Reloj DATETIME2(0)
    , @HorasSinEventos DECIMAL(18, 4)
    , @Tope INT
AS
BEGIN
    SET NOCOUNT ON;

    DECLARE @Limite DATETIME2(0) = DATEADD(MINUTE, -CAST(@HorasSinEventos * 60 AS INT), @Reloj);

    -- RAW guarda texto: la fecha se convierte con el estilo 103 (d/m/aaaa), el de la fuente.
    WITH EventosOrdenados AS (
        SELECT
            evi.number
            , evi.incident_state
            , TRY_CONVERT(DATETIME2(0), evi.sys_updated_at, 103) AS FechaActualizacion
            , ROW_NUMBER() OVER (
                PARTITION BY evi.number
                ORDER BY
                    TRY_CONVERT(DATETIME2(0), evi.sys_updated_at, 103) DESC
                    , TRY_CONVERT(INT, evi.sys_mod_count) DESC
                    , evi.IdEvento DESC
            ) AS OrdenReciente
        FROM raw.evento_incidente AS evi
    )

    , IncidentesQuietos AS (
        SELECT
            evo.number
            , evo.FechaActualizacion
        FROM EventosOrdenados AS evo
        WHERE
            evo.OrdenReciente = 1
            AND evo.incident_state <> 'Closed'
            AND evo.FechaActualizacion < @Limite
    )

    -- Los quietos hace menos tiempo van primero: los estancados por semanas ya se pidieron
    -- cuando cruzaron el umbral y, si fueran primero, llenarían el tope en cada corrida.
    -- COUNT OVER se calcula antes del TOP: dice cuántos calificaron, aunque se pidan menos.
    SELECT TOP (@Tope)
        inq.number AS NumeroIncidente
        , inq.FechaActualizacion AS FechaUltimoEvento
        , COUNT(*) OVER () AS IncidentesCalificados
    FROM IncidentesQuietos AS inq
    ORDER BY
        inq.FechaActualizacion DESC
        , inq.number ASC;
END;
