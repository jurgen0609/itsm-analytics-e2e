# itsm-analytics-e2e

IT service desk observatory, end to end: a mock ITSM API, incremental ingestion, a SQL Server
warehouse with data quality controls, and a Power BI report.

> Status: specification phase. See [docs/spec.md](docs/spec.md).

## Data source

This project uses the *Incident management process enriched event log* from the UCI Machine
Learning Repository: an anonymized audit log of a ServiceNow instance.

- Citation: Amaral, C., Fantinato, M., & Peres, S. (2018). *Incident management process enriched
  event log* [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C57S4H
- License: [Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/legalcode).
- The dataset is not stored in this repository. `herramientas/descargar_fuente.py` downloads it
  and checks its hash. The profile of the source is in
  [docs/fuente-uci-498.md](docs/fuente-uci-498.md).

## License

Code: MIT, see [LICENSE](LICENSE). Data: CC BY 4.0, owned by its authors.

---

## Resumen (ES)

Observatorio de una mesa de servicio de TI, de punta a punta: API ITSM simulada, ingesta
incremental, almacén en SQL Server con controles de calidad y reporte en Power BI. Usa el dataset
público UCI 498 (CC BY 4.0), que se descarga con un script y no se versiona.
