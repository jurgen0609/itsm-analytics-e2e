# itsm-analytics-e2e

**Is the IT service desk meeting its SLAs, where does work get stuck, and can we trust the number?**
An end-to-end analytics build over a real, anonymized ServiceNow audit log: a mock ITSM API,
incremental ingestion, a SQL Server warehouse with declarative data quality, and a 6-page Power BI
report you can open without an account.

**[Open the live report](https://app.powerbi.com/view?r=eyJrIjoiNTU5M2M2MTYtOWZmZC00OTIyLWJiMWEtNTY3OGRlNWQ5YWRiIiwidCI6IjcwMTVkNGQxLTA2YmMtNDg0MS04NmM3LTBhOWQxMmZiYTgyZiIsImMiOjR9)**
(Publish to Web, no sign-in; the report text is in Spanish).

[![Summary page of the report: SLA, resolution times and volume for March to May 2016](docs/img/resumen-claro.png)](https://app.powerbi.com/view?r=eyJrIjoiNTU5M2M2MTYtOWZmZC00OTIyLWJiMWEtNTY3OGRlNWQ5YWRiIiwidCI6IjcwMTVkNGQxLTA2YmMtNDg0MS04NmM3LTBhOWQxMmZiYTgyZiIsImMiOjR9)

## The problem

A service desk handles thousands of incidents, and management cannot say for sure whether it meets
its service levels, where tickets wait, or which teams pass them around. The data exists in the ITSM
tool, but it is read one ticket at a time. This project turns that event log into a trusted,
refreshable view, and proves every published number against agreed control figures.

## What the report answers

| Question | Page |
|---|---|
| Are we meeting the SLA? In which priorities and groups do we fail? | Summary; SLA and resolution |
| How long does resolution take, and how does it trend month by month? | SLA and resolution |
| Where does the backlog pile up, and since when? | Backlog |
| Which tickets bounce between groups, and which get reopened? | Flow |
| How much of a ticket's life is waiting rather than work? | Time waiting |
| Can I trust today's data? | Data quality |

## What the data shows

From the published report, for March to May 2016, where 98.1 % of the incidents were opened:

- **66.2 % of resolved incidents met the SLA.** It collapsed to 5.5 % in the week of 7 to 13 March,
  during a ticket wave, and recovered to around 80 % as the backlog came down from its peak of
  1,901 open incidents on 16 March.
- **The median incident is resolved in 6.7 hours, but the mean is 92.7 hours:** a long tail of
  incidents drives the average, so the report leads with the median and the 90th percentile.
- **62.2 % of the time to resolution is not work:** 26.5 % in queue and 35.7 % waiting.
- **One group receives 24.9 % of all transfers** (16,817 group-to-group handoffs), the clearest place
  to look for routing problems.

## How it is built

```mermaid
flowchart LR
    src["UCI 498 event log"] --> api["Mock ITSM API<br/>simulated clock"]
    api --> ing["Incremental ingestion<br/>Python"]
    ing --> dw["SQL Server<br/>raw, silver, gold"]
    dw --> pbi["Power BI<br/>import model"]
    pbi --> web["Public link"]
```

- **The source is served, not read.** A FastAPI service replays the log with its own clock, cursor
  pagination and injectable failures (outages, rate limits, partial pages, schema changes), and hides
  each event's future fields, so the pipeline faces what it would face with a live ITSM tool.
- **Idempotent incremental ingestion.** Watermark with overlap, a refresh of open incidents that went
  quiet and a periodic sweep; the raw layer is versioned by a business hash, so reprocessing adds no
  rows. Every batch is audited (batch, step, window, rows).
- **Data quality is declarative and blocking.** 16 rules live in a config table with a severity:
  a blocking rule holds the batch and the report stays on the last good one; a warning publishes and
  shows on the quality page. Bad events go to quarantine with their reason (10 of 141,712).
- **Control figures reconcile, or nothing is published.** Every batch reconciles row counts across
  layers; once the full log is loaded, the 9 control figures agreed before building (events,
  incidents, SLA met, median and mean hours, reopens, reassignments) must match to two decimals.
  Any difference rolls the whole publication back. The semantic model is reconciled against the
  same figures.
- **A star schema with written grain:** one row per incident and one per event, seven dimensions,
  and measures defined once and reused across pages.
- **A report designed before it was built:** business questions, wireframe and HTML prototype first;
  an own design system (tokens, SVG chrome, 12 px grid), light and dark modes, "How to read" overlays,
  dynamic titles and AA contrast.

Full detail: [architecture](docs/arquitectura.md), [data dictionary](docs/diccionario-datos.md),
[spec](docs/spec.md) and [build plan](docs/plan.md) (in Spanish).

## Engineering

- **CI on GitHub Actions** with a QA gate that gives a GO or NO-GO verdict by layer: style (ruff,
  sqlfluff), unit tests, integration tests against SQL Server, a full weekly simulation with no
  blocking rule, control figures, the semantic model reconciliation, PBIR schema validation, secrets
  (gitleaks) and documentation (required documents, ADR sections, relative links).
- **Tests:** pytest, unit and integration; the warehouse tests deploy to throwaway databases. The
  data dictionary is tested against the deployed catalog.
- **Reproducible environment:** SQL Server 2022 and the API in Docker Compose; the warehouse deploys
  from numbered, rerunnable scripts and proves a rerun changes nothing.
- **Power BI as code:** the report (PBIR) and the model (TMDL) are versioned; the Best Practice
  Analyzer and a PBIR linter run in the local gate.
- **15 architecture decision records**, each with context, decision, rejected alternatives and
  consequences: [docs/adr](docs/adr/README.md).

## Quickstart

Requirements: Docker with Compose v2, Python 3.13, Git and the Microsoft ODBC Driver 17 or 18 for
SQL Server. Set `DWH_PASSWORD` and `API_ITSM_KEY` in `.env` after copying it.

```bash
cp .env.example .env
py -3.13 -m venv .venv && .venv/Scripts/python -m pip install --group desarrollo
.venv/Scripts/python herramientas/descargar_fuente.py --destino data/fuente
API_ITSM_ADMIN=1 docker compose up -d --build
.venv/Scripts/python -m herramientas.desplegar_dw
.venv/Scripts/python -m herramientas.simular_operacion --desde 2016-02-29 --hasta 2017-02-19 --paso 7d
```

On Linux or macOS use `python3.13` and `.venv/bin/python`. Every step, the tests and the QA gate are
in [docs/development.md](docs/development.md).

## Data source and license

This project uses the *Incident management process enriched event log* from the UCI Machine
Learning Repository: an anonymized audit log of a ServiceNow instance, 141,712 events of 24,918
incidents.

- Citation: Amaral, C., Fantinato, M., & Peres, S. (2018). *Incident management process enriched
  event log* [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C57S4H
- License: [Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/legalcode).
- The dataset is not stored in this repository. `herramientas/descargar_fuente.py` downloads it
  and checks its hash. The profile of the source is in
  [docs/fuente-uci-498.md](docs/fuente-uci-498.md).

Code: MIT, see [LICENSE](LICENSE). Data: CC BY 4.0, owned by its authors.

---

## Resumen (ES)

Observatorio de una mesa de servicio de TI, de punta a punta, sobre el log público UCI 498 (CC BY
4.0): API ITSM simulada con reloj propio, ingesta incremental idempotente, almacén en SQL Server con
16 reglas de calidad declarativas y cifras de control que cuadran entre capas, y un reporte Power BI
de 6 páginas con [enlace público](https://app.powerbi.com/view?r=eyJrIjoiNTU5M2M2MTYtOWZmZC00OTIyLWJiMWEtNTY3OGRlNWQ5YWRiIiwidCI6IjcwMTVkNGQxLTA2YmMtNDg0MS04NmM3LTBhOWQxMmZiYTgyZiIsImMiOjR9).
Responde si se cumple el SLA, dónde se acumula el backlog, qué grupos se pasan los tickets, cuánto
del tiempo es espera y si el dato de hoy es confiable. CI con gate QA GO o NO-GO y 15 ADR. La
documentación técnica está en español: [arquitectura](docs/arquitectura.md),
[diccionario de datos](docs/diccionario-datos.md), [spec](docs/spec.md) y [ADR](docs/adr/README.md).
