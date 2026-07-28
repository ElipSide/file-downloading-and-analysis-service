# Запуск сервиса на Windows (PowerShell).
# Создаёт venv при первом запуске, ставит зависимости и поднимает сервер.
# Порт можно задать: ./run.ps1 -Port 8010

param([int]$Port = 8000)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Test-Path ".venv")) {
    Write-Host "Создаю виртуальное окружение..." -ForegroundColor Cyan
    python -m venv .venv
}

& .\.venv\Scripts\python.exe -m pip install --quiet --upgrade pip
& .\.venv\Scripts\python.exe -m pip install --quiet -r requirements.txt

Write-Host "Сервис доступен на http://127.0.0.1:$Port" -ForegroundColor Green
& .\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port $Port
