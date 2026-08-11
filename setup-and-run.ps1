# Hermes SaaS - Setup completo + Push to GitHub + Run
# Execute: .\setup-and-run.ps1

$ErrorActionPreference = 'Stop'
$projDir = "C:\Users\pichau\Desktop\hermes_saas"
Set-Location $projDir

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  Hermes SaaS Orchestrator - Setup" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# --- 1. Python venv ---
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "[1/6] Criando virtual environment..." -ForegroundColor Yellow
    python -m venv .venv
    Write-Host "  [OK] venv criado" -ForegroundColor Green
} else {
    Write-Host "[1/6] venv ja existe" -ForegroundColor Yellow
}

# --- 2. Install dependencies ---
Write-Host "[2/6] Instalando dependencias..." -ForegroundColor Yellow
& ".venv\Scripts\python.exe" -m pip install -r requirements.txt --quiet
Write-Host "  [OK] dependencias instaladas" -ForegroundColor Green

# --- 3. Create .env ---
if (-not (Test-Path ".env")) {
    Write-Host "[3/6] Criando .env..." -ForegroundColor Yellow
    @"
# Hermes SaaS Orchestrator - Environment
# Copie este arquivo para .env e preencha os valores

# OmniRoute API
OMNIROUTE_BASE_URL=https://ai.ramelseg.com.br/v1
OMNIROUTE_API_KEY=sk-75a30f81b6d45c52-11fdf8-0c73d8f7

# Default model for new instances
OMNIROUTE_DEFAULT_MODEL=hermes-papi

# Docker image for Hermes Agent
HERMES_IMAGE=nousresearch/hermes-agent:latest

# Master key for orchestrator API (Authorization: Bearer <this>)
MASTER_KEY=sk-orc-troque-isso-por-32-chaves-aleatorios

# Domain settings (for production)
TENANT_DOMAIN_BASE=papi.api.br
TENANT_DOMAIN_PREFIX=agent
"@ | Set-Content -Path ".env" -Encoding UTF8
    Write-Host "  [OK] .env criado - EDITE OS VALORES SE NECESSARIO" -ForegroundColor Green
} else {
    Write-Host "[3/6] .env ja existe" -ForegroundColor Yellow
}

# --- 4. Rename frontend ---
if (Test-Path "example-frontend.html") {
    if (-not (Test-Path "index.html")) {
        Write-Host "[4/6] Renomeando frontend..." -ForegroundColor Yellow
        Copy-Item "example-frontend.html" "index.html"
        Remove-Item "example-frontend.html"
        Write-Host "  [OK] example-frontend.html -> index.html" -ForegroundColor Green
    } else {
        Remove-Item "example-frontend.html"
        Write-Host "[4/6] index.html ja existe, example-frontend.html removido" -ForegroundColor Yellow
    }
} else {
    Write-Host "[4/6] Frontend ja renomeado" -ForegroundColor Yellow
}

# --- 5. Create start-all.ps1 ---
if (-not (Test-Path "start-all.ps1")) {
    Write-Host "[5/6] Criando start-all.ps1..." -ForegroundColor Yellow
    $startScript = @'
# Hermes SaaS - Iniciar Backend + Frontend
Write-Host "=== Hermes SaaS ===" -ForegroundColor Cyan
Start-Process powershell -NoExit -ArgumentList @(
    "-NoProfile", "-Command",
    "Set-Location 'C:\Users\pichau\Desktop\hermes_saas'; & '.venv\Scripts\python.exe' -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --env-file .env"
)
Start-Sleep -Seconds 2
Start-Process powershell -NoExit -ArgumentList @(
    "-NoProfile", "-Command",
    "Set-Location 'C:\Users\pichau\Desktop\hermes_saas'; node server.js"
)
Write-Host "Backend: http://localhost:8000" -ForegroundColor Green
Write-Host "Frontend: http://localhost:3000" -ForegroundColor Green
'@
    Set-Content -Path "start-all.ps1" -Value $startScript -Encoding UTF8
    Write-Host "  [OK] start-all.ps1 criado" -ForegroundColor Green
} else {
    Write-Host "[5/6] start-all.ps1 ja existe" -ForegroundColor Yellow
}

# --- 6. Git commit + push ---
Write-Host "[6/6] Git commit + push..." -ForegroundColor Yellow
git add .
$changes = git status --porcelain
if ($changes) {
    git commit -m "feat: dev experience - index.html, start-all.ps1, server.js routing fix"
    git push origin main
    Write-Host "  [OK] Push para GitHub realizado" -ForegroundColor Green
} else {
    Write-Host "  [SKIP] Nenhuma mudanca para commitar" -ForegroundColor Yellow
}

Write-Host ""
Write-Host "========================================" -ForegroundColor Green
Write-Host "  Setup completo!" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Green
Write-Host ""
Write-Host "Para iniciar:" -ForegroundColor Cyan
Write-Host "  .\start-all.ps1" -ForegroundColor White
Write-Host ""
Write-Host "Ou manualmente:" -ForegroundColor Cyan
Write-Host "  Backend:  .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --env-file .env" -ForegroundColor White
Write-Host "  Frontend: node server.js" -ForegroundColor White
Write-Host ""
