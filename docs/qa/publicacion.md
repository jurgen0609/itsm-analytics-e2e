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

## Corrida del 2026-12-04 (cambio de visibilidad)

Antes de abrir el repo, la historia se reescribió con `git filter-repo --mailmap` para que autor y
committer de todos los commits lleven el correo `noreply` de GitHub. El contenido no cambió: el tree
del último commit reescrito es idéntico al de T8. Los SHAs citados en `docs/` se actualizaron en un
commit aparte. GitHub conserva los commits sin referencia y la vista de actividad registra cada push
con su SHA anterior, así que la historia reescrita se subió a un repo nuevo con el mismo nombre; el
repo anterior quedó privado.

| # | Revisión | Alcance | Resultado |
|---|---|---|---|
| 1 | Lista negra (18 términos, sin distinguir mayúsculas) | 461 archivos del árbol en c2ca6af | 0 coincidencias |
| 1 | Lista negra | Todos los cambios de la historia (`git log -p --all`, 50 commits) | 0 coincidencias |
| 1 | Lista negra | Mensajes, nombres de archivo, y nombre y correo de autor y committer | 0 coincidencias |
| 2 | Correo personal | Autor y committer de los 50 commits | 0: todos con el correo `noreply` |
| 3 | `gitleaks git` 8.30.1 | Historia completa, 50 commits | `no leaks found` |
| 3 | `gitleaks dir` 8.30.1 | Carpeta de trabajo | 2 hallazgos, los dos en `.env`, que git ignora; ninguno en lo versionado |
| 4 | Capturas | `docs/img/` | Sin cambios desde la revisión visual de T8 |
| 5 | Archivos que no se versionan | `.pbix`, `cache.abf`, `localSettings.json`, `.env` | 0 versionados |
| 6 | Rastro en GitHub | Commits de la historia anterior y vista de actividad del repo nuevo | Commit anterior no encontrado; la actividad empieza en c2ca6af |

El CI de este registro falló por una transitiva publicada ese día: `opentelemetry-api` 1.46.0 cambió
la firma de `get_logger` y la telemetría de `fastapi` 0.163.1 dejó de responder. Se fijó la 1.45.2 en
el grupo `ejecucion`. Ese cambio se escaneó aparte con la lista negra (0 coincidencias) y con `gitleaks`
(sin fugas). El cambio de visibilidad espera al CI en verde sobre ese commit.

## Corrida del 2026-12-10 (capturas con el formato del ADR 0018)

Las tres imágenes de `docs/img/` se recapturaron del enlace público, sin sesión, tras republicar el reporte
de `1e050e5`. Resumen y Flujo en claro, Calidad en oscuro, recortadas al lienzo y a 1600 x 900.

| # | Revisión | Alcance | Resultado |
|---|---|---|---|
| 1 | Lista negra (26 términos, sin distinguir mayúsculas) | 467 archivos del árbol | 0 coincidencias |
| 2 | `gitleaks git` 8.30.1 | Historia completa, 60 commits | `no leaks found` |
| 3 | Revisión visual de capturas | Las tres imágenes nuevas | Sin barra del navegador, rutas, correos, servidores, cuentas ni pestañas |

## Corrida del 2026-12-24 (reporte reconstruido, antes del primer push de la rama)

La rama `p1-rediseno` reconstruye las 6 páginas del reporte. Sus 3 capturas, `resumen.png`, `traspasos.png` y
`confianza.png`, salen del servicio a 1600 x 900 y reemplazan a las 3 anteriores.

| # | Revisión | Alcance | Resultado |
|---|---|---|---|
| 1 | Lista negra (26 términos, sin distinguir mayúsculas) | 425 archivos del árbol | 0 coincidencias en texto |
| 1 | Lista negra | Todos los cambios de la rama (`git log -p origin/main..HEAD`, 28 commits) y de la historia (`--all`, 93) | 0 coincidencias |
| 1 | Lista negra | Mensajes, nombres de archivo, y nombre y correo de autor y committer de la rama | 0 coincidencias |
| 1 | Lista negra | Archivos binarios | Una sigla de 3 letras en los píxeles comprimidos (`IDAT`) de 2 capturas, que no llevan metadatos: es azar |
| 2 | Correo personal y atribuciones | Autor, committer y mensajes de los 28 commits | 0: todos con el correo `noreply` |
| 3 | `gitleaks git` 8.30.1 | Historia completa, 93 commits | `no leaks found` |
| 3 | `gitleaks dir` 8.30.1 | Carpeta de trabajo | 7 hallazgos, en `.env` y `.venv`, que git ignora; ninguno en lo versionado |
| 4 | Revisión visual de capturas | Las tres imágenes nuevas | Sin barra del navegador, rutas, correos, servidores, cuentas ni pestañas |
| 5 | Archivos que no se versionan | `.pbix`, `cache.abf`, `localSettings.json`, `.env` | 0 versionados |
