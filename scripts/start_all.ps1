# Conflict-free full-stack launcher for IncidentBrain + Band.ai War Room
$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot

Write-Host "1. Freeing ports 8000 and 3000 if already in use..."
Get-NetTCPConnection -LocalPort 8000, 3000 -State Listen -ErrorAction SilentlyContinue |
    Select-Object -ExpandProperty OwningProcess -Unique |
    ForEach-Object { Stop-Process -Id $_ -Force -ErrorAction SilentlyContinue }

Write-Host "2. Starting Docker postgres & hindsight (fresh .env)..."
Push-Location $RepoRoot
try {
    docker compose up -d postgres
    docker compose up -d --force-recreate hindsight
} finally {
    Pop-Location
}

Write-Host "3. Launching Backend (:8000) and Frontend (:3000)..."
$BackendDir = Join-Path $RepoRoot "backend"
$FrontendDir = Join-Path $RepoRoot "frontend"

Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$BackendDir'; uv sync; uv run uvicorn app.main:app --host 0.0.0.0 --port 8000" -WindowStyle Minimized
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$FrontendDir'; npm run dev" -WindowStyle Minimized

Write-Host "4. Restarting Band daemon with fresh .env & launching Band Desktop..."
& (Join-Path $PSScriptRoot "start_band_war_room.ps1")

Write-Host "Done! Open http://localhost:3000 (Left) and Band Desktop (Right)."
