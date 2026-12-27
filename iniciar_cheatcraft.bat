@echo off
setlocal
cd /d "%~dp0"
title CheatCraft Studio - Launcher ^& Mod Generator
color 0B
echo ========================================================
echo          CheatCraft STUDIO // LAUNCHER ^& MODDER
echo ========================================================
echo.

set "PYTHON_EXE=.venv\Scripts\python.exe"
if not exist "%PYTHON_EXE%" (
    if exist "C:\Python314\python.exe" (
        "C:\Python314\python.exe" -m venv .venv
    ) else (
        python -m venv .venv
    )
    if exist "%PYTHON_EXE%" (
        "%PYTHON_EXE%" -m pip install -r requirements.txt
    ) else (
        set "PYTHON_EXE=python"
    )
)

echo Iniciando CheatCraft Desktop...
echo.
"%PYTHON_EXE%" launcher.py %*
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo [ERRO] Falha ao iniciar CheatCraft.
    pause
)
