@echo off
setlocal
echo ========================================================
echo   FacultyConnect - setup and start (backend + frontend)
echo ========================================================

cd /d %~dp0backend
if not exist venv\Scripts\python.exe (
  echo [1/4] Creating Python virtual environment...
  python -m venv venv || (echo Python 3.10+ is required & pause & exit /b 1)
)
echo [2/4] Installing backend packages...
venv\Scripts\python.exe -m pip install -q -r requirements.txt || (pause & exit /b 1)
echo [3/4] Applying database migrations and seeding users + timetables...
venv\Scripts\python.exe manage.py migrate || (pause & exit /b 1)
venv\Scripts\python.exe manage.py seed_users --demo

cd /d %~dp0frontend
if not exist node_modules (
  echo [4/4] Installing frontend packages...
  call npm install || (echo Node.js 18+ is required & pause & exit /b 1)
)

start "FacultyConnect Backend" cmd /k "cd /d %~dp0backend && venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000"
timeout /t 3 /nobreak >nul
start "FacultyConnect Frontend" cmd /k "cd /d %~dp0frontend && npm run dev"

echo.
echo   Backend API + WebSocket : http://127.0.0.1:8000
echo   Web app (open this)     : http://localhost:3000
echo ========================================================
pause
