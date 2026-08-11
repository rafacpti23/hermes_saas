# Script para aplicar atualizacoes faltantes e fazer push
# Execute: .\apply-updates.ps1

$ErrorActionPreference = 'Stop'
Set-Location "C:\Users\pichau\Desktop\hermes_saas"

Write-Host "=== Aplicando atualizacoes ===" -ForegroundColor Cyan

# 1. Renomear example-frontend.html para index.html
if (Test-Path "example-frontend.html") {
    if (-not (Test-Path "index.html")) {
        Copy-Item "example-frontend.html" "index.html"
        Write-Host "[OK] example-frontend.html copiado para index.html" -ForegroundColor Green
    } else {
        Write-Host "[SKIP] index.html ja existe" -ForegroundColor Yellow
    }
}

# 2. Deletar example-frontend.html
if (Test-Path "example-frontend.html") {
    Remove-Item "example-frontend.html"
    Write-Host "[OK] example-frontend.html removido" -ForegroundColor Green
}

# 3. Criar start-all.ps1
$startScript = @'
# Hermes SaaS - Iniciar Backend + Frontend
# Execute: .\start-all.ps1

Write-Host "=== Hermes SaaS ===" -ForegroundColor Cyan
Write-Host "Iniciando backend (porta 8000)..." -ForegroundColor Yellow

Start-Process powershell -NoExit -ArgumentList @(
    "-NoProfile",
    "-Command",
    "Set-Location 'C:\Users\pichau\Desktop\hermes_saas'; & '.venv\Scripts\python.exe' -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --env-file .env"
)

Start-Sleep -Seconds 2

Write-Host "Iniciando frontend (porta 3000)..." -ForegroundColor Yellow

Start-Process powershell -NoExit -ArgumentList @(
    "-NoProfile",
    "-Command",
    "Set-Location 'C:\Users\pichau\Desktop\hermes_saas'; node server.js"
)

Write-Host ""
Write-Host "Backend: http://localhost:8000" -ForegroundColor Green
Write-Host "Frontend: http://localhost:3000" -ForegroundColor Green
Write-Host "Dashboard: http://localhost:3000/" -ForegroundColor Green
Write-Host ""
'@

Set-Content -Path "start-all.ps1" -Value $startScript -Encoding UTF8
Write-Host "[OK] start-all.ps1 criado" -ForegroundColor Green

# 4. Git operations
Write-Host ""
Write-Host "=== Git ===" -ForegroundColor Cyan

git add index.html start-all.ps1 server.js
git add -u  # also track deletions

$changes = git status --porcelain
if ($changes) {
    git commit -m "feat: dev experience improvements - rename to index.html, add start-all.ps1, fix server.js routing"
    Write-Host "[OK] Commit realizado" -ForegroundColor Green
    
    git push origin main
    Write-Host "[OK] Push para GitHub realizado" -ForegroundColor Green
} else {
    Write-Host "[SKIP] Nenhuma mudanca para commitar" -ForegroundColor Yellow
}

Write-Host ""
Write-Host "=== Pronto! ===" -ForegroundColor Green
Write-Host "Git log:" -ForegroundColor Cyan
git log --oneline -5
