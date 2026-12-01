# ADR 0007: linters públicos en el repo y linters propios en el gate local

- Estado: aceptada
- Fecha: 2026-12-01
- Tramo: T6 del [plan](../plan.md)

## Contexto

El repo es público y su calidad tiene que poder comprobarla cualquiera: quien lo clona y el CI de
GitHub Actions. Pero el autor también trabaja con linters propios, que no se publican porque son
activo de su práctica: un verificador de estilo que revisa cabeceras, comentarios y valores de
entorno además de los linters estándar, y un linter del reporte Power BI que llega en T7. Hace
falta un solo veredicto GO o NO-GO que valga en las dos máquinas sin que el repo dependa de lo que
no publica.

## Decisión

- La configuración de los linters estándar vive en el repo y es pública: `ruff.toml` y
  `.sqlfluff`. El CI los corre con las versiones fijadas en el grupo `desarrollo` de
  `pyproject.toml`.
- `herramientas/gate_qa.py` define el veredicto una sola vez, por capas: estilo, unitarias,
  integracion, reglas_frena, cifra_control, reporte, seguridad, documentacion y propios. Cada capa
  da `ok`, `falla` o `no_aplica`; es GO si ninguna falla, y una capa que no dejó resultado cuenta
  como falla.
- En el CI cada job corre sus capas con `--capa X --modo ci` y deja `resultado-<capa>.json`; el
  job `gate` los consolida en el resumen de la corrida. La capa propios no aplica en el CI y la
  seguridad se limita a gitleaks.
- En local, el gate corre todas las capas y suma lo que vive fuera del repo: los linters propios
  y el escaneo de la lista de términos que no pueden publicarse. Sus rutas llegan por `.env`
  (`GATE_VERIFICAR_RUTA`, `GATE_LISTA_NEGRA_RUTA`); sin ellas, el gate local es NO-GO. El reporte
  queda en `docs/qa/gate.md`, versionado: muestra el resultado de los linters propios, nunca su
  código ni los términos de la lista.
- Las capas que usan el almacén trabajan sobre la base `itsm_dw_gate`, que recrean en cada
  corrida: la simulación semanal del log completo no toca la base de desarrollo.

## Alternativas

| Alternativa | Por qué no |
|---|---|
| Publicar los linters propios en el repo | Son activo de la práctica del autor: el portafolio muestra su resultado, no su código |
| Instalarlos en el CI desde un repo privado | Necesita un token con acceso al repo privado guardado en un repo público, y ata el CI de cualquiera que lo clone a un acceso que no tiene |
| Solo los linters públicos, en todos lados | El gate local perdería la revisión de cabeceras, comentarios y valores de entorno que el autor exige a todo su código |
| El veredicto escrito en el YAML del workflow | Habría dos definiciones de GO/NO-GO, una para el CI y otra para la máquina, que divergen |

## Consecuencias

- Quien clona el repo corre el mismo gate que el CI con `--modo ci`; el gate local del autor es
  un superconjunto, nunca un veredicto distinto sobre las mismas capas.
- Un hallazgo que solo detecta un linter propio no se ve en el CI: el autor corre el gate local
  antes de cerrar cada tramo y deja su reporte en `docs/qa/gate.md`.
- La capa reporte no aplica hasta que exista un PBIP en `reporte/`; desde T7, su validación entra
  al gate y un PBIP sin validar da NO-GO.
- Camino de crecimiento: si el proyecto suma autores, los linters propios se publican como
  paquete versionado o se reemplazan por reglas públicas equivalentes, y la capa propios pasa a
  correr también en el CI.
