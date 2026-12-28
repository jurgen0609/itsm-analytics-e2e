# Cifras del proyecto

Cifras medidas sobre la capa gold del data warehouse. Las series de los gráficos están en
[qa/series.json](qa/series.json) y las cifras de control que condicionan cada publicación, en la
sección 8 de la [spec](spec.md).

## Marzo a mayo de 2016

Es el periodo que abre el reporte: en él se abrió el 98.1 % de los incidentes.

| Cifra | Valor |
|---|---|
| Incidentes abiertos en el periodo, sobre el total | 98.1 % (24,437 de 24,918) |
| Incidentes resueltos que cumplieron el SLA | 66.2 % (15,462 de 23,350) |
| Semana de menor cumplimiento, del 7 al 13 de marzo | 5.5 % |
| Máximo de incidentes abiertos, el 16 de marzo | 1,901 |
| Mediana de horas hasta la resolución | 6.7 |
| Promedio de horas hasta la resolución | 92.7 |
| Tiempo hasta la resolución en cola | 26.5 % |
| Tiempo hasta la resolución en espera | 35.7 % |
| Tiempo hasta la resolución que no es trabajo, en cola o en espera | 62.2 % |

## Fuente, calidad y modelo

| Cifra | Valor |
|---|---|
| Eventos de la fuente | 141,712 |
| Incidentes de la fuente | 24,918 |
| Reglas de calidad declaradas | 16 |
| Eventos en cuarentena | 10 |
| Cifras de control que deben cuadrar para publicar | 9 |
| Dimensiones del modelo en estrella | 7 |
| Tablas de hechos, una con una fila por incidente y otra por evento | 2 |
