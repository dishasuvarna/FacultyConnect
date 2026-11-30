"""Warn approved students when a consultation is running over its booked time.

Overruns happen while nobody touches the queue, so run this every few minutes in
production (cron / Render cron job):

    python manage.py notify_overruns
"""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from appointments.models import Appointment
from appointments.services import refresh_delays


class Command(BaseCommand):
    help = 'Notify students delayed by a consultation that ran over its booked time.'

    def handle(self, *args, **options):
        User = get_user_model()
        faculty_ids = Appointment.objects.filter(
            status=Appointment.Status.SERVING
        ).values_list('faculty_id', flat=True).distinct()
        total = 0
        for faculty in User.objects.filter(pk__in=faculty_ids):
            total += len(refresh_delays(faculty))
        self.stdout.write(f'Notified {total} student(s).')
