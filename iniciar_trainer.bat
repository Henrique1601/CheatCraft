@echo off
setlocal
cd /d "%~dp0"
title Spider-Man Trainer Launcher
color 0C
echo ========================================================
echo        SPIDER-MAN REMASTERED - TRAINER LAUNCHER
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

echo Iniciando o Trainer Pro em segundo plano...
echo Hotkeys disponiveis no Numpad (Num 1 a Num 6).
echo.
"%PYTHON_EXE%" main_trainer.py %*
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo [ERRO] Ocorreu uma falha ao iniciar o Trainer.
    echo Verifique se instalou os pacotes com: pip install -r requirements.txt
    pause
)
