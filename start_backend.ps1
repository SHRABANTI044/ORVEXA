#!/usr/bin/env pwsh
# ORVEXA Backend Startup Script
# Starts the FastAPI backend with your local Gemini configuration

Write-Host "=== ORVEXA Backend Startup ===" -ForegroundColor Cyan
Write-Host ""

# Check if .env exists
if (-not (Test-Path ".env")) {
    Write-Host "❌ Error: .env file not found!" -ForegroundColor Red
    Write-Host "Please create .env from .env.example and configure your API keys." -ForegroundColor Yellow
    exit 1
}

# Verify configuration
Write-Host "📋 Checking configuration..." -ForegroundColor Yellow
$config = python -c "from orvexa.config import get_settings; s = get_settings(); import json; print(json.dumps({'base_url': s.resolved_llm_base_url(), 'has_key': s.has_llm_key(), 'analyst': s.resolved_analyst_model(), 'chair': s.resolved_chair_model(), 'alpha': s.has_alpha_vantage_key(), 'missing': s.missing_llm_env_vars()}))" | ConvertFrom-Json

if ($config.missing.Count -gt 0) {
    Write-Host "❌ Missing required configuration:" -ForegroundColor Red
    $config.missing | ForEach-Object { Write-Host "  - $_" -ForegroundColor Red }
    exit 1
}

Write-Host "✓ LLM Base URL: $($config.base_url)" -ForegroundColor Green
Write-Host "✓ LLM API Key: Configured" -ForegroundColor Green
Write-Host "✓ Analyst Model: $($config.analyst)" -ForegroundColor Green
Write-Host "✓ Chair Model: $($config.chair)" -ForegroundColor Green
Write-Host "✓ Alpha Vantage: $(if ($config.alpha) { 'Configured' } else { 'Not configured (optional)' })" -ForegroundColor $(if ($config.alpha) { 'Green' } else { 'Yellow' })
Write-Host ""

# Check if backend is already running
$existing = Get-Process | Where-Object { $_.ProcessName -eq "python" -and $_.Path -like "*Veritas-main*" }
if ($existing) {
    Write-Host "⚠ Backend server appears to be already running (PID: $($existing.Id))" -ForegroundColor Yellow
    $response = Read-Host "Stop existing server and restart? (y/N)"
    if ($response -eq 'y' -or $response -eq 'Y') {
        Stop-Process -Id $existing.Id -Force
        Start-Sleep -Seconds 2
        Write-Host "✓ Stopped existing server" -ForegroundColor Green
    } else {
        Write-Host "Keeping existing server running." -ForegroundColor Yellow
        exit 0
    }
}

# Start the backend
Write-Host ""
Write-Host "🚀 Starting ORVEXA backend server..." -ForegroundColor Cyan
Write-Host "   Backend API: http://127.0.0.1:8080/api/" -ForegroundColor Gray
Write-Host "   Health Check: http://127.0.0.1:8080/api/health" -ForegroundColor Gray
Write-Host "   Dashboard: http://127.0.0.1:8080/dashboard" -ForegroundColor Gray
Write-Host ""
Write-Host "Press Ctrl+C to stop the server" -ForegroundColor Yellow
Write-Host ""

# Try uv first, fall back to python
if (Get-Command uv -ErrorAction SilentlyContinue) {
    uv run uvicorn orvexa.api.app:app --host 127.0.0.1 --port 8080
} else {
    python -m uvicorn orvexa.api.app:app --host 127.0.0.1 --port 8080
}
