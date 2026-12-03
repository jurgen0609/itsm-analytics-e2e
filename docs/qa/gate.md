# Gate QA: GO

Modo local, commit 5176979, con cambios sin commit, 2026-12-03 02:57 UTC.

| Capa | Estado | Detalle | Segundos |
|---|---|---|---:|
| estilo | OK | ruff check, ruff format y sqlfluff sin hallazgos | 10 |
| unitarias | OK | 247 passed in 1.64s | 3 |
| integracion | OK | Despliegue reejecutable sin cambios; 65 passed in 95.69s (0:01:35) | 100 |
| reglas_frena | OK | 52 lotes publicados, 0 FRENA; AVISA por lotes: CA01 51, CI01 2, ES01 2, FE02 2, FR01 2, GR01 1, RA01 1, RE01 50, RE02 51, VO01 4 | 329 |
| cifra_control | OK | Lote 52: CC01 en 0, 12 cuadres sin diferencia | 0 |
| reporte | OK | 253 archivos del PBIP válidos contra 11 esquemas; AVISO: https://developer.microsoft.com/json-schemas/fabric/item/report/definition/bookmark/2.2.0/schema.json no está publicado, se validó contra https://developer.microsoft.com/json-schemas/fabric/item/report/definition/bookmark/2.1.0/schema.json; AVISO: https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.15.0/schema.json no está publicado, se validó contra https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.13.0/schema.json; AVISO: https://developer.microsoft.com/json-schemas/fabric/item/report/definition/report/3.4.0/schema.json no está publicado, se validó contra https://developer.microsoft.com/json-schemas/fabric/item/report/definition/report/3.3.0/schema.json; AVISO: pbip/Observatorio de servicio TI.Report/definition/report.json: /: linguisticSchemaSyncVersion no existe en https://developer.microsoft.com/json-schemas/fabric/item/report/definition/report/3.3.0/schema.json | 22 |
| seguridad | OK | gitleaks sin hallazgos en la historia; lista negra sin coincidencias | 1 |
| documentacion | OK | 12 ADR con sus 4 secciones, documentos obligatorios presentes, sin punto medio ni raya larga en 440 archivos | 0 |
| propios | OK | verificar.py: 71 OK y 0 AVISO en 71 archivos; pbir-lint sin errores en 1 PBIP | 40 |
