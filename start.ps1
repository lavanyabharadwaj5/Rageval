# RAG Eval Dashboard - Start All Services
Write-Host "Starting RAG Eval Dashboard..." -ForegroundColor Cyan

# 1. Start PostgreSQL and Redis
Write-Host "`n[1/4] Starting PostgreSQL and Redis..." -ForegroundColor Yellow
docker compose up -d postgres redis
Start-Sleep -Seconds 5

# 2. Start backend API
Write-Host "[2/4] Starting Backend API..." -ForegroundColor Yellow
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd d:\projects\RAG_eval; .\env\Scripts\Activate.ps1; uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000"

Start-Sleep -Seconds 3

# 3. Start eval worker
Write-Host "[3/4] Starting Evaluation Worker..." -ForegroundColor Yellow
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd d:\projects\RAG_eval; .\env\Scripts\Activate.ps1; python -m backend.workers.evaluation_worker"

# 4. Start frontend
Write-Host "[4/4] Starting Frontend..." -ForegroundColor Yellow
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd d:\projects\RAG_eval\frontend; npm run dev"

Write-Host "`nAll services started!" -ForegroundColor Green
Write-Host "  Backend API:  http://localhost:8000/docs" -ForegroundColor White
Write-Host "  Frontend:     http://localhost:5173" -ForegroundColor White
Write-Host "`nTo seed test data: python scripts/seed_data.py" -ForegroundColor Gray
