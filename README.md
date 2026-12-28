# itsm-analytics-e2e

**¿La mesa de servicio de TI cumple sus SLA, dónde se traba el trabajo y se puede confiar en la cifra?**
Un proyecto de analítica de punta a punta sobre un log de auditoría real y anonimizado de ServiceNow: una API
ITSM simulada, ingesta incremental, un data warehouse en SQL Server con data quality declarativa y un reporte
Power BI de 6 páginas que se abre sin cuenta.

> **English summary:** end-to-end analytics over a real, anonymized ServiceNow audit log (UCI 498, CC BY 4.0): a mock ITSM
> API, idempotent incremental ingestion, a SQL Server data warehouse with 16 declarative data quality rules and a 6-page Power BI
> report you can open without an account. Nothing is published unless 9 control figures reconcile. The report and the
> documentation are in Spanish; the development guide is in English.

**[Abrir el reporte en vivo](https://app.powerbi.com/view?r=eyJrIjoiNTU5M2M2MTYtOWZmZC00OTIyLWJiMWEtNTY3OGRlNWQ5YWRiIiwidCI6IjcwMTVkNGQxLTA2YmMtNDg0MS04NmM3LTBhOWQxMmZiYTgyZiIsImMiOjR9)**
(Publish to web, sin iniciar sesión).

[![Página Resumen del servicio: cumplimiento de SLA por semana, backlog por día, tiempo medio de resolución, espera por respuesta de usuarios e incumplimientos por grupo, de marzo a mayo de 2016](docs/img/resumen.png)](https://app.powerbi.com/view?r=eyJrIjoiNTU5M2M2MTYtOWZmZC00OTIyLWJiMWEtNTY3OGRlNWQ5YWRiIiwidCI6IjcwMTVkNGQxLTA2YmMtNDg0MS04NmM3LTBhOWQxMmZiYTgyZiIsImMiOjR9)

El reporte lleva la marca de Andelia, una empresa ficticia. Los datos son reales y están anonimizados.

## El problema

Una mesa de servicio atiende miles de incidentes y la gerencia no puede decir con certeza si cumple sus niveles
de servicio, dónde esperan los tickets ni qué equipos se los pasan entre sí. El dato existe en la herramienta
ITSM, pero se lee de a un ticket. Este proyecto convierte ese log de eventos en una vista confiable y
actualizable, y prueba cada cifra publicada contra cifras de control fijadas antes de construir.

## Qué responde el reporte

| Pregunta | Página |
|---|---|
| ¿Cumplimos el SLA? ¿En qué prioridades y grupos fallamos? | Resumen del servicio; Cumplimiento de SLA |
| ¿Cuánto tarda la resolución y cómo evoluciona mes a mes? | Resumen del servicio |
| ¿Dónde se acumula el backlog y desde cuándo? | Backlog |
| ¿Entre qué grupos rebotan los incidentes y cuántos se reabren? | Traspasos entre grupos |
| ¿Cuánto de la vida de un ticket es espera y no trabajo? | Tiempo de espera |
| ¿Puedo confiar en el dato? | Confianza de la información |

## Qué muestra el dato

Cifras medidas en el modelo del reporte, de marzo a mayo de 2016, cuando se abrió el 98.1 % de los incidentes
([todas las cifras](docs/cifras.md)):

- **El 66.2 % de los incidentes resueltos cumplió el SLA** (15,462 de 23,350). Cayó a 5.5 % en la semana del 7 al
  13 de marzo, cuando entraron 2,073 incidentes y se resolvieron 1,436, y en mayo llegó a 78.1 %. El backlog bajó
  de 1,901 incidentes abiertos el 16 de marzo a 1,246 el 31 de mayo.
- **El cumplimiento es 80.0 % sin cambios de grupo y 48.8 % con al menos uno.** El 44.1 % de los incidentes
  resueltos cambió de grupo. Los grupos 20 y 70 suman el 10.0 % de los 15,377 traspasos: son el primer par con el
  que conviene acordar qué casos atiende cada uno.
- **El 62.2 % del tiempo hasta la resolución no es trabajo:** 26.5 % en cola y 35.7 % en espera. El 94.3 % de la
  espera es por respuesta del usuario. Los tiempos por fase son aproximados, porque al 34.3 % de los incidentes
  resueltos le faltan actualizaciones en su historial.
- **La mediana de resolución es 6.7 horas, pero el promedio es 92.7 horas:** una cola larga de incidentes
  arrastra el promedio, por eso el reporte muestra al lado la mediana de cada mes.

## Cómo está construido

```mermaid
flowchart LR
    src["Log de eventos UCI 498"] --> api["API ITSM simulada<br/>reloj propio"]
    api --> ing["Ingesta incremental<br/>Python"]
    ing --> dw["Data warehouse en SQL Server<br/>raw, silver, gold"]
    dw --> pbi["Power BI<br/>modelo import"]
    pbi --> web["Enlace público"]
```

- **La fuente se sirve, no se lee.** La API reproduce el log con paginación, caídas y límites de tasa, y oculta lo que todavía no
  ocurrió: el pipeline enfrenta lo mismo que con una herramienta ITSM en vivo ([ADR 0003](docs/adr/0003-api-simulada.md)).
- **Reprocesar no duplica.** La ingesta es incremental y la capa raw se versiona por un hash de negocio
  ([ADR 0002](docs/adr/0002-incremental-marca-refresco-barrido.md)).
- **La data quality puede frenar la carga.** 16 reglas viven en una tabla con su severidad. Si una frena, el reporte se queda con el
  último batch bueno; los eventos malos pasan a quarantine con su motivo (10 de 141,712).
- **Las cifras de control cuadran, o no se publica nada.** Son 9, se fijaron antes de construir y se comparan a dos decimales en el
  data warehouse y en el semantic model.

Cada pull request corre en GitHub Actions el estilo, las pruebas, los secretos y la documentación; la simulación completa contra SQL
Server corre antes de cada pase a producción. El data warehouse se versiona como código, y la
capa gold se publica como release [`gold-v1`](https://github.com/jurgen0609/itsm-analytics-e2e/releases/tag/gold-v1).

Más detalle: [arquitectura](docs/arquitectura.md), [decisiones](docs/adr/README.md),
[diccionario de datos](docs/diccionario-datos.md) y [spec](docs/spec.md).

## El modelo en imágenes

El modelo y el reporte se muestran con capturas; el archivo de Power BI no se publica.

![Modelo estrella del observatorio de servicio TI: tablas y relaciones en la vista de modelo](docs/img/modelo/modelo.png)

**Medidas.** Son 113, ordenadas en carpetas y cada una con su descripción. Un ejemplo es `Backlog`, los incidentes
abiertos y sin resolver al cierre de una fecha: abajo, en la vista de consultas DAX, con su resultado al cierre de marzo,
abril y mayo de 2016.

![Árbol del modelo con las carpetas de medidas](docs/img/modelo/medidas-carpetas.png)

![La medida Backlog en la vista de consultas DAX de Power BI, con su resultado](docs/img/modelo/medidas-dax.png)

**Buenas prácticas.** El Best Practice Analyzer de Tabular Editor deja una sola regla con avisos: 46 medidas ocultas que
ninguna otra medida llama, porque las leen los visuales. Las excepciones aceptadas están anotadas en el modelo
([revisión](docs/qa/bpa.md)).

![Best Practice Analyzer: una sola regla con avisos](docs/img/modelo/bpa.png)

## Puesta en marcha

Requisitos: Docker con Compose v2, Python 3.13, Git y el Microsoft ODBC Driver 17 o 18 para SQL Server. Después
de copiar `.env`, define en él `DWH_PASSWORD` y `API_ITSM_KEY`.

```bash
cp .env.example .env
py -3.13 -m venv .venv && .venv/Scripts/python -m pip install --group desarrollo
.venv/Scripts/python herramientas/descargar_fuente.py --destino data/fuente
API_ITSM_ADMIN=1 docker compose up -d --build
.venv/Scripts/python -m herramientas.desplegar_dw
.venv/Scripts/python -m herramientas.simular_operacion --desde 2016-02-29 --hasta 2017-02-19 --paso 7d
```

En Linux o macOS usa `python3.13` y `.venv/bin/python`. Cada paso, las pruebas y el quality gate están en
[docs/development.md](docs/development.md) (en inglés).

## Fuente de datos y licencia

Este proyecto usa el *Incident management process enriched event log* del UCI Machine Learning Repository: un
log de auditoría anonimizado de una instancia de ServiceNow, con 141,712 eventos de 24,918 incidentes.

- Cita: Amaral, C., Fantinato, M., & Peres, S. (2018). *Incident management process enriched event log*
  [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C57S4H
- Licencia: [Creative Commons Atribución 4.0 Internacional (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/legalcode.es).
- El dataset no se guarda en este repositorio. `herramientas/descargar_fuente.py` lo descarga y verifica su
  hash. El perfil de la fuente está en [docs/fuente-uci-498.md](docs/fuente-uci-498.md).
- Los Parquet del release `gold-v1` derivan del dataset: mantienen la licencia CC BY 4.0 y esta cita, que también
  va en su manifiesto.

Código: MIT, ver [LICENSE](LICENSE). Datos: CC BY 4.0, de sus autores.
