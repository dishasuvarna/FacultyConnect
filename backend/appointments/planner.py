"""Pure slot planner: who gets which time when several requests compete.

No Django imports. ``allocator.py`` loads the data and applies the result.

Inputs
------
movable     appointments whose time may still change (PENDING, not frozen). Each needs:
            pk, student_id, time_mode ('AUTO'|'CHOSEN'), requested_time, duration_minutes,
            created_at, deadline, is_emergency, priority_score, faculty_priority_override.
fixed_busy  [(start, end)] already committed (approved, being served, frozen, ...).
find_slot   callable(busy, appointment, not_before) -> datetime | None: earliest free
            slot that respects the timetable, ``busy`` and the student's own commitments.

Order of placement
------------------
A. CRITICAL / emergency AUTO requests take the earliest free slots. They ignore the
   tentative holds of other people, so they may displace them.
B. CHOSEN (student-picked) tentative slots keep their time unless an emergency took it or
   it now collides with a fixed commitment (e.g. a consultation that ran over).
C. Displaced CHOSEN students move to the next free slot after their original time.
D. Remaining AUTO requests, highest priority first (earlier deadline, then arrival, break
   ties), each get the earliest free slot.
"""
from datetime import datetime, timedelta, timezone as _tz

from .priority import effective_score, is_critical

_NO_DEADLINE = datetime.max.replace(tzinfo=_tz.utc)


def _end(appointment, start):
    return start + timedelta(minutes=appointment.duration_minutes)


def _overlaps(a, b):
    return a[0] < b[1] and a[1] > b[0]


def plan(movable, fixed_busy, find_slot, not_before):
    """Return ``{pk: start_datetime}`` for every appointment in ``movable``."""
    busy = list(fixed_busy)
    fixed = list(fixed_busy)
    placed = {}

    def put(appointment, start):
        placed[appointment.pk] = start
        busy.append((start, _end(appointment, start)))

    auto = [a for a in movable if a.time_mode == 'AUTO']
    chosen = [a for a in movable if a.time_mode != 'AUTO']

    critical = sorted(
        (a for a in auto if is_critical(a)),
        key=lambda a: (-effective_score(a), a.created_at, a.pk),
    )
    rest = sorted(
        (a for a in auto if not is_critical(a)),
        key=lambda a: (-effective_score(a), a.deadline or _NO_DEADLINE, a.created_at, a.pk),
    )

    # A. emergencies first (fixed commitments only, so tentative holds can be displaced)
    for a in critical:
        start = find_slot(busy, a, not_before)
        put(a, start or a.requested_time)
    emergency_intervals = busy[len(fixed_busy):]

    # B. student-chosen times stay unless an emergency took them
    displaced = []
    for a in sorted(chosen, key=lambda a: (a.requested_time, a.created_at, a.pk)):
        interval = (a.requested_time, _end(a, a.requested_time))
        if any(_overlaps(interval, e) for e in emergency_intervals + fixed):
            displaced.append(a)
        else:
            put(a, a.requested_time)

    # C. displaced students: next free slot after the time they asked for
    for a in displaced:
        start = find_slot(busy, a, max(not_before, a.requested_time))
        put(a, start or a.requested_time)

    # D. everyone else who asked for "earliest available"
    for a in rest:
        start = find_slot(busy, a, not_before)
        put(a, start or a.requested_time)

    return placed
