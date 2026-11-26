from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [migrations.CreateModel(name="AcademicArtifact", fields=[
        ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
        ("task", models.CharField(choices=[("lesson_plan", "Lesson plan"), ("assignment", "Assignment"), ("question_paper", "Question paper"), ("quiz", "Quiz"), ("summarize", "Notes summary")], max_length=30)),
        ("subject", models.CharField(blank=True, max_length=160)),
        ("topic", models.CharField(blank=True, max_length=240)),
        ("inputs", models.JSONField(blank=True, default=dict)),
        ("output", models.TextField()),
        ("provider", models.CharField(default="RULES", max_length=30)),
        ("created_at", models.DateTimeField(auto_now_add=True)),
        ("faculty", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="academic_artifacts", to=settings.AUTH_USER_MODEL)),
    ], options={"ordering": ["-created_at"]})]
