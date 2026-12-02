# Gate QA: GO

Modo local, commit 3e8a860, con cambios sin commit, 2026-12-02 05:50 UTC.

| Capa | Estado | Detalle | Segundos |
|---|---|---|---:|
| estilo | OK | ruff check, ruff format y sqlfluff sin hallazgos | 9 |
| unitarias | OK | 247 passed in 1.40s | 2 |
| integracion | OK | Despliegue reejecutable sin cambios; 65 passed in 73.57s (0:01:13) | 77 |
| reglas_frena | OK | 52 lotes publicados, 0 FRENA; AVISA por lotes: CA01 51, CI01 2, ES01 2, FE02 2, FR01 2, GR01 1, RA01 1, RE01 50, RE02 51, VO01 4 | 313 |
| cifra_control | OK | Lote 52: CC01 en 0, 12 cuadres sin diferencia | 0 |
| reporte | OK | 131 archivos del PBIP válidos contra 9 esquemas; AVISO: https://developer.microsoft.com/json-schemas/fabric/item/report/definition/report/3.4.0/schema.json no está publicado, se validó contra https://developer.microsoft.com/json-schemas/fabric/item/report/definition/report/3.3.0/schema.json; AVISO: pbip/Observatorio de servicio TI.Report/definition/report.json: /: linguisticSchemaSyncVersion no existe en https://developer.microsoft.com/json-schemas/fabric/item/report/definition/report/3.3.0/schema.json | 4 |
| seguridad | OK | gitleaks sin hallazgos en la historia; lista negra sin coincidencias | 1 |
| documentacion | OK | 12 ADR con sus 4 secciones, documentos obligatorios presentes, sin punto medio ni raya larga en 315 archivos | 0 |
| propios | OK | verificar.py: 71 OK y 0 AVISO en 71 archivos; pbir-lint sin errores en 1 PBIP | 39 |
