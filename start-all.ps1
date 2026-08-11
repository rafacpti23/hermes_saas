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
