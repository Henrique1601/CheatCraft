@echo off
setlocal
cd /d "%~dp0"
title CheatCraft Studio - Build Standalone EXE
color 0E
echo ========================================================
echo       BUILD STANDALONE EXECUTABLE (CHEATCRAFT)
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

echo Compilando aplicacao nativa para Windows (dist/CheatCraft_Studio)...
echo.
"%PYTHON_EXE%" -m PyInstaller CheatCraft.spec --noconfirm
if %ERRORLEVEL% EQU 0 (
    echo.
    echo ========================================================
    echo   BUILD CONCLUIDO COM SUCESSO!
    echo   Executavel disponivel em: dist\CheatCraft_Studio\CheatCraft_Studio.exe
    echo ========================================================
) else (
    echo.
    echo [ERRO] Ocorreu uma falha durante o build.
)
pause
