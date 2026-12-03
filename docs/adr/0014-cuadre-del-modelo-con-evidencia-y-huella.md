# ADR 0014: cuadre del modelo con evidencia versionada y huella del TMDL

- Estado: aceptada
- Fecha: 2026-12-03
- Tramo: T7, paso 7 del [plan](../plan.md)

## Contexto

La sección 8 de la [spec](../spec.md) pide que el pipeline y el reporte cuadren exacto con las cifras
de control, y la fila Modelado de la sección 9 exige la cifra de control cuadrada al final. El
pipeline ya cuadra gold contra `cfg.cifra_control` en cada lote (CC01, capa `cifra_control` del gate).
El modelo semántico se había verificado a mano por ADOMD contra Desktop en los pasos 5 y 6 del plan,
sin dejar evidencia ni nada en el gate.

Restricciones:

- Solo Power BI Desktop (Windows) o un servicio de pago (Fabric, Azure Analysis Services) evalúan DAX
  sobre el modelo. El CI corre en Linux y no tiene ninguno de los dos.
- La cifra «Eventos en RAW» no se puede medir en el modelo, porque RAW no se importa.
- El 63,4 % de la sección 8 va junto a 15.803 incidentes con `made_sla` sobre 24.918, mientras que
  K1 mide sobre los resueltos: 15.790 / 24.905. Los dos dan 63,4 % con un decimal.

## Decisión

- **Medición, solo en local:** `herramientas/cuadrar_modelo.ps1` usa `pbip-estado.ps1` de pbi-toolkit
  para encontrar Desktop con el PBIP, o lo abre si está cerrado. Después busca el puerto del motor
  tabular y corre `herramientas/dax/cuadre_seccion8.dax` por ADOMD, con la DLL del GAC. Si abrió
  Desktop, lo cierra sin guardar y comprueba con una huella que el PBIP en disco no cambió. Con cambios
  sin guardar en Desktop, no mide.
- **Qué se mide:** las 8 cifras de la sección 8 que el modelo puede calcular, más el porcentaje en
  SLA. Se usan las mismas medidas que pinta el reporte, con todo el registro y sin filtros:
  `Valor Cifra De Control`, `% En Sla` y `COUNTROWS( Transicion )` para la única cifra sin medida.
  «Eventos en RAW» queda como no aplica y la sigue cuadrando CC01.
- **Contra qué:** contra la spec, que es la fuente de verdad. También contra `cfg.cifra_control` tal
  como la importa el modelo, para que la semilla del DW no se aparte de la spec.
- **Tolerancia:** ninguna, a la precisión que imprime la spec. Los conteos tienen que ser iguales; las
  horas se redondean a 2 decimales y el porcentaje a 1, con redondeo de mitad hacia arriba.
- **Evidencia:** `docs/qa/cuadre-modelo.json`, versionado, con una entrada por cifra (esperado de la
  spec y de cfg, obtenido, si cuadra y una nota cuando hace falta). También guarda la fecha, la
  versión de Desktop y la huella sha256 del TMDL (`SemanticModel/definition`, ordenado por ruta y con
  los finales de línea normalizados a LF). La escribe `herramientas/cuadre_modelo.py`, que también
  decide si cuadra.
- **Gate:** la capa `cuadre_modelo` corre en local y en el job `gate` del CI, sin Desktop. Vuelve a
  leer la sección 8, recalcula la huella y reevalúa la evidencia. Da NO-GO si falta la evidencia, si
  el TMDL cambió después de medir, si la spec cambió y una cifra ya no cuadra, o si una fila de la
  sección 8 cambió de nombre.

## Alternativas

| Alternativa | Por qué no |
|---|---|
| DAX en el CI | En Linux no hay motor tabular; un servicio de pago no se justifica para un portafolio |
| Evidencia sin huella | Quedaría vieja sin aviso al cambiar una medida |
| Huella solo de las medidas que se cuadran | Un cambio en una relación o en una tabla también mueve las cifras, y separar qué afecta a qué no vale el riesgo |
| Medir con Python y pythonnet | Suma una dependencia; PowerShell con ADOMD del GAC ya estaba probado en esta PC |
| Agregar «Eventos en hecho_transicion» a `Valor Cifra De Control` | Cambia el «7 de 7» que muestra la página de Calidad; el cuadre es una verificación, no un cambio del modelo |
| Que el script de PowerShell decida si cuadra | Duplicaría la regla; en Python la usan la escritura y el gate y tiene pruebas unitarias |

## Consecuencias

- Medido el 2026-12-03 en Desktop 2.160: 9 de 9 cifras cuadran (141.702 transiciones, 24.918
  incidentes, 24.905 resueltos, 15.803 con `made_sla`, 63,40 %, mediana 16,0833 h, promedio
  167,28 h, 275 reabiertos, 23.414 reasignaciones), y cfg coincide con la spec en las 8 que trae.
- Todo cambio al TMDL obliga a correr `cuadrar_modelo.ps1` antes del commit, incluido el paso 8, que
  agrega descripciones por el Best Practice Analyzer. Sin eso, la capa da NO-GO en local y en el CI.
- La huella de la copia de trabajo (CRLF de Desktop) es igual a la del árbol de git en LF: se comprobó
  calculándola sobre un `git archive` del commit.
- El script depende de una ruta de pbi-toolkit, que se le pasa por parámetro. Cuando se publique la
  herramienta genérica de ADOMD (pbi-toolkit#22), el script puede usarla en lugar de su propia
  conexión.
