Set-Location "C:\Users\Kohno\Desktop\meme_app"

Write-Host "[1/3] Завантажуємо оновлення з GitHub..." -ForegroundColor Cyan
git pull origin main

Write-Host "[2/3] Зупиняємо старі процеси Python..." -ForegroundColor Cyan
Get-Process -Name python, py -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue

Write-Host "[3/3] Запускаємо додаток..." -ForegroundColor Green
py -m uvicorn main:app --host 127.0.0.1 --port 8000
