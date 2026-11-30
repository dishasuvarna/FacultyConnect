from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('timetable', '0003_faculty_period_swap'),
    ]

    operations = [
        migrations.AlterField(
            model_name='timetableentry',
            name='entry_type',
            field=models.CharField(
                choices=[
                    ('CLASS', 'Class / Lab'),
                    ('MEETING', 'Meeting'),
                    ('CONSULTATION', 'Consultation'),
                    ('EXAM', 'Exam / Invigilation'),
                ],
                default='CLASS',
                max_length=20,
            ),
        ),
    ]
