"""Consultations that run longer than the time that was booked.

Problem
-------
A student is approved for e.g. 10:00-10:15, but the discussion takes 25 minutes. Until now
the system still believed the faculty member was free at 10:15, so
  * the next approved student was told 10:15 although the cabin was still busy,
  * new "earliest available" requests (and displaced tentative ones) could be given 10:15,
  * nobody was warned that the day was slipping.

Rules implemented here (pure Python, no Django, easy to test)
-------------------------------------------------------------
* A SERVING consultation occupies the faculty member until it is finished. Once it passes
  its booked end, it keeps blocking time until ``now + OVERRUN_BUFFER_MINUTES`` (we do not
  know when it will end, so we keep looking a little ahead).
* Approved students keep their booked time (it is a reservation) but get an *expected
  start*: ``max(booked start, when the previous consultation is expected to end)``. The
  difference is their ``delay_minutes``.
* Students are only told again when the delay grew by ``NOTIFY_STEP_MINUTES`` or more, so
  nobody is spammed every minute.
* Faculty are never forced to stop: a consultation simply keeps going until they press Done.
  Extending (any number of minutes, no cap) only makes the delay official immediately; it
  is optional, because an overrun is detected and handled automatically either way.
"""
import math
from datetime import timedelta

OVERRUN_BUFFER_MINUTES = 5     # how far ahead an overrunning consultation keeps blocking
NOTIFY_STEP_MINUTES = 5        # tell the student again when the delay grew by this much
MIN_DELAY_TO_NOTIFY = 5        # smaller delays are not worth a notification
GRACE_MINUTES = 10             # a student who has not checked in this long after the slot start
                               # no longer holds up the people behind them
REBOOK_SUGGEST_MINUTES = 20    # from this delay on, "move me to the next free slot" is promoted
HOLD_ALERT_MINUTES = 5         # a student holding their place is called this long before turn
WRAP_UP_WARNING_MINUTES = 2    # "N min left" nudge for the faculty member
DB_MAX_MINUTES = 32767         # column limit only; faculty have no time limit of their own


def consultation_end(appointment):
    """Booked end of a consultation, measured from when it really started."""
    start = appointment.started_at or appointment.requested_time
    return start + timedelta(minutes=appointment.duration_minutes)


def busy_end(appointment, now):
    """When the faculty member is free again because of this appointment (for slot search)."""
    end = appointment.end_time
    if appointment.status == 'SERVING':
        end = max(end, consultation_end(appointment))
        if now >= end:
            end = now + timedelta(minutes=OVERRUN_BUFFER_MINUTES)
    return end


def busy_start(appointment):
    """A consultation that started early blocks time from its real start."""
    if appointment.status == 'SERVING' and appointment.started_at:
        return min(appointment.requested_time, appointment.started_at)
    return appointment.requested_time


def overrun_minutes(appointment, now):
    """How many minutes a SERVING consultation is beyond its booked length (0 otherwise)."""
    if appointment.status != 'SERVING' or not appointment.started_at:
        return 0
    over = (now - consultation_end(appointment)).total_seconds() / 60.0
    return max(0, int(over))


def grace_expired(appointment, now):
    """An approved student who still has not checked in GRACE_MINUTES after their slot began."""
    if appointment.status != 'APPROVED' or getattr(appointment, 'checked_in_at', None):
        return False
    return now > appointment.requested_time + timedelta(minutes=GRACE_MINUTES)


def minutes_left(appointment, now):
    """Whole minutes left of the booked time of the consultation in progress.

    Negative once over time; ``None`` when nobody is being served in this appointment."""
    if appointment.status != 'SERVING' or not appointment.started_at:
        return None
    return math.ceil((consultation_end(appointment) - now).total_seconds() / 60.0)


def project_delays(serving, waiting, now):
    """Expected start and delay of every waiting (approved) appointment.

    ``serving``: the SERVING appointment or None.
    ``waiting``: approved appointments in queue order.
    Returns ``{pk: (expected_start, delay_minutes)}``.
    """
    free_at = None
    if serving is not None:
        free_at = busy_end(serving, now)
    result = {}
    for a in waiting:
        if grace_expired(a, now):
            # Not here yet and past their grace period: they do not hold anyone up. If they
            # arrive later they are treated like any other checked-in student again.
            result[a.pk] = (a.requested_time, 0)
            continue
        expected = a.requested_time
        if free_at is not None and free_at > expected:
            expected = free_at
        delay = max(0, int(round((expected - a.requested_time).total_seconds() / 60.0)))
        result[a.pk] = (expected, delay)
        free_at = expected + timedelta(minutes=a.duration_minutes)
    return result


def should_notify(delay, already_notified):
    """True when the student should hear about ``delay`` (minutes) again."""
    if delay <= 0:
        return False
    if already_notified <= 0:
        return delay >= MIN_DELAY_TO_NOTIFY
    return delay - already_notified >= NOTIFY_STEP_MINUTES


def validate_extension(appointment, minutes):
    """Return an error message if ``appointment`` cannot be extended by ``minutes``.

    Faculty are not limited in how long a consultation takes: any positive number of minutes
    is accepted and there is no overall cap. The only technical bound is what the database
    column can hold.
    """
    if appointment.status != 'SERVING':
        return 'Only the consultation in progress can be extended.'
    if minutes <= 0:
        return 'Extend by at least 1 minute.'
    if appointment.duration_minutes + minutes > DB_MAX_MINUTES:
        return 'That is longer than the system can record.'
    return None


def rebook_suggested(delay_minutes):
    """True when the delay is long enough that moving to a later slot is worth promoting."""
    return delay_minutes >= REBOOK_SUGGEST_MINUTES


def clash_warning(free_at, block_start, block_title=''):
    """Message when a running consultation is expected to run into the next class / meeting /
    exam duty, else None. ``free_at`` is when the faculty member is expected to be free."""
    if block_start is None or free_at is None or free_at <= block_start:
        return None
    minutes = int(round((free_at - block_start).total_seconds() / 60.0))
    what = block_title or 'your next commitment'
    return f'This consultation is expected to run about {max(1, minutes)} min into {what}.'


def cannot_be_seen_before(projection, waiting, block_start):
    """Waiting students whose booked slot is before ``block_start`` but who would not be
    finished by then given their expected start."""
    out = []
    for a in waiting:
        if a.pk not in projection:
            continue
        expected, _ = projection[a.pk]
        if a.requested_time < block_start and expected + timedelta(minutes=a.duration_minutes) > block_start:
            out.append(a)
    return out
