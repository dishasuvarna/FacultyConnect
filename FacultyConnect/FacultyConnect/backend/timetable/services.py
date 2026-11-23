from datetime import time

from .intervals import subtract_intervals, to_hhmm, to_minutes
from .models import TimetableEntry

# College day used when a faculty member has not declared consultation hours.
DAY_START = time(9, 0)
DAY_END = time(16, 35)
LUNCH_START = time(13, 15)
LUNCH_END = time(14, 10)
MIN_SLOT_MINUTES = 15


def bookable_windows(faculty, on_date):
    """(mode, [(start_min, end_min), ...]) when ``faculty`` can be booked on ``on_date``.

    * If the faculty member declared CONSULTATION entries for that weekday, only those
      windows are offered (minus any class/meeting that overlaps them).
    * Otherwise the college day minus lunch is offered, minus classes and meetings.
    """
    entries = list(TimetableEntry.objects.filter(faculty=faculty, weekday=on_date.weekday()))
    busy = [
        (to_minutes(e.start_time), to_minutes(e.end_time))
        for e in entries if e.blocks_booking
    ]
    consult = [
        (to_minutes(e.start_time), to_minutes(e.end_time))
        for e in entries if e.entry_type == TimetableEntry.EntryType.CONSULTATION
    ]
    if consult:
        mode, base = 'consultation_hours', consult
    elif on_date.weekday() == 6:  # Sunday: no college day unless consultation is declared
        mode, base = 'closed', []
    else:
        mode = 'free_time'
        base = [
            (to_minutes(DAY_START), to_minutes(LUNCH_START)),
            (to_minutes(LUNCH_END), to_minutes(DAY_END)),
        ]
    windows = [(s, e) for s, e in subtract_intervals(base, busy) if e - s >= MIN_SLOT_MINUTES]
    return mode, windows


def get_free_slots(faculty, on_date):
    mode, windows = bookable_windows(faculty, on_date)
    return {
        'faculty': faculty.id,
        'date': on_date.isoformat(),
        'weekday': on_date.strftime('%A'),
        'mode': mode,
        'windows': [
            {'start': to_hhmm(s), 'end': to_hhmm(e), 'minutes': e - s} for s, e in windows
        ],
    }
