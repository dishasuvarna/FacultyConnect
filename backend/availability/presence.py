"""Campus presence from an (optional) phone location, without trusting the phone.

Why this exists
---------------
Faculty are often not allowed to carry a phone into a class, a lab or an exam hall. A phone
that stops reporting therefore means *nothing* by itself. The rules below make sure silence
is never read as "absent", and that the timetable always outranks the GPS.

Order of decision (first match wins)
------------------------------------
1. Faculty has not opted in ........ NOT_SHARING. Manual status is used unchanged.
2. Admin-declared no-device window .. NO_PHONE_ZONE (e.g. "Mid-term exams, 10:00-13:00").
                                      Status BUSY. Locations are not even accepted.
3. Timetable block right now ........ NO_PHONE_ZONE. Class -> IN_CLASS, meeting ->
                                      IN_MEETING, exam duty -> BUSY.
4. A block ended a moment ago ....... ON_CAMPUS (inferred, low confidence) for
                                      CARRY_FORWARD_MINUTES, because the phone is still
                                      in the bag / locker and has not reported yet.
5. Fresh ping (<= STALE_AFTER_MINUTES)  ON_CAMPUS or OFF_CAMPUS.
6. Anything else .................... UNKNOWN. Manual status is used unchanged; we never
                                      flip a faculty member to Offline because of silence.

Only an inside/outside answer and its time are ever kept, never coordinates.
No Django imports: runs without a database.
"""
import math
from datetime import timedelta

STALE_AFTER_MINUTES = 15       # a ping older than this no longer says where they are
CARRY_FORWARD_MINUTES = 20     # after a no-phone block: assume still on campus
MAX_ACCURACY_METERS = 150      # coarser fixes are ignored (indoors / bad signal)

NOT_SHARING = 'NOT_SHARING'
NO_PHONE_ZONE = 'NO_PHONE_ZONE'
ON_CAMPUS = 'ON_CAMPUS'
OFF_CAMPUS = 'OFF_CAMPUS'
UNKNOWN = 'UNKNOWN'

LABELS = {
    NOT_SHARING: 'Location not shared',
    NO_PHONE_ZONE: 'Phone-free period',
    ON_CAMPUS: 'On campus',
    OFF_CAMPUS: 'Not on campus',
    UNKNOWN: 'Location unknown',
}

_BLOCK_STATUS = {'CLASS': 'IN_CLASS', 'MEETING': 'IN_MEETING', 'EXAM': 'BUSY'}
_BLOCK_TEXT = {'CLASS': 'In class', 'MEETING': 'In a meeting', 'EXAM': 'On exam duty'}
_EXPLICIT = ('BUSY', 'IN_CLASS', 'IN_MEETING')  # statuses the faculty member set on purpose


def distance_m(lat1, lng1, lat2, lng2):
    """Great-circle distance in metres."""
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def inside_any(lat, lng, geofences):
    """True when the point is within any (lat, lng, radius_m) campus zone."""
    return any(distance_m(lat, lng, glat, glng) <= radius for glat, glng, radius in geofences)


def active_window(now, windows):
    """First (start, end, name) no-device window that covers ``now``."""
    return next((w for w in windows if w[0] <= now < w[1]), None)


def active_block(now, blocks):
    """First (start, end, kind, title) timetable block that covers ``now``."""
    return next((b for b in blocks if b[0] <= now < b[1]), None)


def phone_expected_silent(now, blocks, windows):
    """True while a phone is not allowed / not expected (so pings must not be recorded)."""
    return bool(active_window(now, windows) or active_block(now, blocks))


def resolve(now, consented, manual_status, last_ping_at, last_inside, blocks, windows):
    """Presence state, a human reason and the status students should see.

    ``blocks``: [(start, end, kind, title)] blocking timetable entries of today
    (kind CLASS / MEETING / EXAM). ``windows``: [(start, end, name)] no-device windows.
    """
    def out(state, reason, status, confidence):
        return {
            'state': state, 'label': LABELS[state], 'reason': reason,
            'effective_status': status, 'confidence': confidence,
        }

    if not consented:
        return out(NOT_SHARING, '', manual_status, 'NONE')

    window = active_window(now, windows)
    if window:
        return out(NO_PHONE_ZONE, f'{window[2]}: phones are not allowed', 'BUSY', 'HIGH')

    block = active_block(now, blocks)
    if block:
        kind, title = block[2], block[3]
        text = _BLOCK_TEXT.get(kind, 'Busy') + (f' ({title})' if title else '')
        return out(NO_PHONE_ZONE, f'{text}: phone not expected', _BLOCK_STATUS.get(kind, 'BUSY'), 'HIGH')

    fresh = (
        last_ping_at is not None
        and timedelta(0) <= now - last_ping_at <= timedelta(minutes=STALE_AFTER_MINUTES)
    )

    just_ended = max(
        (b[1] for b in blocks if b[1] <= now <= b[1] + timedelta(minutes=CARRY_FORWARD_MINUTES)),
        default=None,
    )
    if just_ended and not (fresh and last_ping_at >= just_ended):
        # A phone-free period just ended and the phone has not reported since. They are
        # almost certainly still here; do not show "unknown" or "offline".
        return out(ON_CAMPUS, 'Just finished a phone-free period', _on_campus_status(manual_status), 'LOW')

    if fresh:
        if last_inside:
            return out(ON_CAMPUS, '', _on_campus_status(manual_status), 'HIGH')
        return out(OFF_CAMPUS, '', 'OFFLINE', 'HIGH')

    return out(UNKNOWN, 'No recent location (phone may be off or left behind)', manual_status, 'NONE')


def _on_campus_status(manual_status):
    """Being on campus lifts OFFLINE, but never overrides a status set on purpose."""
    return manual_status if manual_status in _EXPLICIT or manual_status == 'AVAILABLE' else 'AVAILABLE'
