from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("appointments", "0008_appointment_ai_analysis_appointment_ai_source_and_more")]

    operations = [
        migrations.AddField(
            model_name="appointment",
            name="faculty_response_reason",
            field=models.TextField(blank=True, default=""),
        ),
    ]
