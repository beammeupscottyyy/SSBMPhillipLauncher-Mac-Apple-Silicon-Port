# Converts a .pkl (JAX) Phillip checkpoint to .onnx, so the launcher can run
# it. Uses slippi-ai's own scripts/export_onnx.py, at the same version as the
# launcher, in its own Python environment (tools\.export-venv, about 1.5 GB).
#
#   powershell -ExecutionPolicy Bypass -File tools\convert_pkl.ps1 "C:\path\to\model.pkl"
#
# Writes model.onnx next to it (batch size 1, float16 weights, int32: the
# same export settings as the published models). TensorFlow-era checkpoints
# must be converted to JAX first with slippi-ai's
# scripts\convert_tf_checkpoint_to_jax.py.
param([Parameter(Mandatory = $true)][string]$Checkpoint, [string]$Output)
$ErrorActionPreference = 'Continue'  # native tools write to stderr; exit codes are checked
$here = $PSScriptRoot
$venv = Join-Path $here '.export-venv'
$src = Join-Path $here '.slippi-ai-src'
$commit = '5ada33e90c6c87fe83a1fb2d1a8105a96fd7b05b'
if (-not (Test-Path (Join-Path $src 'scripts\export_onnx.py'))) {
    $zip = Join-Path $env:TEMP 'slippi-ai.zip'
    Invoke-WebRequest "https://github.com/vladfi1/slippi-ai/archive/$commit.zip" -OutFile $zip
    Expand-Archive $zip -DestinationPath $here -Force
    Move-Item (Join-Path $here "slippi-ai-$commit") $src -Force
}
$python = Join-Path $venv 'Scripts\python.exe'
if (-not (Test-Path $python)) {
    py -3 -m venv $venv
    & $python -m pip install --upgrade pip
    & $python -m pip install -e "$src[jax,onnx-export]"
    if ($LASTEXITCODE) { throw 'pip install failed' }
}
if (-not $Output) { $Output = [System.IO.Path]::ChangeExtension($Checkpoint, '.onnx') }
& $python (Join-Path $src 'scripts\export_onnx.py') "--checkpoint=$Checkpoint" "--output=$Output"
if ($LASTEXITCODE) { throw 'export failed' }
Write-Host "Wrote $Output. Put it in your models folder (Settings › Your models folder)."
