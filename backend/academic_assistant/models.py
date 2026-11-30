from django.conf import settings
from django.db import models

class AcademicArtifact(models.Model):
    TASK_CHOICES = [
        ("lesson_plan", "Lesson plan"), ("assignment", "Assignment"),
        ("question_paper", "Question paper"), ("quiz", "Quiz"),
        ("summarize", "Notes summary"),
    ]
    faculty = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="academic_artifacts")
    task = models.CharField(max_length=30, choices=TASK_CHOICES)
    subject = models.CharField(max_length=160, blank=True)
    topic = models.CharField(max_length=240, blank=True)
    inputs = models.JSONField(default=dict, blank=True)
    output = models.TextField()
    provider = models.CharField(max_length=30, default="RULES")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
