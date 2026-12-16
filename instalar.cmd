@echo off
rem Permite ejecutar instalar.ps1 solo en esta ventana. No cambia la configuracion del equipo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0instalar.ps1" %*
set CODIGO=%ERRORLEVEL%
echo.
pause
exit /b %CODIGO%
