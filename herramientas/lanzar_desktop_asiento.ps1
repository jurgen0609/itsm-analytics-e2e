<#
.SYNOPSIS
    Abre un .pbip en Power BI Desktop dentro del asiento, una sesión hija de Windows, sin tocar el escritorio
    de la persona.

.DESCRIPTION
    Entradas  : la ruta del .pbip y ASIENTO_RUTA, la ruta de asiento.ps1 del plugin pantalla-toolkit, del
                entorno o del .env del repo.
    Salidas   : Desktop abierto en el asiento con el .pbip y, por stdout, el resultado de lanzar en JSON. Sale
                con 0 si lanzó y con 1 si no.
    Ejecución : lo llama pbip-estado.ps1 -Abrir como lanzador declarado (clave PBI_LANZADOR). Si el asiento
                está cerrado lo abre; con un juego abierto falla, porque abrir la sesión hija puede congelarlo
                y esa autorización es de la persona.

.PARAMETER RutaPbip
    Ruta del .pbip que se abre.

.EXAMPLE
    .\herramientas\lanzar_desktop_asiento.ps1 '.\reporte\pbip\Observatorio de servicio TI.pbip'
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory, Position = 0)]
    [ValidateScript({ Test-Path -LiteralPath $_ -PathType Leaf })]
    [string] $RutaPbip
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$RaizRepo = Split-Path -Path $PSScriptRoot -Parent
# Alias de ejecución de Desktop de la Store: el asiento lanza sin el shell, así que el .pbip no sirve de programa.
$RutaDesktop = Join-Path -Path $env:LOCALAPPDATA -ChildPath 'Microsoft\WindowsApps\PBIDesktopStore.exe'
$NombreProcesoDesktop = 'PBIDesktop'

function Import-ArchivoEntorno {
    <#
    .SYNOPSIS
        Carga las claves de un archivo .env en el proceso, sin pisar las que ya existen.
    .DESCRIPTION
        Lee las líneas CLAVE=valor e ignora las vacías y los comentarios. Una variable que el proceso ya tiene
        gana: así el entorno manda sobre el archivo local.
    .PARAMETER Ruta
        Ruta del archivo .env; si no existe, no hace nada.
    .EXAMPLE
        Import-ArchivoEntorno -Ruta (Join-Path -Path $RaizRepo -ChildPath '.env')
    #>
    [CmdletBinding()]
    param(
        [Parameter(Mandatory)]
        [string] $Ruta
    )

    if (-not (Test-Path -LiteralPath $Ruta)) { return }
    foreach ($linea in Get-Content -LiteralPath $Ruta -Encoding UTF8) {
        if ($linea -notmatch '^\s*(?:export\s+)?([A-Z][A-Z0-9_]*)\s*=\s*(.*?)\s*$') { continue }
        $clave = $Matches[1]
        $valor = $Matches[2] -replace '^([''"])(.*)\1$', '$2'
        if ($null -eq [Environment]::GetEnvironmentVariable($clave, 'Process')) {
            [Environment]::SetEnvironmentVariable($clave, $valor, 'Process')
        }
    }
}

try {
    Import-ArchivoEntorno -Ruta (Join-Path -Path $RaizRepo -ChildPath '.env')
    $rutaAsiento = [Environment]::ExpandEnvironmentVariables([string]$env:ASIENTO_RUTA)
    if (-not $rutaAsiento -or -not (Test-Path -LiteralPath $rutaAsiento -PathType Leaf)) {
        throw "ASIENTO_RUTA no apunta a asiento.ps1: '$rutaAsiento'"
    }
    $archivoPbip = (Resolve-Path -LiteralPath $RutaPbip).ProviderPath

    $estado = & $rutaAsiento -Accion estado
    if (-not $estado.ServidorResponde) {
        Write-Verbose 'Asiento cerrado: se abre'
        $null = & $rutaAsiento -Accion abrir
    }
    $lanzado = & $rutaAsiento -Accion lanzar -Ruta $RutaDesktop -ArgumentosProceso "`"$archivoPbip`"" -NombreProceso $NombreProcesoDesktop
    $lanzado | ConvertTo-Json -Depth 4
}
catch {
    throw "No se pudo abrir $RutaPbip en el asiento: $($_.Exception.Message)"
}
