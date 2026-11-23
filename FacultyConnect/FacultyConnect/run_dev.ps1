# One-command setup + launcher for FacultyConnect (Windows PowerShell)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot

Write-Host "FacultyConnect - setup and start" -ForegroundColor Cyan

Set-Location "$root\backend"
if (-not (Test-Path 'venv\Scripts\python.exe')) {
    Write-Host '[1/4] Creating virtual environment...'
    python -m venv venv
}
Write-Host '[2/4] Installing backend packages...'
& .\venv\Scripts\python.exe -m pip install -q -r requirements.txt
Write-Host '[3/4] Migrating database and seeding users + timetables...'
& .\venv\Scripts\python.exe manage.py migrate
& .\venv\Scripts\python.exe manage.py seed_users --demo

Set-Location "$root\frontend"
if (-not (Test-Path 'node_modules')) {
    Write-Host '[4/4] Installing frontend packages...'
    npm install
}

Start-Process powershell -ArgumentList '-NoExit', '-Command', "Set-Location '$root\backend'; .\venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000"
Start-Sleep -Seconds 3
Start-Process powershell -ArgumentList '-NoExit', '-Command', "Set-Location '$root\frontend'; npm run dev"

Write-Host ''
Write-Host '  Backend API + WebSocket : http://127.0.0.1:8000' -ForegroundColor Yellow
Write-Host '  Web app (open this)     : http://localhost:3000' -ForegroundColor Yellow
