# itsm-analytics-e2e

IT service desk observatory, end to end: a mock ITSM API, incremental ingestion, a SQL Server
warehouse with data quality controls, and a Power BI report.

> Status: in development. See [docs/spec.md](docs/spec.md) and [docs/plan.md](docs/plan.md).

## Data source

This project uses the *Incident management process enriched event log* from the UCI Machine
Learning Repository: an anonymized audit log of a ServiceNow instance.

- Citation: Amaral, C., Fantinato, M., & Peres, S. (2018). *Incident management process enriched
  event log* [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C57S4H
- License: [Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/legalcode).
- The dataset is not stored in this repository. `herramientas/descargar_fuente.py` downloads it
  and checks its hash. The profile of the source is in
  [docs/fuente-uci-498.md](docs/fuente-uci-498.md).

## Development

Requirements: Docker with Compose v2 (Docker Desktop on Windows, with WSL2), Python 3.13, Git and
the Microsoft ODBC Driver 17 or 18 for SQL Server (set its name in `DWH_DRIVER`).

1. Create `.env` from `.env.example` and set `DWH_PASSWORD` and `API_ITSM_KEY`. Git ignores
   `.env`. `DWH_PASSWORD` must meet the SQL Server password policy: at least 8 characters, from
   three of uppercase, lowercase, digits and symbols.

   ```bash
   cp .env.example .env
   ```

2. Create the virtual environment and install the development tools (pip 25.1 or later):

   ```bash
   py -3.13 -m venv .venv                      # Linux or macOS: python3.13 -m venv .venv
   .venv/Scripts/python -m pip install --group desarrollo   # Linux or macOS: .venv/bin/python
   ```

3. Download the source dataset and check its hash:

   ```bash
   .venv/Scripts/python herramientas/descargar_fuente.py --destino data/fuente
   ```

4. Start the warehouse, SQL Server 2022 on host port 14330, and wait until it is `healthy`:

   ```bash
   docker compose up -d sqlserver
   docker compose ps
   ```

5. Check the connection from inside the container:

   ```bash
   docker compose exec sqlserver bash -c '/opt/mssql-tools18/bin/sqlcmd -C -S localhost -U sa -P "$MSSQL_SA_PASSWORD" -Q "SELECT @@VERSION"'
   ```

6. Deploy the warehouse: it creates the `itsm_dw` database if missing and applies the numbered
   DDL of `dw/` in order (schemas, `cfg` with the 16 data quality rules, `ctrl` audit tables and
   the RAW layer). It can be rerun at any time; with `--exigir-sin-cambios` it exits with code 1
   if the catalog or the `cfg` seeds changed, which proves a rerun is a no-op:

   ```bash
   .venv/Scripts/python -m herramientas.desplegar_dw
   .venv/Scripts/python -m herramientas.desplegar_dw --exigir-sin-cambios
   ```

7. Start the mock ITSM API on port 8000 and wait until it is `healthy`. It serves the source log
   as an ITSM tool would, with its own clock (by default at the last event, so the full log is
   visible):

   ```bash
   docker compose up -d --build api
   docker compose ps
   curl -H "X-Api-Key: <your API_ITSM_KEY>" "http://localhost:8000/api/v1/eventos?limite=2"
   ```

   `GET /salud` needs no key. The interactive contract is at `http://localhost:8000/docs`. With
   `API_ITSM_ADMIN=1` in `.env`, `PUT /admin/reloj` moves the simulated clock and
   `PUT /admin/fallas` injects failures (outage, server error, rate limit, partial page, delayed
   visibility, schema change) to test the ingestion.

8. Run the tests and lint with the repository configuration (`ruff.toml` and `.sqlfluff`). The
   tests on the real source run only when the dataset was downloaded (step 3). The warehouse
   tests (marker `dw`) deploy to a throwaway `itsm_dw_prueba` database and drop it at the end;
   without the `sqlserver` service they are skipped with the reason:

   ```bash
   .venv/Scripts/python -m pytest
   .venv/Scripts/ruff check .
   .venv/Scripts/ruff format --check .
   .venv/Scripts/sqlfluff lint dw herramientas/sql
   ```

`docker compose down` stops the environment; `docker compose down -v` also deletes the warehouse
data. The choice of a containerized SQL Server is recorded in
[docs/adr/0008-sql-server-en-contenedor.md](docs/adr/0008-sql-server-en-contenedor.md); the
warehouse deployment in
[docs/adr/0009-despliegue-dw-reejecutable.md](docs/adr/0009-despliegue-dw-reejecutable.md); the mock
API in [docs/adr/0003-api-simulada.md](docs/adr/0003-api-simulada.md) and
[docs/adr/0005-api-oculta-el-futuro.md](docs/adr/0005-api-oculta-el-futuro.md).

## License

Code: MIT, see [LICENSE](LICENSE). Data: CC BY 4.0, owned by its authors.

---

## Resumen (ES)

Observatorio de una mesa de servicio de TI, de punta a punta: API ITSM simulada, ingesta
incremental, almacén en SQL Server con controles de calidad y reporte en Power BI. Usa el dataset
público UCI 498 (CC BY 4.0), que se descarga con un script y no se versiona.
