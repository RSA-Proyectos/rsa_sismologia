@echo off
title Sincronizar Lanzadores RSA_Programacion en Escritorio
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0iconos\sincronizar_escritorio_rsa.ps1"
echo.
pause
endlocal
