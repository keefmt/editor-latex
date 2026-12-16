<#
Instalador guiado del editor LaTeX para Windows.

  .\instalar.cmd              Revisa el equipo y ofrece instalar lo que falte
  .\instalar.cmd -Comprobar   Solo revisa: no instala ni cambia nada

Pregunta antes de cada cambio. Se puede repetir: lo que ya está no se toca.
Este fichero va en UTF-8 con BOM: sin él, Windows PowerShell 5.1 estropea los acentos.
#>
param([switch]$Comprobar)

$RAIZ = $PSScriptRoot
$BUILD = Join-Path $RAIZ 'tools\build.py'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}

function Write-Titulo($t) { Write-Host ''; Write-Host "== $t" -ForegroundColor Cyan }
function Write-Bien($t) { Write-Host "  [OK] $t" -ForegroundColor Green }
function Write-Falta($t) { Write-Host "  [--] $t" -ForegroundColor Yellow }
function Write-Mal($t) { Write-Host "  [ERROR] $t" -ForegroundColor Red }

function Read-SiNo($pregunta) {
    if ($Comprobar) { return $false }
    while ($true) {
        $r = Read-Host "  $pregunta [S/n]"
        if ($null -eq $r) { return $false }
        if ($r -match '^\s*(s|si|sí|y)?\s*$') { return $true }
        if ($r -match '^\s*(n|no)\s*$') { return $false }
    }
}

function Test-Programa($nombre) { [bool](Get-Command $nombre -CommandType Application -ErrorAction SilentlyContinue) }

# Windows incluye un python.exe que solo abre la tienda: cuenta si responde, no si existe
function Test-Python {
    if (-not (Test-Programa 'py')) { return $false }
    & py -3 -c 'import sys'
    return ($LASTEXITCODE -eq 0)
}

function Test-Openpyxl {
    & py -3 -c "import importlib.util, sys; sys.exit(importlib.util.find_spec('openpyxl') is None)"
    return ($LASTEXITCODE -eq 0)
}

# Un programa recién instalado cambia el PATH del equipo, no el de esta ventana
function Update-Ruta {
    $nuevas = @([Environment]::GetEnvironmentVariable('Path', 'Machine'), [Environment]::GetEnvironmentVariable('Path', 'User')) -join ';'
    $vistas = @($env:Path -split ';')
    foreach ($d in ($nuevas -split ';')) {
        if ($d -and $vistas -notcontains $d) { $env:Path += ";$d"; $vistas += $d }
    }
}

function Install-Programa($id, $web) {
    if (-not (Test-Programa 'winget')) {
        Write-Mal "Este equipo no tiene winget. Instálalo a mano desde $web y repite este instalador."
        return
    }
    Write-Host "  Instalando $id. Windows puede pedir permiso en otra ventana."
    & winget install --id $id --exact --source winget | Out-Host
    if ($LASTEXITCODE -ne 0) { Write-Mal "winget terminó con el código $LASTEXITCODE. También puedes instalarlo desde $web" }
    Update-Ruta
}

# Compila la plantilla básica en una carpeta temporal y la borra al terminar
function Test-Compilacion {
    $tmp = Join-Path ([IO.Path]::GetTempPath()) ('editor-latex-prueba-' + [guid]::NewGuid().ToString('N'))
    $antesProyecto = $env:EDITOR_PROYECTO; $antesPrincipal = $env:EDITOR_PRINCIPAL
    try {
        Copy-Item (Join-Path $RAIZ 'tools\editor\plantillas\basico') $tmp -Recurse
        $env:EDITOR_PROYECTO = $tmp; $env:EDITOR_PRINCIPAL = 'main.tex'
        # Cada compilación tiene un límite de 5 minutos. Lo ya descargado se conserva entre intentos
        foreach ($intento in 1..3) {
            Write-Host "  Compilando (intento $intento de 3)..."
            & py -3 $BUILD | Out-Host
            if ($LASTEXITCODE -eq 0) { return $true }
        }
        return $false
    } finally {
        $env:EDITOR_PROYECTO = $antesProyecto; $env:EDITOR_PRINCIPAL = $antesPrincipal
        Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
    }
}

Write-Host 'Instalador del editor LaTeX'
if ($Comprobar) { Write-Host 'Solo se revisa el equipo. No se instala ni se cambia nada.' }
else { Write-Host 'Se pregunta antes de cada cambio. Pulsa Enter para aceptar o escribe n para saltarlo.' }

# ---------------------------------------------------------------- programas
$programas = @(
    @{ Nombre = 'Python'; Id = 'Python.Python.3.13'; Web = 'https://www.python.org/downloads/windows/'
       Para = 'Imprescindible: ejecuta la aplicación.'; Hay = { Test-Python } },
    @{ Nombre = 'MiKTeX'; Id = 'MiKTeX.MiKTeX'; Web = 'https://miktex.org/download'
       Para = 'Imprescindible: genera el PDF.'; Hay = { Test-Programa 'lualatex' } },
    @{ Nombre = 'Git'; Id = 'Git.Git'; Web = 'https://git-scm.com/download/win'
       Para = 'Opcional: «Guardar versión» y actualizar la aplicación.'; Hay = { Test-Programa 'git' } },
    @{ Nombre = 'pandoc'; Id = 'JohnMacFarlane.Pandoc'; Web = 'https://pandoc.org/installing.html'
       Para = 'Opcional: exportar a Word.'; Hay = { Test-Programa 'pandoc' } }
)
foreach ($p in $programas) {
    Write-Titulo $p.Nombre
    if (& $p.Hay) { Write-Bien 'Instalado'; continue }
    Write-Falta "No está. $($p.Para)"
    if (Read-SiNo "¿Instalar $($p.Nombre)?") {
        Install-Programa $p.Id $p.Web
        if (& $p.Hay) { Write-Bien 'Instalado' }
        else { Write-Falta 'Todavía no se encuentra. Cierra esta ventana y repite el instalador.' }
    }
}
$hayPython = Test-Python
$hayTex = Test-Programa 'lualatex'

# ---------------------------------------------------------------- ajustes
if ($hayTex -and (Test-Programa 'initexmf')) {
    Write-Titulo 'Paquetes de MiKTeX'
    $auto = "$(& initexmf --show-config-value '[MPM]AutoInstall')".Trim()
    if ($auto -eq '1') { Write-Bien 'MiKTeX descarga solo los paquetes que faltan' }
    else {
        Write-Falta 'MiKTeX pregunta antes de descargar un paquete, y eso detendría la compilación.'
        if (Read-SiNo '¿Permitir que los descargue sin preguntar?') {
            & initexmf --set-config-value '[MPM]AutoInstall=1'
            if ($LASTEXITCODE -eq 0) { Write-Bien 'Cambiado' } else { Write-Mal 'No se pudo cambiar. Hazlo en MiKTeX Console, en Settings.' }
        }
    }
    foreach ($q in @(@('biber', 'biber-windows-x64', 'la bibliografía'), @('makeglossaries-lite', 'glossaries', 'las siglas'))) {
        if (Test-Programa $q[0]) { Write-Bien "$($q[0]) disponible"; continue }
        Write-Falta "Falta $($q[0]), necesario para $($q[2])."
        if (Read-SiNo "¿Descargarlo?") {
            & miktex packages install $q[1] | Out-Host
            if (Test-Programa $q[0]) { Write-Bien 'Descargado' } else { Write-Mal "Instala el paquete $($q[1]) desde MiKTeX Console." }
        }
    }
}

if ($hayPython) {
    Write-Titulo 'Tablas desde Excel (openpyxl)'
    if (Test-Openpyxl) { Write-Bien 'Instalado' }
    else {
        Write-Falta 'No está. Opcional: solo hace falta para los .xlsx; los .csv funcionan sin él.'
        if (Read-SiNo '¿Instalar openpyxl?') {
            & py -3 -m pip install openpyxl | Out-Host
            if (Test-Openpyxl) { Write-Bien 'Instalado' } else { Write-Mal 'No se pudo instalar openpyxl.' }
        }
    }
}

if (Test-Programa 'git') {
    Write-Titulo 'Nombre para las versiones de Git'
    $nombre = & git config --global user.name
    $correo = & git config --global user.email
    if ($nombre -and $correo) { Write-Bien 'Configurado' }
    else {
        Write-Falta 'Git firma cada versión con un nombre y un correo. Quedan en tu equipo.'
        if (Read-SiNo '¿Configurarlo ahora?') {
            if (-not $nombre) { $nombre = "$(Read-Host '  Nombre')".Trim(); if ($nombre) { & git config --global user.name $nombre } }
            if (-not $correo) { $correo = "$(Read-Host '  Correo')".Trim(); if ($correo) { & git config --global user.email $correo } }
            if ($nombre -and $correo) { Write-Bien 'Configurado' } else { Write-Falta 'Incompleto: «Guardar versión» no funcionará.' }
        }
    }
}

# ---------------------------------------------------------------- resultado
Write-Titulo 'Resultado'
if (-not ($hayPython -and $hayTex)) {
    Write-Mal 'Falta Python o MiKTeX. Sin los dos no se puede usar la aplicación.'
    exit 1
}
Write-Bien 'Está todo lo imprescindible'
if ($Comprobar) { exit 0 }

if (Read-SiNo '¿Compilar un documento de prueba? La primera vez puede tardar varios minutos') {
    if (Test-Compilacion) { Write-Bien 'El documento de prueba se compila bien' }
    else {
        Write-Mal 'El documento de prueba no compila. Consulta «Problemas frecuentes» en docs\INSTALACION.md.'
        exit 1
    }
}
Write-Host ''
Write-Host 'Para abrir la aplicación, haz doble clic en abrir.cmd.'
if (Read-SiNo '¿Abrirla ahora?') { Start-Process (Join-Path $RAIZ 'abrir.cmd') -WorkingDirectory $RAIZ }
exit 0
