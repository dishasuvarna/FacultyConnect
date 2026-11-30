"""Queue workflow: check-in, Call Next, skip, cancel.

Every function takes a row lock on the faculty member first, so two simultaneous requests
(two students checking in, faculty clicking Call Next twice) are handled one at a time and
the queue can never end up with two students being served.
"""
from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from realtime.events import broadcast_appointment_updated, broadcast_turn_event

from .models import Appointment
from .overrun import validate_extension
from .priority import waiting_key
from .services import recompute_queue
from .slots import lock_users

CHECK_IN_EARLY_MINUTES = 30
MAX_SKIPS = 2  # the second skip turns into a no-show

Status = Appointment.Status


def _lock(appointment):
    lock_users(appointment.faculty_id)
    return (
        Appointment.objects.select_for_update(of=('self',))
        .select_related('student', 'faculty')
        .get(pk=appointment.pk)
    )


def _finish(appointment):
    recompute_queue(appointment.faculty)
    appointment.refresh_from_db()
    broadcast_appointment_updated(appointment)
    return appointment


@transaction.atomic
def check_in(appointment, now=None):
    """Student arrives. Allowed for approved appointments, from 30 minutes before the slot."""
    now = now or timezone.now()
    a = _lock(appointment)
    if a.status != Status.APPROVED:
        raise ValidationError({'detail': 'Only approved appointments can be checked in.'})
    if a.checked_in_at:
        raise ValidationError({'detail': 'You are already checked in.'})
    opens = a.requested_time - timedelta(minutes=CHECK_IN_EARLY_MINUTES)
    if now < opens:
        opens_local = timezone.localtime(opens)
        raise ValidationError({
            'detail': f'Check-in opens at {opens_local:%H:%M} on {opens_local:%d %b}.'
        })
    a.checked_in_at = now
    a.save(update_fields=['checked_in_at', 'updated_at'])
    result = _finish(a)
    from notifications import triggers
    triggers.student_checked_in(result)
    return result


@transaction.atomic
def call_next(faculty, now=None):
    """Faculty calls the next checked-in student; they become SERVING (position 1)."""
    now = now or timezone.now()
    lock_users(faculty.pk)
    if Appointment.objects.filter(faculty=faculty, status=Status.SERVING).exists():
        raise ValidationError({
            'detail': 'Finish or skip the student being served before calling the next one.'
        })
    waiting = sorted(
        Appointment.objects.select_for_update(of=('self',))
        .filter(faculty=faculty, status=Status.APPROVED, checked_in_at__isnull=False),
        key=waiting_key,
    )
    waiting = waiting[0] if waiting else None
    if waiting is None:
        raise NotFound('No checked-in students are waiting.')
    waiting.status = Status.SERVING
    waiting.started_at = now
    waiting.save(update_fields=['status', 'started_at', 'updated_at'])
    broadcast_turn_event(waiting.student_id, 'turn_called', {
        'appointment_id': waiting.id,
        'faculty_id': faculty.pk,
        'faculty_name': faculty.get_full_name() or faculty.username,
        'cabin': faculty.cabin_number,
    })
    try:
        from notifications.models import Notification
        from notifications.services import send_notification
        fac_name = faculty.get_full_name() or faculty.username
        cabin_str = f' in cabin {faculty.cabin_number}' if faculty.cabin_number else ''
        send_notification(
            recipient=waiting.student,
            actor=faculty,
            category=Notification.Category.TURN_CALLED,
            title="It's your turn!",
            message=f'{fac_name} is ready to see you now{cabin_str}.',
            appointment=waiting,
        )
    except Exception:
        pass
    return _finish(waiting)


@transaction.atomic
def skip(appointment, now=None):
    """Student is absent when called (or deferred by the faculty member).

    First skip: back to the end of the queue and must check in again.
    Second skip: recorded as a no-show.
    """
    now = now or timezone.now()
    a = _lock(appointment)
    if a.status not in (Status.SERVING, Status.APPROVED):
        raise ValidationError({'detail': 'Only approved or serving appointments can be skipped.'})
    a.skip_count += 1
    a.started_at = None
    a.checked_in_at = None
    if a.skip_count >= MAX_SKIPS:
        a.status = Status.NO_SHOW
        a.finished_at = now
    else:
        a.status = Status.APPROVED
    a.save(update_fields=[
        'skip_count', 'started_at', 'checked_in_at', 'finished_at', 'status', 'updated_at',
    ])
    result = _finish(a)
    from notifications import triggers
    triggers.skipped(result)
    return result


@transaction.atomic
def cancel(appointment, by_role='STUDENT'):
    """Student (or admin) cancels a waiting appointment. The history is kept."""
    a = _lock(appointment)
    if a.status == Status.SERVING:
        raise ValidationError({'detail': 'You are being served right now and cannot cancel.'})
    if a.status not in (Status.PENDING, Status.APPROVED):
        raise ValidationError({'detail': 'Only waiting appointments can be cancelled.'})
    a.status = Status.CANCELLED
    a.save(update_fields=['status', 'updated_at'])
    result = _finish(a)
    from notifications import triggers
    triggers.cancelled(result, by_role)
    return result


@transaction.atomic
def extend(appointment, minutes):
    """Faculty: the consultation in progress needs more time than was booked.

    The booked length grows, so the extra time is blocked for new bookings, tentative slots
    that now collide are re-planned, and the approved students behind are told how late
    they will start (see ``services.refresh_delays``).
    """
    try:
        minutes = int(minutes)
    except (TypeError, ValueError):
        raise ValidationError({'minutes': 'Provide the number of extra minutes.'})
    a = _lock(appointment)
    error = validate_extension(a, minutes)
    if error:
        raise ValidationError({'detail': error})
    a.duration_minutes += minutes
    a.save(update_fields=['duration_minutes', 'updated_at'])
    result = _finish(a)
    from notifications import triggers
    triggers.consultation_extended(result, minutes)
    return result
