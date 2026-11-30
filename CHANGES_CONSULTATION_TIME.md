# Consultation time handling and optional campus presence

## Run after deploying
    python manage.py migrate        # appointments 0011, 0012; availability 0002; timetable 0004
    python manage.py test           # includes the new tests
    python manage.py notify_overruns   # schedule every ~5 min (cron) so late-warnings do not
                                       # depend on someone opening the queue
Optional: set CAMPUS_GEOFENCES="lat,lng,radius_m;..." to enable the presence feature.

## Booked time is a checkpoint, not a wall
* Booking length 5-60 min (default 15); the form suggests a length from the faculty member's
  real average and the request wording (GET /appointments/duration-hint/).
* "N min left" nudge for faculty; Extend (+5/+10/+15/any) or "Needs follow-up" (ends now,
  books a continuation, student keeps priority). Faculty are never forced to stop.
* A running consultation keeps the faculty member busy until Done: new bookings and
  auto-assigned slots avoid the overrun; student-picked pending slots that collide are moved.
* Waiting students get a live expected start and a "running late" notice (>=5 min, again only
  when it grows 5 min). They can Keep waiting, Hold my place (called 5 min before their turn),
  or Move me to the next free slot (token and priority kept).
* Faculty see warnings: overrun heading into a class/meeting/exam duty, students who cannot be
  seen before it (they are told), deadlines that would be missed, high-priority waits.
* A student not checked in 10 min after their slot start stops holding up the others.
* Faculty finishing early: the first checked-in student is told to come in.

## Optional campus presence (phones are not allowed in class/exams)
* Opt-in; only inside/outside campus is stored, never coordinates.
* Timetable and admin "no-device windows" (exams) outrank GPS; pings are not recorded then.
* Silence is never "absent": unknown falls back to the manual status; 20 min carry-forward
  after a phone-free period.

## Tests
Pure (no DB): appointments.test_overrun, test_duration_hint, availability.test_presence.
Django:       appointments.test_handling, availability.test_presence_api.
