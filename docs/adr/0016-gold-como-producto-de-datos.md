# ADR 0016: gold como producto de datos versionado, en Parquet con manifiesto

- Estado: aceptada
- Fecha: 2026-12-07
- Tramo: posterior a T7; lo pide un consumidor externo, el agente de preguntas sobre estos datos

## Contexto

Otro proyecto necesita leer el gold de este repo para responder preguntas de negocio con las mismas
cifras del reporte. Leerlo del almacén obligaría a ese proyecto a levantar SQL Server y a correr la
simulación completa en su propio CI, y lo ataría al esquema interno de este repo: un cambio en una
tabla de gold lo rompería sin aviso.

Restricciones:

- El dataset no se guarda en el repositorio, y lo derivado de él tampoco: los datos derivados llevan
  su licencia, CC BY 4.0, con atribución.
- El consumidor tiene que poder comprobar que recibió lo mismo que se publicó y que ese dato cuadra con
  las 9 cifras de control de la sección 8 de la [spec](../spec.md).
- La regla de oro del gate es la misma: un gold que no pasa CC01 no sale.

## Decisión

- **Formato:** un Parquet por tabla, comprimido con zstd: las 7 dimensiones, los 2 hechos y
  `calidad_cuarentena`, que sale de `gold.vw_calidad_cuarentena`. Con la cuarentena el consumidor
  comprueba los eventos en RAW como transiciones más cuarentena, igual que CC01.
- **Esquema explícito:** el tipo de cada columna sale del catálogo del almacén
  (`INFORMATION_SCHEMA.COLUMNS`) con una traducción cerrada a Arrow: `DECIMAL` con su precisión y
  escala, `DATETIME2` en milisegundos o más fino, `BIT` a booleano, y la nulabilidad del almacén. Un
  tipo sin traducción declarada detiene la exportación.
- **Bytes reproducibles:** las filas salen ordenadas por la clave de cada tabla y la versión de
  pyarrow está fijada, así que dos exportaciones de la misma base dan el mismo sha256.
- **Manifiesto:** `manifiesto.json` con versión, commit, fecha, atribución de los datos, y por tabla
  archivo, sha256, filas y esquema; más las 9 cifras de `cfg.cifra_control`.
- **Compuerta:** `herramientas/exportar_gold.py` exige CC01 en 0 en el último lote publicado, medida
  con el reloj en el final del log, y el árbol de git sin cambios; si no, no escribe nada.
- **Publicación:** un release de GitHub inmutable por versión (`gold-v1`), creado sobre el commit de
  `main` que produjo el dato, con los Parquet y el manifiesto como archivos adjuntos. Un cambio en gold
  sale como `gold-v2`; el consumidor fija la versión y el sha256 del manifiesto.

## Alternativas

| Alternativa | Por qué no |
|---|---|
| El consumidor se conecta a SQL Server | Necesita Docker y la simulación completa en su CI, y lee el esquema interno del productor |
| CSV | Pierde los tipos: decimales, fechas y nulos se vuelven texto |
| Un archivo DuckDB | Ata al consumidor a un motor y a su versión de formato |
| Parquet versionado en el repo o con Git LFS | Los datos derivados no se guardan en el repo; LFS tiene cuota y no cambia eso |
| Un bucket en la nube | Costo y credenciales para un dato público de 2,7 MB |
| Inferir el esquema de los valores | Una columna sin filas o toda en nulos cambiaría de tipo entre versiones |

## Consecuencias

- La prueba `dw` de `pruebas/integracion/test_gold.py` exporta el fixture con un evento en
  cuarentena y comprueba que el manifiesto cuadra con gold (filas, sha256, esquema y cifras), que dos
  exportaciones dan los mismos bytes y que sin las cifras medidas no se escribe nada.
- El grupo de dependencias `producto` (pyarrow) entra en `desarrollo`, así el CI corre esa prueba.
- La cuarentena trae `FechaRegistroUtc` y los lotes de la carga que la produjo: dos cargas distintas
  dan bytes distintos aunque cuadren las cifras. El sha256 identifica una exportación, no el dato
  lógico; por eso el consumidor verifica además las 9 cifras.
- El release queda fuera del CI: se crea a mano, después del merge, con el manifiesto generado sobre
  el commit de `main`.
