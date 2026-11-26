from django.db import transaction
from django.utils import timezone
from realtime.events import broadcast_queue_updated, broadcast_turn_event

from .allocator import rebalance
from .models import Appointment
from .priority import waiting_key

ACTIVE = Appointment.ACTIVE_STATUSES

# A student is told their turn is close when at most this many people are ahead of
# them plus themselves (2 = "you are next after the person in front of you").
APPROACH_THRESHOLD = 2


def queue_sort_key(appointment):
    """Serving first, then the urgent tier, skip fairness, booked slot time, FIFO tie-break.

    A booked slot is a reservation, so ordinary requests are served in slot order; only
    urgent ones (emergency / HIGH / CRITICAL) jump ahead. See ``priority.waiting_key``.
    """
    return (appointment.status != Appointment.Status.SERVING,) + waiting_key(appointment)


@transaction.atomic
def recompute_queue(faculty):
    """Renumber a faculty member's queue.

    Active appointments get positions 1..n: the serving student is first, followed by
    faculty-adjusted / AI priority, skip fairness, and FIFO tie-breaking.
    Finished ones (REJECTED/COMPLETED/CANCELLED/NO_SHOW) get position 0.
    Call this after any create, status change or deletion.
    """
    now = timezone.now()

    # Tentative slots may move first (priority / freed slots); positions follow the new times.
    rebalance(faculty, now)

    active = sorted(
        Appointment.objects.select_for_update().filter(faculty=faculty, status__in=ACTIVE),
        key=queue_sort_key,
    )
    changed, approaching = [], []
    for position, appointment in enumerate(active, start=1):
        old_position = appointment.queue_position
        if old_position != position:
            appointment.queue_position = position
            appointment.updated_at = now  # bulk_update skips auto_now
            changed.append(appointment)
            moved_up = 0 < position < old_position
            if (
                moved_up
                and position <= APPROACH_THRESHOLD
                and appointment.status == Appointment.Status.APPROVED
            ):
                approaching.append(appointment)
    if changed:
        Appointment.objects.bulk_update(changed, ['queue_position', 'updated_at'])

    (
        Appointment.objects.filter(faculty=faculty)
        .exclude(status__in=ACTIVE)
        .exclude(queue_position=0)
        .update(queue_position=0, updated_at=now)
    )

    # Broadcast real-time queue length and student queue positions with AI wait predictions
    positions = []
    for appt in active:
        info = {
            'appointment_id': appt.id,
            'queue_position': appt.queue_position,
        }
        try:
            from .prediction import predict_waiting_time
            pred = predict_waiting_time(faculty, appt.queue_position, appointment=appt)
            info['estimated_wait_minutes'] = pred['estimated_minutes']
            info['estimated_wait_text'] = pred['display_text']
        except Exception:
            pass
        positions.append((appt.student_id, info))
    broadcast_queue_updated(faculty.id, len(active), positions)

    # "Your turn is approaching": only when someone moves up into the front of the queue.
    for appointment in approaching:
        broadcast_turn_event(appointment.student_id, 'turn_approaching', {
            'appointment_id': appointment.id,
            'faculty_id': faculty.id,
            'queue_position': appointment.queue_position,
        })
        try:
            from notifications.models import Notification
            from notifications.services import send_notification
            fac_name = faculty.get_full_name() or faculty.username
            cabin_str = f' in cabin {faculty.cabin_number}' if faculty.cabin_number else ''
            send_notification(
                recipient=appointment.student,
                actor=faculty,
                category=Notification.Category.TURN_APPROACHING,
                title='Your turn is approaching!',
                message=f'You are #{appointment.queue_position} in line for {fac_name}. Please head towards the department{cabin_str}.',
                appointment=appointment,
            )
        except Exception:
            pass
