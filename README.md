# itsm-analytics-e2e

**¿La mesa de servicio de TI cumple sus SLA, dónde se traba el trabajo y se puede confiar en la cifra?**
Un proyecto de analítica de punta a punta sobre un log de auditoría real y anonimizado de ServiceNow: una API
ITSM simulada, ingesta incremental, un data warehouse en SQL Server con data quality declarativa y un reporte
Power BI de 6 páginas que se abre sin cuenta.

> **English summary:** an end-to-end analytics build over a real, anonymized ServiceNow audit log (UCI 498,
> CC BY 4.0): a mock ITSM API with its own clock, idempotent incremental ingestion, a SQL Server data warehouse
> with 16 declarative data quality rules, 9 control figures that must reconcile before anything is published,
> and a 6-page Power BI report you can open without an account. It answers whether the SLA is met, where the
> backlog piles up, how much lower compliance is for incidents that change groups, how much of the time is
> waiting and whether the data can be trusted. CI on GitHub Actions with a GO or NO-GO quality gate and 20 ADRs.
> The gold layer is also published as a versioned data product (`gold-v1`: Parquet files plus a manifest with
> checksums and the control figures). The report carries the brand of Andelia, a fictional company; the data is
> real and anonymized. The report and the documentation are in Spanish; the development guide is in English.

**[Abrir el reporte en vivo](https://app.powerbi.com/view?r=eyJrIjoiNTU5M2M2MTYtOWZmZC00OTIyLWJiMWEtNTY3OGRlNWQ5YWRiIiwidCI6IjcwMTVkNGQxLTA2YmMtNDg0MS04NmM3LTBhOWQxMmZiYTgyZiIsImMiOjR9)**
(Publish to web, sin iniciar sesión).

[![Página Resumen del servicio: cumplimiento de SLA por semana, backlog por día, tiempo medio de resolución, espera por respuesta de usuarios e incumplimientos por grupo, de marzo a mayo de 2016](docs/img/resumen.png)](https://app.powerbi.com/view?r=eyJrIjoiNTU5M2M2MTYtOWZmZC00OTIyLWJiMWEtNTY3OGRlNWQ5YWRiIiwidCI6IjcwMTVkNGQxLTA2YmMtNDg0MS04NmM3LTBhOWQxMmZiYTgyZiIsImMiOjR9)

El reporte lleva la marca de Andelia, una empresa ficticia. Los datos son reales y están anonimizados.

## El problema

Una mesa de servicio atiende miles de incidentes y la gerencia no puede decir con certeza si cumple sus niveles
de servicio, dónde esperan los tickets ni qué equipos se los pasan entre sí. El dato existe en la herramienta
ITSM, pero se lee de a un ticket. Este proyecto convierte ese log de eventos en una vista confiable y
actualizable, y prueba cada cifra publicada contra cifras de control acordadas antes de construir.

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

Cifras medidas en el modelo del reporte, de marzo a mayo de 2016, cuando se abrió el 98.1 % de los incidentes:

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

- **La fuente se sirve, no se lee.** Un servicio FastAPI reproduce el log con su propio reloj, paginación por
  cursor y fallas inyectables (caídas, límites de tasa, páginas parciales, cambios de schema), y oculta los
  campos futuros de cada evento: el pipeline enfrenta lo mismo que frente a una herramienta ITSM en vivo.
- **Ingesta incremental idempotente.** Watermark con solape, refresco de los incidentes abiertos que dejaron de
  moverse y un barrido periódico; la capa raw se versiona por un hash de negocio, así que reprocesar no agrega
  filas. Cada batch queda auditado (batch, paso, ventana y filas).
- **La data quality es declarativa y bloqueante.** 16 reglas viven en una tabla de configuración con su
  severidad: una regla que frena retiene el batch y el reporte se queda con el último bueno; un aviso publica y
  queda registrado con su batch. Los eventos malos pasan a quarantine con su motivo (10 de 141,712). La página
  Confianza de la información lo dice en palabras del negocio: qué parte del dato está completa, qué se excluyó y
  qué conviene corregir en el sistema de origen.
- **Las cifras de control cuadran, o no se publica nada.** Cada batch cuadra el conteo de filas entre capas; con
  el log completo cargado, las 9 cifras de control acordadas antes de construir (eventos, incidentes, SLA
  cumplido, mediana y promedio de horas, reaperturas y reasignaciones) deben coincidir a dos decimales.
  Cualquier diferencia revierte toda la publicación. El semantic model se cuadra contra las mismas cifras.
- **Un star schema con grano escrito:** una fila por incidente y una por evento, siete dimensiones y measures
  definidas una vez y reutilizadas en todas las páginas.
- **Un reporte diseñado antes de construirse:** preguntas de negocio, wireframe y prototipo HTML primero; design
  system propio (tokens y chrome en SVG), un solo modo claro ([ADR 0019](docs/adr/0019-un-solo-modo-claro.md)),
  titulares que cambian con los filtros, overlays «¿Cómo leer?» y contraste AA.

Detalle completo: [arquitectura](docs/arquitectura.md), [diccionario de datos](docs/diccionario-datos.md),
[spec](docs/spec.md) y [plan de construcción](docs/plan.md).

## Ingeniería

- **CI en GitHub Actions** con un quality gate que da un veredicto GO o NO-GO por capa: estilo (ruff, sqlfluff),
  pruebas unitarias, pruebas de integración contra SQL Server, una simulación semanal completa sin reglas que
  frenen, cifras de control, cuadre del semantic model, validación del schema PBIR, secretos (gitleaks) y
  documentación (documentos obligatorios, secciones de los ADR y enlaces relativos). Cada pull request corre
  lo crucial según lo que cambia, y la suite completa corre antes del pase a producción
  ([ADR 0017](docs/adr/0017-ci-por-niveles.md)).
- **Pruebas:** pytest, unitarias y de integración; las del data warehouse se despliegan en bases desechables. El
  diccionario de datos se prueba contra el catálogo desplegado.
- **Entorno reproducible:** SQL Server 2022 y la API en Docker Compose; el data warehouse se despliega desde
  scripts numerados que se pueden volver a correr, y se comprueba que repetirlos no cambia nada.
- **Power BI como código:** el reporte (PBIR) y el modelo (TMDL) se versionan; el Best Practice Analyzer y un
  linter de PBIR corren en el gate local.
- **Producto de datos:** gold se publica como release `gold-v1`, un Parquet por tabla con esquema explícito y un
  manifiesto con sha256, filas y las 9 cifras de control. Solo se exporta con CC01 en 0
  ([ADR 0016](docs/adr/0016-gold-como-producto-de-datos.md)).
- **20 ADR (registros de decisiones de arquitectura)**, cada uno con contexto, decisión, alternativas descartadas
  y consecuencias: [docs/adr](docs/adr/README.md).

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
