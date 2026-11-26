# FacultyConnect

Real-Time Faculty Availability, Appointment and Queue Management System.

```
FacultyConnect/
├── backend/    Django 5 + Channels (ASGI/Daphne) + DRF + SimpleJWT
├── frontend/   React 18 + Vite SPA (Modern Component Architecture)
├── run_dev.bat Windows launcher (starts backend + frontend in separate terminals)
└── run_dev.ps1 PowerShell launcher
```

## Quick Start

Requirements: **Python 3.10+** and **Node.js 18+**.

### Option A – one command (sets everything up and starts both servers)

| OS | Command |
|---|---|
| Windows (CMD) | `run_dev.bat` |
| Windows (PowerShell) | `.\run_dev.ps1` |
| macOS / Linux | `./run_dev.sh` |

Then open **http://localhost:3000**.

### Option B – manual steps

**Terminal 1 – backend (Django + Channels/Daphne)**
```bash
cd backend
python -m venv venv
venv\Scripts\activate            # macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_users --demo # 29 faculty, 65 students, admin, timetables, demo data
python manage.py runserver 127.0.0.1:8000
python manage.py test              # optional: run the automated tests
```

**Terminal 2 – frontend (React + Vite)**
```bash
cd frontend
npm install
npm run dev                        # http://localhost:3000 (proxies /api and /ws to :8000)
npm run build                      # production build into frontend/dist
```

The Vite dev server proxies `/api` and `/ws` to the backend, so no CORS or URL setup is needed.
To use a backend hosted elsewhere, create `frontend/.env` with
`VITE_API_BASE=https://host/api` and `VITE_WS_BASE=wss://host/ws/events/`.

Everything is configured through optional environment variables (see `backend/.env.example`).
Defaults work out of the box for local development (SQLite, DEBUG on, CORS open).
With `DJANGO_DEBUG=False` you **must** set `DJANGO_SECRET_KEY`, and should set
`DJANGO_ALLOWED_HOSTS` and `CORS_ALLOWED_ORIGINS`. Set `DB_ENGINE=postgres` for PostgreSQL.

## Login Credentials

| Role | Username / ID | Password | Notes |
|---|---|---|---|
| **Faculty** | VTU ID (e.g. `4CBCS0003227`, `4NMIS0015827`) | 12-digit Aadhaar number | 29 CSE faculty seeded from department schedule |
| **Student** | USN (e.g. `4CB24CS001`) | 12-digit Aadhaar number | 65 CSE students seeded (Sem 1–8) |
| **Admin** | `ADM2026` | `987654321012` | Full administration, directory management, analytics |

*Note: Aadhaar numbers can be entered with or without spaces (e.g. `1602 7866 0114` or `160278660114`).*

---

## System Architecture & Implemented Features

### 1. Faculty Timetable & Calendar Integration (`/api/timetable/`)
- **Weekly Schedule Model**: `TimetableEntry` with classes, labs, meetings, and student consultation hours.
- **Calendar-style UI**: Interactive weekly schedule view with colored blocks (Class = Blue, Meeting = Orange, Consultation = Green).
- **Double Booking & Overlap Protection**: Prevents students from booking during teaching hours or overlapping existing visits.
- **Alternative Free Slot Suggestions**: Automatically generates and suggests alternative bookable slots when a chosen time is unavailable.

### 2. Intelligent Real-Time Queue (`/api/appointments/`)
- **Unique Tokens**: Cryptographically secure 6-character tokens (`Appointment.token`) and QR pass generation.
- **Digital Queue Workflow**:
  - `Check-in`: Student check-in via button or 6-char token scan.
  - `Call Next`: Faculty calls the next student, advancing them to `SERVING` (Position 1).
  - `Skip & No-Show`: First skip moves to back of queue; second skip marks `NO_SHOW`.
  - `Turn Approaching Alert`: Real-time notification when a student moves to within 2 spots of the front.

### 3. AI-Based Waiting-Time Prediction
- **Feature Extraction**: Number of students ahead, faculty-specific historical average duration, Bayesian shrinkage with department benchmark, time-of-day traffic multipliers, active consultation elapsed time, and historical skip rates.
- **Live Output**: Estimated waiting times (`estimated_wait_minutes`, `estimated_wait_text`) delivered via REST and WebSocket events.
- **Dashboard Badge**: Students see live estimated wait times (e.g. `~14 mins (11–18 mins)`).

### 4. Persistent Notification System (`/api/notifications/`)
- **Persistent Model**: In-app notifications stored in database with categories (`STATUS_CHANGE`, `TURN_APPROACHING`, `TURN_CALLED`, `QUEUE_UPDATE`).
- **Real-Time Push**: Instant delivery over WebSockets with live unread badge count in UI.
- **Email Delivery**: Asynchronous email delivery with automatic retry mechanism and duplicate prevention.
- **Preferences**: User-configurable email and in-app alert toggles (`/api/notifications/preferences/`).

### 5. Security & Reliability
- **Rate Limiting**: Configured DRF throttles (`AnonRateThrottle`, `UserRateThrottle`).
- **Database Locks**: Row-level locking (`select_for_update`) during appointment booking and queue mutations.
- **Automated Backup**: `python manage.py backup_db` creates timestamped backups in `backend/backups/`.
- **Structured Logging**: Timed console and file logs.

### 6. Mobile Responsiveness & PWA
- Touch-friendly navigation with responsive top bar and sticky bottom nav.
- Single-day filter toggles for timetable on small screens.
- Web app manifest (`manifest.json`) and Service Worker (`sw.js`) for mobile browser installation.

### 7. Analytics & Feedback
- **Admin Analytics** (`/api/appointments/analytics/`): Consultation volume, outcome breakdown, peak consultation hours bar chart, faculty workload leaderboard, average student ratings.
- **Post-Consultation Feedback** (`/api/appointments/<id>/feedback/`): 5-star rating and comment submission.

## API

All endpoints except register/login need `Authorization: Bearer <access token>`.

### Accounts — `/api/accounts/`
| Method | Path | Notes |
|---|---|---|
| POST | `register/` | `username, password, role (STUDENT\|FACULTY), department (required for faculty), ...` |
| POST | `login/` | returns `access` + `refresh` |
| POST | `token/refresh/` | |
| GET/PATCH | `profile/` | role & username are read-only; no password field |
| POST | `password/change/` | `old_password, new_password` |
| GET | `faculty/` | `?department=`, `?search=`; includes `availability_status` / `availability_message` |

### Availability — `/api/availability/`
| Method | Path | Notes |
|---|---|---|
| GET | `/` | all faculty; `?department=`, `?status=AVAILABLE`, `?since=<ISO datetime>` |
| GET | `<faculty_id>/` | one faculty member |
| GET/PATCH | `me/` | **faculty only**; `status` (AVAILABLE, IN_CLASS, IN_MEETING, BUSY, OFFLINE), `message` |

A record is created automatically for every faculty member (default `OFFLINE`).

### Appointments — `/api/appointments/`
| Method | Path | Notes |
|---|---|---|
| GET | `/` | scoped by role; `?status=`, `?faculty=<id>`, `?since=<ISO datetime>` |
| POST | `/` | students only: `faculty, requested_time (future), reason` |
| GET | `<id>/` | only people involved (others get 404) |
| PATCH | `<id>/` | faculty/admin: `{"status": ...}`; student: `reason` / `requested_time` while PENDING |
| DELETE | `<id>/` | student cancels own active appointment; admin deletes any; faculty cannot |
| GET | `queue/` | faculty: own full queue |
| GET | `queue/<faculty_id>/` | faculty/admin: full queue; student: `queue_length` + own `my_position` |

**Status flow:** `PENDING → APPROVED | REJECTED`, `APPROVED → COMPLETED | REJECTED`. Anything else is a 400.

**Queue:** PENDING and APPROVED appointments are numbered 1..n per faculty, first come first served.
Positions are recomputed automatically on create, status change and cancel; finished
(REJECTED/COMPLETED) appointments have position `0`.

## Real-Time Events (Django Channels & WebSockets)

FacultyConnect uses **Django Channels** and **WebSockets** for push-based, real-time event delivery powered by **Daphne**.

### WebSocket Endpoint: `/ws/events/?token=<access_token>`

Clients connect using their SimpleJWT access token either via query string (`?token=...`) or `Authorization: Bearer <token>` header.

#### Real-Time Event Types:
- `availability_updated`: Broadcast to all connected users when any faculty member updates their availability status or note.
- `appointment_created`: Sent to student, faculty, and admins immediately when a visit is booked.
- `appointment_updated`: Sent when an appointment status changes (`APPROVED`, `REJECTED`, `COMPLETED`) or is edited.
- `appointment_deleted`: Sent when a visit is cancelled by a student or deleted by an admin.
- `queue_updated`: Broadcasts the faculty member's updated queue length.
- `my_queue_position_updated`: Directly notifies students when their position in the queue advances (e.g. "You are next in line!").

### Channel Layer Configuration
- **Local development (default):** Zero setup required. Uses Django Channels' built-in `InMemoryChannelLayer`.
- **Production / Multi-worker:** Set environment variable `REDIS_URL` or `CHANNEL_LAYER_REDIS_URL` (e.g. `redis://localhost:6379/0`) to enable `channels-redis`.

### Resilient Polling Fallback
The REST API continues to support `?since=<ISO 8601>` filtering for availability and appointments:
```
GET /api/availability/?since=2026-11-13T10:30:00Z
```
The frontend automatically uses WebSockets for instant updates while maintaining a relaxed polling fallback if disconnected.


## Logins (created by `seed_users`)

| Role | ID | Password |
|---|---|---|
| Student | USN from `seed_data/students.xlsx` (e.g. `4CB24CS001`) | Aadhaar number from the sheet (spaces allowed) |
| Faculty | Random ID `FAC####` (list in `Login_IDs.xlsx`) | Aadhaar number from the sheet |
| Admin | Random ID `ADM####` | Random 12-digit number printed by the command |

* `python manage.py seed_users --demo` also adds sample availability statuses and appointments so the screens are not empty. Leave `--demo` off for a clean start.
* The command is safe to re-run: IDs are generated from a fixed seed and nothing is duplicated. `--reset-passwords` puts accounts back to their Aadhaar password.
* Aadhaar numbers are stored only as hashed passwords. `backend/seed_data/*.xlsx` is in `.gitignore`; keep it out of git.
* Users can change their password in **Profile**. The login screen accepts the new password the same way.

## Run the frontend

```bash
cd frontend
python -m http.server 5500      # then open http://127.0.0.1:5500
```

The API address is in `frontend/js/config.js` (`API_BASE`, default `http://127.0.0.1:8000/api`).
Live pages poll every 8 seconds using `?since=` for availability.

| Role | Screens |
|---|---|
| Student | Faculty board (live door signs, filters, book a visit), My tokens (queue place, edit, cancel, history), Profile |
| Faculty | My desk (set status and note, live queue with approve / reject / mark done), All requests, Profile |
| Admin | Overview (lamp wall, longest queues, activity), Faculty directory with queue view, All appointments (decide or delete), Profile |


## Intelligent request prioritization (optional AI)

The existing appointment, queue, timetable, availability, authentication, and notification modules remain in place. A separate `request_intelligence` Django app adds `/api/requests/` and the student/faculty request panel.

Run the new migration with `python manage.py migrate`.

Optional environment variables in `backend/.env.example` enable OpenAI-compatible chat extraction, semantic embeddings, and Whisper transcription. Without an API key, submissions are still persisted and receive deterministic fallback scores. AI work for non-emergency requests runs after the initial save/response. Similar-issue grouping is enabled when embeddings are available; it never merges individual student requests. `FacultyExpertise` records are managed in Django admin and contain subjects, courses, keywords, and a workload cap. Faculty can be configured in `EmergencyContact`; `CAMPUS_EMERGENCY_WEBHOOK` is an optional independent responder endpoint.

The student interface provides Kannada/English browser dictation with editable text and always displays the India emergency number 112 for immediate danger. The backend also exposes `/api/requests/transcribe/` for authenticated Whisper uploads. Faculty decisions and priority overrides are audited.

### Important deployment notes

- Configure a real PostgreSQL database for production concurrency; SQLite is suitable for local development only.
- Configure `OPENAI_API_KEY`, responder contacts, and the campus webhook before relying on optional AI/escalation integrations.
- The current background AI execution uses a bounded, best-effort worker thread. For production durability across process restarts and multiple replicas, connect this task to a durable queue such as Celery/RQ and a monitored worker.
- Browser speech recognition availability depends on browser/device support. Typed requests remain available.
- Emergency phrase detection is a conservative fast-path, not a medical or safety diagnostic. The application is not a substitute for emergency services.
- Faculty consultation scheduling continues through the existing appointment/free-slot APIs; this addition does not create or book consultations automatically.

## Deployment (Render + Vercel)

Vercel cannot run Django Channels (WebSockets), so: **backend → Render**, **frontend → Vercel**.

1. Push this repo to GitHub.
2. **Render**: New → Blueprint → select the repo (uses `render.yaml`; creates the web service + PostgreSQL).
   After the first deploy, set `CORS_ALLOWED_ORIGINS` and `CSRF_TRUSTED_ORIGINS` to your Vercel URL
   (no trailing slash) and redeploy.
3. **Vercel**: New Project → same repo → Root Directory `frontend`. Add env vars
   `VITE_API_BASE=https://<render-service>.onrender.com/api` and
   `VITE_WS_BASE=wss://<render-service>.onrender.com/ws/events/`, then deploy.
4. Optional AI keys (`OPENAI_API_KEY`, etc.) go in the Render service's environment.
