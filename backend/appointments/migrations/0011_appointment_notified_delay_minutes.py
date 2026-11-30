from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('appointments', '0010_unified_request_scheduling'),
    ]

    operations = [
        migrations.AddField(
            model_name='appointment',
            name='notified_delay_minutes',
            field=models.PositiveSmallIntegerField(default=0),
        ),
    ]
