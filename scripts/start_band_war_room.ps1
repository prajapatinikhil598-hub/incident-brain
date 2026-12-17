# Launch Band AI Desktop with IncidentBrain's .env credentials and workspace trust
$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$EnvPath = Join-Path $RepoRoot ".env"

if (Test-Path $EnvPath) {
    Get-Content $EnvPath | ForEach-Object {
        if ($_ -match "^(GEMINI_API_KEY|GEMINI_API_KEY_2|GROQ_API_KEY|BAND_WAR_ROOM_ID)=(.+)$") {
            [Environment]::SetEnvironmentVariable($matches[1], $matches[2], "Process")
        }
    }
}
$env:GEMINI_CLI_TRUST_WORKSPACE = "true"

$BandExe = "D:\CLG Software\Band\band.exe"
$BandDesktopExe = "D:\CLG Software\Band\band-desktop.exe"

if (-not (Test-Path $BandExe)) {
    throw "Band CLI not found at $BandExe"
}

$status = & $BandExe daemon status 2>&1
if ($status -notmatch "not running") {
    Write-Host "Stopping existing Band daemon so fresh .env keys are loaded..."
    & $BandExe daemon stop | Out-Null
    Start-Sleep -Seconds 2
}

Write-Host "Starting Band daemon (jamd) with fresh .env credentials..."
Start-Process -FilePath $BandExe -ArgumentList "daemon", "run" -WindowStyle Hidden
Start-Sleep -Seconds 3

Write-Host "Checking Band preflight..."
& $BandExe preflight

if (Test-Path $BandDesktopExe) {
    Write-Host "Launching Band Desktop..."
    Start-Process -FilePath $BandDesktopExe
}
