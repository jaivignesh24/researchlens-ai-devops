# Single-terminal launcher for ResearchLens-AI college demo.
# Usage in VS Code PowerShell terminal:
#   .\scripts\run_demo.ps1
# Opens (once both servers report healthy):
#   1. Live ResearchLens-AI Streamlit UI (http://127.0.0.1:8501)
#   2. GitHub Repository (https://github.com/jaivignesh24/researchlens-ai-devops)
#   3. Green GitHub Actions CI/CD Graph (latest passing main run)
# Press Ctrl+C in this terminal to stop both local servers cleanly.

param(
    [int]$BackendPort = 8000,
    [int]$FrontendPort = 8501,
    [string]$EmbedBackend = "hash",
    [switch]$Offline
)

$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot
$AppDir = Join-Path $RepoRoot "research_lens"
$PythonExe = Join-Path $AppDir ".venv\Scripts\python.exe"
$UvicornExe = Join-Path $AppDir ".venv\Scripts\uvicorn.exe"
$StreamlitExe = Join-Path $AppDir ".venv\Scripts\streamlit.exe"
$GitHubRepoUrl = "https://github.com/jaivignesh24/researchlens-ai-devops"
$GitHubActionsUrl = "https://github.com/jaivignesh24/researchlens-ai-devops/actions/runs/51926734015"

if (-not (Test-Path $PythonExe)) {
    Write-Host "Virtual environment not found at $AppDir\.venv" -ForegroundColor Red
    Write-Host "Run: python -m venv research_lens\.venv; research_lens\.venv\Scripts\pip install -r research_lens\requirements-backend.txt -r research_lens\requirements-frontend.txt"
    exit 1
}

$env:EMBED_BACKEND = $EmbedBackend
$env:API_URL = "http://127.0.0.1:$BackendPort"
$backend = $null
$frontend = $null

function Wait-Endpoint([string]$Url, [System.Diagnostics.Process]$Proc, [string]$Label) {
    for ($i = 0; $i -lt 40; $i++) {
        if ($Proc.HasExited) {
            throw "$Label exited early (code $($Proc.ExitCode)). Check if the port is already in use."
        }
        try {
            $r = Invoke-WebRequest -Uri $Url -TimeoutSec 2 -UseBasicParsing
            if ($r.StatusCode -eq 200) {
                return $r.Content
            }
        } catch {
            Start-Sleep -Milliseconds 500
        }
    }
    throw "$Label did not respond at $Url within 20 seconds."
}

try {
    Write-Host "[1/4] Starting FastAPI backend on http://127.0.0.1:$BackendPort ..." -ForegroundColor Cyan
    $backend = Start-Process `
        -FilePath $UvicornExe `
        -ArgumentList "app.main:app", "--host", "127.0.0.1", "--port", "$BackendPort" `
        -WorkingDirectory $AppDir `
        -NoNewWindow `
        -PassThru
    $healthRaw = Wait-Endpoint -Url "http://127.0.0.1:$BackendPort/health" -Proc $backend -Label "FastAPI backend"
    $health = $healthRaw | ConvertFrom-Json
    Write-Host "      Backend healthy! (v$($health.version), mode=$($health.llm_mode), embeddings=$($health.embedding_backend))" -ForegroundColor Green

    Write-Host "[2/4] Starting Streamlit UI on http://127.0.0.1:$FrontendPort ..." -ForegroundColor Cyan
    $frontend = Start-Process `
        -FilePath $StreamlitExe `
        -ArgumentList "run", "frontend/streamlit_app.py", "--server.address", "127.0.0.1", "--server.port", "$FrontendPort", "--server.headless", "true" `
        -WorkingDirectory $AppDir `
        -NoNewWindow `
        -PassThru
    Wait-Endpoint -Url "http://127.0.0.1:$FrontendPort/_stcore/health" -Proc $frontend -Label "Streamlit frontend" | Out-Null
    Write-Host "      Streamlit UI healthy!" -ForegroundColor Green

    Write-Host "[3/4] Opening all demo browser tabs:" -ForegroundColor Yellow
    Write-Host "      - Web App (Streamlit): http://127.0.0.1:$FrontendPort" -ForegroundColor White
    Write-Host "      - API Docs (FastAPI):  http://127.0.0.1:$BackendPort/docs" -ForegroundColor White
    if (-not $Offline) {
        Write-Host "      - GitHub Repo:         $GitHubRepoUrl" -ForegroundColor White
        Write-Host "      - CI/CD Pipeline:      $GitHubActionsUrl" -ForegroundColor White
        Start-Process $GitHubActionsUrl
        Start-Process $GitHubRepoUrl
    }
    Start-Process "http://127.0.0.1:$FrontendPort"

    Write-Host "[4/4] Demo is LIVE! Press Ctrl+C here to stop BOTH servers." -ForegroundColor Green
    while (-not $backend.HasExited -and -not $frontend.HasExited) {
        Start-Sleep -Seconds 1
    }
}
finally {
    if ($frontend -and -not $frontend.HasExited) {
        Write-Host "`nStopping Streamlit UI (PID $($frontend.Id))..." -ForegroundColor Cyan
        Stop-Process -Id $frontend.Id -Force -ErrorAction SilentlyContinue
    }
    if ($backend -and -not $backend.HasExited) {
        Write-Host "Stopping FastAPI backend (PID $($backend.Id))..." -ForegroundColor Cyan
        Stop-Process -Id $backend.Id -Force -ErrorAction SilentlyContinue
    }
    Set-Location $RepoRoot
    Write-Host "Both servers stopped cleanly." -ForegroundColor Green
}
