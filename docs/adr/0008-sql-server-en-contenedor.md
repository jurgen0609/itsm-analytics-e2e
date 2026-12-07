# ADR 0008: SQL Server 2022 en contenedor para desarrollo y CI

- Estado: aceptada
- Fecha: 2026-11-30
- Tramo: T0 del [plan](../plan.md)

## Contexto

El almacén `itsm_dw` necesita un SQL Server 2022 que cualquiera pueda levantar igual: quien clona
el repo, el autor en su máquina y el CI de GitHub Actions. La máquina de desarrollo ya tiene una
instancia local (Developer, puerto 1433) con bases de otros trabajos, que este proyecto no debe
tocar. El README promete un quickstart con docker compose.

## Decisión

El almacén corre en el contenedor oficial `mcr.microsoft.com/mssql/server`, edición Developer,
declarado como servicio `sqlserver` en `docker-compose.yml`:

- La imagen se fija por CU (`2022-CU27-GDR2-ubuntu-22.04`): actualizar el motor es un cambio
  explícito del archivo, que pasa por el CI. Hasta el 2026-12-07 fue `2022-CU28-ubuntu-22.04`;
  Microsoft retiró ese tag del registro (responde 404 y `2022-latest` volvió a CU27 GDR2), y la
  imagen pasó a CU27 GDR2.
- Se publica en el puerto 14330 del host (`DWH_PUERTO`), no en el 1433, para convivir con una
  instancia local.
- La contraseña de `sa` sale de `DWH_PASSWORD` en `.env`, que git ignora; compose falla con un
  mensaje que nombra la clave si falta.
- Los datos persisten en el volumen `datos_sqlserver`; `docker compose down -v` deja el entorno
  limpio.
- La memoria del motor se limita a 2 GB (`MSSQL_MEMORY_LIMIT_MB`), el mínimo del motor, suficiente
  para unos 141.712 eventos.
- Un healthcheck con `sqlcmd` dentro del contenedor marca el servicio como sano cuando acepta
  consultas.
- La collation es la del contenedor (`SQL_Latin1_General_CP1_CI_AS` por defecto) y la base la
  declara igual en su DDL (T2).

En el CI, el job de integración levanta la misma imagen con `docker run` y una contraseña aleatoria
enmascarada (T6).

## Alternativas

| Alternativa | Por qué no |
|---|---|
| La instancia local de la máquina de desarrollo | No es reproducible fuera de esa máquina y comparte el servidor con bases ajenas al proyecto |
| Azure SQL Database o una VM en la nube | Costo fijo y credenciales en la nube para un proyecto que corre completo en local y en el CI |
| SQL Server Express instalado | Instalación por máquina, distinta en Windows y en el runner Linux del CI |
| Otro motor (PostgreSQL, DuckDB) | La spec y el plan fijan SQL Server 2022 como almacén: el proyecto muestra T-SQL |

## Consecuencias

- Hace falta Docker (Docker Desktop con WSL2 en Windows) para todo paso que toque la base. Sin él
  se puede avanzar la API, las pruebas unitarias y el DDL lintado, sin desplegar.
- La imagen ocupa unos 2,2 GB en disco y la primera descarga tarda.
- Microsoft puede retirar un CU del registro: el CI falla al descargar la imagen («manifest
  unknown») y se fija el CU al que apunta `2022-latest` en ese momento.
- El entorno local y el CI usan el mismo motor y la misma versión: una diferencia de resultados no
  viene del servidor.
- Camino de crecimiento: servidor, puerto, base y credenciales se leen de `.env`, así que apuntar
  el despliegue a un SQL Server administrado no cambia el código.
