"""What a student or faculty member can do when a consultation takes longer than booked.

* ``set_hold``            student: leave and be called shortly before the turn.
* ``move_to_next_slot``   student: give up the delayed slot, take the next free one. Token,
                          priority and place in the "fairness order" are kept.
* ``follow_up``           faculty: end the consultation now and book the student a
                          continuation instead of running over.

Every function takes the same faculty lock as the rest of the queue code, so these actions
can never interleave with Call Next, check-in or another booking.
"""
from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from realtime.events import broadcast_appointment_created

from .allocator import LEAD_MINUTES, _horizon_end
from .models import Appointment
from .queueing import _finish, _lock
from .services import delay_projection, recompute_queue
from .slots import MAX_DURATION, MIN_DURATION, _load_busy, find_slot

Status = Appointment.Status


@transaction.atomic
def set_hold(appointment, hold):
    """Student: ``hold=True`` means "I will wait elsewhere, call me before my turn"."""
    a = _lock(appointment)
    if a.status != Status.APPROVED:
        raise ValidationError({'detail': 'Only approved appointments can be put on hold.'})
    a.hold_place = bool(hold)
    a.hold_alerted = False
    a.save(update_fields=['hold_place', 'hold_alerted', 'updated_at'])
    return _finish(a)


@transaction.atomic
def move_to_next_slot(appointment, now=None):
    """Student: move a delayed visit to the earliest free slot after the expected start."""
    now = now or timezone.now()
    a = _lock(appointment)
    if a.status != Status.APPROVED:
        raise ValidationError({'detail': 'Only approved appointments can be moved.'})
    found = delay_projection(a.faculty, now).get(a.pk)
    expected, delay = found if found else (a.requested_time, 0)
    if delay <= 0:
        raise ValidationError({'detail': 'Your visit is not delayed, so there is nothing to move.'})

    not_before = max(now + timedelta(minutes=LEAD_MINUTES), expected)
    busy_f, busy_s = _load_busy(
        a.faculty, a.student, now, _horizon_end(now), exclude_pk=a.pk
    )
    start = find_slot(busy_f, busy_s, a.faculty, a.duration_minutes, not_before)
    if start is None:
        raise ValidationError({'detail': 'No free slot in the next two weeks. Please keep your place.'})

    old_time = a.requested_time
    a.requested_time = start
    a.original_time = a.original_time or old_time
    a.reschedule_count += 1
    a.checked_in_at = None          # they have to check in again for the new time
    a.notified_delay_minutes = 0
    a.hold_alerted = False
    a.early_call_notified = False
    a.save(update_fields=[
        'requested_time', 'original_time', 'reschedule_count', 'checked_in_at',
        'notified_delay_minutes', 'hold_alerted', 'early_call_notified', 'updated_at',
    ])
    result = _finish(a)
    from notifications import triggers
    triggers.moved_to_next_slot(result, old_time)
    return result


@transaction.atomic
def follow_up(appointment, minutes=None, note='', now=None):
    """Faculty: close the consultation in progress and book a continuation.

    The student keeps their priority; the continuation is approved straight away at the
    earliest free slot, with its own token. Returns the new (follow-up) appointment.
    """
    now = now or timezone.now()
    a = _lock(appointment)
    if a.status != Status.SERVING:
        raise ValidationError({'detail': 'Only the consultation in progress can get a follow-up.'})
    if minutes in (None, ''):
        minutes = Appointment.DEFAULT_DURATION_MINUTES
    try:
        minutes = int(minutes)
    except (TypeError, ValueError):
        raise ValidationError({'minutes': 'Provide the follow-up length in minutes.'})
    if not MIN_DURATION <= minutes <= MAX_DURATION or minutes % 5:
        raise ValidationError({
            'minutes': f'Use a multiple of 5 between {MIN_DURATION} and {MAX_DURATION}.'
        })

    # Find the slot first (ignoring the running consultation) so nothing changes on failure.
    busy_f, busy_s = _load_busy(
        a.faculty, a.student, now, _horizon_end(now), exclude_pk=a.pk
    )
    start = find_slot(
        busy_f, busy_s, a.faculty, minutes, now + timedelta(minutes=LEAD_MINUTES)
    )
    if start is None:
        raise ValidationError({'detail': 'No free slot in the next two weeks for a follow-up.'})

    a.status = Status.COMPLETED
    a.finished_at = now
    a.save(update_fields=['status', 'finished_at', 'updated_at'])

    note = (note or '').strip()
    base = note or (a.reason or '').strip()
    follow = Appointment.objects.create(
        student=a.student,
        faculty=a.faculty,
        requested_time=start,
        original_time=start,
        duration_minutes=minutes,
        status=Status.APPROVED,
        time_mode=Appointment.TimeMode.CHOSEN,
        reason=f'Follow-up: {base}'[:1000],
        deadline=a.deadline if a.deadline and a.deadline > now else None,
        priority=a.priority,
        priority_score=a.priority_score,
        ai_source=a.ai_source,
        faculty_priority_override=a.faculty_priority_override,
        faculty_override_reason=a.faculty_override_reason,
        follow_up_of=a,
    )
    recompute_queue(a.faculty)
    follow.refresh_from_db()
    a.refresh_from_db()
    from realtime.events import broadcast_appointment_updated
    broadcast_appointment_updated(a)
    broadcast_appointment_created(follow)
    from notifications import triggers
    triggers.completed(a)
    triggers.follow_up_booked(a, follow)
    return follow
