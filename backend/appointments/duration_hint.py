"""Suggested booking length, because the real conversation is rarely what the form said.

Pure Python (no Django). Two signals:
* how long this faculty member's consultations really last (their own recent average);
* words in the request that usually mean a longer discussion (project review, viva ...).
The student can always pick any length from MIN to MAX; this only suggests one.
"""
import math

MIN_SUGGESTED = 15
MAX_SUGGESTED = 60
MIN_SAMPLE = 3  # fewer finished consultations than this: the average says nothing yet

LONG_WORDS = (
    'project', 'thesis', 'viva', 'research', 'paper', 'report', 'review', 'internship',
    'placement', 'recommendation', 'seminar', 'dissertation', 'mentoring', 'career',
    'proposal', 'presentation', 'publication',
)


def suggest_minutes(avg_minutes, sample_count, reason=''):
    """Return ``{'minutes': int, 'basis': [str, ...]}``; minutes is a multiple of 5."""
    basis = []
    minutes = MIN_SUGGESTED
    if sample_count >= MIN_SAMPLE and avg_minutes:
        from_history = int(math.ceil(avg_minutes / 5.0) * 5)
        if from_history > minutes:
            minutes = from_history
            basis.append(f'their recent consultations last about {from_history} min')
    text = (reason or '').lower()
    hit = next((w for w in LONG_WORDS if w in text), None)
    if hit:
        minutes += 15
        basis.append(f'"{hit}" requests usually need more time')
    minutes = max(MIN_SUGGESTED, min(MAX_SUGGESTED, minutes))
    return {'minutes': minutes, 'basis': basis}
