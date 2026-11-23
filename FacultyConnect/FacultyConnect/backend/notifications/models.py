from django.conf import settings
from django.db import models
from django.utils import timezone


class Notification(models.Model):
    class Category(models.TextChoices):
        STATUS_CHANGE = 'STATUS_CHANGE', 'Status Change'
        TURN_APPROACHING = 'TURN_APPROACHING', 'Turn Approaching'
        TURN_CALLED = 'TURN_CALLED', 'Turn Called'
        QUEUE_UPDATE = 'QUEUE_UPDATE', 'Queue Update'
        TIMETABLE = 'TIMETABLE', 'Timetable'
        SYSTEM = 'SYSTEM', 'System'

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notifications',
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='actor_notifications',
    )
    category = models.CharField(
        max_length=30, choices=Category.choices, default=Category.STATUS_CHANGE
    )
    title = models.CharField(max_length=255)
    message = models.TextField()
    appointment = models.ForeignKey(
        'appointments.Appointment',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='notifications',
    )
    is_read = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)
    email_sent = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['recipient', 'is_read', '-created_at']),
        ]

    def mark_read(self):
        if not self.is_read:
            self.is_read = True
            self.read_at = timezone.now()
            self.save(update_fields=['is_read', 'read_at'])

    def __str__(self):
        return f'{self.recipient.username} - {self.title}'


class NotificationPreference(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notification_preference',
    )
    email_on_approved = models.BooleanField(default=True)
    email_on_rejected = models.BooleanField(default=True)
    email_on_turn_approaching = models.BooleanField(default=True)
    email_on_turn_called = models.BooleanField(default=True)
    email_on_cancelled = models.BooleanField(default=False)
    in_app_enabled = models.BooleanField(default=True)

    def __str__(self):
        return f'Preferences for {self.user.username}'
