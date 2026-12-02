# restart-local.ps1
# One-click RESTART of backend (on -BackendPort) and agent (:8001).
#   [0] sync agent/.env + frontend/.env.development to -BackendPort
#   [1] auto-find & kill whatever process listens on -BackendPort / 8001
#   [2] start backend   on -BackendPort  (app.main:app)
#   [3] start agent     :8001  (main:app)
# DB is NOT touched here (assumed still running).
#
# Usage (PowerShell, any directory):
#   powershell -NoProfile -ExecutionPolicy Bypass -File restart-local.ps1
#   powershell -NoProfile -ExecutionPolicy Bypass -File restart-local.ps1 -BackendPort 8010
#   (or double-click restart-local.bat, then pass -BackendPort 8010 after it)
#
# ASCII-only on purpose: PowerShell 5.1 misreads UTF-8 (no BOM) Chinese text.

param([int]$BackendPort = 8000)

$ErrorActionPreference = 'Stop'

$repoRoot   = Split-Path -Parent $MyInvocation.MyCommand.Path
$backendDir = Join-Path $repoRoot 'backend'
$agentDir   = Join-Path $repoRoot 'agent'
$venvPy     = Join-Path $repoRoot '.venv\Scripts\python.exe'
$agentEnv   = Join-Path $agentDir '.env'
$frontEnv   = Join-Path $repoRoot 'frontend\.env.development'

function Step([string]$n, [string]$msg) { Write-Host "`n== [$n] $msg ==" -ForegroundColor Cyan }

function Stop-Port([int]$port) {
    $conns = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    if (-not $conns) {
        Write-Host "  port $port : nothing listening (already stopped)" -ForegroundColor Yellow
        return
    }
    # one port may have several PIDs (IPv4 + IPv6); dedupe and kill each.
    $pids = $conns.OwningProcess | Sort-Object -Unique
    foreach ($procId in $pids) {
        Write-Host "  port $port : killing PID $procId ..." -ForegroundColor Yellow
        Stop-Process -Id $procId -Force -ErrorAction SilentlyContinue
    }
    Start-Sleep -Milliseconds 800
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

# ---------- [1] stop old backend / agent ----------
Step '1' "Stop old backend(:$BackendPort) and agent(:8001) if running"
Stop-Port $BackendPort
Stop-Port 8001

# ---------- [2] start backend ----------
Step '2' "Start backend :$BackendPort"
Start-Process -FilePath $venvPy -ArgumentList '-m','uvicorn','app.main:app','--host','0.0.0.0','--port',"$BackendPort" -WorkingDirectory $backendDir
Write-Host '  backend window opened.' -ForegroundColor Green

# ---------- [3] start agent ----------
Step '3' 'Start agent :8001'
Start-Process -FilePath $venvPy -ArgumentList '-m','uvicorn','main:app','--host','127.0.0.1','--port','8001' -WorkingDirectory $agentDir
Write-Host '  agent window opened.' -ForegroundColor Green

Write-Host "`nRestarted. Verify (a few seconds for startup):" -ForegroundColor Green
Write-Host "  backend : http://127.0.0.1:$BackendPort/api/health   (expect status=ok database=ok)"
Write-Host '  agent   : http://127.0.0.1:8001/health        (expect llm=true)'
