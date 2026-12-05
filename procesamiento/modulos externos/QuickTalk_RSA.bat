@echo off
chcp 65001 >nul
setlocal
set "PYTHON_EXE=C:\entornos\venv_py309\Scripts\python.exe"
if not exist "%PYTHON_EXE%" set "PYTHON_EXE=C:\entornos\sismologia_py39_v2\Scripts\python.exe"
if not exist "%PYTHON_EXE%" (
    echo [ERROR] No se encontro el entorno virtual Python 3.9.
    pause
    exit /b 1
)
cd /d "%~dp0..\..\acel_rsa\src"
"%PYTHON_EXE%" "%~dp0..\..\acel_rsa\src\quicktalk_rsa.py"
if errorlevel 1 pause
