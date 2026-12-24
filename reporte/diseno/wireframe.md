# Wireframe del reporte: Observatorio de servicio TI

Estado: **construido** en el PBIP (2026-12-24) sobre el diseño aprobado el 2026-12-23. El diseño anterior
está en git, en el commit `e9557a3`. Las definiciones que cambiaron están en la enmienda E9 de la
[spec](../../docs/spec.md).

Lo lee un gerente de TI en su escritorio, con mouse. La pregunta que ordena las 6 páginas es qué espera
conviene atacar primero. Las cifras de este documento son las de marzo a mayo de 2016, al abrir.

## Marco común

Lienzo de 1920 x 1080. El fondo de cada página sale de [chrome/spec.json](chrome/spec.json), y sus zonas, de
`chrome/salida/zonas.json`.

| Zona | Contenido |
|---|---|
| Riel | marca de Andelia, la empresa ficticia, y un ícono con nombre por página: Resumen, SLA, Backlog, Traspasos, Espera y Confianza; la activa, en un bloque de color |
| Cabecera | página y nombre del reporte a la izquierda; filete; titular de 90 caracteres como máximo; «Restablecer filtros» y «¿Cómo leer?» |
| Filtros | Año, Mes, Prioridad y Grupo; Categoría y Canal en «Más filtros»; a la derecha, período, base y unidad |
| Pie | página y fecha de la información |

Confianza de la información no tiene filtros ni «Restablecer filtros».

- **Mes** abre en «Marzo a mayo» y ofrece los 3 meses sueltos. No hay opción de todo el registro: de los 24,918
  incidentes, 274 se abrieron desde junio.
- **Grupo** es el último que tuvo el incidente. Espera y backlog por grupo cuentan al grupo que lo tenía en ese
  momento.
- **Fuera de la vista** quedan los códigos de KPI y de reglas, los lotes y las cifras de control. Van en el
  README y en `docs/qa/`.
- **Modo claro** ([ADR 0019](../../docs/adr/0019-un-solo-modo-claro.md)).
- **Español en los nombres:** «Grupo 70» y prioridad crítica, alta, moderada y baja. Gold no cambia: la etiqueta
  se traduce en el modelo.
- **Cifras:** coma de miles y punto decimal ([ADR 0018](../../docs/adr/0018-un-solo-formato-de-cifras.md)),
  con un decimal bajo 100 y ninguno desde 100.
- **«¿Cómo leer?»** numera cada bloque sobre la página, lo explica en un panel con los mismos números y cierra
  con el crédito de los datos.

## Páginas

Cada página responde una pregunta de la sección 3 de la spec.

| Página | Pregunta | Titular al abrir | Bloques | KPI |
|---|---|---|---|---|
| Resumen del servicio | ¿Cumplimos el SLA y cuánto tardamos? | 7,888 de 23,350 incidentes incumplieron el SLA, aunque mayo ya cumple 78.1 % | Cumplimiento de SLA y backlog, en 2 franjas; tiempo medio de resolución, con sus fases al reverso; espera por respuesta de usuarios; incumplimientos por grupo | K1, K2, K3, K4, K5, K10, K11 |
| Cumplimiento de SLA | ¿En qué grupos y prioridades fallamos? | Entre el Grupo 70 y los casos sin grupo suman 31.2 % de los 7,888 incumplimientos | Incumplimientos por grupo y mes; por prioridad; tiempo de resolución según SLA | K1, K2, K3 |
| Backlog | ¿Dónde se acumula y desde hace cuánto? | Al 31 de mayo, 412 de los 1,246 incidentes abiertos llevan más de 30 días | Backlog por antigüedad; por grupo a cargo; abiertos y resueltos por semana | K5, K6, K11 |
| Traspasos entre grupos | ¿Qué incidentes rebotan entre grupos y cuáles se reabren? | El cumplimiento cae de 80.0 % sin cambios de grupo a 48.8 % con al menos uno | Cumplimiento de SLA por cambios de grupo; traspasos entre pares de grupos; cambios y reaperturas | K1, K3, K7, K8, K9 |
| Tiempo de espera | ¿Qué parte del tiempo es espera y no trabajo? | Sin grupo a cargo, los incidentes esperaron 141,903 horas, más que con cualquier grupo | Horas de espera por grupo a cargo; esperas de usuarios por duración; tiempo medio por fase; motivo de la espera | K10 |
| Confianza de la información | ¿Puedo confiar en el dato? | Los 3 meses están completos, aunque los tiempos por fase son aproximados | Estado por tema; registros excluidos; correcciones en el sistema de origen | Reglas de la sección 7 |

El Resumen enlaza con Tiempo de espera y con Cumplimiento de SLA, y el enlace conserva los filtros.

## Comportamiento con filtros

- **Titular:** cambia con los filtros y nombra la prioridad y el grupo. Categoría y Canal filtran, pero no se
  nombran en los textos.
- **Título de bloque:** suma el filtro que lo afecta, como «: Grupo 70, prioridad alta».
- **Sin incidentes resueltos:** el bloque dice «Sin casos», no 0 %.
- **Prioridad elegida:** en los paneles por prioridad se resalta y las otras 3 siguen a la vista.
- **Grupo elegido:** donde el eje es el grupo a cargo, los textos aclaran que se miran los incidentes que
  quedaron en el grupo elegido.
- **«Restablecer filtros»** vuelve a los filtros del inicio, incluidos Categoría y Canal.

## Acciones que recomienda

Una acción aparece solo si hay algo que corregir. Revisar el plazo de SLA pide además 10 casos y 90 % de
incumplimiento, y acordar quién atiende qué entre 2 grupos, 10 traspasos.

| Página | Acción al abrir | Tamaño |
|---|---|---|
| Resumen del servicio y Tiempo de espera | Recordar al usuario y cerrar a los 5 días sin respuesta | hasta 369,563 horas menos de espera |
| Resumen del servicio y Cumplimiento de SLA | Asignar un grupo al abrir el incidente | 1,108 incumplimientos sin grupo |
| Cumplimiento de SLA | Revisar si el plazo de los críticos y altos es alcanzable | 609 de 615 incumplieron |
| Backlog | Revisar los casos de más de 30 días del Grupo 9 | 179 de 412 |
| Traspasos entre grupos | Acordar qué casos atienden los grupos 20 y 70 | 1,539 de 15,377 traspasos |
| Confianza de la información | Registrar cada cambio de estado, asignar un grupo al abrir y llenar la fecha al resolver | 8,020, 2,155 y 1,528 incidentes |

## Cobertura

| KPI | Página |
|---|---|
| K1 % en SLA | Resumen; Cumplimiento de SLA; Traspasos entre grupos |
| K2 Incidentes fuera de SLA | Resumen; Cumplimiento de SLA |
| K3 Tiempo de resolución (mediana y p90) | Resumen; Cumplimiento de SLA; Traspasos entre grupos |
| K4 MTTR | Resumen |
| K5 Backlog a una fecha | Resumen; Backlog |
| K6 Antigüedad del backlog | Backlog |
| K7 Reasignaciones promedio | Traspasos entre grupos, sobre los incidentes resueltos |
| K8 Traspasos entre grupos | Traspasos entre grupos |
| K9 Tasa de reapertura | Traspasos entre grupos |
| K10 % del tiempo en espera | Resumen; Tiempo de espera |
| K11 Volumen | Resumen; Backlog |
| Reglas de la sección 7 | Confianza de la información |

Ningún KPI queda sin página y ninguna página tiene un visual sin pregunta.

## Prototipo

[prototipo.html](prototipo.html), con las cifras de [prototipo/datos.json](prototipo/datos.json), es el diseño que
se aprobó. No es el reporte: no cruza prioridad con grupo (elegir una quita el otro), su «Más filtros» abre
pero Categoría y Canal no filtran, y los textos para esos cruces solo están en el reporte.
