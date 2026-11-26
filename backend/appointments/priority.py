"""Priority helpers shared by the queue, the call-next picker and the slot planner.

Pure functions (no Django imports) so they are cheap to test.

Rules
-----
* ``effective_score``: a faculty override wins over the AI score.
* tier 0 (urgent): potential emergency, or effective score >= 70 (HIGH / CRITICAL).
* tier 2: the faculty member explicitly marked the request LOW.
* tier 1: everything else.

Inside the queue a booked slot is a reservation: students are served by slot time. Only
tier 0 jumps ahead of earlier slots, and tier 2 waits behind them.
"""

OVERRIDE_SCORE = {'LOW': 20, 'MEDIUM': 55, 'HIGH': 80, 'CRITICAL': 95}
URGENT_SCORE = 70
CRITICAL_SCORE = 90


def effective_score(appointment):
    override = OVERRIDE_SCORE.get(getattr(appointment, 'faculty_priority_override', '') or '')
    if override is not None:
        return override
    return int(getattr(appointment, 'priority_score', 0) or 0)


def is_critical(appointment):
    return bool(appointment.is_emergency) or effective_score(appointment) >= CRITICAL_SCORE


def tier(appointment):
    if appointment.is_emergency or effective_score(appointment) >= URGENT_SCORE:
        return 0
    if getattr(appointment, 'faculty_priority_override', '') == 'LOW':
        return 2
    return 1


def waiting_key(appointment):
    """Order for people who are waiting (nobody is being served yet).

    urgent tier first, then skipped students go behind unskipped ones, urgent students are
    ordered by score, everyone else by booked slot time; created_at / id break ties.
    """
    t = tier(appointment)
    score = effective_score(appointment)
    return (
        t,
        appointment.skip_count,
        -score if t == 0 else 0,
        appointment.requested_time,
        -score,
        appointment.created_at,
        appointment.id,
    )
