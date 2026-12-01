# ADR 0009: despliegue del DW con scripts reejecutables y huella del catálogo

- Estado: aceptada
- Fecha: 2026-11-30
- Tramo: T2 del [plan](../plan.md)

## Contexto

El almacén `itsm_dw` lo levantan tres actores: el autor en su máquina, quien clona el repo y el
CI, que parte de un SQL Server vacío en cada corrida (ADR 0008). El esquema crece por tramos:
T2 crea `cfg`, `ctrl` y `raw`; T4 suma silver y T5 gold. Las reglas de calidad y sus umbrales se
calibran durante la construcción (FR01 y VO01 en T4) y esa calibración tiene que quedar trazada.
Hace falta un despliegue que cualquiera corra igual, las veces que quiera, y una prueba objetiva
de que correrlo de nuevo no cambia nada.

## Decisión

- El DDL vive en `dw/` como archivos `NNN_nombre.sql`, numerados por dependencia de las FK.
  Las tablas e índices llevan guarda (`IF OBJECT_ID(...) IS NULL`, `INDEXPROPERTY`); las vistas y
  procedimientos de los tramos siguientes, `CREATE OR ALTER`; una columna nueva, guarda con
  `COL_LENGTH`.
- La configuración de `cfg` (16 reglas y 7 parámetros) se carga con `MERGE` desde
  `dw/090_semilla_cfg.sql`. El repo es la fuente de verdad: calibrar un umbral es un commit, y un
  cambio hecho a mano en la base se revierte en el siguiente despliegue. Una regla que sale del
  archivo no se borra, porque `ctrl.resultado_regla` conserva su historia.
- `herramientas/desplegar_dw.py` crea la base si falta (collation `SQL_Latin1_General_CP1_CI_AS`,
  recuperación simple; si existe con otra collation, se detiene), aplica los archivos en orden,
  partidos por `GO`, con una transacción por archivo, y compara una **huella** antes y después:
  esquemas, columnas (tipo, nulos, collation, orden, default), índices, CHECK, FK, hash de cada
  módulo y hash de cada fila de `cfg`. Con `--exigir-sin-cambios` sale con 1 si la huella cambió.
- El cliente es Python con `pyodbc`, el mismo que usa la ingesta; la conexión se arma desde las
  variables `DWH_*` de `.env`.

## Alternativas

| Alternativa | Por qué no |
|---|---|
| Migraciones versionadas (Flyway, DbUp, Alembic) | Agregan una herramienta y una tabla de historial que un proyecto de un autor, que se reconstruye desde la fuente, no necesita |
| Dacpac con `sqlpackage` (proyecto SSDT) | Calcula el diff solo, pero ata el repo a SSDT, es pesado en el runner Linux del CI y oculta el DDL que el portafolio quiere mostrar |
| `sqlcmd` dentro del contenedor (`docker exec`) | Ata el despliegue a Docker y no sirve contra un SQL Server administrado |
| Comprobar la reejecución solo por ausencia de errores | Un script que borra y recrea una tabla también corre sin errores y pierde los datos: la huella lo detecta |

## Consecuencias

- La reejecución se prueba, no se supone: el criterio de hecho de T2 y el CI corren dos
  despliegues seguidos con `--exigir-sin-cambios`, y una prueba de integración altera una semilla
  y comprueba que la huella lo detecta y el `MERGE` la restaura.
- Cambiar el tipo de una columna existente no lo resuelve una guarda: necesita un script de
  alteración explícito con su propia guarda. Mientras el proyecto tenga un autor y el almacén se
  reconstruya desde la fuente, ese costo es bajo.
- Camino de crecimiento: con varios autores o un ambiente de producción con datos que no se
  pueden reconstruir, se pasa a migraciones versionadas; los archivos numerados de `dw/` ya tienen
  la forma que esas herramientas esperan.
