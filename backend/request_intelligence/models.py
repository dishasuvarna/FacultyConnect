from django.conf import settings
from django.db import models
from django.utils import timezone


class IssueGroup(models.Model):
    title = models.CharField(max_length=240, blank=True)
    normalized_summary = models.TextField(blank=True)
    embedding = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def affected_students(self):
        return self.requests.values("student_id").distinct().count()


class StudentRequest(models.Model):
    class Kind(models.TextChoices):
        ACADEMIC = "ACADEMIC", "Academic"
        URGENT_ACADEMIC = "URGENT_ACADEMIC", "Urgent academic"
        ADMIN = "ADMIN", "Administrative emergency"
        SAFETY = "SAFETY", "Safety / medical emergency"
    class Priority(models.TextChoices):
        CRITICAL = "CRITICAL", "Critical"
        HIGH = "HIGH", "High"
        MEDIUM = "MEDIUM", "Medium"
        LOW = "LOW", "Low"
    class Status(models.TextChoices):
        NEW = "NEW", "New"
        REVIEWING = "REVIEWING", "Reviewing"
        INFO = "INFO", "More information requested"
        ACCEPTED = "ACCEPTED", "Accepted"
        DECLINED = "DECLINED", "Declined"
        RESOLVED = "RESOLVED", "Resolved"
        ESCALATED = "ESCALATED", "Escalated"

    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="intelligent_requests")
    faculty = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="assigned_intelligent_requests")
    original_message = models.TextField()
    transcript = models.TextField(blank=True)
    deadline = models.DateTimeField(null=True, blank=True)
    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.ACADEMIC)
    priority = models.CharField(max_length=10, choices=Priority.choices, default=Priority.MEDIUM)
    score = models.PositiveSmallIntegerField(default=0)
    ai_summary = models.TextField(blank=True)
    reasoning = models.TextField(blank=True)
    extracted = models.JSONField(default=dict, blank=True)
    confidence = models.FloatField(default=0)
    analysis_source = models.CharField(max_length=12, default="RULES")
    recurrence_count = models.PositiveSmallIntegerField(default=0)
    previous_declines = models.PositiveSmallIntegerField(default=0)
    recurrence_bonus = models.PositiveSmallIntegerField(default=0)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.NEW)
    group = models.ForeignKey(IssueGroup, on_delete=models.SET_NULL, null=True, blank=True, related_name="requests")
    idempotency_key = models.CharField(max_length=100, null=True, blank=True)
    faculty_override_reason = models.TextField(blank=True)
    override_priority = models.CharField(max_length=10, choices=Priority.choices, blank=True)
    response_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(default=timezone.now, editable=False, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-score", "created_at", "id"]
        constraints = [
            models.UniqueConstraint(fields=["student", "idempotency_key"], condition=models.Q(idempotency_key__isnull=False), name="uniq_student_request_idem")
        ]
        indexes = [models.Index(fields=["faculty", "status", "priority"], name="request_int_faculty_status_idx"), models.Index(fields=["group", "created_at"], name="request_int_group_created_idx")]


class RequestAudit(models.Model):
    request = models.ForeignKey(StudentRequest, on_delete=models.CASCADE, related_name="audit_events")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    event = models.CharField(max_length=40)
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class EmergencyContact(models.Model):
    name = models.CharField(max_length=120)
    phone = models.CharField(max_length=30)
    role = models.CharField(max_length=120, blank=True)
    active = models.BooleanField(default=True)
    def __str__(self):
        return f"{self.name} ({self.phone})"


class FacultyExpertise(models.Model):
    faculty = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="request_expertise")
    subjects = models.JSONField(default=list, blank=True)
    courses = models.JSONField(default=list, blank=True)
    keywords = models.JSONField(default=list, blank=True)
    max_open_requests = models.PositiveSmallIntegerField(default=25)
    def __str__(self):
        return f"Expertise: {self.faculty}"
