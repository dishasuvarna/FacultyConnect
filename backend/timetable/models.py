from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q


class TimetableEntry(models.Model):
    """One block in a faculty member's weekly timetable."""

    class Weekday(models.IntegerChoices):
        MONDAY = 0, 'Monday'
        TUESDAY = 1, 'Tuesday'
        WEDNESDAY = 2, 'Wednesday'
        THURSDAY = 3, 'Thursday'
        FRIDAY = 4, 'Friday'
        SATURDAY = 5, 'Saturday'
        SUNDAY = 6, 'Sunday'

    class EntryType(models.TextChoices):
        CLASS = 'CLASS', 'Class / Lab'
        MEETING = 'MEETING', 'Meeting'
        CONSULTATION = 'CONSULTATION', 'Consultation'
        EXAM = 'EXAM', 'Exam / Invigilation'

    class Source(models.TextChoices):
        IMPORTED = 'IMPORTED', 'Imported from spreadsheet'
        MANUAL = 'MANUAL', 'Added by faculty/admin'

    # Entry types during which students cannot book the faculty member.
    BLOCKING_TYPES = (EntryType.CLASS, EntryType.MEETING, EntryType.EXAM)

    faculty = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='timetable_entries',
    )
    weekday = models.PositiveSmallIntegerField(choices=Weekday.choices)
    start_time = models.TimeField()
    end_time = models.TimeField()
    entry_type = models.CharField(
        max_length=20, choices=EntryType.choices, default=EntryType.CLASS
    )
    title = models.CharField(max_length=255, blank=True)  # subject / meeting name
    section = models.CharField(max_length=100, blank=True)  # e.g. "3A, 3B"
    room = models.CharField(max_length=100, blank=True)
    source = models.CharField(
        max_length=20, choices=Source.choices, default=Source.MANUAL
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['weekday', 'start_time']
        verbose_name_plural = 'timetable entries'
        constraints = [
            models.CheckConstraint(
                condition=Q(end_time__gt=F('start_time')),
                name='timetable_end_after_start',
            ),
            models.UniqueConstraint(
                fields=['faculty', 'weekday', 'start_time', 'end_time'],
                name='timetable_unique_block',
            ),
        ]
        indexes = [models.Index(fields=['faculty', 'weekday'])]

    def __str__(self):
        return (
            f'{self.faculty_id} {self.get_weekday_display()} '
            f'{self.start_time:%H:%M}-{self.end_time:%H:%M} {self.entry_type}'
        )

    @property
    def blocks_booking(self):
        return self.entry_type in self.BLOCKING_TYPES

    @classmethod
    def overlapping(cls, faculty_id, weekday, start, end, exclude_pk=None):
        """Entries of this faculty member that overlap the given time range."""
        qs = cls.objects.filter(
            faculty_id=faculty_id,
            weekday=weekday,
            start_time__lt=end,
            end_time__gt=start,
        )
        if exclude_pk:
            qs = qs.exclude(pk=exclude_pk)
        return qs

    def clean(self):
        super().clean()
        if self.start_time and self.end_time:
            if self.end_time <= self.start_time:
                raise ValidationError({'end_time': 'End time must be after start time.'})
            if self.faculty_id and self.overlapping(
                self.faculty_id, self.weekday, self.start_time, self.end_time, self.pk
            ).exists():
                raise ValidationError('This entry overlaps another entry in the timetable.')



class FacultySubstitution(models.Model):
    """Date-specific, faculty-approved replacement for a timetable block or full day."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "Awaiting substitute response"
        ACCEPTED = "ACCEPTED", "Accepted"
        DECLINED = "DECLINED", "Declined"
        CANCELLED = "CANCELLED", "Cancelled"

    date = models.DateField()
    original_faculty = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name="substitutions_requested",
    )
    substitute_faculty = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name="substitutions_assigned",
    )
    timetable_entry = models.ForeignKey(
        TimetableEntry, on_delete=models.CASCADE, null=True, blank=True,
        related_name="substitution_records",
    )
    reason = models.TextField(blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["date", "created_at"]
        indexes = [
            models.Index(fields=["date", "original_faculty", "status"], name="timetable_date_orig_status_idx"),
            models.Index(fields=["date", "substitute_faculty", "status"], name="timetable_date_sub_status_idx"),
        ]

    def __str__(self):
        return f"{self.original_faculty_id} → {self.substitute_faculty_id} on {self.date}"


class FacultyPeriodSwap(models.Model):
    """A date-specific two-way period exchange, activated only after peer approval."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "Awaiting peer approval"
        ACCEPTED = "ACCEPTED", "Accepted"
        DECLINED = "DECLINED", "Declined"
        CANCELLED = "CANCELLED", "Cancelled"

    date = models.DateField()
    requester = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name="period_swaps_requested",
    )
    peer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name="period_swaps_received",
    )
    requester_entry = models.ForeignKey(
        TimetableEntry, on_delete=models.CASCADE, related_name="swaps_as_requester",
    )
    peer_entry = models.ForeignKey(
        TimetableEntry, on_delete=models.CASCADE, related_name="swaps_as_peer",
    )
    reason = models.TextField(blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["date", "created_at"]
        indexes = [
            models.Index(fields=["date", "requester", "status"], name="period_swap_req_status_idx"),
            models.Index(fields=["date", "peer", "status"], name="period_swap_peer_status_idx"),
        ]

    def __str__(self):
        return f"{self.requester_id} ↔ {self.peer_id} on {self.date}"
