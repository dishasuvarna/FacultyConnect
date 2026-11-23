from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('appointments', '0005_backfill_tokens'),
    ]

    operations = [
        migrations.AlterField(
            model_name='appointment',
            name='token',
            field=models.CharField(blank=True, editable=False, max_length=12, null=True, unique=True),
        ),
        migrations.RemoveConstraint(
            model_name='appointment',
            name='uniq_active_faculty_slot',
        ),
        migrations.AddConstraint(
            model_name='appointment',
            constraint=models.UniqueConstraint(
                condition=models.Q(('status__in', ['PENDING', 'APPROVED', 'SERVING'])),
                fields=('faculty', 'requested_time'),
                name='uniq_active_faculty_slot',
            ),
        ),
    ]
