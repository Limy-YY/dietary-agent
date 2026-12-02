# start-local.ps1
# One-click local full-stack startup:
#   [0] sync agent/.env + frontend/.env.development to -BackendPort (single source of truth)
#   [1] ensure DB container (diet-agent-db) is up + healthy
#   [2] create diet_backend login account (diet_app group is NOLOGIN, cannot log in)
#   [3] start backend on -BackendPort (default 8000)   (app.main:app)
#   [4] start agent   :8001   (main:app)
#
# Usage (PowerShell, any directory):
#   powershell -NoProfile -ExecutionPolicy Bypass -File start-local.ps1
#   powershell -NoProfile -ExecutionPolicy Bypass -File start-local.ps1 -BackendPort 8010   # 8000 occupied
#   (or double-click start-local.bat, then pass -BackendPort 8010 after it)
#
# ASCII-only on purpose: PowerShell 5.1 misreads UTF-8 (no BOM) Chinese text.

param([int]$BackendPort = 8000)

$ErrorActionPreference = 'Stop'

$repoRoot   = Split-Path -Parent $MyInvocation.MyCommand.Path
$dockerDir  = Join-Path $repoRoot 'docker'
$backendDir = Join-Path $repoRoot 'backend'
$agentDir   = Join-Path $repoRoot 'agent'
$venvPy     = Join-Path $repoRoot '.venv\Scripts\python.exe'
$agentEnv   = Join-Path $agentDir '.env'
$frontEnv   = Join-Path $repoRoot 'frontend\.env.development'

function Step([string]$n, [string]$msg) { Write-Host "`n== [$n] $msg ==" -ForegroundColor Cyan }

function Test-PortListening([int]$port) {
    $conn = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    return [bool]$conn
}

function Test-BackendHealthy([int]$port) {
    try {
        $r = Invoke-RestMethod -Uri "http://127.0.0.1:$port/api/health" -TimeoutSec 3 -ErrorAction Stop
        return ($r.service -eq 'diet-agent-backend')
    } catch { return $false }
}

# Update one KEY=VALUE line in a dotenv file, preserving UTF-8 (no BOM) + Chinese comments.
function Set-EnvValue([string]$Path, [string]$Key, [string]$Value) {
    $utf8 = New-Object System.Text.UTF8Encoding($false)
    $content = [System.IO.File]::ReadAllText($Path, $utf8)
    $pattern = "(?m)^[ \t]*$([regex]::Escape($Key))[ \t]*=[^\r\n]*"
    $replacement = "$Key=$Value"
    if ($content -match $pattern) {
        $content = $content -replace $pattern, $replacement
    } else {
        $content = $content.TrimEnd() + "`r`n" + $replacement + "`r`n"
    }
    [System.IO.File]::WriteAllText($Path, $content, $utf8)
}

# ---------- [0] sync config to -BackendPort ----------
Step '0' "Sync agent/.env + frontend/.env.development to backend port $BackendPort"
Set-EnvValue $agentEnv 'BACKEND_BASE_URL' "http://127.0.0.1:$BackendPort"
Set-EnvValue $frontEnv 'VITE_API_BASE' "http://127.0.0.1:$BackendPort"
Write-Host "  BACKEND_BASE_URL / VITE_API_BASE -> http://127.0.0.1:$BackendPort" -ForegroundColor Green

# ---------- [1] DB ----------
Step '1' 'Ensure DB container is running + healthy'
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Host 'ERROR: docker not found. Install / start Docker Desktop first.' -ForegroundColor Red
    exit 1
}
$running = docker ps --filter 'name=diet-agent-db' --format '{{.Names}}' 2>$null
if ($running -notmatch 'diet-agent-db') {
    Write-Host 'DB container not running -> docker compose up -d --build (first build may take minutes)...'
    Push-Location $dockerDir
    docker compose up -d --build
    Pop-Location
}
$healthy = $false
for ($i = 0; $i -lt 60; $i++) {
    $st = docker inspect --format '{{.State.Health.Status}}' diet-agent-db 2>$null
    if ($st -eq 'healthy') { $healthy = $true; break }
    Start-Sleep -Seconds 2
}
if (-not $healthy) {
    Write-Host 'ERROR: DB not healthy after 120s. Check: docker compose -f docker/docker-compose.yml logs db' -ForegroundColor Red
    exit 1
}
Write-Host 'DB healthy.' -ForegroundColor Green

# ---------- [2] login account ----------
Step '2' 'Create diet_backend login account (grant_backend_login.sql)'
$grant = Join-Path $backendDir 'scripts\grant_backend_login.sql'
docker cp $grant diet-agent-db:/tmp/grant_backend_login.sql
docker exec diet-agent-db psql -U postgres -d diet_agent -f /tmp/grant_backend_login.sql

# ---------- [3] backend ----------
Step '3' "Start backend :$BackendPort"
if (Test-BackendHealthy $BackendPort) {
    Write-Host "backend already healthy on $BackendPort, skip." -ForegroundColor Yellow
} elseif (Test-PortListening $BackendPort) {
    Write-Host "ERROR: port $BackendPort is occupied by another process (not diet-agent-backend)." -ForegroundColor Red
    Write-Host "  Re-run with: start-local.ps1 -BackendPort 8010   (or another free port)" -ForegroundColor Red
    exit 1
} else {
    Start-Process -FilePath $venvPy -ArgumentList '-m','uvicorn','app.main:app','--host','0.0.0.0','--port',"$BackendPort" -WorkingDirectory $backendDir
    Write-Host 'backend window opened.' -ForegroundColor Green
}

# ---------- [4] agent ----------
Step '4' 'Start agent :8001'
if (Test-PortListening 8001) {
    Write-Host 'agent already listening on 8001, skip.' -ForegroundColor Yellow
} else {
    Start-Process -FilePath $venvPy -ArgumentList '-m','uvicorn','main:app','--host','127.0.0.1','--port','8001' -WorkingDirectory $agentDir
    Write-Host 'agent window opened.' -ForegroundColor Green
}

Write-Host "`nAll done. Verify:" -ForegroundColor Green
Write-Host "  backend : http://127.0.0.1:$BackendPort/api/health   (expect status=ok database=ok)"
Write-Host '  agent   : http://127.0.0.1:8001/health        (expect llm=true)'
Write-Host '  frontend: cd frontend; npm run dev  (VITE_API_BASE was synced above to the backend port)'
