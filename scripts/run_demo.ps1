# Single-terminal launcher for ResearchLens-AI local demo (FastAPI + Streamlit).
# Usage in VS Code PowerShell terminal:
#   .\scripts\run_demo.ps1
# Press Ctrl+C in the same terminal to stop both servers cleanly.

param(
    [int]$BackendPort = 8000,
    [int]$FrontendPort = 8501,
    [string]$EmbedBackend = "hash"
)

$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot
$AppDir = Join-Path $RepoRoot "research_lens"
$PythonExe = Join-Path $AppDir ".venv\Scripts\python.exe"
$UvicornExe = Join-Path $AppDir ".venv\Scripts\uvicorn.exe"
$StreamlitExe = Join-Path $AppDir ".venv\Scripts\streamlit.exe"

if (-not (Test-Path $PythonExe)) {
    Write-Host "Virtual environment not found at $AppDir\.venv" -ForegroundColor Red
    Write-Host "Run: python -m venv research_lens\.venv; research_lens\.venv\Scripts\pip install -r research_lens\requirements-backend.txt -r research_lens\requirements-frontend.txt"
    exit 1
}

$env:EMBED_BACKEND = $EmbedBackend
$env:API_URL = "http://127.0.0.1:$BackendPort"

Write-Host "[1/3] Starting FastAPI backend on http://127.0.0.1:$BackendPort ..." -ForegroundColor Cyan
$backend = Start-Process `
    -FilePath $UvicornExe `
    -ArgumentList "app.main:app", "--host", "127.0.0.1", "--port", "$BackendPort" `
    -WorkingDirectory $AppDir `
    -NoNewWindow `
    -PassThru

try {
    $ready = $false
    for ($i = 0; $i -lt 30; $i++) {
        if ($backend.HasExited) {
            throw "FastAPI backend exited early (code $($backend.ExitCode)). Check if port $BackendPort is already in use."
        }
        try {
            $resp = Invoke-RestMethod -Uri "http://127.0.0.1:$BackendPort/health" -TimeoutSec 2
            if ($resp.status -eq "ok") {
                $ready = $true
                break
            }
        } catch {
            Start-Sleep -Milliseconds 500
        }
    }
    if (-not $ready) {
        throw "Backend did not become healthy on port $BackendPort within 15 seconds."
    }
    Write-Host "[2/3] Backend is healthy! Starting Streamlit UI on http://127.0.0.1:$FrontendPort ..." -ForegroundColor Green
    Write-Host "[3/3] Opening browser... Press Ctrl+C in this terminal to stop BOTH servers." -ForegroundColor Yellow

    Start-Process "http://127.0.0.1:$FrontendPort"
    Set-Location $AppDir
    & $StreamlitExe run "frontend/streamlit_app.py" --server.address 127.0.0.1 --server.port $FrontendPort --server.headless true
}
finally {
    if ($backend -and -not $backend.HasExited) {
        Write-Host "`nStopping FastAPI backend (PID $($backend.Id))..." -ForegroundColor Cyan
        Stop-Process -Id $backend.Id -Force -ErrorAction SilentlyContinue
    }
    Set-Location $RepoRoot
    Write-Host "Both servers stopped." -ForegroundColor Green
}
