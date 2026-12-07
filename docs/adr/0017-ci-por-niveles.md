# ADR 0017: CI por niveles, lo crucial en cada pull request y la suite completa en el pase a producción

- Estado: aceptada
- Fecha: 2026-12-07
- Tramo: posterior a T7; ingeniería del repo

## Contexto

Cada push de un pull request corría la suite entera y tardaba entre 7 y 9 minutos en el job
`integracion`, la mayor parte en la simulación semanal de 52 lotes. Un cambio de documentación pagaba
lo mismo que uno de SQL, y el autor corría además el gate completo en local antes de subir.

La suite completa es la que da confianza, así que no se recorta: se decide cuándo corre.

## Decisión

- **Dos niveles.** `rapido` en cada push de un pull request; `completo` en el pase a producción.
- **El pase a producción se pide con la etiqueta `pase-a-prod`.** Corre la suite completa sobre el
  último commit y el merge squash va solo con esa corrida en verde. El nivel completo corre también en
  el push a `main` y a mano (`workflow_dispatch`).
- **El nivel rápido mira qué cambió.** Si el pull request toca el pipeline, corre la integración con una
  simulación de paso `30d`; si no, omite las capas que levantan SQL Server y la API (`integracion`,
  `reglas_frena`, `cifra_control`) y el veredicto las marca «no aplica» con su motivo. «Toca el
  pipeline» es cambiar algo en `dw/`, `ingesta/`, `api_itsm/`, `herramientas/`, `.github/`, `pruebas/`
  (salvo `pruebas/unitarias/`), `docker-compose.yml`, `pyproject.toml` o `.dockerignore`.
- **El veredicto falla en cerrado.** Si el job que calcula el nivel no deja salida, `gate` exige todas
  las capas. El resumen de la corrida dice el nivel.
- **El driver ODBC 18 se instala solo en `integracion`**, el único job que se conecta a SQL Server.

El paso de la simulación se midió en local sobre una base vacía, hasta el final del log:

| Paso | Lotes | Duración | Reglas FRENA | CC01 en el último lote |
|---|---:|---:|---:|---:|
| `30d` | 13 | 106 s | 0 | 0 |
| `14d` | 27 | 181 s | 0 | 0 |

Se eligió `30d`: es el más largo de los dos que publica todo, cuadra las cifras y deja lotes de sobra
para ejercitar la carga incremental.

## Alternativas

| Alternativa | Por qué no |
|---|---|
| Regla de protección de `main` con el check requerido | GitHub cuenta un job saltado como éxito: un pull request en nivel rápido cumpliría la regla sin haber corrido la suite completa |
| Filtros `paths` en el disparador | Saltan el workflow entero, también las capas rápidas, y no distinguen niveles |
| Una acción de terceros para detectar cambios | `git diff --name-only` alcanza y no suma una dependencia que auditar |
| Quitar la simulación del pull request | Un cambio en la carga incremental se vería recién en el pase |
| Caché del `.venv` o `uv` para instalar más rápido | `pip install` tarda de 6 a 8 s con la caché de pip: no hay 30 s que ahorrar |

## Consecuencias

- La condición del merge vive en el procedimiento, no en una regla de GitHub: quien integra comprueba
  que la última corrida diga «nivel completo».
- El nivel rápido simula 13 lotes y no 52: un problema que solo aparezca con pasos cortos se detecta en
  el pase a producción, antes del merge.
- La lista de rutas del pipeline se mantiene a mano en `.github/workflows/ci.yml`: una carpeta nueva
  del pipeline tiene que entrar ahí.
- En local, `herramientas.gate_qa --nivel rapido` da el mismo recorte de la simulación mientras se
  desarrolla; el valor por defecto sigue siendo `completo`.
