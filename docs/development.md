# Development

How to run the whole pipeline on your machine, step by step: environment, source data, warehouse,
mock API, ingestion, daily simulation, tests and the QA gate. The short version is the quickstart in
the [README](../README.md#puesta-en-marcha).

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

8. Run one ingestion batch. Each batch is audited in `ctrl.lote` and `ctrl.paso`: it reads the
   window since the watermark minus a 60 minute overlap, refreshes open incidents that went
   quiet, sweeps the last days every few batches, loads into RAW only the events whose business
   hash is new, evaluates the quality rules of `cfg.regla` with `ctrl.EvaluarReglas` (results in
   `ctrl.resultado_regla`, rejected events in `ctrl.cuarentena`) and publishes. The `silver.evento`
   and `silver.incidente` views show only published events outside quarantine. Rerunning it adds
   no rows. It exits with 0 if the batch is published, 1 if a quality rule stops it and 2 if it
   fails:

   ```bash
   .venv/Scripts/python -m ingesta.ejecutar_lote
   ```

   If a batch process dies, the batch stays in progress and blocks the next one; close it with
   `--cerrar-lote-abandonado`.

9. Simulate the daily operation: the tool moves the API clock and runs one batch per step. The
   API needs admin mode, which a shell variable turns on without editing `.env`. A daily run over
   the whole log, 357 batches, takes about 31 minutes: all batches publish, RAW holds the 141,712
   source events, 10 go to quarantine and `silver.evento` shows 141,702:

   ```bash
   API_ITSM_ADMIN=1 docker compose up -d --build api
   .venv/Scripts/python -m herramientas.simular_operacion --desde 2016-02-29 --hasta 2017-02-19 --paso 1d
   ```

10. Run the tests and lint with the repository configuration (`ruff.toml` and `.sqlfluff`). The
    tests on the real source run only when the dataset was downloaded (step 3). The warehouse
    tests (marker `dw`) deploy to throwaway `itsm_dw_prueba*` databases and drop them at the end;
    the ingestion tests run the API in process. Without the `sqlserver` service they are skipped
    with the reason:

    ```bash
    .venv/Scripts/python -m pytest
    .venv/Scripts/ruff check .
    .venv/Scripts/ruff format --check .
    .venv/Scripts/sqlfluff lint dw herramientas/sql
    ```

11. Run the QA gate. It gives a GO or NO-GO verdict by layer: style, unit tests, integration
    (two deployments in a row and the warehouse tests), a weekly simulation of the whole log with
    no blocking rule, the control figures (rule CC01), the semantic model against those same
    figures, the report (from T7), secrets (gitleaks), and documentation. The model check reads
    the evidence in [docs/qa/cuadre-modelo.json](qa/cuadre-modelo.json), measured with DAX in
    Power BI Desktop by `herramientas/cuadrar_modelo.ps1`; any change to the model's TMDL needs a
    new measurement. The simulation recreates its own `itsm_dw_gate` database, so it needs the
    API in admin mode (step 9) and `gitleaks` on the `PATH`. `--modo ci` runs the same layers as
    GitHub Actions (`.github/workflows/ci.yml`), where each job leaves its result and the `gate`
    job writes the verdict to the run summary:

    While developing, use the quick level: it simulates with a 30 day step (13 batches) instead of
    a weekly one:

    ```bash
    .venv/Scripts/python -m herramientas.gate_qa --modo ci --nivel rapido
    ```

    The full level is the default and the one that clears a change for `main`. On a pull request
    CI runs the quick level, and adding the `pase-a-prod` label runs the full one
    ([docs/adr/0017-ci-por-niveles.md](adr/0017-ci-por-niveles.md)).

    Without `--modo`, the author's local gate also runs linters that are not published and
    writes [docs/qa/gate.md](qa/gate.md). The split is recorded in
    [docs/adr/0007-linters-publicos-y-propios.md](adr/0007-linters-publicos-y-propios.md).

12. Export the gold data product. It needs a database whose last published batch passed CC01
    over the whole log (the gate leaves one in `itsm_dw_gate`) and a clean git tree, because the
    manifest records the commit. It writes one Parquet file per table and `manifiesto.json`, with
    checksums, row counts, schemas and the 9 control figures; the `gold-vN` release attaches those
    files to the `main` commit that produced them
    ([docs/adr/0016-gold-como-producto-de-datos.md](adr/0016-gold-como-producto-de-datos.md)):

    ```bash
    .venv/Scripts/python -m herramientas.exportar_gold --version gold-v1 --base itsm_dw_gate --destino ../gold-v1
    ```

`docker compose down` stops the environment; `docker compose down -v` also deletes the warehouse
data. The choice of a containerized SQL Server is recorded in
[docs/adr/0008-sql-server-en-contenedor.md](adr/0008-sql-server-en-contenedor.md); the
warehouse deployment in
[docs/adr/0009-despliegue-dw-reejecutable.md](adr/0009-despliegue-dw-reejecutable.md); the mock
API in [docs/adr/0003-api-simulada.md](adr/0003-api-simulada.md) and
[docs/adr/0005-api-oculta-el-futuro.md](adr/0005-api-oculta-el-futuro.md); the ingestion in
[docs/adr/0001-python-para-la-ingesta.md](adr/0001-python-para-la-ingesta.md),
[docs/adr/0002-incremental-marca-refresco-barrido.md](adr/0002-incremental-marca-refresco-barrido.md)
and [docs/adr/0006-publicacion-por-lote.md](adr/0006-publicacion-por-lote.md); the quality
rules in [docs/adr/0010-reglas-sobre-estado-candidato.md](adr/0010-reglas-sobre-estado-candidato.md).
