@echo off
rem NVIDIA GPUs: sets up CUDA for the bot in .venv-cuda (about 1.5 GB). Safe to run again.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\install_cuda.ps1"
pause
