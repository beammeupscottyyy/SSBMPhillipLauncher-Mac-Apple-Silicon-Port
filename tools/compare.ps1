# Compares the launcher with your own slippi-ai (xpilot) setup and writes one
# report. Every part is optional: pass what you have.
#
#   powershell -ExecutionPolicy Bypass -File tools\compare.ps1 `
#       -PlayModel  "C:\path\to\slippi-ai_windows\models\falco.onnx" `
#       -LauncherModel falco_d21_vs_marth `
#       -PlayScript "C:\path\to\slippi-ai_windows\play.ps1" `
#       -Traces launcher.jsonl, official.jsonl `
#       -Replay  "C:\Users\<you>\Documents\Slippi\Game_....slp"
#
#  1. Same file?      sha256 of the model your play script loads vs the launcher's copy
#  2. Same settings?  the flags in your play script vs the launcher's settings
#  3. Same timing?    tools\compare_traces.py on per-frame traces
#  4. Same bot?       tools\replay_check.py: both models on one replay, and whether
#                     the bot's real inputs line up with what the model picks
#
# -LauncherModel can be a file, or part of a model name to look up in the
# launcher's download folder (%LOCALAPPDATA%\phillip\models).
# The report opens when done; it's saved in the launcher's logs folder.
param(
    [string]$PlayModel,
    [string]$LauncherModel,
    [string]$PlayScript,
    [string[]]$Traces,
    [string]$Replay,
    [string]$Out
)
$ErrorActionPreference = 'Continue'  # native tools write to stderr; exit codes are checked
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) { throw "Double-click 'Start Phillip Launcher.bat' once first (it sets up Python in $root\.venv)." }
$logs = Join-Path $env:LOCALAPPDATA 'SSBMPhillipLauncher\logs'
New-Item -ItemType Directory -Force $logs | Out-Null
if (-not $Out) { $Out = Join-Path $logs ("compare-{0}.md" -f (Get-Date -Format 'yyyyMMdd-HHmmss')) }
$report = @("# Launcher vs your slippi-ai setup", "", "Made $(Get-Date -Format 'yyyy-MM-dd HH:mm').", "")

if ($LauncherModel -and -not (Test-Path $LauncherModel)) {
    $cache = Join-Path $env:LOCALAPPDATA 'phillip\models'
    $found = Get-ChildItem $cache -Recurse -Filter '*.onnx' -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -like "*$LauncherModel*" } | Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if ($found) { $LauncherModel = $found.FullName } else { Write-Warning "No downloaded model matches '$LauncherModel'." ; $LauncherModel = $null }
}

# 1. Same file?
if ($PlayModel -or $LauncherModel) {
    $report += "## 1. Same model file?", "", "| | file | sha256 |", "| --- | --- | --- |"
    $hashes = @{}
    foreach ($pair in @(@('Your play setup', $PlayModel), @('Launcher', $LauncherModel))) {
        if ($pair[1] -and (Test-Path $pair[1])) {
            $h = (Get-FileHash $pair[1] -Algorithm SHA256).Hash.ToLower()
            $hashes[$pair[0]] = $h
            $report += "| $($pair[0]) | $(Split-Path -Leaf $pair[1]) | $($h.Substring(0, 16))… |"
        }
    }
    $report += ""
    if ($hashes.Count -eq 2) {
        if ($hashes['Your play setup'] -eq $hashes['Launcher']) { $report += "**Same file.** The model isn't the difference.", "" }
        else { $report += "**Different files.** Pick your own file in the launcher (Settings › Your models folder), then compare again. Part 4 shows how different they play.", "" }
    }
}

# 2. Same settings?
if ($PlayScript) {
    $report += "## 2. Your play script's settings", "", '```'
    $report += (& $python -c "import sys; sys.path.insert(0, r'$root\launcher'); import playsetup; print(playsetup.describe(playsetup.parse_file(sys.argv[1])))" $PlayScript)
    $report += '```', "", "Use Settings › Match my play setup… in the launcher to copy these.", ""
    $settings = Join-Path $env:LOCALAPPDATA 'SSBMPhillipLauncher\settings.json'
    if (Test-Path $settings) {
        $s = Get-Content $settings -Raw | ConvertFrom-Json
        $report += "Launcher now: temperature $($s.temperature), name tag '$($s.name_tag)', Direct console delay $($s.online_delay), runs on '$($s.provider)', Dolphin '$($s.dolphin_path)'.", ""
    }
}

# 3. Same timing?
if ($Traces) {
    $tmp = [System.IO.Path]::GetTempFileName()
    & $python (Join-Path $PSScriptRoot 'compare_traces.py') @Traces --out $tmp | Out-Null
    $report += "## 3. Per-frame traces", "", (Get-Content $tmp -Raw), ""
}

# 4. Same bot?
if ($Replay) {
    $model = if ($LauncherModel) { $LauncherModel } else { $PlayModel }
    if (-not $model) { Write-Warning 'Replay check needs -LauncherModel or -PlayModel.' }
    else {
        $tmp = [System.IO.Path]::GetTempFileName()
        $args4 = @((Join-Path $PSScriptRoot 'replay_check.py'), $Replay, '--model', $model, '--out', $tmp)
        if ($PlayModel -and $LauncherModel) { $args4 += @('--model2', $PlayModel) }
        & $python @args4 | Out-Null
        $report += "## 4. Replay check", "", (Get-Content $tmp -Raw), ""
    }
}

$report | Set-Content -Encoding UTF8 $Out
Write-Host "Report: $Out"
Start-Process $Out
