# Installs Microsoft's Windows App SDK Runtime 2.3, which Windows ML needs to
# run the bot on the GPU (TensorRT-RTX on NVIDIA RTX cards, Windows 11 24H2+).
# Same file, version and sha256 check as vladfi1's own slippi-ai installer
# (packaging/slippi_ai.iss). Without it the bot runs on the CPU.
$ErrorActionPreference = 'Continue'
$version = [version]'2.3.1.0'
$url = 'https://aka.ms/windowsappsdk/2.3/2.3.1/windowsappruntimeinstall-x64.exe'
$sha256 = '4011748ddf472b7e856d909fdfb4e9b19c3d23fcd8121039ac91f99d5ffa65db'

function Has($name) {
    @(Get-AppxPackage $name | Where-Object { $_.Architecture -eq 'X64' -and [version]$_.Version -ge $version }).Count -gt 0
}
if ((Has 'MicrosoftCorporationII.WinAppRuntime.Main.2') -and (Has 'Microsoft.WindowsAppRuntime.2')) {
    Write-Host "The Windows App SDK Runtime $version is already installed."
    exit 0
}
$file = Join-Path $env:TEMP 'windowsappruntimeinstall-x64.exe'
Write-Host "Downloading the Windows App SDK Runtime $version from Microsoft (about 113 MB)..."
try {
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    Invoke-WebRequest $url -OutFile $file -UseBasicParsing
} catch {
    Write-Host "Download failed: $_"
    exit 1
}
$got = (Get-FileHash $file -Algorithm SHA256).Hash.ToLower()
if ($got -ne $sha256) {
    Write-Host "The download doesn't match the expected file (sha256 $got). Not installing it."
    Remove-Item $file -ErrorAction SilentlyContinue
    exit 1
}
Write-Host 'Installing...'
$p = Start-Process -FilePath $file -ArgumentList '--quiet' -Wait -PassThru
Remove-Item $file -ErrorAction SilentlyContinue
if ($p.ExitCode -ne 0) {
    Write-Host "The installer exited with code $($p.ExitCode)."
    exit 1
}
Write-Host 'Done. Start the launcher again: the bot now runs on the GPU if this PC has one Windows ML supports.'
