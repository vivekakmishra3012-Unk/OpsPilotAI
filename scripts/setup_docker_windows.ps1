# Run this script in an ADMINISTRATOR PowerShell window on Windows 11.
# It installs WSL2 (without launching a distro) and Docker Desktop via winget.
# A Windows reboot is typically required after WSL2/Docker Desktop installation.

$ErrorActionPreference = "Stop"

$isAdmin = ([Security.Principal.WindowsPrincipal] [Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator
)
if (-not $isAdmin) {
    Write-Host "ERROR: Please re-run this script in PowerShell opened as Administrator." -ForegroundColor Red
    exit 1
}

Write-Host "[1/2] Installing WSL2 (no default distro required for Docker Desktop)..." -ForegroundColor Cyan
wsl.exe --install --no-distribution

Write-Host "[2/2] Installing Docker Desktop via winget..." -ForegroundColor Cyan
winget install -e --id Docker.DockerDesktop --accept-source-agreements --accept-package-agreements

Write-Host ""
Write-Host "DONE. Please REBOOT Windows now if prompted, then:" -ForegroundColor Green
Write-Host "  1. Open Docker Desktop once and accept the license prompt."
Write-Host "  2. In this repo folder, run: docker compose up -d"
Write-Host "  3. Then run: cd backend; .venv\Scripts\alembic.exe upgrade head"
Write-Host "  4. Then run: backend\.venv\Scripts\python.exe scripts\seed_demo.py"
