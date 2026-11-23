"""Pure interval helpers (minutes since midnight). No Django imports."""


def to_minutes(t):
    return t.hour * 60 + t.minute


def to_hhmm(minutes):
    return f'{minutes // 60:02d}:{minutes % 60:02d}'


def subtract_intervals(base, busy):
    """Return the parts of each (start, end) in ``base`` not covered by ``busy``."""
    busy = sorted(busy)
    result = []
    for b_start, b_end in base:
        cur = b_start
        for s, e in busy:
            if e <= cur or s >= b_end:
                continue
            if s > cur:
                result.append((cur, s))
            cur = max(cur, e)
            if cur >= b_end:
                break
        if cur < b_end:
            result.append((cur, b_end))
    return result
