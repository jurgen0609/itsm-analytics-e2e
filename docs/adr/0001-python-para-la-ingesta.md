# ADR 0001: Python y no C# para la ingesta

- Estado: aceptada
- Fecha: 2026-11-30
- Tramo: T3 del [plan](../plan.md)

## Contexto

La ingesta pide la API ITSM simulada con reintentos, calcula el hash de negocio de cada evento,
carga RAW en SQL Server y audita cada corrida en `ctrl`. Corre en tres lugares: la máquina del
autor, el contenedor del CI y, en el camino de crecimiento, un orquestador. El repo ya tiene en
Python la API simulada (ADR 0003), el despliegue del almacén (ADR 0009) y las herramientas de la
fuente. Las dos opciones razonables eran Python y C# (.NET), que el autor también usa.

## Decisión

- La ingesta es un paquete Python (`ingesta/`) con `httpx2` para la API y `pyodbc` para SQL Server,
  las mismas dependencias fijadas del grupo `pipeline` que ya usa el despliegue.
- La carga masiva usa `fast_executemany` sobre una tabla de entrada y un procedimiento que inserta
  solo los hashes nuevos: el trabajo de conjunto queda en SQL, donde se lee y se prueba.
- Las pruebas de integración usan la API en proceso (`TestClient` de FastAPI es un `httpx2.Client`)
  contra el SQL Server real, sin levantar el contenedor de la API.

## Alternativas

| Alternativa | Por qué no |
|---|---|
| C# (.NET) con `HttpClient` y `SqlBulkCopy` | Carga masiva más rápida y tipado fuerte, pero un segundo lenguaje, un segundo gestor de dependencias y un segundo linter en el CI para un volumen (141.712 eventos, 19 s en la carga completa) que Python resuelve |
| SSIS o Azure Data Factory | Ata el proyecto a una plataforma, no corre en el runner Linux del CI y esconde la lógica en un diseñador en vez de mostrarla en el repo |
| Python con pandas o un ORM | Agregan dependencias pesadas para mover texto a una tabla; el contrato y el hash se escriben igual de claros con la biblioteca estándar |

## Consecuencias

- Un solo lenguaje para la API, el despliegue, la ingesta y las herramientas: una configuración de
  ruff, un `pyproject.toml` y un job de pruebas.
- `fast_executemany` manda los parámetros en memoria: la carga completa se parte en envíos de 5.000
  filas porque un solo envío agotó los 2 GB del SQL Server del contenedor (error 701).
- Camino de crecimiento: con volúmenes de millones de filas por corrida, la carga pasa a
  `bcp` o a `SqlBulkCopy` detrás de la misma tabla de entrada, sin cambiar el contrato ni el hash.
