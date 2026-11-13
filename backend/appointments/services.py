from django.db import transaction
from django.utils import timezone
from realtime.events import broadcast_queue_updated

from .models import Appointment

ACTIVE = Appointment.ACTIVE_STATUSES


@transaction.atomic
def recompute_queue(faculty):
    """Renumber a faculty member's queue.

    Active (PENDING/APPROVED) appointments get positions 1..n in first-come,
    first-served order; finished ones (REJECTED/COMPLETED) get position 0.
    Call this after any create, status change or deletion.
    """
    now = timezone.now()

    active = list(
        Appointment.objects.select_for_update()
        .filter(faculty=faculty, status__in=ACTIVE)
        .order_by('created_at', 'id')
    )
    changed = []
    for position, appointment in enumerate(active, start=1):
        if appointment.queue_position != position:
            appointment.queue_position = position
            appointment.updated_at = now  # bulk_update skips auto_now
            changed.append(appointment)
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
