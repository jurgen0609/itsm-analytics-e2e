# Best Practice Analyzer del modelo semántico

Revisión del modelo `Observatorio de servicio TI` con el Best Practice Analyzer (BPA) de Tabular
Editor 2.28 y las 71 reglas de Microsoft, en el paso 8 de T7 del [plan](../plan.md). La capa `bpa`
del gate local lo vuelve a correr en cada gate ([ADR 0015](../adr/0015-bpa-en-el-gate-local.md)).

## Resultado

| Medición | Hallazgos |
|---|---|
| Antes, 2026-12-03 | 555 en 17 reglas |
| Corregidos en el modelo | 345 |
| Aceptados con excepción declarada en el TMDL | 210 |
| Después, efectivos | **0** |

Al ocultar las medidas de soporte apareció la regla «Remove unnecessary measures» con 72 medidas:
ocultas y sin referencias DAX. Dos no las usaba nadie (`LA Filtros Activos` y `LA Titular Resumen`)
y se quitaron. Las 70 restantes las usan los visuales, que el BPA no ve: la capa `bpa` las cruza con
las medidas que referencia el reporte y da NO-GO solo si una no aparece en ningún visual.

## Qué se corrigió

| Regla | Hallazgos | Corrección |
|---|---|---|
| Provide format string for measures | 130 | Las 144 medidas de soporte (`CO`, `HTML`, `LA` y `PA`) van ocultas: no son para el lector |
| Visible objects with no description | 140 | Descripción en cada tabla y en cada columna visible |
| Set IsAvailableInMdx to false on non-attribute columns | 29 | `isAvailableInMdx: false` en las columnas ocultas que no ordenan ni son ordenadas |
| Do not use floating point data types | 15 | 13 columnas pasan a decimal fijo: 11 que vienen de `DECIMAL` en el almacén (`Currency.Type` en M) y las 2 de `TramoHoras` (`CURRENCY` en su tabla calculada). Las otras 2 eran columnas redundantes y se quitaron |
| Hide fact table columns | 12 | Ocultas: las usan solo las medidas |
| Remove redundant columns in related tables | 7 | Quitadas del modelo con `Table.RemoveColumns`; las vistas de gold no cambian |
| Use the DIVIDE function for division | 6 | `DIVIDE` en las minilíneas y en las conversiones a días y a semanas |
| Remove unnecessary columns | 2 de 3 | `Transicion[IdEvento]` e `[IdLotePublicacion]` quitadas, también del refresco incremental |
| Inactive relationships that are never activated | 2 | Quitadas las relaciones de `Incidente[IdFechaCierre]` (con su columna) y `Transicion[IdEstadoAnterior]` (la columna queda como excepción) |
| Hide foreign keys | 1 de 2 | `CalidadLote[IdLote]` oculta |
| Avoid using '1-(x/y)' syntax | 1 | `HTML Ayuda Espera` calcula la parte sin huecos con `DIVIDE( fuente - sinHuecos, fuente )` |

Además, las 13 medidas enteras visibles que tenían formato `0` pasan a `#,0`, que es la intención de
«Whole numbers should be formatted with thousands separators».

## Revisión del 2026-12-23: modelo del rediseño

Las tablas `Tramo` y `TramoEspera`, el período por mes y las medidas nuevas dieron 18 hallazgos. Se corrigieron
6: `Fecha[AnioMes]`, `Transicion[NumeroModificacion]`, `[OrdenEvento]` y `TramoAntiguedad[DiasDesde]` van ocultas,
`Periodo[AnioMes]` lleva `isAvailableInMdx: false` e `Incidente[NumeroIncidente]` queda marcada como clave. Los
otros 12 son excepciones y están en la tabla de abajo, que cuenta los hallazgos vigentes. La capa `bpa` queda en 0.

El marco del rediseño (un solo modo) retira `Modo` y cuatro colores sin uso, y suma dos excepciones: colores
de rol distinto que hoy coinciden y el orden del segmentador `Grupo`. La capa `bpa` queda en 0.

## Excepciones aceptadas

Cada excepción vive en el TMDL como anotación `BestPracticeAnalyzer_IgnoreRules`, en el objeto que
la tiene o en el modelo si es de todo el modelo. Tabular Editor la respeta también por línea de
comandos.

| Regla (ID) | Hallazgos | Dónde | Motivo |
|---|---|---|---|
| `INTEGER_FORMATTING` | 171 | modelo | La regla no mira el tipo de dato: marca medidas de texto y horas con 2 decimales. Las enteras visibles ya usan `#,0` |
| `PERCENTAGE_FORMATTING` | 13 | modelo | Exige `#,0.0%` sin espacio; el reporte escribe `63,4 %`, con el espacio de la norma del español |
| `REDUCE_USAGE_OF_CALCULATED_TABLES` | 5 | `Periodo`, `TramoHoras`, `TramoAntiguedad`, `BaldeSla`, `TramoEspera` | Tablas chicas de parámetros y tramos, sin fuente en el almacén |
| `ENSURE_TABLES_HAVE_RELATIONSHIPS` | 6 | las de arriba menos `Periodo`, `Medidas` y `CifraControl` | Desconectadas a propósito: parámetros, ejes y la tabla que aloja las medidas |
| `AVOID_DUPLICATE_MEASURES` | 14 | las medidas `CO` cuyo color coincide con el de otra | Cada una pinta un rol distinto del diseño; con un solo modo varios roles comparten valor |
| `MINIMIZE_POWER_QUERY_TRANSFORMATIONS` | 1 | partición de `Grupo` | El orden por número es de presentación: no se lleva al almacén |
| `AVOID_DUPLICATE_MEASURES` | 8 | `PA Decimales Cuadre`, `PA Nivel Prioridad Alta Maximo`, `PA Grupos Visibles Flujo`, `PA Rutas Visibles Flujo`, `PA Grupos Visibles Espera`, `PA Minimo Casos`, `PA Percentil Alto`, `PA Casi Todos` | Parámetros distintos que hoy coinciden en valor (2, 10 y 0.9) |
| `RELATIONSHIP_COLUMNS_SHOULD_BE_OF_INTEGER_DATA_TYPE` | 7 | `IdRegla` en `Regla`, `CalidadRegla` y `CalidadCuarentena`; `NumeroIncidente` en `Incidente` y `Tramo`; `AnioMes` en `Fecha` y `Periodo` | Son los códigos naturales (`FR01`, `INC0000131`, `2016-03`), los mismos en el almacén |
| `UNNECESSARY_COLUMNS` | 7 | `Medidas[Columna1]`, `CifraControl[ValorEsperado]`, `Transicion[IdEstadoAnterior]`, `CalidadLote[FilasNuevas]`, `[ReglasAvisa]` y `[ReglasFrena]`, `CalidadRegla[Valor]` | La primera es el ancla de la tabla de medidas, que no puede quedar sin columnas, y la segunda la lee `herramientas/dax/cuadre_seccion8.dax`, que el BPA no ve. Las otras 5 no las usa ninguna medida desde el rediseño de «Traspasos entre grupos» y «Confianza de la información»: son temporales y salen con la limpieza del modelo, que pide refrescar |
| `HIDE_FOREIGN_KEYS` | 2 | `Regla[IdRegla]`, `Incidente[NumeroIncidente]` | Son la clave primaria de su tabla y se muestran como código; la regla las toma por clave foránea por su nombre |
| `SNOWFLAKE_SCHEMA_ARCHITECTURE` | 2 | `Fecha`, `Incidente` | `Periodo` filtra `Fecha` para elegir el período, y los tramos cuelgan del incidente, de donde heredan sus filtros |
| `CHECK_IF_BI-DIRECTIONAL_AND_MANY-TO-MANY_RELATIONSHIPS_ARE_VALID` | 1 | relación `Fecha[AnioMes]` con `Periodo[AnioMes]` | Muchos a muchos a propósito y en un solo sentido: una opción del segmentador cubre varios meses |
| `REMOVE_REDUNDANT_COLUMNS_IN_RELATED_TABLES` | 1 | `Fecha[Anio]` | Atributo propio del calendario; `Periodo[Anio]` es el del segmentador |

## Cómo se reproduce

```powershell
& "<ruta>\TabularEditor.exe" "reporte/pbip/Observatorio de servicio TI.SemanticModel/definition" -A "<ruta>\bpa-rules.json"
```

O, con las rutas en `.env` (`GATE_TABULAR_EDITOR_RUTA` y `GATE_BPA_REGLAS_RUTA`):

```powershell
.venv/Scripts/python -m herramientas.gate_qa --capa bpa
```

Tabular Editor sale con 0 aunque no cargue el modelo, y en ese caso no imprime hallazgos. Por eso la
capa exige la línea «Running Best Practice Analyzer» y falla si aparece «Error loading».
