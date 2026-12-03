<#
.SYNOPSIS
    Mide en Power BI Desktop las cifras de la sección 8 de la spec y escribe la evidencia del cuadre.

.DESCRIPTION
    Entradas  : el PBIP de reporte/pbip abierto en Desktop (o cerrado: el script lo abre), la consulta
                herramientas/dax/cuadre_seccion8.dax, la DLL de ADOMD del GAC y pbip-estado.ps1 de
                pbi-toolkit.
    Salidas   : docs/qa/cuadre-modelo.json, que escribe herramientas.cuadre_modelo con la medición. El
                código de salida es el de ese módulo: 0 si todo cuadra, 1 si no.
    Ejecución : a mano, en local, antes de cada commit que toque el TMDL; solo lectura sobre el modelo.
                Si el script abrió Desktop, lo cierra sin guardar y comprueba que el PBIP en disco no
                cambió. Reejecutable.

.PARAMETER RutaPbipEstado
    Ruta de pbip-estado.ps1 (carpeta tools del plugin pbi-toolkit), que decide si Desktop tiene el
    PBIP abierto y lo abre si está cerrado.

.PARAMETER EsperaPuertoSegundos
    Segundos que se espera a que el motor de Desktop publique su puerto.

.EXAMPLE
    .\herramientas\cuadrar_modelo.ps1 -RutaPbipEstado C:\ruta\pbi-toolkit\tools\pbip-estado.ps1
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [ValidateScript({ Test-Path -LiteralPath $_ -PathType Leaf })]
    [string] $RutaPbipEstado,

    [int] $EsperaPuertoSegundos = 120
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$RaizRepo = Split-Path -Path $PSScriptRoot -Parent
$CarpetaPbip = Join-Path -Path $RaizRepo -ChildPath 'reporte\pbip'
$RutaConsulta = Join-Path -Path $PSScriptRoot -ChildPath 'dax\cuadre_seccion8.dax'
$RutaPython = Join-Path -Path $RaizRepo -ChildPath '.venv\Scripts\python.exe'
# Tabular Editor de esta PC no trae el cliente ADOMD; el del GAC lo instala Desktop.
$RutaAdomd = Join-Path -Path $env:WINDIR -ChildPath ('Microsoft.NET\assembly\GAC_MSIL\Microsoft.AnalysisServices.AdomdClient\' +
    'v4.0_15.0.0.0__89845dcd8080cc91\Microsoft.AnalysisServices.AdomdClient.dll')
$VeredictoAbierto = 'ABIERTO_OK'

function Get-HuellaPbip {
    <#
    .SYNOPSIS
        Devuelve la huella sha256 de los archivos del PBIP, sin la caché local de Desktop.
    .PARAMETER Carpeta
        Carpeta que contiene el .pbip.
    #>
    [CmdletBinding()]
    param(
        [Parameter(Mandatory)]
        [string] $Carpeta
    )

    $lineas = Get-ChildItem -LiteralPath $Carpeta -Recurse -File |
        Where-Object { $_.FullName -notmatch '\\\.pbi\\' } |
        Sort-Object -Property FullName |
        ForEach-Object {
            $relativa = $_.FullName.Substring($Carpeta.Length)
            "$relativa $((Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash)"
        }
    $bytes = [Text.Encoding]::UTF8.GetBytes(($lineas -join "`n"))
    $sha = [Security.Cryptography.SHA256]::Create()
    try {
        return [BitConverter]::ToString($sha.ComputeHash($bytes)) -replace '-', ''
    }
    finally {
        $sha.Dispose()
    }
}

function Get-PuertoMotor {
    <#
    .SYNOPSIS
        Devuelve el puerto en el que escucha el motor tabular (msmdsrv) de una instancia de Desktop.
    .PARAMETER IdDesktop
        Id del proceso PBIDesktop.
    .PARAMETER EsperaSegundos
        Segundos que se espera a que el puerto aparezca.
    #>
    [CmdletBinding()]
    param(
        [Parameter(Mandatory)]
        [int] $IdDesktop,

        [Parameter(Mandatory)]
        [int] $EsperaSegundos
    )

    $limite = (Get-Date).AddSeconds($EsperaSegundos)
    do {
        $motor = Get-CimInstance -ClassName Win32_Process -Filter "Name = 'msmdsrv.exe' AND ParentProcessId = $IdDesktop"
        if ($null -ne $motor) {
            $escucha = @(Get-NetTCPConnection -OwningProcess $motor.ProcessId -State Listen -ErrorAction SilentlyContinue)
            if ($escucha.Count -gt 0) { return $escucha[0].LocalPort }
        }
        Start-Sleep -Seconds 2
    } while ((Get-Date) -lt $limite)
    throw "El motor de Desktop (pid $IdDesktop) no publicó su puerto en $EsperaSegundos s"
}

function Get-CifraModelo {
    <#
    .SYNOPSIS
        Ejecuta la consulta del cuadre por ADOMD y devuelve una fila por cifra.
    .PARAMETER Puerto
        Puerto del motor tabular de Desktop.
    .PARAMETER Consulta
        Texto de la consulta DAX.
    #>
    [CmdletBinding()]
    param(
        [Parameter(Mandatory)]
        [int] $Puerto,

        [Parameter(Mandatory)]
        [string] $Consulta
    )

    Add-Type -Path $RutaAdomd
    $conexion = New-Object -TypeName Microsoft.AnalysisServices.AdomdClient.AdomdConnection -ArgumentList "Data Source=localhost:$Puerto"
    $conexion.Open()
    try {
        $comando = $conexion.CreateCommand()
        $comando.CommandText = $Consulta
        $lector = $comando.ExecuteReader()
        $cifras = @()
        while ($lector.Read()) {
            # Las columnas de SELECTCOLUMNS llegan como [Codigo], [Obtenido] y [EsperadoCfg], en ese orden.
            $cifras += [ordered]@{
                codigo = $lector.GetValue(0)
                obtenido = if ($lector.IsDBNull(1)) { $null } else { [double] $lector.GetValue(1) }
                esperadoCfg = if ($lector.IsDBNull(2)) { $null } else { [double] $lector.GetValue(2) }
            }
        }
        $lector.Close()
        return $cifras
    }
    finally {
        $conexion.Close()
    }
}

$estado = ((& $RutaPbipEstado -Path $CarpetaPbip -Abrir) -join "`n") | ConvertFrom-Json
if ($estado.veredicto -ne $VeredictoAbierto) {
    throw "Desktop no está listo con el PBIP ($($estado.veredicto)): $($estado.accion)"
}
# Con cambios sin guardar, el modelo en memoria no es el TMDL en disco y la huella mentiría.
if ($estado.bridge.hasUnsavedChanges) {
    throw 'Desktop tiene cambios sin guardar: guardar o descartar antes de medir'
}
$idDesktop = [int] $estado.bridge.pid
$huellaAntes = if ($estado.lanzado) { Get-HuellaPbip -Carpeta $CarpetaPbip } else { $null }
$rutaMedicion = Join-Path -Path $env:TEMP -ChildPath "cuadre-medicion-$([guid]::NewGuid()).json"

try {
    $puerto = Get-PuertoMotor -IdDesktop $idDesktop -EsperaSegundos $EsperaPuertoSegundos
    $consulta = Get-Content -LiteralPath $RutaConsulta -Raw -Encoding UTF8
    $medicion = [ordered]@{
        medido = (Get-Date).ToString('yyyy-MM-dd HH:mm')
        desktop = (Get-Process -Id $idDesktop).MainModule.FileVersionInfo.ProductVersion
        cifras = @(Get-CifraModelo -Puerto $puerto -Consulta $consulta)
    }
    $medicion | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $rutaMedicion -Encoding UTF8
    Write-Verbose "Medidas $($medicion.cifras.Count) cifras en Desktop $($medicion.desktop)"
}
finally {
    # Solo se cierra la instancia que abrió el script; una abierta por la persona queda como estaba.
    if ($estado.lanzado) {
        Stop-Process -Id $idDesktop
        Wait-Process -Id $idDesktop -Timeout 60 -ErrorAction SilentlyContinue
        if ((Get-HuellaPbip -Carpeta $CarpetaPbip) -ne $huellaAntes) {
            Write-Error 'El PBIP en disco cambió al cerrar Desktop: revisar git diff antes de seguir'
        }
    }
}

Push-Location -Path $RaizRepo
try {
    & $RutaPython -m herramientas.cuadre_modelo --medicion $rutaMedicion
    $codigoSalida = $LASTEXITCODE
}
finally {
    Pop-Location
    Remove-Item -LiteralPath $rutaMedicion -ErrorAction SilentlyContinue
}
exit $codigoSalida
