"""Booking rules: timetable availability, overlap / double-booking checks, slot suggestions."""
from datetime import datetime, time, timedelta

from django.contrib.auth import get_user_model
from django.db import connection
from django.db.models import F, Q
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from timetable.intervals import to_hhmm
from timetable.models import TimetableEntry
from timetable.services import bookable_windows

from .models import Appointment
from .overrun import busy_end, busy_start

User = get_user_model()

MIN_DURATION = 5
MAX_DURATION = 60
SUGGESTION_LIMIT = 5
SUGGESTION_DAYS = 14


def _minutes(dt):
    return dt.hour * 60 + dt.minute


def _at(day, minute):
    """Timezone-aware datetime for ``minute`` of the day in the project time zone."""
    return timezone.make_aware(datetime.combine(day, time(minute // 60, minute % 60)))


def _name(user):
    return user.get_full_name() or user.username


def lock_users(*user_ids):
    """Serialise concurrent bookings for the same people.

    PostgreSQL: lock the rows in a fixed order (no deadlocks).
    SQLite has no row locks, so a no-op UPDATE takes the database write lock instead: the
    second request waits until the first transaction commits and then re-reads fresh data.
    Call this first inside the transaction, before any read.
    """
    ids = set(user_ids)
    if connection.vendor == 'sqlite':
        User.objects.filter(pk__in=ids).update(role=F('role'))
        return
    list(User.objects.select_for_update().filter(pk__in=ids).order_by('pk'))


def _load_busy(faculty, student, range_start, range_end, exclude_pk=None, exclude_pks=()):
    """Active appointments of the faculty member and of the student in the time range."""
    qs = Appointment.objects.filter(
        status__in=Appointment.ACTIVE_STATUSES,
        requested_time__lt=range_end,
    ).filter(
        # Waiting slots are short; a consultation in progress counts however long it runs.
        Q(requested_time__gt=range_start - timedelta(hours=4))
        | Q(status=Appointment.Status.SERVING)
    )
    if exclude_pk:
        qs = qs.exclude(pk=exclude_pk)
    if exclude_pks:
        qs = qs.exclude(pk__in=list(exclude_pks))
    now = timezone.now()
    for_faculty, for_student = [], []
    # A consultation running past its booked time keeps the faculty member busy (busy_end).
    for a in qs.filter(faculty=faculty):
        for_faculty.append((busy_start(a), busy_end(a, now)))
    if student is not None:
        for a in qs.filter(student=student):
            for_student.append((a.requested_time, a.end_time))
    return for_faculty, for_student


def _overlaps(intervals, start, end):
    return any(s < end and e > start for s, e in intervals)


def check_timetable(faculty, start, duration):
    """Return an error message if ``faculty`` cannot be booked at ``start``, else None.

    A faculty member with no timetable at all is not restricted (nothing declared yet).
    """
    if not TimetableEntry.objects.filter(faculty=faculty).exists():
        return None
    local_start = timezone.localtime(start)
    local_end = local_start + timedelta(minutes=duration)
    if local_start.date() != local_end.date():
        return 'An appointment must finish on the same day it starts.'
    mode, windows = bookable_windows(faculty, local_start.date())
    s_min = _minutes(local_start)
    e_min = s_min + duration
    if any(ws <= s_min and e_min <= we for ws, we in windows):
        return None

    for entry in TimetableEntry.objects.filter(faculty=faculty, weekday=local_start.weekday()):
        if entry.blocks_booking and entry.start_time < local_end.time().replace(microsecond=0) \
                and entry.end_time > local_start.time():
            what = entry.title or entry.get_entry_type_display().lower()
            return (
                f'{_name(faculty)} is busy then ({what}, '
                f'{entry.start_time:%H:%M}-{entry.end_time:%H:%M}).'
            )
    if mode == 'absent':
        return f'{_name(faculty)} is away that day (a substitute is covering). Please choose another date.'
    if mode == 'consultation_hours':
        return f'That time is outside the consultation hours {_name(faculty)} has declared.'
    return f'{_name(faculty)} cannot be booked at that time.'


def candidate_slots(faculty, day, duration, busy_faculty, busy_student, not_before):
    """Free slots on ``day``, stepping through each bookable window in ``duration`` steps."""
    _, windows = bookable_windows(faculty, day)
    for ws, we in windows:
        minute = ws
        while minute + duration <= we:
            start = _at(day, minute)
            end = start + timedelta(minutes=duration)
            if (
                start >= not_before
                and not _overlaps(busy_faculty, start, end)
                and not _overlaps(busy_student, start, end)
            ):
                yield start, end
            minute += duration


def find_slot(busy_faculty, busy_student, faculty, duration, not_before, days=SUGGESTION_DAYS):
    """Earliest free slot at or after ``not_before`` (None if nothing within ``days``).

    ``busy_*`` are lists of (start, end); the caller keeps appending slots it hands out.
    """
    first_day = timezone.localtime(not_before).date()
    for offset in range(days + 1):
        day = first_day + timedelta(days=offset)
        for start, _ in candidate_slots(
            faculty, day, duration, busy_faculty, busy_student, not_before
        ):
            return start
    return None


def suggest_slots(faculty, student, from_dt, duration, limit=SUGGESTION_LIMIT, exclude_pk=None):
    """The next free slots at or after ``from_dt`` (ISO strings, project time zone)."""
    from_dt = max(from_dt, timezone.now())
    first_day = timezone.localtime(from_dt).date()
    range_end = _at(first_day + timedelta(days=SUGGESTION_DAYS + 1), 0)
    busy_f, busy_s = _load_busy(faculty, student, from_dt, range_end, exclude_pk)
    found = []
    for offset in range(SUGGESTION_DAYS + 1):
        day = first_day + timedelta(days=offset)
        for start, _ in candidate_slots(faculty, day, duration, busy_f, busy_s, from_dt):
            found.append(timezone.localtime(start))
            if len(found) >= limit:
                return found
    return found


def validate_booking(faculty, student, start, duration, exclude_pk=None):
    """Raise a 400 (with ``suggested_slots``) unless ``student`` can book ``faculty`` at ``start``."""
    message = check_timetable(faculty, start, duration)
    if message is None:
        end = start + timedelta(minutes=duration)
        busy_f, busy_s = _load_busy(faculty, student, start, end, exclude_pk)
        if _overlaps(busy_f, start, end):
            message = f'{_name(faculty)} already has an appointment overlapping that time.'
        elif _overlaps(busy_s, start, end):
            message = 'You already have another appointment overlapping that time.'
    if message is None:
        return

    suggestions = suggest_slots(faculty, student, start, duration, exclude_pk=exclude_pk)
    if suggestions:
        message += ' Next available: ' + ', '.join(
            s.strftime('%a %d %b %H:%M') for s in suggestions[:3]
        ) + '.'
    raise ValidationError({
        'detail': message,
        'suggested_slots': [s.isoformat() for s in suggestions],
    })


def slots_for_day(faculty, student, day, duration):
    """All free slots on ``day`` (used by the slot-picker endpoint)."""
    day_start, day_end = _at(day, 0), _at(day + timedelta(days=1), 0)
    busy_f, busy_s = _load_busy(faculty, student, day_start, day_end)
    mode, _ = bookable_windows(faculty, day)
    slots = [
        {
            'start': timezone.localtime(s).isoformat(),
            'end': timezone.localtime(e).isoformat(),
            'label': timezone.localtime(s).strftime('%H:%M'),
        }
        for s, e in candidate_slots(faculty, day, duration, busy_f, busy_s, timezone.now())
    ]
    return mode, slots
