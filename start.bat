@echo off
rem Doble clic para levantar el proyecto. Acepta los mismos parametros que start.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1" %*
echo.
pause
