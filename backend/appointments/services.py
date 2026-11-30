from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from realtime.events import broadcast_queue_updated, broadcast_turn_event

from .allocator import rebalance
from .models import Appointment
from .overrun import (
    HOLD_ALERT_MINUTES, clash_warning, cannot_be_seen_before, busy_end, grace_expired,
    project_delays, should_notify,
)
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
    refresh_delays(faculty, now)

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


def delay_projection(faculty, now=None):
    """``{appointment_pk: (expected_start, delay_minutes)}`` for the approved queue of
    ``faculty``, taking a consultation that is running over its booked time into account."""
    now = now or timezone.now()
    active = sorted(
        Appointment.objects.filter(faculty=faculty, status__in=ACTIVE), key=queue_sort_key
    )
    serving = next((a for a in active if a.status == Appointment.Status.SERVING), None)
    waiting = [a for a in active if a.status == Appointment.Status.APPROVED]
    return project_delays(serving, waiting, now)


@transaction.atomic
def refresh_delays(faculty, now=None):
    """Keep approved students informed while the day slips.

    Called after every queue change, when a consultation is extended and when a queue is
    opened (an overrun happens while nobody touches anything). It
    * tells a student about a delay of MIN_DELAY_TO_NOTIFY minutes or more, and again only
      when it grew by NOTIFY_STEP_MINUTES; it resets once they are back on time;
    * calls a student who chose "hold my place" HOLD_ALERT_MINUTES before their turn;
    * tells the first checked-in student to come in when the faculty member is free early.
    Returns the appointments that were told about a delay.
    """
    from notifications import triggers
    from realtime.events import broadcast_appointment_updated

    now = now or timezone.now()
    projection = delay_projection(faculty, now)
    by_pk = {
        a.pk: a for a in Appointment.objects.select_related('student', 'faculty').filter(
            pk__in=projection.keys()
        )
    }
    active = list(Appointment.objects.filter(faculty=faculty, status__in=ACTIVE))
    serving = next((a for a in active if a.status == Appointment.Status.SERVING), None)
    serving_now = serving is not None
    # Students who will not be seen before the faculty member's next class / meeting / exam
    # duty are told straight away (even for a small delay) so they can rebook.
    waiting_objs = sorted(
        (a for a in active if a.status == Appointment.Status.APPROVED), key=queue_sort_key
    )
    _, _, blocked = _clash_context(faculty, serving, waiting_objs, projection, now)
    blocked_pks = {a.pk for a in blocked}
    notified = []
    early_done = False
    for pk in projection:  # queue order
        a = by_pk.get(pk)
        if a is None:
            continue
        expected, delay = projection[pk]
        updates = {}

        if delay == 0:
            if a.notified_delay_minutes:
                updates['notified_delay_minutes'] = 0
        elif should_notify(delay, a.notified_delay_minutes) or (
            a.pk in blocked_pks and not a.notified_delay_minutes
        ):
            updates['notified_delay_minutes'] = delay
            notified.append(a)

        minutes_to_turn = (expected - now).total_seconds() / 60.0
        if a.hold_place and not a.checked_in_at:
            if minutes_to_turn <= HOLD_ALERT_MINUTES and not a.hold_alerted:
                updates['hold_alerted'] = True
            elif minutes_to_turn > HOLD_ALERT_MINUTES * 2 and a.hold_alerted:
                updates['hold_alerted'] = False  # the turn slipped again: call them again later

        # Faculty is free and idle: the first checked-in student may come in early.
        early = bool(
            not serving_now and not early_done and a.checked_in_at
            and not a.early_call_notified and a.requested_time > now + timedelta(minutes=3)
        )
        if a.checked_in_at and not early_done and not serving_now:
            early_done = True  # only the first checked-in student in the queue is considered
        if early:
            updates['early_call_notified'] = True

        if not updates:
            continue
        Appointment.objects.filter(pk=a.pk).update(updated_at=now, **updates)
        if updates.get('hold_alerted') is True:
            triggers.hold_call(a, int(round(max(0.0, minutes_to_turn))))
        if early:
            triggers.faculty_free_now(a)
        if 'notified_delay_minutes' in updates and updates['notified_delay_minutes']:
            a.notified_delay_minutes = updates['notified_delay_minutes']
            triggers.running_late(a, delay, expected)
        a.refresh_from_db()
        broadcast_appointment_updated(a)
    return notified


def _next_blocking_start(faculty, now):
    """(start datetime, title) of the faculty member's next class / meeting / exam duty today."""
    from datetime import datetime
    from timetable.services import effective_entries

    local = timezone.localtime(now)
    entries, _ = effective_entries(faculty, local.date())
    best = None
    for e in entries:
        if not e.blocks_booking:
            continue
        start = timezone.make_aware(datetime.combine(local.date(), e.start_time))
        if start > now and (best is None or start < best[0]):
            best = (start, e.title or e.get_entry_type_display())
    return best


def _clash_context(faculty, serving, waiting, projection, now):
    """(clash message, next commitment, students who cannot be seen before it).

    Only relevant while a consultation is running and it is expected to end close to (or
    after) the faculty member's next class / meeting / exam duty."""
    nxt = _next_blocking_start(faculty, now)
    if nxt is None or serving is None:
        return None, nxt, []
    free_at = busy_end(serving, now)
    message = clash_warning(free_at, nxt[0], nxt[1])
    if free_at <= nxt[0] - timedelta(minutes=10):
        return message, nxt, []
    return message, nxt, cannot_be_seen_before(projection, waiting, nxt[0])


def faculty_warnings(faculty, now=None):
    """Heads-up items for the faculty member while a consultation is running long.

    ``kind`` is one of: clash (about to run into a class / meeting / exam duty),
    cannot_be_seen (students who will not be seen before it), deadline, priority.
    """
    now = now or timezone.now()
    active = sorted(
        Appointment.objects.select_related('student').filter(faculty=faculty, status__in=ACTIVE),
        key=queue_sort_key,
    )
    serving = next((a for a in active if a.status == Appointment.Status.SERVING), None)
    waiting = [a for a in active if a.status == Appointment.Status.APPROVED]
    projection = project_delays(serving, waiting, now)
    warnings = []

    message, nxt, blocked = _clash_context(faculty, serving, waiting, projection, now)
    if message:
        warnings.append({'kind': 'clash', 'message': message})
    for a in blocked:
        warnings.append({
            'kind': 'cannot_be_seen', 'appointment': a.pk,
            'message': (
                f'{a.student.get_full_name() or a.student.username} (booked '
                f'{timezone.localtime(a.requested_time):%H:%M}) will not be seen before '
                f'{nxt[1]}. They have been told and can move to the next free slot.'
            ),
        })

    from .priority import tier
    for a in waiting:
        if a.pk not in projection or grace_expired(a, now):
            continue
        expected, delay = projection[a.pk]
        if delay <= 0:
            continue
        name = a.student.get_full_name() or a.student.username
        if a.deadline and expected + timedelta(minutes=a.duration_minutes) > a.deadline:
            warnings.append({
                'kind': 'deadline', 'appointment': a.pk,
                'message': f'{name} gave a deadline and would now be seen after it.',
            })
        if tier(a) == 0:
            warnings.append({
                'kind': 'priority', 'appointment': a.pk,
                'message': f'{name} is a high-priority request and is waiting {delay} min longer.',
            })
    return warnings
