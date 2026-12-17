<#
Instalador guiado del editor LaTeX para Windows.

  .\instalar.cmd              Revisa el equipo y ofrece instalar lo que falte
  .\instalar.cmd -Comprobar   Solo revisa: no instala ni cambia nada

Pregunta antes de cada cambio. Se puede repetir: lo que ya está no se toca.
Deja un registro de lo ocurrido en instalar.log, junto a este fichero.
Este fichero va en UTF-8 con BOM: sin él, Windows PowerShell 5.1 estropea los acentos.
#>
# Códigos de salida:
#    0  todo bien
#   10  falta Python o MiKTeX (o no se encuentran)
#   11  el documento de prueba no compila
#   12  este equipo o esta carpeta no sirven (carpeta incompleta, PowerShell restringido...)
param([switch]$Comprobar)

$RAIZ = $PSScriptRoot
if (-not $RAIZ) { $RAIZ = Split-Path -Parent $MyInvocation.MyCommand.Path }
$BUILD = Join-Path $RAIZ 'tools\build.py'
$script:PY = $null          # ruta o lanzador de Python que funciona
$script:Avisos = 0
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}

# ---------------------------------------------------------------- registro
$LOG = Join-Path $RAIZ 'instalar.log'
$script:EnRegistro = $false
try { Start-Transcript -LiteralPath $LOG -Force | Out-Null; $script:EnRegistro = $true }
catch {
    $LOG = Join-Path ([IO.Path]::GetTempPath()) 'editor-latex-instalar.log'
    try { Start-Transcript -LiteralPath $LOG -Force | Out-Null; $script:EnRegistro = $true } catch {}
}

function Write-Titulo($t) { Write-Host ''; Write-Host "== $t" -ForegroundColor Cyan }
function Write-Bien($t) { Write-Host "  [OK] $t" -ForegroundColor Green }
function Write-Falta($t) { Write-Host "  [--] $t" -ForegroundColor Yellow }
function Write-Mal($t) { Write-Host "  [ERROR] $t" -ForegroundColor Red }
function Write-Aviso($t) { $script:Avisos++; Write-Host "  [AVISO] $t" -ForegroundColor Yellow }

# Termina el script cerrando antes el registro
function Salir($codigo) {
    Write-Host ''
    if ($script:EnRegistro) {
        Write-Host "Registro de lo ocurrido: $LOG" -ForegroundColor DarkGray
        Write-Host 'Si necesitas ayuda, envía ese fichero.' -ForegroundColor DarkGray
        try { Stop-Transcript | Out-Null } catch {}
    }
    exit $codigo
}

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

# Un programa recién instalado cambia el PATH del equipo, no el de esta ventana.
# Se relee del registro y se añaden las carpetas habituales. Solo toca esta ventana.
function Update-Ruta {
    $nuevas = @()
    foreach ($ambito in 'Machine', 'User') {
        try { $nuevas += ([Environment]::GetEnvironmentVariable('Path', $ambito) -split ';') } catch {}
    }
    $habituales = @(
        (Join-Path $env:LOCALAPPDATA 'Programs\MiKTeX\miktex\bin\x64'),
        (Join-Path $env:ProgramFiles 'MiKTeX\miktex\bin\x64'),
        (Join-Path $env:ProgramFiles 'Git\cmd'),
        (Join-Path $env:LOCALAPPDATA 'Pandoc'),
        (Join-Path $env:ProgramFiles 'Pandoc'),
        (Join-Path $env:LOCALAPPDATA 'Microsoft\WindowsApps')
    )
    $vistas = @($env:Path -split ';' | Where-Object { $_ })
    foreach ($d in ($nuevas + $habituales)) {
        if (-not $d) { continue }
        $d = [Environment]::ExpandEnvironmentVariables($d).TrimEnd('\')
        if ($vistas -contains $d -or $vistas -contains "$d\") { continue }
        # Las carpetas habituales solo cuentan si existen
        if ($nuevas -contains $d -or (Test-Path -LiteralPath $d)) { $env:Path += ";$d"; $vistas += $d }
    }
}

# ---------------------------------------------------------------- Python
# Devuelve la versión «3.13» del Python indicado, o $null si no responde.
# El python.exe de WindowsApps solo abre la tienda: cuenta si responde, no si existe.
function Get-VersionPython($exe, $extra) {
    try {
        $v = & $exe @extra -c 'import sys; print(sys.version_info[0], sys.version_info[1])' 2>$null
        if ($LASTEXITCODE -eq 0 -and "$v".Trim() -match '^(\d+) (\d+)$') { return "$($Matches[1]).$($Matches[2])" }
    } catch {}
    return $null
}

# Busca un Python 3 que funcione: lanzador py, python en el PATH y rutas habituales
function Find-Python {
    $candidatos = @()
    if (Test-Programa 'py') { $candidatos += , @('py', @('-3')) }
    $pp = Get-Command python -CommandType Application -ErrorAction SilentlyContinue
    foreach ($c in $pp) { $candidatos += , @($c.Source, @()) }
    $carpetas = @(
        (Join-Path $env:LOCALAPPDATA 'Programs\Python'),
        $env:ProgramFiles,
        ${env:ProgramFiles(x86)}
    ) | Where-Object { $_ -and (Test-Path -LiteralPath $_) }
    foreach ($c in $carpetas) {
        $hijos = Get-ChildItem -LiteralPath $c -Directory -Filter 'Python3*' -ErrorAction SilentlyContinue | Sort-Object Name -Descending
        foreach ($h in $hijos) {
            $e = Join-Path $h.FullName 'python.exe'
            if (Test-Path -LiteralPath $e) { $candidatos += , @($e, @()) }
        }
    }
    foreach ($c in $candidatos) {
        $v = Get-VersionPython $c[0] $c[1]
        if (-not $v) { continue }
        $partes = $v -split '\.'
        if ([int]$partes[0] -ne 3 -or [int]$partes[1] -lt 9) { continue }
        return @{ Exe = $c[0]; Args = $c[1]; Version = $v }
    }
    return $null
}

function Test-Python {
    $p = Find-Python
    if ($p) { $script:PY = $p }
    return [bool]$p
}

function Invoke-Python {
    & ($script:PY.Exe) @($script:PY.Args) @args
}

function Test-Openpyxl {
    Invoke-Python -c "import importlib.util, sys; sys.exit(importlib.util.find_spec('openpyxl') is None)" 2>$null
    return ($LASTEXITCODE -eq 0)
}

# ---------------------------------------------------------------- winget
# Códigos de winget que no son un fallo: «ya instalado» y «no hay versión más nueva»
$WINGET_YA_INSTALADO = -1978335135   # 0x8A150061
$WINGET_SIN_ACTUALIZACION = -1978335189   # 0x8A15002B

function Test-Winget {
    if (-not (Test-Programa 'winget')) { return $false }
    try { & winget --version 2>$null | Out-Null; return ($LASTEXITCODE -eq 0) } catch { return $false }
}

# Pasos exactos para instalar a mano cuando no hay winget o falla
$PASOS = @{
    'Python.Python.3.13' = 'Descarga «Windows installer (64-bit)» de https://www.python.org/downloads/windows/ , ábrelo, marca «Add python.exe to PATH» y pulsa «Install Now».'
    'MiKTeX.MiKTeX' = 'Descarga el instalador de https://miktex.org/download , ábrelo, elige «Install for: Only for me» y en «Install missing packages on-the-fly» elige «Yes».'
    'Git.Git' = 'Descarga el instalador de https://git-scm.com/download/win y acepta las opciones por defecto.'
    'JohnMacFarlane.Pandoc' = 'Descarga el instalador .msi de https://pandoc.org/installing.html y acepta las opciones por defecto.'
}

function Install-Programa($id, $web) {
    $paso = $PASOS[$id]
    if (-not (Test-Winget)) {
        Write-Mal 'Este equipo no tiene winget (el gestor de programas de Windows), o no funciona.'
        Write-Host "  Plan B, a mano: $paso" -ForegroundColor Yellow
        Write-Host '  Después cierra esta ventana y repite el instalador.' -ForegroundColor Yellow
        Write-Host '  Para tener winget: actualiza «Instalador de aplicación» en Microsoft Store, o mira https://aka.ms/getwinget' -ForegroundColor DarkGray
        return
    }
    Write-Host "  Instalando $id. Windows puede pedir permiso en otra ventana."
    $args2 = @('install', '--id', $id, '--exact', '--source', 'winget', '--accept-source-agreements', '--accept-package-agreements', '--disable-interactivity')
    try {
        # Se descartan las líneas de barra de progreso para no ensuciar el registro
        & winget @args2 2>&1 | ForEach-Object { "$_" } | Where-Object { $_ -notmatch '^\s*[-\\|/]?\s*$' -and $_ -notmatch '[█▒]' } | Out-Host
    } catch { Write-Mal "winget falló: $($_.Exception.Message)" }
    $c = $LASTEXITCODE
    if ($c -eq 0 -or $c -eq $WINGET_YA_INSTALADO -or $c -eq $WINGET_SIN_ACTUALIZACION -or $c -eq 3010) {
        if ($c -eq 3010) { Write-Aviso 'La instalación pide reiniciar el equipo. Reinicia y repite el instalador.' }
    } else {
        Write-Mal "winget terminó con el código $c. Causas habituales: sin conexión o detrás de un proxy, o permiso denegado."
        Write-Host "  Plan B, a mano: $paso" -ForegroundColor Yellow
    }
    Update-Ruta
}

# ---------------------------------------------------------------- compilación de prueba
# Compila la plantilla básica en una carpeta temporal y la borra al terminar
function Test-Compilacion {
    $tmp = Join-Path ([IO.Path]::GetTempPath()) ('editor-latex-prueba-' + [guid]::NewGuid().ToString('N'))
    $antesProyecto = $env:EDITOR_PROYECTO; $antesPrincipal = $env:EDITOR_PRINCIPAL
    try {
        Copy-Item -LiteralPath (Join-Path $RAIZ 'tools\editor\plantillas\basico') -Destination $tmp -Recurse
        $env:EDITOR_PROYECTO = $tmp; $env:EDITOR_PRINCIPAL = 'main.tex'
        Write-Host '  La primera vez MiKTeX genera el formato de LuaLaTeX y descarga paquetes.' -ForegroundColor DarkGray
        Write-Host '  Puede parecer parado durante varios minutos: no cierres la ventana.' -ForegroundColor DarkGray
        # Cada compilación tiene un límite de 5 minutos. Lo ya descargado se conserva entre intentos
        foreach ($intento in 1..3) {
            Write-Host "  Compilando (intento $intento de 3)..."
            Invoke-Python $BUILD | Out-Host
            if ($LASTEXITCODE -eq 0) { return $true }
        }
        return $false
    } finally {
        $env:EDITOR_PROYECTO = $antesProyecto; $env:EDITOR_PRINCIPAL = $antesPrincipal
        Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
    }
}

# ================================================================ inicio
Write-Host 'Instalador del editor LaTeX'
if ($Comprobar) { Write-Host 'Solo se revisa el equipo. No se instala ni se cambia nada.' }
else { Write-Host 'Se pregunta antes de cada cambio. Pulsa Enter para aceptar o escribe n para saltarlo.' }

# ---------------------------------------------------------------- el equipo y la carpeta
Write-Titulo 'Este equipo y esta carpeta'
Update-Ruta

# Datos para el registro
try {
    $so = Get-CimInstance Win32_OperatingSystem -ErrorAction Stop
    Write-Host "  Windows: $($so.Caption) (compilación $($so.BuildNumber)), $($so.OSArchitecture)"
    $build = [int]$so.BuildNumber
} catch { $build = 0 }
Write-Host "  PowerShell: $($PSVersionTable.PSVersion), modo $($ExecutionContext.SessionState.LanguageMode)"
Write-Host "  Carpeta: $RAIZ"
try {
    $admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    Write-Host "  Administrador: $(if ($admin) { 'sí' } else { 'no (no hace falta)' })"
} catch {}

if ($PSVersionTable.PSVersion.Major -ge 6 -and -not $IsWindows) {
    Write-Mal 'Este instalador es solo para Windows.'; Salir 12
}
if ($ExecutionContext.SessionState.LanguageMode -ne 'FullLanguage') {
    Write-Mal 'PowerShell está en modo restringido (lo fija tu organización) y el instalador no puede funcionar.'
    Write-Host '  Instala los programas a mano siguiendo docs\INSTALACION.md, o pide ayuda a quien administra el equipo.' -ForegroundColor Yellow
    Salir 12
}
foreach ($f in @('tools\build.py', 'tools\editor.py', 'tools\editor\server.py', 'tools\editor\plantillas\basico\main.tex')) {
    if (-not (Test-Path -LiteralPath (Join-Path $RAIZ $f))) {
        Write-Mal "Falta ${f}: la carpeta está incompleta."
        Write-Host '  Si descargaste el ZIP, haz clic derecho en él, elige «Extraer todo», y ejecuta el instalador desde la carpeta extraída, no desde dentro del ZIP.' -ForegroundColor Yellow
        Write-Host '  Si usaste git clone, repítelo en una carpeta vacía.' -ForegroundColor Yellow
        Salir 12
    }
}
if ($RAIZ -match '\\Temp\\Temp\d+_' -or $RAIZ -match '\.zip(\\|$)') {
    Write-Mal 'El instalador se está ejecutando desde dentro del ZIP (carpeta temporal). Se perdería al cerrar la ventana.'
    Write-Host '  Haz clic derecho en el ZIP, elige «Extraer todo» y repite desde la carpeta extraída.' -ForegroundColor Yellow
    Salir 12
}
if ($RAIZ.StartsWith('\\')) {
    Write-Aviso 'La carpeta está en una unidad de red. Funciona mal (lenta, y Git protesta por el propietario). Copia la carpeta a C:\ y repite.'
}
elseif ($RAIZ.Length -ge 3 -and $RAIZ[1] -eq ':') {
    try {
        $unidad = New-Object IO.DriveInfo ($RAIZ.Substring(0, 1))
        if ($unidad.DriveType -eq 'Network') { Write-Aviso 'La carpeta está en una unidad de red. Funciona mal. Copia la carpeta a C:\ y repite.' }
    } catch {}
}
if ($RAIZ -match '\\OneDrive') {
    Write-Aviso 'La carpeta está dentro de OneDrive. La sincronización puede bloquear ficheros mientras compilas. Es mejor una carpeta como C:\LaTeX\editor-latex.'
}
if ($RAIZ.Length -gt 100) {
    Write-Aviso "La ruta de la carpeta es larga ($($RAIZ.Length) caracteres). Windows limita las rutas a 260 y LaTeX genera ficheros con nombres largos. Usa una carpeta más corta."
}
if ($RAIZ -match '[^\u0020-\u007E]' -or $RAIZ -match ' ') {
    Write-Host '  La ruta tiene espacios o acentos: la aplicación lo admite, pero si algo falla prueba con una ruta sencilla, como C:\LaTeX\editor-latex.' -ForegroundColor DarkGray
}
if ($build -and $build -lt 17763) {
    Write-Aviso 'Windows es anterior a la versión 1809: winget no está disponible. Tendrás que instalar los programas a mano (se explica en cada paso).'
}
if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64') {
    Write-Aviso 'Equipo ARM64: Python y MiKTeX funcionan mediante emulación x64. Sin verificar; si algo falla, envía instalar.log.'
}
Write-Bien 'Carpeta y equipo revisados'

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
    if (& $p.Hay) {
        if ($p.Nombre -eq 'Python') {
            Write-Bien "Instalado (Python $($script:PY.Version))"
            if ([version]"$($script:PY.Version)" -lt [version]'3.13') { Write-Aviso 'La aplicación solo se ha probado con Python 3.13.' }
        } else { Write-Bien 'Instalado' }
        continue
    }
    Write-Falta "No está. $($p.Para)"
    if ($p.Nombre -eq 'Python' -and (Get-Command python -CommandType Application -ErrorAction SilentlyContinue | Where-Object { $_.Source -match 'WindowsApps' })) {
        Write-Host '  Windows trae un «python» falso que solo abre la tienda: no cuenta. Hace falta instalarlo desde python.org.' -ForegroundColor DarkGray
    }
    if (Read-SiNo "¿Instalar $($p.Nombre)?") {
        Install-Programa $p.Id $p.Web
        if (& $p.Hay) { Write-Bien 'Instalado' }
        else { Write-Falta ('Todavía no se encuentra. Cierra esta ventana y repite el instalador; si sigue igual, instálalo a mano desde ' + $p.Web) }
    }
}
$hayPython = Test-Python
$hayTex = Test-Programa 'lualatex'

# ---------------------------------------------------------------- ajustes
if ($hayTex -and (Test-Programa 'initexmf')) {
    Write-Titulo 'Paquetes de MiKTeX'
    $auto = "$(& initexmf --show-config-value '[MPM]AutoInstall' 2>$null)".Trim()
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
            if (Test-Programa $q[0]) { Write-Bien 'Descargado' } else { Write-Mal "Instala el paquete $($q[1]) desde MiKTeX Console. Si estás detrás de un proxy, configúralo en MiKTeX Console, en Settings." }
        }
    }
    # Sin el formato de lualatex, la primera compilación lo genera sola y parece colgada
    if ($true) {
        $fmt = $null
        foreach ($b in @((Join-Path $env:LOCALAPPDATA 'MiKTeX\miktex\data\le'), (Join-Path $env:ProgramData 'MiKTeX\miktex\data\le'))) {
            if (-not $fmt -and (Test-Path -LiteralPath $b)) { $fmt = Get-ChildItem -LiteralPath $b -Recurse -Filter 'lualatex.fmt' -ErrorAction SilentlyContinue | Select-Object -First 1 }
        }
        if ($fmt) { Write-Bien 'Formato de LuaLaTeX generado' }
        else {
            Write-Falta 'El formato de LuaLaTeX aún no está generado. Tarda uno o dos minutos y parece que no avanza.'
            if ((Test-Programa 'miktex') -and (Read-SiNo '¿Generarlo ahora?')) {
                & miktex formats build lualatex | Out-Host
                if ($LASTEXITCODE -eq 0) { Write-Bien 'Generado' } else { Write-Aviso 'No se pudo generar ahora. La primera compilación lo intentará.' }
            }
        }
    }
}

if ($hayPython) {
    Write-Titulo 'Tablas desde Excel (openpyxl)'
    if (Test-Openpyxl) { Write-Bien 'Instalado' }
    else {
        Write-Falta 'No está. Opcional: solo hace falta para los .xlsx; los .csv funcionan sin él.'
        if (Read-SiNo '¿Instalar openpyxl?') {
            Invoke-Python -m pip --version 2>$null | Out-Null
            if ($LASTEXITCODE -ne 0) { Invoke-Python -m ensurepip --user 2>&1 | Out-Host }
            Invoke-Python -m pip install openpyxl 2>&1 | Out-Host
            # Sin permisos en la carpeta de Python, se prueba en la carpeta del usuario
            if (-not (Test-Openpyxl)) { Invoke-Python -m pip install --user openpyxl 2>&1 | Out-Host }
            if (Test-Openpyxl) { Write-Bien 'Instalado' } else { Write-Mal 'No se pudo instalar openpyxl (¿sin conexión o proxy?). La aplicación funciona sin él, salvo con .xlsx.' }
        }
    }
}

if (Test-Programa 'git') {
    Write-Titulo 'Nombre para las versiones de Git'
    $nombre = & git config --global user.name 2>$null
    $correo = & git config --global user.email 2>$null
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
    if (-not $hayPython) { Write-Mal 'No se encuentra Python.' }
    if (-not $hayTex) { Write-Mal 'No se encuentra MiKTeX (lualatex).' }
    Write-Mal 'Sin los dos no se puede usar la aplicación.'
    Write-Host '  Si los acabas de instalar, cierra esta ventana y repite el instalador. Si sigue igual, consulta «Problemas frecuentes» en docs\INSTALACION.md.' -ForegroundColor Yellow
    Salir 10
}
Write-Bien 'Está todo lo imprescindible'
if ($Comprobar) { Salir 0 }

if (Read-SiNo '¿Compilar un documento de prueba? La primera vez puede tardar varios minutos') {
    if (Test-Compilacion) { Write-Bien 'El documento de prueba se compila bien' }
    else {
        Write-Mal 'El documento de prueba no compila. Consulta «Problemas frecuentes» en docs\INSTALACION.md.'
        Salir 11
    }
}
Write-Host ''
Write-Host 'Para abrir la aplicación, haz doble clic en abrir.cmd.'
if (Read-SiNo '¿Abrirla ahora?') { Start-Process (Join-Path $RAIZ 'abrir.cmd') -WorkingDirectory $RAIZ }
Salir 0
