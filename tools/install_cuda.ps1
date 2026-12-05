# Sets up .venv-cuda: slippi-ai with onnxruntime-gpu, for NVIDIA cards (GTX and RTX).
# The launcher's speed test then compares CUDA with Windows ML and the CPU and uses the fastest.
$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent $PSScriptRoot
$log = Join-Path $root 'setup-cuda.log'
"==== CUDA setup $(Get-Date) ====" | Out-File $log -Encoding utf8
function Say($m) { Write-Host $m; $m | Out-File $log -Append -Encoding utf8 }

$smi = Get-Command nvidia-smi -ErrorAction SilentlyContinue
if (-not $smi) { Say 'No NVIDIA GPU (nvidia-smi not found). CUDA needs an NVIDIA card and driver.'; exit 1 }
$q = (& nvidia-smi --query-gpu=name,driver_version,compute_cap --format=csv,noheader | Select-Object -First 1).Split(',') | ForEach-Object { $_.Trim() }
$name, $driver, $cc = $q[0], [double]($q[1].Split('.')[0]), [double]$q[2]
Say "GPU: $name, driver $($q[1]), compute capability $cc"
# onnxruntime-gpu 1.27+ uses CUDA 13: Turing (GTX 16, RTX 20) or newer, driver 580+.
# 1.26 uses CUDA 12: Maxwell/Pascal (GTX 900/1000) too, driver 525+.
if ($cc -ge 7.5 -and $driver -ge 580) { $ort = 'onnxruntime-gpu[cuda,cudnn]' }
elseif ($driver -ge 525) { $ort = 'onnxruntime-gpu[cuda,cudnn]==1.26.0'; Say 'Using CUDA 12 (older card or driver).' }
else { Say "The NVIDIA driver ($($q[1])) is too old for CUDA 12: update it from nvidia.com, then run this again."; exit 1 }

$base = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $base)) { Say 'Start Phillip Launcher.bat first (it sets up Python), then run this.'; exit 1 }
$venv = Join-Path $root '.venv-cuda'
$py = Join-Path $venv 'Scripts\python.exe'
if (Test-Path $venv) { Remove-Item -Recurse -Force $venv }
& $base -m venv $venv *>> $log
Say 'Installing slippi-ai and onnxruntime-gpu with CUDA and cuDNN (about 1.5 GB, a few minutes)...'
& $py -m pip install --upgrade pip *>> $log
& $py -m pip install -r (Join-Path $root 'requirements-cuda.txt') *>> $log
& $py -m pip uninstall -y onnxruntime onnxruntime-gpu *>> $log
& $py -m pip install $ort *>> $log
$check = & $py -c "import onnxruntime as o; o.preload_dlls(); import numpy; print(o.get_available_providers())" 2>&1
$check | Out-File $log -Append -Encoding utf8
if ("$check" -match 'CUDAExecutionProvider') {
    Say 'CUDA support is installed. Restart the launcher: its speed test now includes CUDA.'
    exit 0
}
Say "CUDA did not load: $check"
Say 'See setup-cuda.log. Updating the NVIDIA driver usually fixes this.'
exit 1
