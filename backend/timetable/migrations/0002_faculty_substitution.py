import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("timetable", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="FacultySubstitution",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("date", models.DateField()),
                ("reason", models.TextField(blank=True)),
                ("status", models.CharField(choices=[("PENDING", "Awaiting substitute response"), ("ACCEPTED", "Accepted"), ("DECLINED", "Declined"), ("CANCELLED", "Cancelled")], default="PENDING", max_length=12)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("original_faculty", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="substitutions_requested", to=settings.AUTH_USER_MODEL)),
                ("substitute_faculty", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="substitutions_assigned", to=settings.AUTH_USER_MODEL)),
                ("timetable_entry", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="substitution_records", to="timetable.timetableentry")),
            ],
            options={"ordering": ["date", "created_at"], "indexes": [
                models.Index(fields=["date", "original_faculty", "status"], name="timetable_date_orig_status_idx"),
                models.Index(fields=["date", "substitute_faculty", "status"], name="timetable_date_sub_status_idx"),
            ]},
        ),
    ]
