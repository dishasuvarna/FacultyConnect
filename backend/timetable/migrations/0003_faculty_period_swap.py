import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("timetable", "0002_faculty_substitution"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="FacultyPeriodSwap",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("date", models.DateField()),
                ("reason", models.TextField(blank=True)),
                ("status", models.CharField(choices=[("PENDING", "Awaiting peer approval"), ("ACCEPTED", "Accepted"), ("DECLINED", "Declined"), ("CANCELLED", "Cancelled")], default="PENDING", max_length=12)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("peer", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="period_swaps_received", to=settings.AUTH_USER_MODEL)),
                ("requester", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="period_swaps_requested", to=settings.AUTH_USER_MODEL)),
                ("peer_entry", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="swaps_as_peer", to="timetable.timetableentry")),
                ("requester_entry", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="swaps_as_requester", to="timetable.timetableentry")),
            ],
            options={"ordering": ["date", "created_at"], "indexes": [
                models.Index(fields=["date", "requester", "status"], name="period_swap_req_status_idx"),
                models.Index(fields=["date", "peer", "status"], name="period_swap_peer_status_idx"),
            ]},
        ),
    ]
