@echo off
setlocal EnableExtensions
rem Double-click to start the improved SSBM Phillip Launcher.
rem The first start sets up Python and slippi-ai in .venv (a few minutes).
rem Everything it does is also written to setup.log next to this file.
title SSBM Phillip Launcher
cd /d "%~dp0"
set "LOG=%~dp0setup.log"
set "VENV=%~dp0.venv"
set "VPY=%VENV%\Scripts\python.exe"

if exist "%VENV%\installed.ok" goto run

echo Setting up (first start only, a few minutes)...
echo ==== setup %date% %time% ==== > "%LOG%"

rem Find Python 3.12 or newer: the py launcher first, then python on PATH.
set "PY="
for %%V in (3.13 3.12 3.14 3) do (
    if not defined PY (
        py -%%V -c "import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)" >nul 2>&1 && set "PY=py -%%V"
    )
)
if not defined PY (
    python -c "import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)" >nul 2>&1 && set "PY=python"
)
if not defined PY (
    echo.
    echo Python 3.12 or newer was not found.
    echo Install it with:   winget install Python.Python.3.12
    echo or from python.org ^(tick "Add python.exe to PATH"^), then double-click this file again.
    echo Python not found >> "%LOG%"
    pause
    exit /b 1
)
echo Using %PY% >> "%LOG%"
%PY% --version

if exist "%VENV%" rmdir /s /q "%VENV%"
%PY% -m venv "%VENV%" >> "%LOG%" 2>&1
if not exist "%VPY%" (
    echo Could not make the Python environment. See setup.log.
    pause
    exit /b 1
)
"%VPY%" -m pip install --upgrade pip >> "%LOG%" 2>&1

echo Installing slippi-ai with GPU support (Windows ML)...
"%VPY%" -m pip install -r requirements.txt >> "%LOG%" 2>&1
if errorlevel 1 (
    echo GPU version would not install here, installing the CPU-only version...
    echo ---- falling back to CPU-only ---- >> "%LOG%"
    "%VPY%" -m pip uninstall -y onnxruntime-windowsml >> "%LOG%" 2>&1
    "%VPY%" -m pip install -r requirements-cpu.txt >> "%LOG%" 2>&1
    if errorlevel 1 (
        echo.
        echo Installing slippi-ai failed. Please send setup.log ^(next to this file^).
        pause
        exit /b 1
    )
)
"%VPY%" -c "import slippi_ai, melee, PySide6, onnxruntime" >> "%LOG%" 2>&1
if errorlevel 1 (
    echo.
    echo The install is incomplete. Please send setup.log ^(next to this file^).
    pause
    exit /b 1
)
echo ok > "%VENV%\installed.ok"
echo Setup done.

:run
echo Starting the launcher... (keep this window open while you play; errors show here)
"%VPY%" launcher\app.py
if errorlevel 1 (
    echo.
    echo The launcher stopped with an error ^(above^). Please send a screenshot of this window.
    pause
)
