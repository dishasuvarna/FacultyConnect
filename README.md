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
python manage.py seed_users --demo # 29 faculty, 189 student records (65 existing + 61 B-section + 63 C-section roster), admin, timetables, demo data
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

### Student section roster (A + B + C)

- The built-in student seed list includes the existing A-section cohort.
- `backend/seed_data/students_b.xlsx` contains the 61-student B-section name/USN roster; `students_c.xlsx` contains the 63-student C-section name/USN roster.
- `backend/seed_data/students_b_c_dummy_aadhaar.xlsx` contains the supplied B and C section sheets with 61 and 63 records respectively, including dummy Aadhaar numbers. These are dummy credentials for development/demo use only; never replace them with real Aadhaar data in a committed workbook.
- `python manage.py seed_users` imports both B/C rosters and stores each supplied dummy Aadhaar value in the account's Aadhaar field. For new accounts and existing accounts with unusable passwords, the dummy Aadhaar (digits only) is used as the initial password.
- Existing usable passwords are not overwritten during normal seeding. Use `python manage.py seed_users --reset-passwords` only when you intentionally want to reset seeded accounts to their Aadhaar values. Students should change initial passwords after first login.
- To use alternate files, run `python manage.py seed_users --students-b path/to/B_Sec.xlsx --students-c path/to/C_Sec.xlsx --students-bc-aadhaar path/to/Dummy_Aadhaar_B_and_C_Sec.xlsx`.

Everything is configured through optional environment variables (see `backend/.env.example`).
Defaults work out of the box for local development (SQLite, DEBUG on, CORS open).
With `DJANGO_DEBUG=False` you **must** set `DJANGO_SECRET_KEY`, and should set
`DJANGO_ALLOWED_HOSTS` and `CORS_ALLOWED_ORIGINS`. Set `DB_ENGINE=postgres` for PostgreSQL.

## Login Credentials

| Role | Username / ID | Password | Notes |
|---|---|---|---|
| **Faculty** | VTU ID (e.g. `4CBCS0003227`, `4NMIS0015827`) | 12-digit Aadhaar number | 29 CSE faculty seeded from department schedule |
| **Student** | USN (e.g. `4CB24CS001`) | 12-digit Aadhaar number | 189 CSE student records (65 existing + 61 B + 63 C) |
| **Admin** | `ADM2026` | `987654321012` | Full administration, directory management, analytics |

*Note: Aadhaar numbers can be entered with or without spaces (e.g. `1602 7866 0114` or `160278660114`).*

---

## AI Features (v2 improvements)

All AI calls go through `backend/config/ai_client.py`: timeouts, automatic retries with backoff on 429/5xx, JSON repair, and prompt-injection guarding (student text is passed as delimited data). Everything still works with no `OPENAI_API_KEY`.

- **Request triage:** the model must quote evidence that literally appears in the student's message or its analysis is discarded. The offline fallback now matches whole words, understands calm wording ("no rush"), handles medical/attendance cases and Kannada, records the phrases it relied on, and infers relative deadlines ("tomorrow", "in 3 hours", "by Friday") for scoring.
- **Faculty routing:** expertise matching uses word stems and ignores generic words; keywords outweigh subjects.
- **Appointment triage:** fixed a crash for very short appointment reasons.
- **Wait-time prediction:** recency-weighted consultation history, and ranges computed from the observed spread instead of a fixed +/-%.
- **Academic Assistant:** task-specific prompts (Bloom's levels, marks that sum, answer keys), map-reduce summarising of long uploads, and a visible notice when AI is unavailable and a template was used.

Tests: `python manage.py test config request_intelligence academic_assistant appointments`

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

### 2b. Unified request + scheduling (Book a Visit and Intelligent Request merged)
One form ("Request a visit" on the Faculty Board) replaces the separate booking form and the
AI request box. The student describes the issue, optionally adds a deadline, and either
picks a real free slot (`GET /appointments/slots/`) or chooses **Earliest available**
(`auto_assign: true`). Everything is one `Appointment`, so the AI priority, emergency
fast-path (112 guidance + optional `CAMPUS_EMERGENCY_WEBHOOK`), timetable rules, queue and
notifications all apply to every request. The old `/requests/` inbox stays only for older
requests and disappears from the faculty desk when there are none.

**Who gets which time** (`appointments/allocator.py`, `planner.py`, `priority.py`)
- A booked slot is a reservation, claimed first come first served under a lock.
- Tentative (PENDING) "earliest available" slots are re-planned by priority (score, then
  earlier deadline, then arrival) after every create / approve / reject / cancel. A higher
  priority request that arrives later gets the earlier time; the other student is notified.
- APPROVED, SERVING, checked-in and slots starting within 30 minutes (`FREEZE_MINUTES`) never move.
- A slot the student picked themselves only moves when an emergency needs that time.
- Emergencies take the earliest free slot and jump the queue; HIGH/CRITICAL also jump ahead
  of earlier slots; everyone else is called in slot order. A faculty "LOW" override waits last.
- Slots always stay inside the faculty timetable (classes, meetings, lunch, consultation hours).
- On SQLite the booking lock is a write lock (`slots.lock_users`); on PostgreSQL it is a row lock.

Tests: `python -m unittest appointments.test_planner` (no database needed) and
`python manage.py test appointments`.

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


### 8. Faculty AI Academic Work Assistant (`/api/academic-assistant/`)
- Faculty-only workspace for generating lesson plans, assignments with marking rubrics, draft question papers, quizzes, and study-note summaries.
- Accepts subject, topic, learner level, learning outcomes, question count and marks; summaries accept pasted notes or PDF, DOCX, TXT and Markdown uploads (10 MB maximum; text-based PDFs up to 40 pages).
- Saves the latest 20 generated drafts per faculty member and lets faculty reopen/copy previous outputs.
- Uses `OPENAI_API_KEY` and `OPENAI_MODEL` (default `gpt-4o-mini`) for model-generated materials. If the key is absent or the model call fails, a clearly-labelled deterministic template/extractive fallback remains available; fallback quizzes/question papers require faculty completion and verification.
- All generated materials are drafts. Faculty must verify syllabus alignment, correctness, marks, answer keys and institutional rules before sharing.
- Run `python manage.py migrate` to create the academic-artifact history table. Install `pypdf` and `python-docx` from `backend/requirements.txt` for document extraction.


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
| PATCH | `<id>/` | faculty/admin: status (decline requires `faculty_response_reason`) or a reasoned `faculty_priority_override`; student: `reason` / `requested_time` while PENDING |
| DELETE | `<id>/` | student cancels own active appointment; admin deletes any; faculty cannot |
| GET | `queue/` | faculty: own full queue |
| GET | `queue/<faculty_id>/` | faculty/admin: full queue; student: `queue_length` + own `my_position` |

**Status flow:** `PENDING → APPROVED | REJECTED`, `APPROVED → COMPLETED | REJECTED`. Anything else is a 400.

**Queue:** PENDING and APPROVED appointments are numbered 1..n per faculty using evidence-based priority score first, then skip fairness, then submission time and ID as stable tie-breakers. The student being served remains position 1. Faculty's Call Next action uses the same priority order among checked-in students. Positions are recomputed automatically on create, status change, cancellation, and AI re-analysis; finished appointments have position `0`.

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
- `timetable_updated`: Refreshes open date-specific timetable views after an accepted substitution, accepted period exchange, or manual timetable edit.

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


## Intelligent request prioritization and adaptive timetable

The separate `request_intelligence` app adds `/api/requests/` and the student/faculty request panel without replacing the existing appointment, queue, timetable, availability, authentication, or notification modules.

### AI triage for appointment queue

The appointment booking flow now analyses the student's reason immediately with a deterministic local fallback and, when `OPENAI_API_KEY` is configured, a background language-model refinement. It uses the same evidence dimensions as the intelligent request inbox (urgency, immediacy, consequence, academic impact and distress), plus repeated same-student/same-faculty issue history. The appointment stores its priority, score, analysis evidence and source; the faculty desk and student ticket show the recommendation. Queue positions and Call Next use the effective priority while preserving skip fairness and a stable FIFO tie-break. Faculty can apply a reasoned priority override; the student can see the override reason. Declining an appointment requires a student-facing explanation, which is retained in the request history and contributes to repeat-issue tracking. A potential emergency is flagged separately and the UI directs the student to 112 rather than relying on a faculty appointment.

### Request understanding and priority bands

When configured, an OpenAI-compatible model extracts evidence from the student's message: urgency, immediacy, consequence, academic impact, emotional distress, category, and explicit evidence phrases. It does **not** directly choose a final priority. The backend combines the extracted factors with deadline proximity and the student's similar-request history, then applies fixed score bands:

| Priority | Score |
|---|---:|
| LOW | 0–39 |
| MEDIUM | 40–69 |
| HIGH | 70–89 |
| CRITICAL | 90–100 |

Immediate safety/medical danger has a separate deterministic CRITICAL fast path and the UI instructs the student to call 112; it does not wait for the AI or a faculty reply. Emotional distress is considered, but distress alone cannot turn a routine request into an emergency. Faculty can override the recommendation with an audited reason.

The system checks earlier similar requests from the same student. It displays how many earlier unresolved requests were similar and how many were declined. Repeated unresolved requests add a capped attention bonus; after at least one similar decline, a repeat issue is kept at MEDIUM or above so a calm re-submission is not buried. Resolved issues do not keep receiving a recurrence bonus. Similar-issue grouping also works with conservative lexical matching when embeddings are unavailable; semantic/lexical grouping never merges individual student records. The faculty inbox orders active requests before declined/resolved history, then by effective priority (including an explicit faculty override), score, and submission time.

### Adaptive faculty substitution

Faculty can request a replacement for one timetable block or an entire date at `/api/timetable/substitutions/`. The recommendation endpoint ranks conflict-free faculty using configured subject/course/keyword expertise and open request workload, and returns a transparent fit score and reasons. The proposed substitute must accept before the date-specific schedule changes. Faculty can also request feasible peer-period suggestions at `/api/timetable/period-swaps/suggestions/` and propose a two-way period exchange at `/api/timetable/period-swaps/`; suggestions score expertise fit and workload after hard conflict checks. The colleague must accept, and both sides are revalidated for timetable/substitution/exchange conflicts before activation. Accepted exchanges affect only the selected date, not the recurring weekly timetable. Students and faculty can inspect the effective schedule for a selected date using `GET /api/timetable/faculty/<faculty_id>/?date=YYYY-MM-DD`. Substitution and period-exchange requests and decisions create in-app notifications.

### Configuration and operation

Run migrations with `python manage.py migrate`.

Optional environment variables in `backend/.env.example` enable chat extraction, semantic embeddings, and Whisper transcription. Without an API key, submissions are still persisted and receive a deterministic local fallback analysis. Similar-issue grouping is enabled when embeddings are available. `FacultyExpertise` records are managed in Django admin and contain subjects, courses, keywords, and a workload cap. Faculty can be configured in `EmergencyContact`; `CAMPUS_EMERGENCY_WEBHOOK` is an optional independent responder endpoint.

The student interface provides Kannada/English browser dictation with editable text and always displays India emergency number 112 for immediate danger. The backend also exposes `/api/requests/transcribe/` for authenticated Whisper uploads. Faculty decisions and priority overrides are audited.

Period exchange endpoints: `GET /api/timetable/period-swaps/suggestions/?date=YYYY-MM-DD&requester_entry=<id>` returns feasible peer-period recommendations; `POST /api/timetable/period-swaps/` creates a pending exchange; `GET /api/timetable/period-swaps/` lists the faculty member's exchanges; `PATCH /api/timetable/period-swaps/<id>/` accepts, declines, or cancels. The effective date view is `GET /api/timetable/faculty/<faculty_id>/?date=YYYY-MM-DD`.

### Important deployment notes

- Configure a real PostgreSQL database for production concurrency; SQLite is suitable for local development only.
- Configure `OPENAI_API_KEY`, responder contacts, and the campus webhook before relying on optional AI/escalation integrations.
- The current background AI execution uses a best-effort worker thread. For production durability across process restarts and multiple replicas, connect this task to a durable queue such as Celery/RQ and a monitored worker.
- Browser speech recognition availability depends on browser/device support. Typed requests remain available.
- Emergency phrase detection is a conservative fast-path, not a medical or safety diagnostic. The application is not a substitute for emergency services.
- Faculty substitution and period-exchange suggestions are decision support. Faculty retain approval authority; no timetable change becomes effective until the receiving faculty member accepts. The period exchange is date-specific and does not rewrite the recurring weekly timetable.
- Faculty consultation scheduling continues through the existing appointment/free-slot APIs; this addition does not create or book consultations automatically.

## Live request tracking, queue refresh and schedule-change safeguards

- The student **My Tokens** page now lists both appointment tokens and AI academic/campus requests. It refreshes on appointment/request WebSocket events, when the tab becomes active, and every 12 seconds as a fallback.
- The faculty desk refreshes appointment queues and assigned AI requests on WebSocket events and every 10 seconds. Its summary distinguishes active appointment requests, pending faculty decisions, checked-in students waiting, completed visits, and AI requests awaiting action.
- Queue position updates are emitted per appointment (not just per student), including queue length and estimated wait. This prevents one student's second appointment from overwriting the first appointment's position.
- Queue order remains deterministic: currently served first, then AI/faculty priority, skip fairness and FIFO tie-breakers. Faculty can still override a recommendation with a recorded reason.
- Faculty weekly timetables refresh on timetable events and every 30 seconds. The date-specific effective timetable in the substitution planner refreshes every 15 seconds and displays accepted cover/exchange blocks in aligned cards.
- Period exchanges and substitutions now serialize competing changes by locking the participating faculty rows in a stable order, then re-check timetable conflicts at creation and acceptance.
- The planner rejects past dates and already-ended periods, prevents a faculty member with an active full-day absence from being selected as a substitute, and checks pending/accepted substitutions and period exchanges before activation.
- These safeguards reduce race conditions and stale UI state; the full application test suite should still be run against the target database before deployment.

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
