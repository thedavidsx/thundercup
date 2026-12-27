<#
.SYNOPSIS
Instala ThunderCup solo para tu usuario, o lo quita con -Quitar. No necesita permisos de administrador.

.DESCRIPTION
Copia esta carpeta a %LOCALAPPDATA%\Programs\ThunderCup y crea los accesos en el escritorio y en el
menú Inicio. Con -Quitar borra esa carpeta y los dos accesos.

Nunca toca los modelos de voz (%LOCALAPPDATA%\ThunderCup) ni tus documentos exportados
(Documentos\ThunderCup).

.EXAMPLE
powershell -ExecutionPolicy Bypass -File instalar.ps1

.EXAMPLE
powershell -ExecutionPolicy Bypass -File instalar.ps1 -Quitar
#>
[CmdletBinding()]
param(
    [switch]$Quitar,
    [string]$Destino = (Join-Path $env:LOCALAPPDATA 'Programs\ThunderCup'),
    [string]$Escritorio = [Environment]::GetFolderPath('Desktop'),
    [string]$MenuInicio = [Environment]::GetFolderPath('Programs')
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$programa = 'ThunderCup.exe'
$voz = 'thundercup-voz.exe'
$acceso = 'ThunderCup.lnk'
$origen = $PSScriptRoot
$Destino = [IO.Path]::GetFullPath($Destino)

function Test-Elevado {
    $actual = [Security.Principal.WindowsIdentity]::GetCurrent()
    ([Security.Principal.WindowsPrincipal]$actual).IsInRole(
        [Security.Principal.WindowsBuiltInRole]::Administrator)
}

# Solo se borra una carpeta que sea de ThunderCup: nunca una que el usuario escribió por error.
function Test-CarpetaDeThunderCup([string]$carpeta) {
    (Test-Path -LiteralPath (Join-Path $carpeta $programa) -PathType Leaf) -and
    (Test-Path -LiteralPath (Join-Path $carpeta $voz) -PathType Leaf) -and
    (Test-Path -LiteralPath (Join-Path $carpeta '_internal') -PathType Container)
}

function Remove-Accesos {
    foreach ($carpeta in @($Escritorio, $MenuInicio)) {
        $enlace = Join-Path $carpeta $acceso
        if (Test-Path -LiteralPath $enlace) { Remove-Item -LiteralPath $enlace -Force }
    }
}

if (Test-Elevado) {
    Write-Warning ('Estás ejecutando esto como administrador. ThunderCup se instala por usuario: ' +
        'ciérralo y ábrelo con tu usuario normal.')
}

if ($Quitar) {
    if (Test-Path -LiteralPath $Destino) {
        if (-not (Test-CarpetaDeThunderCup $Destino)) {
            throw "No se borró nada: '$Destino' no parece una instalación de ThunderCup."
        }
        Remove-Item -LiteralPath $Destino -Recurse -Force
    }
    Remove-Accesos
    Write-Host 'ThunderCup se quitó de este usuario.'
    Write-Host 'No se tocaron tus modelos de voz ni tus documentos exportados.'
    return
}

if (-not (Test-CarpetaDeThunderCup $origen)) {
    throw 'Ejecuta instalar.ps1 desde la carpeta descomprimida de ThunderCup, junto a ThunderCup.exe.'
}
if ($Destino -eq [IO.Path]::GetFullPath($origen).TrimEnd('\')) {
    throw 'ThunderCup ya está en esa carpeta; elige otro destino.'
}
if ((Test-Path -LiteralPath $Destino) -and -not (Test-CarpetaDeThunderCup $Destino)) {
    throw "No se instaló: '$Destino' existe y no es una instalación de ThunderCup."
}

# Reinstalar reemplaza solo la carpeta del programa; los datos del usuario viven en otro lugar.
if (Test-Path -LiteralPath $Destino) { Remove-Item -LiteralPath $Destino -Recurse -Force }
New-Item -ItemType Directory -Path $Destino -Force | Out-Null
Copy-Item -Path (Join-Path $origen '*') -Destination $Destino -Recurse -Force

$shell = New-Object -ComObject WScript.Shell
foreach ($carpeta in @($Escritorio, $MenuInicio)) {
    New-Item -ItemType Directory -Path $carpeta -Force | Out-Null
    $enlace = $shell.CreateShortcut((Join-Path $carpeta $acceso))
    $enlace.TargetPath = Join-Path $Destino $programa
    $enlace.WorkingDirectory = $Destino
    $enlace.Description = 'ThunderCup: convierte un video en texto, imágenes y documentos'
    $enlace.Save()
}

Write-Host "ThunderCup quedó instalado en $Destino"
Write-Host 'Encontrarás ThunderCup en el escritorio y en el menú Inicio.'
