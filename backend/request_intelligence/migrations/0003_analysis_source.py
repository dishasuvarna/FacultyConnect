from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("request_intelligence", "0002_request_recurrence")]

    operations = [
        migrations.AddField(
            model_name="studentrequest",
            name="analysis_source",
            field=models.CharField(default="RULES", max_length=12),
        ),
    ]
