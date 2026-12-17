@echo off
rem Deja esta ventana abierta mientras trabajas. Para cerrar la aplicacion, pulsa Ctrl+C.
rem Mensajes sin acentos a proposito: cmd no los muestra bien en todos los equipos.
setlocal
set "EDITOR=%~dp0tools\editor.py"
set "PY="
set "CODIGO=0"

if not exist "%EDITOR%" (
    echo ERROR: no se encuentra tools\editor.py. La carpeta esta incompleta.
    echo Si descargaste el ZIP, extraelo entero y abre abrir.cmd desde la carpeta extraida.
    set "CODIGO=12"
    goto :fin
)

rem 1. El lanzador py. 2. python, si no es el falso de la tienda. 3. Las carpetas habituales.
py -3 -c "import sys" >nul 2>&1 && set "PY=py -3"
if not defined PY python -c "import sys; sys.exit(0 if sys.version_info>=(3,9) else 1)" >nul 2>&1 && set "PY=python"
if not defined PY for /d %%D in ("%LocalAppData%\Programs\Python\Python3*" "%ProgramFiles%\Python3*") do if exist "%%~D\python.exe" set "PY="%%~D\python.exe""

if not defined PY (
    echo ERROR: no se encuentra Python.
    echo Ejecuta instalar.cmd, o instalalo desde https://www.python.org/downloads/windows/ y abre una ventana nueva.
    set "CODIGO=10"
    goto :fin
)

%PY% "%EDITOR%" %*
set "CODIGO=%ERRORLEVEL%"
if not "%CODIGO%"=="0" (
    echo.
    echo La aplicacion se ha cerrado con un error. Si dice que el puerto esta ocupado, prueba: abrir.cmd --port 8770
    echo Si el navegador no se abre solo, copia en el la direccion que aparece arriba.
)

:fin
if not "%CODIGO%"=="0" pause
exit /b %CODIGO%
