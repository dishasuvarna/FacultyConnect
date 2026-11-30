"""Automatic slot allocation for the unified "request a visit" flow.

* ``earliest_slot``  : the slot a brand-new "earliest available" request is given.
* ``rebalance``      : re-plans the tentative (PENDING) slots of one faculty member so the
                       higher priority request gets the earlier time. Runs from
                       ``recompute_queue`` after every create / approve / reject / cancel.

What can move (the rules the student is told about)
---------------------------------------------------
* APPROVED, SERVING and checked-in appointments never move.
* A PENDING slot starting within FREEZE_MINUTES never moves.
* PENDING "earliest available" (AUTO) slots are re-planned by priority.
* PENDING slots the student picked themselves (CHOSEN) only move when an emergency needs
  the time; the student is notified and given the next free slot.
All moves respect the faculty timetable (classes, meetings, lunch, consultation hours).
"""
from datetime import datetime, timedelta, timezone as dt_timezone

from django.db import transaction
from django.utils import timezone

from .models import Appointment
from .overrun import busy_end, busy_start
from .planner import plan
from .slots import SUGGESTION_DAYS, _at, _load_busy, find_slot, lock_users

LEAD_MINUTES = 15      # earliest start offered to a new request
FREEZE_MINUTES = 30    # a tentative slot this close to its start is locked in
_PARK = datetime(2100, 1, 1, tzinfo=dt_timezone.utc)
_PARK_NEW = datetime(2101, 1, 1, tzinfo=dt_timezone.utc)  # for rows being inserted

Status = Appointment.Status


def insert_time(faculty, slot, student_id):
    """Start time to INSERT a new AUTO request with.

    An emergency may be given a slot that a tentative booking still holds. The database
    allows only one active appointment per (faculty, start), so in that case the row is
    inserted at a unique parking time and ``rebalance`` moves it into the real slot (and
    moves the displaced student). Otherwise the slot itself is used.
    """
    taken = Appointment.objects.filter(
        faculty=faculty, status__in=Appointment.ACTIVE_STATUSES, requested_time=slot
    ).exists()
    return _PARK_NEW + timedelta(minutes=student_id) if taken else slot


def _horizon_end(now):
    return _at(timezone.localtime(now).date() + timedelta(days=SUGGESTION_DAYS + 2), 0)


def earliest_slot(faculty, student, duration, now=None, preempt=False):
    """First free slot for a new AUTO request, or None when the next two weeks are full.

    ``preempt`` (emergencies) ignores tentative PENDING holds that are not yet frozen.
    """
    now = now or timezone.now()
    not_before = now + timedelta(minutes=LEAD_MINUTES)
    exclude = ()
    if preempt:
        exclude = list(
            Appointment.objects.filter(
                faculty=faculty, status=Status.PENDING,
                requested_time__gte=now + timedelta(minutes=FREEZE_MINUTES),
            ).values_list('pk', flat=True)
        )
    busy_f, busy_s = _load_busy(
        faculty, student, not_before, _horizon_end(now), exclude_pks=exclude
    )
    return find_slot(busy_f, busy_s, faculty, duration, not_before)


@transaction.atomic
def rebalance(faculty, now=None, silent_pks=()):
    """Re-plan tentative slots. Returns the list of appointments that were moved.

    ``silent_pks``: appointments created in this request; their first placement is not
    reported to the student as a "your time changed" event.
    """
    now = now or timezone.now()
    lock_users(faculty.pk)
    active = list(
        Appointment.objects.select_for_update()
        .filter(faculty=faculty, status__in=Appointment.ACTIVE_STATUSES)
    )
    freeze_at = now + timedelta(minutes=FREEZE_MINUTES)
    movable = [
        a for a in active
        if a.status == Status.PENDING and not a.checked_in_at and a.requested_time >= freeze_at
    ]
    movable_ids = {a.pk for a in movable}
    # Fixed commitments include a consultation that is running over its booked time.
    fixed_busy = [
        (busy_start(a), busy_end(a, now)) for a in active if a.pk not in movable_ids
    ]
    # Nobody's time is touched unless someone asked for "earliest available" or a
    # student-picked slot now collides with a commitment (e.g. an overrunning consultation).
    needs_plan = any(a.time_mode == Appointment.TimeMode.AUTO for a in movable) or any(
        a.requested_time < e and a.end_time > s for a in movable for s, e in fixed_busy
    )
    if not needs_plan:
        return []
    horizon_end = _horizon_end(now)
    student_busy = {}

    def finder(busy_f, appointment, not_before):
        if appointment.student_id not in student_busy:
            _, student_busy[appointment.student_id] = _load_busy(
                faculty, appointment.student_id, now, horizon_end, exclude_pks=movable_ids
            )
        return find_slot(
            busy_f, student_busy[appointment.student_id], faculty,
            appointment.duration_minutes, not_before,
        )

    placed = plan(movable, fixed_busy, finder, now + timedelta(minutes=LEAD_MINUTES))
    changed = [a for a in movable if placed.get(a.pk) and placed[a.pk] != a.requested_time]
    if not changed:
        return []

    # Park the moving rows on unique far-future times first so two students swapping slots
    # never collide with the (faculty, requested_time) unique constraint half way through.
    for a in changed:
        Appointment.objects.filter(pk=a.pk).update(requested_time=_PARK + timedelta(minutes=a.pk))
    silent = set(silent_pks)
    for a in changed:
        new_time = placed[a.pk]
        fields = {'requested_time': new_time, 'updated_at': now}
        if a.pk in silent:
            fields['original_time'] = new_time
        else:
            fields['original_time'] = a.original_time or a.requested_time
            fields['reschedule_count'] = a.reschedule_count + 1
        Appointment.objects.filter(pk=a.pk).update(**fields)

    moved = []
    for a in changed:
        if a.pk in silent:
            continue
        fresh = Appointment.objects.select_related('student', 'faculty').get(pk=a.pk)
        moved.append((fresh, a.requested_time))
    for fresh, old_time in moved:
        from notifications import triggers
        from realtime.events import broadcast_appointment_updated
        triggers.rescheduled(fresh, old_time)
        broadcast_appointment_updated(fresh)
    return [fresh for fresh, _ in moved]
