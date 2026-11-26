from datetime import time

from django.db.models import Q

from .intervals import subtract_intervals, to_hhmm, to_minutes
from .models import FacultyPeriodSwap, FacultySubstitution, TimetableEntry

# College day used when a faculty member has not declared consultation hours.
DAY_START = time(9, 0)
DAY_END = time(16, 35)
LUNCH_START = time(13, 15)
LUNCH_END = time(14, 10)
MIN_SLOT_MINUTES = 15


def effective_entries(faculty, on_date):
    """(entries, absent) for ``faculty`` on ``on_date`` after accepted schedule changes.

    * an accepted substitution handing over a block (or the whole day) removes it;
    * an accepted substitution where this faculty member is the substitute adds it;
    * an accepted period exchange swaps one block for the colleague's block.
    ``absent`` is True when the whole day has been handed over.
    """
    weekday = on_date.weekday()
    own = list(TimetableEntry.objects.filter(faculty=faculty, weekday=weekday))
    removed, added, absent = set(), [], False
    accepted = FacultySubstitution.Status.ACCEPTED
    for sub in FacultySubstitution.objects.filter(
        date=on_date, status=accepted
    ).filter(Q(original_faculty=faculty) | Q(substitute_faculty=faculty)).select_related('timetable_entry'):
        if sub.original_faculty_id == faculty.pk:
            if sub.timetable_entry_id:
                removed.add(sub.timetable_entry_id)
            else:
                absent = True
        else:
            if sub.timetable_entry_id:
                added.append(sub.timetable_entry)
            else:
                added.extend(TimetableEntry.objects.filter(
                    faculty_id=sub.original_faculty_id, weekday=weekday
                ))
    for swap in FacultyPeriodSwap.objects.filter(
        date=on_date, status=FacultyPeriodSwap.Status.ACCEPTED
    ).filter(Q(requester=faculty) | Q(peer=faculty)).select_related('requester_entry', 'peer_entry'):
        if swap.requester_id == faculty.pk:
            removed.add(swap.requester_entry_id)
            added.append(swap.peer_entry)
        else:
            removed.add(swap.peer_entry_id)
            added.append(swap.requester_entry)
    entries = [e for e in own if e.id not in removed] + [e for e in added if e]
    return entries, absent


def bookable_windows(faculty, on_date):
    """(mode, [(start_min, end_min), ...]) when ``faculty`` can be booked on ``on_date``.

    * If the faculty member declared CONSULTATION entries for that weekday, only those
      windows are offered (minus any class/meeting that overlaps them).
    * Otherwise the college day minus lunch is offered, minus classes and meetings.
    * Accepted substitutions and period exchanges for that date are applied first, so a
      substitute is busy while covering and an absent faculty member is not bookable.
    """
    entries, absent = effective_entries(faculty, on_date)
    if absent:  # whole day covered by an accepted substitute: not bookable
        return 'absent', []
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
