<#
.SYNOPSIS
Instala VideoScriptio solo para tu usuario, o lo quita con -Quitar. No necesita permisos de administrador.

.DESCRIPTION
Copia esta carpeta a %LOCALAPPDATA%\Programs\VideoScriptio y crea los accesos en el escritorio y en
el menú Inicio. Con -Quitar borra esa carpeta y los dos accesos.

La copia nueva se arma aparte y se comprueba antes de reemplazar a la instalada: si algo falla o se
corta a mitad, sigue la versión anterior.

Si en el mismo lugar estaba instalado ThunderCup, que es el nombre anterior, lo quita junto con sus
accesos, y solo después de comprobar que la copia nueva quedó completa.

Nunca toca los datos (%LOCALAPPDATA%\VideoScriptio, o %LOCALAPPDATA%\ThunderCup si todavía no abres
la versión nueva) ni tus documentos exportados.

.EXAMPLE
powershell -ExecutionPolicy Bypass -File instalar.ps1

.EXAMPLE
powershell -ExecutionPolicy Bypass -File instalar.ps1 -Quitar
#>
[CmdletBinding()]
param(
    [switch]$Quitar,
    [string]$Destino = (Join-Path $env:LOCALAPPDATA 'Programs\VideoScriptio'),
    [string]$Escritorio = [Environment]::GetFolderPath('Desktop'),
    [string]$MenuInicio = [Environment]::GetFolderPath('Programs')
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$programa = 'VideoScriptio.exe'
$voz = 'videoscriptio-voz.exe'
$acceso = 'VideoScriptio.lnk'
$origen = $PSScriptRoot
$Destino = [IO.Path]::GetFullPath($Destino).TrimEnd('\')
# Junto al destino, en el mismo disco: cambiar de nombre una carpeta ocurre entero o no ocurre.
$nueva = "$Destino.nuevo"
$apartada = "$Destino.anterior"
$marca = '.videoscriptio-copia'

function Test-Elevado {
    $actual = [Security.Principal.WindowsIdentity]::GetCurrent()
    ([Security.Principal.WindowsPrincipal]$actual).IsInRole(
        [Security.Principal.WindowsBuiltInRole]::Administrator)
}

# Solo se borra una carpeta que tenga la forma de una instalación: nunca una escrita por error.
function Test-Instalacion([string]$carpeta, [string]$exe, [string]$exeDeVoz) {
    (Test-Path -LiteralPath (Join-Path $carpeta $exe) -PathType Leaf) -and
    (Test-Path -LiteralPath (Join-Path $carpeta $exeDeVoz) -PathType Leaf) -and
    (Test-Path -LiteralPath (Join-Path $carpeta '_internal') -PathType Container)
}

function Remove-Accesos {
    foreach ($carpeta in @($Escritorio, $MenuInicio)) {
        $enlace = Join-Path $carpeta $acceso
        if (Test-Path -LiteralPath $enlace) { Remove-Item -LiteralPath $enlace -Force }
    }
}

function Get-Huella([string]$archivo) {
    $sha = [Security.Cryptography.SHA256]::Create()
    $flujo = [IO.File]::OpenRead($archivo)
    try { [BitConverter]::ToString($sha.ComputeHash($flujo)) }
    finally { $flujo.Dispose(); $sha.Dispose() }
}

function Test-Enlace([string]$carpeta) {
    [bool]((Get-Item -LiteralPath $carpeta -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)
}

# Solo se borra lo que dejó un instalador: una copia marcada, una instalación o una carpeta vacía.
function Remove-Resto([string]$carpeta) {
    if (-not (Test-Path -LiteralPath $carpeta)) { return }
    $propia = -not (Test-Enlace $carpeta) -and (
        (Test-Path -LiteralPath (Join-Path $carpeta $marca)) -or
        (Test-Instalacion $carpeta $programa $voz) -or
        -not (Get-ChildItem -LiteralPath $carpeta -Force))
    if (-not $propia) {
        throw "No se cambió nada: '$carpeta' no la dejó este instalador. Muévela y vuelve a intentar."
    }
    Remove-Item -LiteralPath $carpeta -Recurse -Force
}

# Si el instalador de un archivo se corta, deja su desinstalador con el registro (.dat) vacío.
function Test-DesinstaladorCortado([string]$archivo) {
    $registro = [IO.Path]::ChangeExtension($archivo, '.dat')
    (Test-Path -LiteralPath $registro -PathType Leaf) -and
    (Get-Item -LiteralPath $registro -Force).Length -eq 0
}

# Cada archivo del paquete tiene que haber llegado entero.
function Confirm-Copia {
    $raiz = (Get-Item -LiteralPath $origen).FullName.TrimEnd('\')
    foreach ($archivo in Get-ChildItem -LiteralPath $raiz -Recurse -File -Force) {
        $relativo = $archivo.FullName.Substring($raiz.Length + 1)
        $copia = Join-Path $nueva $relativo
        if (-not (Test-Path -LiteralPath $copia -PathType Leaf) -or
            (Get-Huella $copia) -ne (Get-Huella $archivo.FullName)) {
            throw "La copia quedó incompleta: falta o cambió '$relativo'."
        }
    }
}

# Quita ThunderCup, instalado junto al destino, y los accesos que apuntaban a él.
function Remove-Anterior {
    $anterior = Join-Path (Split-Path -Parent $Destino) 'ThunderCup'
    if ($anterior -eq $Destino.TrimEnd('\')) { return }
    if (Test-Path -LiteralPath $anterior) {
        # Un enlace no se sigue: borrarlo podría llevarse lo que haya al otro lado.
        $esEnlace = (Get-Item -LiteralPath $anterior -Force).Attributes -band
            [IO.FileAttributes]::ReparsePoint
        if ($esEnlace -or -not (Test-Instalacion $anterior 'ThunderCup.exe' 'thundercup-voz.exe')) {
            Write-Warning "No se tocó '$anterior': no es una instalación de ThunderCup."
            return
        }
        # Renombrar primero: falla entero si está abierto, y así nunca queda borrado a medias.
        $retirada = "$anterior.quitar-$([Guid]::NewGuid().ToString('N'))"
        try { [IO.Directory]::Move($anterior, $retirada) }
        catch {
            Write-Warning ('No se pudo quitar ThunderCup, probablemente porque está abierto. ' +
                'Ciérralo y vuelve a ejecutar este instalador.')
            return
        }
        try { Remove-Item -LiteralPath $retirada -Recurse -Force }
        catch { Write-Warning "Quedaron restos que puedes borrar a mano: '$retirada'." }
        Write-Host 'Se quitó ThunderCup, el nombre anterior de este programa.'
    }
    $shell = New-Object -ComObject WScript.Shell
    foreach ($carpeta in @($Escritorio, $MenuInicio)) {
        $enlace = Join-Path $carpeta 'ThunderCup.lnk'
        if ((Test-Path -LiteralPath $enlace) -and $shell.CreateShortcut($enlace).TargetPath.StartsWith(
                "$anterior\", [StringComparison]::OrdinalIgnoreCase)) {
            Remove-Item -LiteralPath $enlace -Force
        }
    }
}

if (Test-Elevado) {
    Write-Warning ('Estás ejecutando esto como administrador. VideoScriptio se instala por ' +
        'usuario: ciérralo y ábrelo con tu usuario normal.')
}

if ($Quitar) {
    if (Test-Path -LiteralPath $Destino) {
        if (-not (Test-Instalacion $Destino $programa $voz)) {
            throw "No se borró nada: '$Destino' no parece una instalación de VideoScriptio."
        }
        $desinstaladores = @(Get-ChildItem -LiteralPath $Destino -Filter 'unins*.exe' -File |
            Where-Object { -not (Test-DesinstaladorCortado $_.FullName) })
        if ($desinstaladores.Count) {
            throw ('No se borró nada: esta instalación se hizo con el instalador. Desinstala ' +
                'VideoScriptio desde Windows, en Aplicaciones instaladas.')
        }
        Remove-Item -LiteralPath $Destino -Recurse -Force
    }
    foreach ($resto in @($nueva, $apartada)) {
        try { Remove-Resto $resto } catch { Write-Warning $_.Exception.Message }
    }
    Remove-Accesos
    Write-Host 'VideoScriptio se quitó de este usuario.'
    Write-Host 'No se tocaron tus modelos de voz ni tus documentos exportados.'
    return
}

if (-not (Test-Instalacion $origen $programa $voz)) {
    throw ('Ejecuta instalar.ps1 desde la carpeta descomprimida de VideoScriptio, ' +
        'junto a VideoScriptio.exe.')
}
if (@($Destino, $nueva, $apartada) -contains [IO.Path]::GetFullPath($origen).TrimEnd('\')) {
    throw 'VideoScriptio ya está en esa carpeta; elige otro destino.'
}
if ((Test-Path -LiteralPath $Destino) -and (Test-Enlace $Destino)) {
    throw "No se instaló: '$Destino' es un enlace a otro lugar y no se sigue."
}
# Un corte entre los dos cambios de nombre deja la versión anterior apartada: vuelve a su lugar.
if (-not (Test-Path -LiteralPath $Destino) -and (Test-Instalacion $apartada $programa $voz)) {
    Rename-Item -LiteralPath $apartada -NewName (Split-Path -Leaf $Destino)
}
if ((Test-Path -LiteralPath $Destino) -and -not (Test-Instalacion $Destino $programa $voz)) {
    throw "No se instaló: '$Destino' existe y no es una instalación de VideoScriptio."
}

function New-Accesos {
    $shell = New-Object -ComObject WScript.Shell
    foreach ($carpeta in @($Escritorio, $MenuInicio)) {
        New-Item -ItemType Directory -Path $carpeta -Force | Out-Null
        $enlace = $shell.CreateShortcut((Join-Path $carpeta $acceso))
        $enlace.TargetPath = Join-Path $Destino $programa
        $enlace.WorkingDirectory = $Destino
        $enlace.Description = 'VideoScriptio: convierte un video en texto, imágenes y documentos'
        $enlace.Save()
    }
}

# Reinstalar reemplaza solo la carpeta del programa; los datos del usuario viven en otro lugar.
# La versión instalada no se toca hasta tener la nueva completa al lado.
Remove-Resto $nueva
Remove-Resto $apartada
try {
    New-Item -ItemType Directory -Path $nueva -Force | Out-Null
    New-Item -ItemType File -Path (Join-Path $nueva $marca) | Out-Null
    Copy-Item -Path (Join-Path $origen '*') -Destination $nueva -Recurse -Force
    Confirm-Copia
    # Si se instaló con el instalador, Windows sigue necesitando su desinstalador.
    if (Test-Path -LiteralPath $Destino) {
        foreach ($archivo in Get-ChildItem -LiteralPath $Destino -Filter 'unins*' -File) {
            if (-not (Test-DesinstaladorCortado $archivo.FullName)) {
                [IO.File]::Copy($archivo.FullName, (Join-Path $nueva $archivo.Name), $true)
            }
        }
    }
    Remove-Item -LiteralPath (Join-Path $nueva $marca) -Force

    if (Test-Path -LiteralPath $Destino) {
        try { Rename-Item -LiteralPath $Destino -NewName (Split-Path -Leaf $apartada) }
        catch {
            throw ('No se instaló: VideoScriptio está abierto, o hay una ventana usando su ' +
                'carpeta. Ciérralo y vuelve a ejecutar este instalador. No se cambió nada.')
        }
    }
    try {
        Rename-Item -LiteralPath $nueva -NewName (Split-Path -Leaf $Destino)
        New-Accesos
    } catch {
        # Vuelve la anterior, con los accesos que ya apuntaban a ella.
        if (Test-Path -LiteralPath $apartada) {
            if (Test-Path -LiteralPath $Destino) {
                Rename-Item -LiteralPath $Destino -NewName (Split-Path -Leaf $nueva)
            }
            Rename-Item -LiteralPath $apartada -NewName (Split-Path -Leaf $Destino)
        }
        throw
    }
} catch {
    Remove-Item -LiteralPath $nueva -Recurse -Force -ErrorAction SilentlyContinue
    throw
}
try { Remove-Resto $apartada }
catch { Write-Warning "Quedaron restos de la versión anterior en '$apartada'; puedes borrarlos." }

Remove-Anterior

Write-Host "VideoScriptio quedó instalado en $Destino"
Write-Host 'Encontrarás VideoScriptio en el escritorio y en el menú Inicio.'
