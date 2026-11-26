from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('appointments', '0009_appointment_faculty_response_reason'),
    ]

    operations = [
        migrations.AddField(
            model_name='appointment',
            name='time_mode',
            field=models.CharField(
                choices=[
                    ('CHOSEN', 'Chosen by the student'),
                    ('AUTO', 'Assigned automatically (earliest available)'),
                ],
                default='CHOSEN',
                max_length=8,
            ),
        ),
        migrations.AddField(
            model_name='appointment',
            name='deadline',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='appointment',
            name='original_time',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='appointment',
            name='reschedule_count',
            field=models.PositiveSmallIntegerField(default=0),
        ),
    ]
