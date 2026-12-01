# Gate QA: GO

Modo local, commit cf16fb4, árbol limpio, 2026-12-01 17:47 UTC.

| Capa | Estado | Detalle | Segundos |
|---|---|---|---:|
| estilo | OK | ruff check, ruff format y sqlfluff sin hallazgos | 9 |
| unitarias | OK | 182 passed in 1.49s | 2 |
| integracion | OK | Despliegue reejecutable sin cambios; 65 passed in 91.18s (0:01:31) | 95 |
| reglas_frena | OK | 52 lotes publicados, 0 FRENA; AVISA por lotes: CA01 51, CI01 2, ES01 2, FE02 2, FR01 2, GR01 1, RA01 1, RE01 50, RE02 51, VO01 4 | 335 |
| cifra_control | OK | Lote 52: CC01 en 0, 12 cuadres sin diferencia | 0 |
| reporte | no aplica | Sin PBIP en reporte/: el reporte llega en T7 | 0 |
| seguridad | OK | gitleaks sin hallazgos en la historia; lista negra sin coincidencias | 1 |
| documentacion | OK | 11 ADR con sus 4 secciones, documentos obligatorios presentes, sin punto medio ni raya larga en 88 archivos | 0 |
| propios | OK | verificar.py: 59 OK y 0 AVISO en 59 archivos | 33 |
