# FacultyConnect

Real-Time Faculty Availability, Appointment and Queue Management System.

```
FacultyConnect/
├── backend/    Django + DRF + JWT API
└── frontend/   (put the frontend here)
```

## Run the backend

```bash
cd backend
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser  # superusers automatically get the ADMIN role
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

## "Real-time" updates

The API is polling-friendly rather than push-based (no websockets). Availability and
appointment lists accept `?since=<ISO 8601>` and return only records changed after that
time, so the frontend can poll cheaply, e.g. every 5–10 s:

```
GET /api/availability/?since=2026-11-13T10:30:00Z
```

(URL-encode `+` in offsets as `%2B`, or use `Z`.) Django Channels/websockets can be added
later without changing the data model.
