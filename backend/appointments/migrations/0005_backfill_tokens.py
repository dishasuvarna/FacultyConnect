import secrets

from django.db import migrations

ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'


def backfill_tokens(apps, schema_editor):
    Appointment = apps.get_model('appointments', 'Appointment')
    used = set(Appointment.objects.exclude(token__isnull=True).values_list('token', flat=True))
    for appointment in Appointment.objects.filter(token__isnull=True):
        while True:
            token = ''.join(secrets.choice(ALPHABET) for _ in range(6))
            if token not in used:
                break
        used.add(token)
        appointment.token = token
        appointment.save(update_fields=['token'])


class Migration(migrations.Migration):

    dependencies = [
        ('appointments', '0004_queue_fields'),
    ]

    operations = [
        migrations.RunPython(backfill_tokens, migrations.RunPython.noop),
    ]
