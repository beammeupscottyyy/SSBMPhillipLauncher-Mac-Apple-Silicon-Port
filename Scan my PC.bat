@echo off
rem Read-only scan for tuning Phillip Launcher. Changes nothing. Copies the report to the clipboard.
set "OUT=%USERPROFILE%\Desktop\phillip-pc-scan.txt"
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
 "$o = & {" ^
 "'== GPU'; Get-CimInstance Win32_VideoController | Select Name,DriverVersion,DriverDate,AdapterRAM | Format-List | Out-String;" ^
 "'== CPU'; Get-CimInstance Win32_Processor | Select Name,NumberOfCores,NumberOfLogicalProcessors,MaxClockSpeed | Format-List | Out-String;" ^
 "'== PC'; Get-CimInstance Win32_ComputerSystem | Select Manufacturer,Model,@{n='RAM_GB';e={[math]::Round($_.TotalPhysicalMemory/1GB)}} | Format-List | Out-String;" ^
 "'== Windows'; $k=Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'; (Get-CimInstance Win32_OperatingSystem).Caption; $k.DisplayVersion; ($k.CurrentBuild+'.'+$k.UBR);" ^
 "'== nvidia-smi'; try { nvidia-smi --query-gpu=name,driver_version,pstate,power.limit --format=csv 2>&1 | Out-String } catch { 'none' };" ^
 "'== Power plan'; powercfg /getactivescheme;" ^
 "'== Windows App SDK Runtime'; Get-AppxPackage *WindowsAppRuntime* | Select Name,Version,Architecture | Format-Table -AutoSize | Out-String;" ^
 "'== GPU preferences'; Get-ItemProperty 'HKCU:\Software\Microsoft\DirectX\UserGpuPreferences' -ErrorAction SilentlyContinue | Format-List | Out-String;" ^
 "'== Launcher logs'; $d=Join-Path $env:LOCALAPPDATA 'SSBMPhillipLauncher\logs'; Get-ChildItem $d -ErrorAction SilentlyContinue | Sort LastWriteTime -Desc | Select -First 2 | %% { '--- '+$_.Name; Get-Content $_.FullName -Tail 80 | Out-String };" ^
 "'== Launcher copies'; Get-ChildItem ($env:USERPROFILE+'\Desktop'),($env:USERPROFILE+'\Downloads'),($env:USERPROFILE+'\Documents') -Recurse -Depth 3 -Filter 'Start Phillip Launcher.bat' -ErrorAction SilentlyContinue | %% { $f=$_.DirectoryName; '--- '+$f; $py=Join-Path $f '.venv\Scripts\python.exe'; if (Test-Path $py) { & $py -c 'import onnxruntime as o,sys;print(sys.version);print(o.__version__,o.get_available_providers());from slippi_ai import onnx_policies as p;print([c.label for c in p.provider_choices()])' 2>&1 | Out-String }; if (Test-Path (Join-Path $f 'setup.log')) { Get-Content (Join-Path $f 'setup.log') -Tail 30 | Out-String } };" ^
 "'== Official slippi-ai_windows'; $s=$env:USERPROFILE+'\Desktop\local phillip\slippi-ai_windows'; Get-ChildItem $s -ErrorAction SilentlyContinue | Select Name | Out-String; Get-ChildItem $s -Filter 'play*' -File -ErrorAction SilentlyContinue | %% { '--- '+$_.Name; Get-Content $_.FullName -TotalCount 80 | Out-String }" ^
 "}; $o | Out-File -Encoding utf8 '%OUT%'; $o | Set-Clipboard"
echo.
echo Done. The report is saved to %OUT% and copied to your clipboard.
echo Paste it into the Claude chat (Ctrl+V).
pause
