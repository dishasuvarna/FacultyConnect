from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework.exceptions import ValidationError


def parse_since(request):
    """Parse the optional ?since=<ISO 8601 datetime> query parameter.

    Used by the frontend to poll for changes. Remember to URL-encode '+' in
    time zone offsets as %2B (or use 'Z').
    """
    raw = request.query_params.get('since')
    if not raw:
        return None
    value = parse_datetime(raw)
    if value is None:
        raise ValidationError(
            {'since': 'Use an ISO 8601 datetime, e.g. 2026-11-13T10:30:00Z'}
        )
    if timezone.is_naive(value):
        value = timezone.make_aware(value)
    return value
