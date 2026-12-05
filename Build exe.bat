@echo off
rem Double-click to build a normal Windows app: dist\SSBMPhillipLauncher\SSBM Phillip Launcher.exe
rem (plus an installer if Inno Setup 6 is installed). Takes 5 to 10 minutes. Needs Python 3.12+.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0packaging\build.ps1"
pause
