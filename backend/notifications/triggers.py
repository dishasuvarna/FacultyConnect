"""Notification triggers for the appointment workflow.

Every helper is safe to call from business code: a failure to notify is logged and
swallowed so it can never break a booking, check-in or queue action.

Who is told what
----------------
* Student requests a visit ......... faculty  ("New visit request")
* Faculty approves / declines ...... student  (handled in appointments.views)
* Student checks in ................ faculty  ("Student arrived")
* Faculty calls next ............... student  (handled in appointments.queueing)
* Turn approaching ................. student  (handled in appointments.services)
* Student / admin cancels .......... the other side ("Appointment cancelled")
* Skipped / marked no-show ......... student
* Consultation completed ........... student  (invites feedback)
* Earlier consultation runs over ... next approved students ("Faculty is running late")
"""
import logging

from .models import Notification
from .services import send_notification

logger = logging.getLogger(__name__)
Category = Notification.Category


def _name(user):
    return user.get_full_name() or user.username


def _safe(fn):
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except Exception:  # pragma: no cover - notifications must never break the flow
            logger.exception('Notification trigger %s failed', fn.__name__)
            return None
    wrapper.__name__ = fn.__name__
    return wrapper


def _when(appointment):
    from django.utils import timezone
    return timezone.localtime(appointment.requested_time).strftime('%a %d %b, %H:%M')


@_safe
def new_request(appointment):
    send_notification(
        recipient=appointment.faculty,
        actor=appointment.student,
        category=Category.QUEUE_UPDATE,
        title='New visit request',
        message=(
            f'{_name(appointment.student)} requested a visit on {_when(appointment)}.'
            + (f' Reason: {appointment.reason}' if appointment.reason else '')
        ),
        appointment=appointment,
    )


@_safe
def student_checked_in(appointment):
    send_notification(
        recipient=appointment.faculty,
        actor=appointment.student,
        category=Category.QUEUE_UPDATE,
        title='Student arrived',
        message=f'{_name(appointment.student)} has checked in (token {appointment.token}).',
        appointment=appointment,
    )


@_safe
def cancelled(appointment, by_role='STUDENT'):
    """Tell the other party. ``appointment`` may be about to be deleted, so the
    notification is stored without a link to it."""
    when = _when(appointment)
    if by_role == 'STUDENT':
        send_notification(
            recipient=appointment.faculty,
            actor=appointment.student,
            category=Category.QUEUE_UPDATE,
            title='Appointment cancelled',
            message=f'{_name(appointment.student)} cancelled the visit planned for {when}.',
        )
    else:
        send_notification(
            recipient=appointment.student,
            actor=appointment.faculty,
            category=Category.STATUS_CHANGE,
            title='Appointment cancelled',
            message=f'Your visit with {_name(appointment.faculty)} planned for {when} was cancelled.',
        )


@_safe
def skipped(appointment):
    no_show = appointment.status == 'NO_SHOW'
    fac = _name(appointment.faculty)
    send_notification(
        recipient=appointment.student,
        actor=appointment.faculty,
        category=Category.STATUS_CHANGE,
        title='Marked as no-show' if no_show else 'You were skipped',
        message=(
            f'You missed your turn with {fac} twice, so the visit was closed as a no-show.'
            if no_show else
            f'You were not present when {fac} called you. You moved to the back of the queue '
            f'and must check in again.'
        ),
        appointment=appointment,
    )


@_safe
def completed(appointment):
    send_notification(
        recipient=appointment.student,
        actor=appointment.faculty,
        category=Category.STATUS_CHANGE,
        title='Consultation completed',
        message=f'Your visit with {_name(appointment.faculty)} is complete. Please rate it from My Visits.',
        appointment=appointment,
    )


@_safe
def no_show_marked(appointment):
    skipped(appointment)


@_safe
def rescheduled(appointment, old_time):
    """The planner moved a tentative slot (higher priority request, freed slot, emergency)."""
    from django.utils import timezone
    before = timezone.localtime(old_time).strftime('%a %d %b, %H:%M')
    send_notification(
        recipient=appointment.student,
        actor=appointment.faculty,
        category=Category.STATUS_CHANGE,
        title='Your visit time changed',
        message=(
            f'Your tentative visit with {_name(appointment.faculty)} moved from {before} '
            f'to {_when(appointment)} because of request priorities, a newly freed slot or an earlier consultation running over. '
            'The time becomes fixed once the faculty member approves it.'
        ),
        appointment=appointment,
    )


@_safe
def running_late(appointment, delay_minutes, expected_start):
    """An earlier consultation ran over its booked time, so this student will start late."""
    from django.utils import timezone
    expected = timezone.localtime(expected_start).strftime('%H:%M')
    send_notification(
        recipient=appointment.student,
        actor=appointment.faculty,
        category=Category.QUEUE_UPDATE,
        title='Faculty is running late',
        message=(
            f'{_name(appointment.faculty)} is still with an earlier student. Your visit booked for '
            f'{timezone.localtime(appointment.requested_time):%H:%M} is now expected around '
            f'{expected} (about {delay_minutes} min later). Your place in the queue is kept; '
            'You can keep waiting, hold your place and be called shortly before your turn, '
            'or move to the next free slot from My Visits.'
        ),
        appointment=appointment,
    )


@_safe
def consultation_extended(appointment, minutes):
    """Tell the faculty member's own record / student being served that time was extended."""
    send_notification(
        recipient=appointment.student,
        actor=appointment.faculty,
        category=Category.STATUS_CHANGE,
        title='Your consultation was extended',
        message=f'{_name(appointment.faculty)} extended your consultation by {minutes} minutes.',
        appointment=appointment,
    )


@_safe
def hold_call(appointment, minutes):
    """A student who left (hold my place) is asked to come back now."""
    send_notification(
        recipient=appointment.student,
        actor=appointment.faculty,
        category=Category.TURN_APPROACHING,
        title='Please head back now',
        message=(
            f'{_name(appointment.faculty)} will see you in about {max(0, minutes)} min'
            + (f' (cabin {appointment.faculty.cabin_number})' if appointment.faculty.cabin_number else '')
            + '. Check in when you arrive.'
        ),
        appointment=appointment,
    )


@_safe
def faculty_free_now(appointment):
    """The faculty member finished early; a checked-in student may come in ahead of time."""
    send_notification(
        recipient=appointment.student,
        actor=appointment.faculty,
        category=Category.TURN_APPROACHING,
        title='Faculty is free now',
        message=f'{_name(appointment.faculty)} is free and you are checked in. You can be seen earlier than {_when(appointment)}.',
        appointment=appointment,
    )


@_safe
def moved_to_next_slot(appointment, old_time):
    """Student moved themselves to the next free slot: tell both sides."""
    from django.utils import timezone
    before = timezone.localtime(old_time).strftime('%a %d %b, %H:%M')
    send_notification(
        recipient=appointment.student,
        actor=appointment.faculty,
        category=Category.STATUS_CHANGE,
        title='Moved to the next free slot',
        message=(
            f'Your visit with {_name(appointment.faculty)} moved from {before} to {_when(appointment)}. '
            f'Your token {appointment.token} and priority are unchanged; check in again when you arrive.'
        ),
        appointment=appointment,
    )
    send_notification(
        recipient=appointment.faculty,
        actor=appointment.student,
        category=Category.QUEUE_UPDATE,
        title='Student moved to a later slot',
        message=f'{_name(appointment.student)} moved from {before} to {_when(appointment)} because of the delay.',
        appointment=appointment,
    )


@_safe
def follow_up_booked(original, follow_up):
    send_notification(
        recipient=follow_up.student,
        actor=follow_up.faculty,
        category=Category.STATUS_CHANGE,
        title='Follow-up booked',
        message=(
            f'{_name(follow_up.faculty)} booked a follow-up for you on {_when(follow_up)} '
            f'({follow_up.duration_minutes} min). Token {follow_up.token}; your priority is kept.'
        ),
        appointment=follow_up,
    )
