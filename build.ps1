# Build standalone Windows MetzRemote.exe using PyInstaller
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Test-Path "ui\metz_remote.ico")) {
    python scripts\gen_icon.py
}

python -m PyInstaller --noconfirm --clean MetzRemote.spec

if (Test-Path "config.json") {
    Copy-Item "config.json" "dist\MetzRemote\config.json" -Force
}

Write-Host "`nBuild succeeded: dist\MetzRemote\MetzRemote.exe" -ForegroundColor Green
