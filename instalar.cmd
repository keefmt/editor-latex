@echo off
rem Permite ejecutar instalar.ps1 solo en esta ventana. No cambia la configuracion del equipo.
rem Mensajes sin acentos a proposito: cmd no los muestra bien en todos los equipos.
rem Codigos de salida: 0 bien, 10 falta Python o MiKTeX, 11 la prueba no compila, 12 el equipo o la carpeta no sirven.
setlocal
set "PATH=%SystemRoot%\System32\WindowsPowerShell\v1.0;%PATH%"
set "CODIGO=0"

if not exist "%~dp0instalar.ps1" (
    echo ERROR: no se encuentra instalar.ps1 junto a este fichero.
    echo Si descargaste el ZIP, haz clic derecho en el ZIP, elige "Extraer todo" y ejecuta instalar.cmd desde la carpeta extraida.
    set "CODIGO=12"
    goto :fin
)

rem Una directiva de grupo puede fijar la politica de scripts: -ExecutionPolicy Bypass no la supera
set "POLITICA=Undefined"
for /f "usebackq delims=" %%P in (`powershell -NoProfile -Command "foreach($a in 'MachinePolicy','UserPolicy'){$p=Get-ExecutionPolicy -Scope $a; if($p -ne 'Undefined'){$p; break}}" 2^>nul`) do set "POLITICA=%%P"
if /i "%POLITICA%"=="Restricted" goto :bloqueado
if /i "%POLITICA%"=="AllSigned" goto :bloqueado

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0instalar.ps1" %*
set "CODIGO=%ERRORLEVEL%"
if "%CODIGO%"=="0" goto :fin
if "%CODIGO%"=="10" goto :fin
if "%CODIGO%"=="11" goto :fin
if "%CODIGO%"=="12" goto :fin
echo.
echo El instalador no ha podido arrancar o ha fallado antes de empezar.
echo Si el mensaje habla de que la ejecucion de scripts esta deshabilitada o de que el fichero no esta firmado:
echo   - Si descargaste el ZIP: cierra esto, haz clic derecho en el ZIP, Propiedades, marca "Desbloquear", Aceptar, y vuelve a extraerlo.
echo   - Si no, tu organizacion restringe PowerShell: instala los programas a mano con docs\INSTALACION.md.
goto :fin

:bloqueado
echo.
echo Tu organizacion ha fijado la politica de PowerShell en "%POLITICA%" mediante directiva de grupo.
echo El instalador no puede ejecutarse y este programa no la cambia.
echo Instala Python y MiKTeX a mano siguiendo docs\INSTALACION.md, o pide ayuda a quien administra el equipo.
set "CODIGO=12"

:fin
echo.
pause
exit /b %CODIGO%
