from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("request_intelligence", "0001_initial")]

    operations = [
        migrations.AddField(
            model_name="studentrequest", name="recurrence_count",
            field=models.PositiveSmallIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="studentrequest", name="previous_declines",
            field=models.PositiveSmallIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="studentrequest", name="recurrence_bonus",
            field=models.PositiveSmallIntegerField(default=0),
        ),
    ]
