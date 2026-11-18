from django.db import transaction
from django.utils import timezone
from realtime.events import broadcast_queue_updated, broadcast_turn_event

from .models import Appointment

ACTIVE = Appointment.ACTIVE_STATUSES

# A student is told their turn is close when at most this many people are ahead of
# them plus themselves (2 = "you are next after the person in front of you").
APPROACH_THRESHOLD = 2


def queue_sort_key(appointment):
    """Being served first, then students who were never skipped, then first come first served."""
    return (
        appointment.status != Appointment.Status.SERVING,
        appointment.skip_count,
        appointment.created_at,
        appointment.id,
    )


@transaction.atomic
def recompute_queue(faculty):
    """Renumber a faculty member's queue.

    Active (PENDING/APPROVED/SERVING) appointments get positions 1..n: the student being
    served is always 1, then first-come first-served, with skipped students behind.
    Finished ones (REJECTED/COMPLETED/CANCELLED/NO_SHOW) get position 0.
    Call this after any create, status change or deletion.
    """
    now = timezone.now()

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

    # Broadcast real-time queue length and student queue positions
    positions = {
        appt.student_id: {
            'appointment_id': appt.id,
            'queue_position': appt.queue_position,
        }
        for appt in active
    }
    broadcast_queue_updated(faculty.id, len(active), positions)

    # "Your turn is approaching": only when someone moves up into the front of the queue.
    for appointment in approaching:
        broadcast_turn_event(appointment.student_id, 'turn_approaching', {
            'appointment_id': appointment.id,
            'faculty_id': faculty.id,
            'queue_position': appointment.queue_position,
        })
