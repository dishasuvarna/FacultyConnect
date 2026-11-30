# import secrets
# from datetime import timedelta

# from django.conf import settings
# from django.db import models


# DEFAULT_DURATION_MINUTES = 15
# TOKEN_ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'  # no 0/O/1/I to avoid misreading
# TOKEN_LENGTH = 6


# class Appointment(models.Model):
#     class Status(models.TextChoices):
#         PENDING = 'PENDING', 'Pending'
#         APPROVED = 'APPROVED', 'Approved'
#         REJECTED = 'REJECTED', 'Rejected'
#         COMPLETED = 'COMPLETED', 'Completed'
#         SERVING = 'SERVING', 'Serving'
#         CANCELLED = 'CANCELLED', 'Cancelled'
#         NO_SHOW = 'NO_SHOW', 'No-show'

#     # Statuses that occupy a place in a faculty member's queue.
#     ACTIVE_STATUSES = (Status.PENDING, Status.APPROVED, Status.SERVING)
#     DEFAULT_DURATION_MINUTES = DEFAULT_DURATION_MINUTES

#     student = models.ForeignKey(
#         settings.AUTH_USER_MODEL,
#         on_delete=models.CASCADE,
#         related_name='student_appointments',
#     )
#     faculty = models.ForeignKey(
#         settings.AUTH_USER_MODEL,
#         on_delete=models.CASCADE,
#         related_name='faculty_appointments',
#     )
#     requested_time = models.DateTimeField()
#     # Length of the slot starting at requested_time (used to detect overlaps).
#     duration_minutes = models.PositiveSmallIntegerField(default=DEFAULT_DURATION_MINUTES)
#     status = models.CharField(
#         max_length=20, choices=Status.choices, default=Status.PENDING
#     )
#     # 1..n for active appointments (being served first, then first come first served;
#     # skipped students go behind), 0 once finished.
#     queue_position = models.IntegerField(default=0)
#     # Short unique code shown to the student and read by the faculty (also usable for QR).
#     token = models.CharField(max_length=12, unique=True, null=True, blank=True, editable=False)
#     checked_in_at = models.DateTimeField(null=True, blank=True)
#     # Actual consultation start/end: the data the waiting-time prediction learns from.
#     started_at = models.DateTimeField(null=True, blank=True)
#     finished_at = models.DateTimeField(null=True, blank=True)
#     skip_count = models.PositiveSmallIntegerField(default=0)
#     reason = models.TextField(blank=True, null=True)
#     created_at = models.DateTimeField(auto_now_add=True)
#     updated_at = models.DateTimeField(auto_now=True)

#     class Meta:
#         constraints = [
#             # Two active appointments can never start at exactly the same moment for one
#             # faculty member. Partial overlaps are caught by appointments.slots under a lock.
#             models.UniqueConstraint(
#                 fields=['faculty', 'requested_time'],
#                 condition=models.Q(status__in=['PENDING', 'APPROVED', 'SERVING']),
#                 name='uniq_active_faculty_slot',
#             ),
#         ]

#     def save(self, *args, **kwargs):
#         if not self.token:
#             self.token = self.generate_token()
#             if 'update_fields' in kwargs and kwargs['update_fields'] is not None:
#                 kwargs['update_fields'] = list(kwargs['update_fields']) + ['token']
#         super().save(*args, **kwargs)

#     @classmethod
#     def generate_token(cls):
#         while True:
#             token = ''.join(secrets.choice(TOKEN_ALPHABET) for _ in range(TOKEN_LENGTH))
#             if not cls.objects.filter(token=token).exists():
#                 return token

#     @property
#     def end_time(self):
#         return self.requested_time + timedelta(minutes=self.duration_minutes)

#     def __str__(self):
#         return f'{self.student.username} -> {self.faculty.username} ({self.status})'


# class AppointmentFeedback(models.Model):
#     """Student feedback and rating (1-5 stars) after consultation."""

#     appointment = models.OneToOneField(
#         Appointment,
#         on_delete=models.CASCADE,
#         related_name='feedback',
#     )
#     student = models.ForeignKey(
#         settings.AUTH_USER_MODEL,
#         on_delete=models.CASCADE,
#         related_name='appointment_feedbacks',
#     )
#     rating = models.PositiveSmallIntegerField(default=5)  # 1 to 5 stars
#     comments = models.TextField(blank=True)
#     created_at = models.DateTimeField(auto_now_add=True)

#     class Meta:
#         ordering = ['-created_at']

#     def __str__(self):
#         return f'{self.student.username} -> {self.appointment.faculty.username} ({self.rating} stars)'




import secrets
from datetime import timedelta

from django.conf import settings
from django.db import models


DEFAULT_DURATION_MINUTES = 15
TOKEN_ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
TOKEN_LENGTH = 6


class Appointment(models.Model):

    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        APPROVED = 'APPROVED', 'Approved'
        REJECTED = 'REJECTED', 'Rejected'
        COMPLETED = 'COMPLETED', 'Completed'
        SERVING = 'SERVING', 'Serving'
        CANCELLED = 'CANCELLED', 'Cancelled'
        NO_SHOW = 'NO_SHOW', 'No-show'

    ACTIVE_STATUSES = (
        Status.PENDING,
        Status.APPROVED,
        Status.SERVING
    )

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

    duration_minutes = models.PositiveSmallIntegerField(
        default=DEFAULT_DURATION_MINUTES
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING
    )

    queue_position = models.IntegerField(default=0)

    token = models.CharField(
        max_length=12,
        unique=True,
        null=True,
        blank=True,
        editable=False
    )

    checked_in_at = models.DateTimeField(null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    skip_count = models.PositiveSmallIntegerField(default=0)

    reason = models.TextField(blank=True, null=True)
    faculty_response_reason = models.TextField(blank=True, default='')

    # =====================================
    # AI PRIORITY AND REQUEST ANALYSIS
    # =====================================

    priority = models.CharField(
        max_length=10,
        default='MEDIUM',
        db_index=True
    )

    priority_score = models.PositiveSmallIntegerField(
        default=40
    )

    ai_analysis = models.JSONField(
        default=dict,
        blank=True
    )

    ai_source = models.CharField(
        max_length=20,
        default='RULES'
    )

    # =====================================
    # EMERGENCY DETECTION
    # =====================================

    is_emergency = models.BooleanField(
        default=False,
        db_index=True
    )

    # =====================================
    # SIMILAR REQUEST GROUPING
    # =====================================

    # Stores IDs of related student appointments.
    # Each student still retains an independent token.
    similar_issue_ids = models.JSONField(
        default=list,
        blank=True
    )

    # =====================================
    # FACULTY PRIORITY OVERRIDE
    # =====================================

    faculty_priority_override = models.CharField(
        max_length=10,
        blank=True,
        default=''
    )

    faculty_override_reason = models.CharField(
        max_length=500,
        blank=True,
        default=''
    )

    # =====================================
    # UNIFIED REQUEST + SCHEDULING
    # =====================================

    class TimeMode(models.TextChoices):
        CHOSEN = 'CHOSEN', 'Chosen by the student'
        AUTO = 'AUTO', 'Assigned automatically (earliest available)'

    # AUTO slots are tentative while PENDING: the planner may move them when a higher
    # priority request arrives or a slot is freed. They become fixed once approved.
    time_mode = models.CharField(
        max_length=8,
        choices=TimeMode.choices,
        default=TimeMode.CHOSEN,
    )

    # Optional deadline the student gave ("assignment due Friday"); feeds the priority score.
    deadline = models.DateTimeField(null=True, blank=True)

    # First time shown to the student and how often the planner has moved it since.
    original_time = models.DateTimeField(null=True, blank=True)
    reschedule_count = models.PositiveSmallIntegerField(default=0)

    # Delay (minutes) the student was last told about because an earlier consultation ran
    # over its booked time; used so students are only re-notified when it grows.
    notified_delay_minutes = models.PositiveSmallIntegerField(default=0)

    # Student chose to leave and be called shortly before their turn ("hold my place").
    hold_place = models.BooleanField(default=False)
    hold_alerted = models.BooleanField(default=False)
    # The faculty member is free early and this checked-in student was told to come in.
    early_call_notified = models.BooleanField(default=False)
    # Set on the continuation booked when a consultation "needs follow-up".
    follow_up_of = models.ForeignKey(
        'self', null=True, blank=True, on_delete=models.SET_NULL, related_name='follow_ups'
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['faculty', 'requested_time'],
                condition=models.Q(
                    status__in=['PENDING', 'APPROVED', 'SERVING']
                ),
                name='uniq_active_faculty_slot',
            ),
        ]

    def save(self, *args, **kwargs):

        if not self.token:
            self.token = self.generate_token()

            if (
                'update_fields' in kwargs
                and kwargs['update_fields'] is not None
            ):
                kwargs['update_fields'] = (
                    list(kwargs['update_fields']) + ['token']
                )

        super().save(*args, **kwargs)

    @classmethod
    def generate_token(cls):

        while True:
            token = ''.join(
                secrets.choice(TOKEN_ALPHABET)
                for _ in range(TOKEN_LENGTH)
            )

            if not cls.objects.filter(token=token).exists():
                return token

    @property
    def end_time(self):
        return self.requested_time + timedelta(
            minutes=self.duration_minutes
        )

    def __str__(self):
        return (
            f'{self.student.username} -> '
            f'{self.faculty.username} ({self.status})'
        )


class AppointmentFeedback(models.Model):

    """Student feedback and rating after consultation."""

    appointment = models.OneToOneField(
        Appointment,
        on_delete=models.CASCADE,
        related_name='feedback',
    )

    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='appointment_feedbacks',
    )

    rating = models.PositiveSmallIntegerField(default=5)

    comments = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return (
            f'{self.student.username} -> '
            f'{self.appointment.faculty.username} '
            f'({self.rating} stars)'
        )
