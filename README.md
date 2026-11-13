# FacultyConnect

Real-Time Faculty Availability, Appointment and Queue Management System.

```
FacultyConnect/
├── backend/    Django + DRF + JWT API
└── frontend/   Plain HTML/CSS/JS app (no build step)
```

## Run the backend

```bash
cd backend
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_users --demo   # creates all logins from backend/seed_data/*.xlsx
python manage.py runserver
python manage.py test             # run the test suite
```

Everything is configured through optional environment variables (see `backend/.env.example`).
Defaults work out of the box for local development (SQLite, DEBUG on, CORS open).
With `DJANGO_DEBUG=False` you **must** set `DJANGO_SECRET_KEY`, and should set
`DJANGO_ALLOWED_HOSTS` and `CORS_ALLOWED_ORIGINS`. Set `DB_ENGINE=postgres` for PostgreSQL.

## Roles

| Role    | How created                         | Can do |
|---------|-------------------------------------|--------|
| STUDENT | `POST /api/accounts/register/`      | Browse faculty, request/edit/cancel own appointments, see queue position |
| FACULTY | register with `role` + `department` | Update own availability, approve/reject/complete appointments addressed to them, see full queue |
| ADMIN   | `createsuperuser` / Django admin    | See and manage everything |

`ADMIN` cannot be self-registered.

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
