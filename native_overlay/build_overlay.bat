@echo off
setlocal enabledelayedexpansion

set "SCRIPT_DIR=%~dp0"
set "SRC=%SCRIPT_DIR%dx_overlay.cpp"
set "OUT_DLL=%SCRIPT_DIR%dx_overlay.dll"

if not exist "%SRC%" (
    echo [ERROR] Source file not found: %SRC%
    exit /b 1
)

echo === CheatCraft Native DX11 Overlay Builder ===

:: 1. Check if MSVC cl.exe is already in PATH
where cl.exe >nul 2>&1
if %errorlevel%==0 (
    goto :build_msvc
)

:: 2. Try locating Visual Studio via vswhere.exe
set "VSWHERE=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe"
if exist "%VSWHERE%" (
    for /f "usebackq tokens=*" %%i in (`"%VSWHERE%" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do (
        set "VS_PATH=%%i"
    )
    if defined VS_PATH (
        if exist "!VS_PATH!\VC\Auxiliary\Build\vcvars64.bat" (
            echo [*] Initializing MSVC x64 environment from !VS_PATH!...
            call "!VS_PATH!\VC\Auxiliary\Build\vcvars64.bat" >nul 2>&1
            where cl.exe >nul 2>&1
            if !errorlevel!==0 goto :build_msvc
        )
    )
)

:: 3. Fallback to MinGW-w64 g++
where g++.exe >nul 2>&1
if %errorlevel%==0 (
    goto :build_mingw
)

echo [ERROR] Neither MSVC (cl.exe) nor MinGW-w64 (g++.exe) was found.
echo         Install Visual Studio C++ Build Tools or MinGW-w64 and retry.
exit /b 1

:build_msvc
echo [*] Compiling with MSVC cl.exe...
cl.exe /nologo /std:c++17 /O2 /EHsc /LD /DUNICODE /D_UNICODE ^
    "%SRC%" /Fe:"%OUT_DLL%" /Fo:"%SCRIPT_DIR%dx_overlay.obj" ^
    /link d3d11.lib dxgi.lib d3dcompiler.lib gdi32.lib user32.lib
if %errorlevel% neq 0 (
    echo [ERROR] MSVC build failed.
    exit /b %errorlevel%
)
if exist "%SCRIPT_DIR%dx_overlay.obj" del /q "%SCRIPT_DIR%dx_overlay.obj" >nul 2>&1
if exist "%SCRIPT_DIR%dx_overlay.exp" del /q "%SCRIPT_DIR%dx_overlay.exp" >nul 2>&1
if exist "%SCRIPT_DIR%dx_overlay.lib" del /q "%SCRIPT_DIR%dx_overlay.lib" >nul 2>&1
echo [OK] Built %OUT_DLL%
exit /b 0

:build_mingw
echo [*] Compiling with MinGW g++...
g++.exe -shared -O2 -std=c++17 -DUNICODE -D_UNICODE ^
    "%SRC%" -o "%OUT_DLL%" ^
    -ld3d11 -ldxgi -ld3dcompiler -lgdi32 -luser32 -static-libgcc -static-libstdc++
if %errorlevel% neq 0 (
    echo [ERROR] MinGW build failed.
    exit /b %errorlevel%
)
echo [OK] Built %OUT_DLL%
exit /b 0
