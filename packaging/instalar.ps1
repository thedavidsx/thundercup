<#
.SYNOPSIS
Instala VideoScriptio solo para tu usuario, o lo quita con -Quitar. No necesita permisos de administrador.

.DESCRIPTION
Copia esta carpeta a %LOCALAPPDATA%\Programs\VideoScriptio y crea los accesos en el escritorio y en
el menú Inicio. Con -Quitar borra esa carpeta y los dos accesos.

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
$Destino = [IO.Path]::GetFullPath($Destino)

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

# Cada archivo del paquete tiene que haber llegado entero.
function Confirm-Copia {
    $raiz = (Get-Item -LiteralPath $origen).FullName.TrimEnd('\')
    foreach ($archivo in Get-ChildItem -LiteralPath $raiz -Recurse -File -Force) {
        $relativo = $archivo.FullName.Substring($raiz.Length + 1)
        $copia = Join-Path $Destino $relativo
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
        Remove-Item -LiteralPath $Destino -Recurse -Force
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
if ($Destino -eq [IO.Path]::GetFullPath($origen).TrimEnd('\')) {
    throw 'VideoScriptio ya está en esa carpeta; elige otro destino.'
}
if ((Test-Path -LiteralPath $Destino) -and -not (Test-Instalacion $Destino $programa $voz)) {
    throw "No se instaló: '$Destino' existe y no es una instalación de VideoScriptio."
}

# Reinstalar reemplaza solo la carpeta del programa; los datos del usuario viven en otro lugar.
if (Test-Path -LiteralPath $Destino) { Remove-Item -LiteralPath $Destino -Recurse -Force }
try {
    New-Item -ItemType Directory -Path $Destino -Force | Out-Null
    Copy-Item -Path (Join-Path $origen '*') -Destination $Destino -Recurse -Force
    Confirm-Copia
} catch {
    # Una copia a medias no sirve y además impediría volver a intentarlo.
    Remove-Item -LiteralPath $Destino -Recurse -Force -ErrorAction SilentlyContinue
    throw
}

$shell = New-Object -ComObject WScript.Shell
foreach ($carpeta in @($Escritorio, $MenuInicio)) {
    New-Item -ItemType Directory -Path $carpeta -Force | Out-Null
    $enlace = $shell.CreateShortcut((Join-Path $carpeta $acceso))
    $enlace.TargetPath = Join-Path $Destino $programa
    $enlace.WorkingDirectory = $Destino
    $enlace.Description = 'VideoScriptio: convierte un video en texto, imágenes y documentos'
    $enlace.Save()
}

Remove-Anterior

Write-Host "VideoScriptio quedó instalado en $Destino"
Write-Host 'Encontrarás VideoScriptio en el escritorio y en el menú Inicio.'
