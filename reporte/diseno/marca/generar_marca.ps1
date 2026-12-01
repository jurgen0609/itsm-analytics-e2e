<#
.SYNOPSIS
    Dibuja la marca neutra del reporte y deja los archivos que lee el generador del chrome.

.DESCRIPTION
    Propósito : dibuja la marca del Observatorio (tres barras ascendentes) en un PNG transparente.
    Entradas  : el color de la marca y el lado del PNG, como parámetros.
    Salidas   : marca.png, marca.dataurl.txt (data URL en una línea) y marca.meta.json (tamaño y
                matriz del recorte), junto a este script.
    Ejecución : powershell -File reporte/diseno/marca/generar_marca.ps1; es reejecutable y
                sobrescribe las tres salidas.

.PARAMETER ColorMarca
    Color de las barras en hexadecimal (#RRGGBB).

.PARAMETER LadoPixeles
    Lado del PNG cuadrado, en píxeles.

.EXAMPLE
    powershell -File reporte/diseno/marca/generar_marca.ps1 -ColorMarca '#2952B8'
#>
[CmdletBinding()]
param(
    [ValidatePattern('^#[0-9A-Fa-f]{6}$')]
    [string]$ColorMarca = '#2952B8',

    [ValidateRange(48, 1024)]
    [int]$LadoPixeles = 144
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

Add-Type -AssemblyName System.Drawing

# Las barras ocupan el centro del lienzo y crecen de izquierda a derecha: la marca evoca una serie que mejora.
$ProporcionesAlto = @(0.40, 0.62, 0.84)
$ProporcionAnchoBarra = 0.18
$ProporcionSeparacion = 0.09

function Get-FiguraBarra {
    <#
    .SYNOPSIS
        Arma la figura de un rectángulo con las esquinas de arriba redondeadas.

    .PARAMETER X
        Borde izquierdo, en píxeles.

    .PARAMETER Y
        Borde superior, en píxeles.

    .PARAMETER Ancho
        Ancho, en píxeles.

    .PARAMETER Alto
        Alto, en píxeles.

    .OUTPUTS
        System.Drawing.Drawing2D.GraphicsPath con la figura cerrada.
    #>
    [CmdletBinding()]
    [OutputType([System.Drawing.Drawing2D.GraphicsPath])]
    param(
        [Parameter(Mandatory)] [single]$X,
        [Parameter(Mandatory)] [single]$Y,
        [Parameter(Mandatory)] [single]$Ancho,
        [Parameter(Mandatory)] [single]$Alto
    )
    $diametro = $Ancho
    $figura = New-Object System.Drawing.Drawing2D.GraphicsPath
    $figura.AddArc($X, $Y, $diametro, $diametro, 180, 180)
    $figura.AddLine($X + $Ancho, $Y + $diametro / 2, $X + $Ancho, $Y + $Alto)
    $figura.AddLine($X + $Ancho, $Y + $Alto, $X, $Y + $Alto)
    $figura.CloseFigure()
    return $figura
}

$carpeta = $PSScriptRoot
$rutaPng = Join-Path $carpeta 'marca.png'
$rutaDataUrl = Join-Path $carpeta 'marca.dataurl.txt'
$rutaMeta = Join-Path $carpeta 'marca.meta.json'

$lienzo = New-Object System.Drawing.Bitmap($LadoPixeles, $LadoPixeles)
$grafico = [System.Drawing.Graphics]::FromImage($lienzo)
try {
    $grafico.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
    $grafico.Clear([System.Drawing.Color]::Transparent)
    $pincel = New-Object System.Drawing.SolidBrush([System.Drawing.ColorTranslator]::FromHtml($ColorMarca))

    $anchoBarra = $LadoPixeles * $ProporcionAnchoBarra
    $separacion = $LadoPixeles * $ProporcionSeparacion
    $anchoTotal = 3 * $anchoBarra + 2 * $separacion
    $xInicial = ($LadoPixeles - $anchoTotal) / 2
    $base = $LadoPixeles * 0.88
    for ($indice = 0; $indice -lt $ProporcionesAlto.Count; $indice++) {
        $alto = $LadoPixeles * $ProporcionesAlto[$indice]
        $x = $xInicial + $indice * ($anchoBarra + $separacion)
        $figura = Get-FiguraBarra -X $x -Y ($base - $alto) -Ancho $anchoBarra -Alto $alto
        $grafico.FillPath($pincel, $figura)
        $figura.Dispose()
    }
    $pincel.Dispose()
    $lienzo.Save($rutaPng, [System.Drawing.Imaging.ImageFormat]::Png)
}
finally {
    $grafico.Dispose()
    $lienzo.Dispose()
}

$base64 = [Convert]::ToBase64String([System.IO.File]::ReadAllBytes($rutaPng))
$utf8SinBom = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText($rutaDataUrl, "data:image/png;base64,$base64`n", $utf8SinBom)

# El patrón del SVG usa unidades del cuadro del objeto: la imagen se escala a 1 dividiendo por su lado.
$escala = [Math]::Round(1 / $LadoPixeles, 8).ToString([System.Globalization.CultureInfo]::InvariantCulture)
$meta = [ordered]@{
    patternTransformMatrix = "$escala 0 0 $escala 0 0"
    imageWidth = $LadoPixeles
    imageHeight = $LadoPixeles
}
[System.IO.File]::WriteAllText($rutaMeta, (($meta | ConvertTo-Json) + "`n"), $utf8SinBom)
Write-Verbose "Generada la marca en $rutaPng"
