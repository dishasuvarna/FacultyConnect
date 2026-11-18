from datetime import timedelta

from django.conf import settings
from django.db import models


DEFAULT_DURATION_MINUTES = 15


class Appointment(models.Model):
    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        APPROVED = 'APPROVED', 'Approved'
        REJECTED = 'REJECTED', 'Rejected'
        COMPLETED = 'COMPLETED', 'Completed'

    # Statuses that occupy a place in a faculty member's queue.
    ACTIVE_STATUSES = (Status.PENDING, Status.APPROVED)
    DEFAULT_DURATION_MINUTES = DEFAULT_DURATION_MINUTES

    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='student_appointments',
    )
    faculty = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='faculty_appointments',
    )
    requested_time = models.DateTimeField()
    # Length of the slot starting at requested_time (used to detect overlaps).
    duration_minutes = models.PositiveSmallIntegerField(default=DEFAULT_DURATION_MINUTES)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING
    )
    # 1..n for active appointments (first come, first served), 0 once finished.
    queue_position = models.IntegerField(default=0)
    reason = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            # Two active appointments can never start at exactly the same moment for one
            # faculty member. Partial overlaps are caught by appointments.slots under a lock.
            models.UniqueConstraint(
                fields=['faculty', 'requested_time'],
                condition=models.Q(status__in=['PENDING', 'APPROVED']),
                name='uniq_active_faculty_slot',
            ),
        ]

    @property
    def end_time(self):
        return self.requested_time + timedelta(minutes=self.duration_minutes)

    def __str__(self):
        return f'{self.student.username} -> {self.faculty.username} ({self.status})'
