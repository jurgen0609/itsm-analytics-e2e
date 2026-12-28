# Gate QA: GO

Modo local, nivel completo, commit d914593, árbol limpio, 2026-12-28 04:15 UTC.

| Capa | Estado | Detalle | Segundos |
|---|---|---|---:|
| estilo | OK | ruff check, ruff format y sqlfluff sin hallazgos | 11 |
| unitarias | OK | 353 passed in 2.45s | 4 |
| integracion | OK | Despliegue reejecutable sin cambios; 74 passed in 113.59s (0:01:53) | 118 |
| reglas_frena | OK | 52 lotes publicados, 0 FRENA; AVISA por lotes: CA01 51, CI01 2, ES01 2, FE02 2, FR01 2, GR01 1, RA01 1, RE01 50, RE02 51, VO01 4 | 314 |
| cifra_control | OK | Lote 52: CC01 en 0, 12 cuadres sin diferencia | 0 |
| cuadre_modelo | OK | 9 cifras de la sección 8 cuadran con el modelo medido el 2026-12-24 12:18; no aplica: eventos_raw (RAW no entra al modelo; la cuadra CC01 en la capa cifra_control) | 0 |
| reporte | OK | 228 archivos del PBIP válidos contra 11 esquemas, 3 temas también tipados por tipo de visual; AVISO: https://developer.microsoft.com/json-schemas/fabric/item/report/definition/bookmark/2.2.0/schema.json no está publicado, se validó contra https://developer.microsoft.com/json-schemas/fabric/item/report/definition/bookmark/2.1.0/schema.json; AVISO: https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.15.0/schema.json no está publicado, se validó contra https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.13.0/schema.json; AVISO: https://developer.microsoft.com/json-schemas/fabric/item/report/definition/report/3.4.0/schema.json no está publicado, se validó contra https://developer.microsoft.com/json-schemas/fabric/item/report/definition/report/3.3.0/schema.json; AVISO: pbip/Observatorio de servicio TI.Report/definition/report.json: /: linguisticSchemaSyncVersion no existe en https://developer.microsoft.com/json-schemas/fabric/item/report/definition/report/3.3.0/schema.json | 13 |
| seguridad | OK | gitleaks sin hallazgos en la historia; lista negra sin coincidencias | 1 |
| documentacion | OK | 20 ADR con sus 4 secciones y en el índice, documentos obligatorios presentes, enlaces relativos resueltos, sin punto medio ni raya larga en 429 archivos | 0 |
| propios | OK | linter de código: 84 OK y 1 AVISO en 85 archivos; linter del PBIP sin errores en 1 PBIP | 42 |
| bpa | OK | BPA sin hallazgos; 46 medidas sin referencias DAX que usa el reporte | 3 |
