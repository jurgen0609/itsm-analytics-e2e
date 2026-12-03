# ADR 0015: Best Practice Analyzer en el gate local, con excepciones declaradas en el modelo

- Estado: aceptada
- Fecha: 2026-12-03
- Tramo: T7, paso 8 del [plan](../plan.md)

## Contexto

La fila Modelado de la sección 9 de la [spec](../spec.md) pide un modelo revisado, y el paso 8 de T7
lo concreta con el Best Practice Analyzer (BPA) de Tabular Editor. Medido el 2026-12-03 con Tabular
Editor 2.28 y las 71 reglas de Microsoft, el modelo tenía 555 hallazgos en 17 reglas
([bpa.md](../qa/bpa.md)). Restricciones:

- Tabular Editor 2 es un programa de Windows. El CI corre en `ubuntu-24.04`.
- Por línea de comandos, Tabular Editor sale con 0 aunque haya hallazgos, y también cuando no puede
  cargar el modelo: en ese caso escribe «Error loading file» y ningún hallazgo. Se vio en esta sesión,
  con un TMDL mal indentado.
- Varias reglas no encajan con el modelo y hay que aceptarlas: tablas de parámetros desconectadas a
  propósito, el porcentaje con el espacio del español, una clave de texto que es el código natural.
- La regla «Remove unnecessary measures» marca las medidas ocultas sin referencias DAX. Las medidas de
  soporte del reporte (`CO`, `HTML`, `LA`, `PA`) van ocultas y las usan los visuales, que el BPA no ve.

## Decisión

- **Excepciones en el modelo:** cada regla aceptada va como anotación
  `BestPracticeAnalyzer_IgnoreRules` (`{"RuleIDs":[...]}`) en el objeto que la tiene, o en el modelo si
  vale para todo él. Queda en el TMDL versionado, junto al objeto, y Tabular Editor la respeta. El
  motivo de cada una está en [bpa.md](../qa/bpa.md).
- **Capa `bpa` del gate, solo local:** corre Tabular Editor con `-A` sobre cada
  `*.SemanticModel/definition` de `reporte/`. Las rutas del programa y de las reglas vienen de `.env`
  (`GATE_TABULAR_EDITOR_RUTA`, `GATE_BPA_REGLAS_RUTA`). En el CI da «no aplica» con su motivo, como la
  capa `propios` ([ADR 0007](0007-linters-publicos-y-propios.md)).
- **Carga comprobada:** la capa exige la línea «Running Best Practice Analyzer» y falla si aparece
  «Error loading». No se fía del código de salida.
- **Medidas que usa el reporte:** un hallazgo de «Remove unnecessary measures» se descarta si la medida
  aparece como referencia `Measure` en el JSON del reporte (visuales, filtros y formato). Cualquier otro
  hallazgo da NO-GO.

## Alternativas

| Alternativa | Por qué no |
|---|---|
| Archivo de excepciones versionado que filtra la salida | Separa la excepción del objeto; la anotación viaja con él y Tabular Editor la respeta también en su interfaz |
| Quitar las reglas que no encajan del archivo de reglas | El archivo es común a otros proyectos y la excepción dejaría de verse en el modelo |
| Anotar «Remove unnecessary measures» en las 70 medidas de soporte | Escondería también la medida que deje de usar el reporte; el cruce la detecta |
| Tabular Editor en el CI con Wine o en un runner de Windows | Suma mantenimiento o minutos de pago para un portafolio; el modelo se revisa antes de cada commit al TMDL |
| Fiarse del código de salida | Sale con 0 aun sin cargar el modelo: un gate verde sin haber revisado nada |

## Consecuencias

- El modelo queda con 0 hallazgos efectivos: 345 se corrigieron y 210 se aceptan con su anotación.
- Una regla nueva del archivo de reglas, o un objeto nuevo que la incumpla, da NO-GO en el gate local
  hasta corregirlo o declarar la excepción con su motivo en `bpa.md`.
- El CI no revisa el modelo con el BPA. Un cambio al TMDL hecho sin correr el gate local llega al CI sin
  esta revisión; la capa `cuadre_modelo` sí lo detecta, porque cambia la huella.
- La capa depende del formato de la salida de Tabular Editor 2 («X violates rule "..."»), que fijan
  las pruebas unitarias. Una línea con «violates» que no tenga ese formato hace fallar la capa. Si una
  versión nueva cambia también esa palabra, la capa leería 0 hallazgos: al subir de versión se corre
  una vez con un hallazgo a propósito.
