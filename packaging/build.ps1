# Builds the release: the PyInstaller folder, the installer (if Inno Setup is here) and two zips:
#
#   SSBMPhillipLauncher-v<VERSION>-win64-cuda-<stamp>.zip   READY TO RUN: unzip, double-click
#                                                         "SSBM Phillip Launcher.exe". Nothing to install.
#   SSBMPhillipLauncher-v<VERSION>-source-<stamp>.zip       the source, for rebuilding (no .venv, no builds)
#
# <stamp> is the build's local time (yyyyMMdd-HHmm), so every delivery has its own name.
#
#   powershell -ExecutionPolicy Bypass -File packaging\build.ps1                 build + package
#   powershell -ExecutionPolicy Bypass -File packaging\build.ps1 -PackageOnly    package dist\ again (no rebuild)
#   ... -OutDir C:\somewhere                                                     where the zips go (default: dist\)
#
# Needs Python 3.12+; Inno Setup 6 is optional (winget install JRSoftware.InnoSetup).
# The version comes from launcher\common.py (VERSION).
param(
    [switch]$PackageOnly,
    [string]$OutDir = ''
)
$ErrorActionPreference = 'Continue'  # pip writes notices to stderr; exit codes are checked
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$version = ([regex]::Match((Get-Content -Raw 'launcher\common.py'), "(?m)^VERSION\s*=\s*'([^']+)'")).Groups[1].Value
if (-not $version) { throw 'VERSION not found in launcher\common.py' }
$flavor = 'cpu'

if (-not $PackageOnly) {
    $python = Join-Path $root '.venv\Scripts\python.exe'
    # NVIDIA: build from .venv-cuda (Install CUDA support.bat), so the .exe runs the bot with CUDA.
    $cuda = Join-Path $root '.venv-cuda\Scripts\python.exe'
    if ((Test-Path $cuda) -and ($env:PHILLIP_BUILD -ne 'winml')) {
        Write-Host 'Building the CUDA (NVIDIA) version from .venv-cuda.'
        & $cuda -m pip install pyinstaller PySide6-Essentials
        if ($LASTEXITCODE) { throw 'pip install failed' }
        $python = $cuda
        $skipInstall = $true
    }
    if (-not (Test-Path $python)) {
        if (Get-Command py -ErrorAction SilentlyContinue) { py -3 -m venv .venv } else { python -m venv .venv }
        if (-not (Test-Path $python)) { throw 'Python 3.12+ not found: winget install Python.Python.3.12' }
        & $python -m pip install --upgrade pip
    }
    # GPU build (Windows ML) first; the CPU-only one if winml won't install here.
    if (-not $skipInstall) { & $python -m pip install -r requirements.txt pyinstaller }
    if (-not $skipInstall -and $LASTEXITCODE) {
        Write-Warning 'The Windows ML (GPU) build would not install; building the CPU-only one.'
        & $python -m pip uninstall -y onnxruntime-windowsml *> $null
        & $python -m pip install -r requirements-cpu.txt pyinstaller
        if ($LASTEXITCODE) { throw 'pip install failed' }
    }
    Write-Host "Building SSBM Phillip Launcher $version"

    Remove-Item -Recurse -Force build, dist -ErrorAction SilentlyContinue
    & $python -m PyInstaller --noconfirm packaging\launcher.spec
    if ($LASTEXITCODE) { throw 'PyInstaller failed' }

    $iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
              "$env:ProgramFiles\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
    if ($iscc) {
        & $iscc "/DAppVersion=$version" packaging\installer.iss
        if ($LASTEXITCODE) { throw 'Inno Setup failed' }
    } else {
        Write-Warning 'Inno Setup 6 not found, so no installer (winget install JRSoftware.InnoSetup). The app itself is built.'
    }
}

# ---- packaging -------------------------------------------------------------------------------
$app = Join-Path $root 'dist\SSBMPhillipLauncher'
if (-not (Test-Path (Join-Path $app 'SSBM Phillip Launcher.exe'))) { throw "No build in $app" }
if (Test-Path (Join-Path $app '_internal\nvidia')) { $flavor = 'cuda' }
if (-not $OutDir) { $OutDir = Join-Path $root 'dist' }
New-Item -ItemType Directory -Force $OutDir | Out-Null
$stamp = Get-Date -Format 'yyyyMMdd-HHmm'
$name = "SSBMPhillipLauncher-v$version-win64-$flavor-$stamp"
$srcName = "SSBMPhillipLauncher-v$version-source-$stamp"
$work = Join-Path $root 'build\package'
Remove-Item -Recurse -Force $work -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force $work | Out-Null

function New-Zip($folderName, $zipPath) {
    # tar.exe (Windows 10 1803+) writes Zip64, so packages over 2 GB work; Compress-Archive in
    # Windows PowerShell 5.1 does not. .NET's ZipFile is the fallback.
    Remove-Item -Force $zipPath -ErrorAction SilentlyContinue
    & tar.exe -a -c -f $zipPath -C $work $folderName
    if ($LASTEXITCODE -or -not (Test-Path $zipPath)) {
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        Remove-Item -Force $zipPath -ErrorAction SilentlyContinue
        [IO.Compression.ZipFile]::CreateFromDirectory((Join-Path $work $folderName), $zipPath,
            [IO.Compression.CompressionLevel]::Optimal, $true)
    }
}

# 1. Ready to run: the app folder as built, plus licenses and two short text files. No scripts.
$pkg = Join-Path $work $name
New-Item -ItemType Directory -Force $pkg | Out-Null
Copy-Item (Join-Path $app 'SSBM Phillip Launcher.exe'), (Join-Path $app 'phillip-bot.exe') $pkg
Copy-Item -Recurse (Join-Path $app '_internal') $pkg
Copy-Item LICENSE (Join-Path $pkg 'LICENSE.txt')
Copy-Item THIRD_PARTY.md (Join-Path $pkg 'THIRD_PARTY.txt')
Copy-Item -Recurse licenses (Join-Path $pkg 'licenses')
$gpu = if ($flavor -eq 'cuda') { 'NVIDIA GPU (CUDA) build: runs the bot on an NVIDIA card; other PCs use the CPU.' } else { 'CPU build.' }
@"
SSBM Phillip Launcher v$version  (build $stamp)

1. Double-click "SSBM Phillip Launcher.exe". Nothing to install: no Python, no .bat files.
2. Pick a bot and press Start: the first Start downloads that bot (once).
3. Logs (send these if something goes wrong): %LOCALAPPDATA%\SSBMPhillipLauncher\logs

Keep this folder together: the .exe needs _internal and phillip-bot.exe next to it.
$gpu
"@ | Set-Content -Encoding UTF8 (Join-Path $pkg 'START HERE.txt')
@"
name=$name
version=$version
build=$stamp
flavor=$flavor
built_on=$env:COMPUTERNAME
"@ | Set-Content -Encoding UTF8 (Join-Path $pkg 'build-info.txt')
$bad = Get-ChildItem $pkg -Recurse -File -Include *.bat, *.ps1, *.py
if ($bad) { throw "Scripts in the ready package: $($bad.FullName -join ', ')" }
$zip = Join-Path $OutDir "$name.zip"
Write-Host "Zipping $name (a few minutes)..."
New-Zip $name $zip

# 2. Source: everything needed to rebuild, without environments, builds, logs or user data.
$src = Join-Path $work $srcName
robocopy $root $src /E /NFL /NDL /NJH /NJS /NP `
    /XD (Join-Path $root '.venv') (Join-Path $root '.venv-cuda') (Join-Path $root 'build') (Join-Path $root 'dist') `
        __pycache__ .git .claude logs `
    /XF 'setup*.log' '*.pyc' 'settings*.json' 'bot-account*.json' 'speed.json' 'auto-models.json' | Out-Null
if ($LASTEXITCODE -ge 8) { throw "robocopy failed ($LASTEXITCODE)" }
$global:LASTEXITCODE = 0
$srcZip = Join-Path $OutDir "$srcName.zip"
New-Zip $srcName $srcZip

Remove-Item -Recurse -Force $work -ErrorAction SilentlyContinue
Write-Host ''
Write-Host "Ready-to-run zip (unzip, double-click SSBM Phillip Launcher.exe):"
foreach ($z in $zip, $srcZip) {
    $f = Get-Item $z
    "{0}`n  {1:N0} MB  sha256 {2}" -f $f.FullName, ($f.Length / 1MB), (Get-FileHash $f -Algorithm SHA256).Hash
}
