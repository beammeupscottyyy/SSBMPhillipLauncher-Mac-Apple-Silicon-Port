@echo off
rem Double-click to let the bot use your graphics card (installs Microsoft's Windows App SDK Runtime 2.3).
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\install_gpu_runtime.ps1"
pause
