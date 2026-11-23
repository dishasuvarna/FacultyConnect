#!/usr/bin/env bash
# One-command setup + launcher for FacultyConnect (macOS / Linux)
set -e
ROOT="$(cd "$(dirname "$0")" && pwd)"

cd "$ROOT/backend"
[ -d venv ] || python3 -m venv venv
./venv/bin/pip install -q -r requirements.txt
./venv/bin/python manage.py migrate
./venv/bin/python manage.py seed_users --demo

cd "$ROOT/frontend"
[ -d node_modules ] || npm install

trap 'kill 0' EXIT
(cd "$ROOT/backend" && ./venv/bin/python manage.py runserver 127.0.0.1:8000) &
sleep 3
(cd "$ROOT/frontend" && npm run dev) &
echo
echo "  Backend API + WebSocket : http://127.0.0.1:8000"
echo "  Web app (open this)     : http://localhost:3000"
wait
