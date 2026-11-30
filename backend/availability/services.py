"""Presence for a faculty member: loads today's timetable and no-device windows, then
applies the pure rules in ``presence.py``."""
from datetime import datetime, timedelta

from django.db.models import Q
from django.utils import timezone

from timetable.services import effective_entries

from . import presence as rules
from .models import FacultyAvailability, FacultyPresence, NoDeviceWindow


def _day_blocks(faculty, now):
    today = timezone.localtime(now).date()
    entries, absent = effective_entries(faculty, today)
    blocks = []
    for e in entries:
        if not e.blocks_booking:
            continue
        start = timezone.make_aware(datetime.combine(today, e.start_time))
        end = timezone.make_aware(datetime.combine(today, e.end_time))
        blocks.append((start, end, e.entry_type, e.title))
    return blocks


def _scoped(faculty):
    return NoDeviceWindow.objects.filter(
        Q(department='') | Q(department__iexact=faculty.department or '')
    )


def _windows(faculty, now):
    """No-device windows covering ``now``."""
    return [(w.start, w.end, w.name) for w in _scoped(faculty).filter(start__lte=now, end__gt=now)]


def _recent_windows(faculty, now):
    """Windows that ended in the last 30 minutes (the phone has not reported since)."""
    return [
        (w.start, w.end, 'EXAM', w.name)
        for w in _scoped(faculty).filter(end__lte=now, end__gt=now - timedelta(minutes=30))
    ]


def phone_free_now(faculty, now=None):
    """True while a phone is not allowed or not expected for this faculty member."""
    now = now or timezone.now()
    return rules.phone_expected_silent(now, _day_blocks(faculty, now), _windows(faculty, now))


def presence_for(faculty, now=None, manual_status=None):
    now = now or timezone.now()
    presence = FacultyPresence.objects.filter(faculty=faculty).first()
    if manual_status is None:
        record = FacultyAvailability.objects.filter(faculty=faculty).first()
        manual_status = record.status if record else FacultyAvailability.Status.OFFLINE
    consented = bool(presence and presence.share_location)
    return rules.resolve(
        now,
        consented=consented,
        manual_status=manual_status,
        last_ping_at=presence.last_ping_at if consented else None,
        last_inside=presence.last_inside if consented else False,
        blocks=_day_blocks(faculty, now) + _recent_windows(faculty, now),
        windows=_windows(faculty, now),
    )
