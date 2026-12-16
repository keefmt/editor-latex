@echo off
rem Deja esta ventana abierta mientras trabajas. Para cerrar la aplicacion, pulsa Ctrl+C.
py -3 "%~dp0tools\editor.py" %*
if errorlevel 1 pause
