# Checklist de publicación segura

Evidencia de la revisión que precede a abrir el repo al público. Se registran conteos, nunca los
términos buscados: la lista negra es privada del autor y no sale de su repo.

## Corrida del 2026-12-04 (T8)

| # | Revisión | Alcance | Resultado |
|---|---|---|---|
| 1 | Lista negra (18 términos, sin distinguir mayúsculas) | 460 archivos del árbol: versionados y nuevos de T8 | 0 coincidencias |
| 1 | Lista negra | Todos los cambios de la historia (`git log -p --all`, 46 commits) | 0 coincidencias |
| 1 | Lista negra | Mensajes de commit y nombres de archivo de toda la historia | 0 coincidencias |
| 2 | `gitleaks git` 8.30.1 | Historia completa, 46 commits | `no leaks found` |
| 2 | `gitleaks dir` 8.30.1 | Carpeta de trabajo | 2 hallazgos, los dos en `.env`, que git ignora; ninguno en lo versionado |
| 3 | Revisión visual de capturas | `docs/img/`: Resumen y Flujo en claro, Calidad en oscuro, tomadas del enlace público y recortadas al lienzo | Sin barra del navegador, rutas, correos, servidores, cuentas ni pestañas |
| 4 | Licencia y atribución | README | Cita de UCI 498 con DOI, licencia CC BY 4.0 y MIT para el código |
| 5 | Archivos que no se versionan | `.pbix`, `cache.abf`, `localSettings.json`, `.env` | 0 versionados |

Comandos, desde la raíz del repo (la ruta de la lista negra es la del repo privado del autor):

```bash
git ls-files -z -c -o --exclude-standard | xargs -0 grep -I -i -F -c -f <lista-negra>
git log -p --all --no-color | grep -i -F -c -f <lista-negra>
gitleaks git . --no-banner
gitleaks dir . --no-banner --redact
```

## Antes de pasar el repo a público

- Los commits llevan el correo personal del autor, visible al abrir el repo. Se decide si se reescribe
  la historia con el correo `noreply` de GitHub; si se reescribe, el checklist se vuelve a correr.
- El checklist se repite sobre el último commit de `main` el mismo día del cambio de visibilidad.
