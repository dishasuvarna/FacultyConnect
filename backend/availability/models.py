from django.conf import settings
from django.db import models


class FacultyAvailability(models.Model):
  class Status(models.TextChoices):
    AVAILABLE = 'AVAILABLE', 'Available'
    IN_CLASS = 'IN_CLASS', 'In Class'
    IN_MEETING = 'IN_MEETING', 'In Meeting'
    BUSY = 'BUSY', 'Busy'
    OFFLINE = 'OFFLINE', 'Offline'

  faculty = models.OneToOneField(
      settings.AUTH_USER_MODEL,
      on_delete=models.CASCADE,
      related_name='availability',
  )
  status = models.CharField(
      max_length=20, choices=Status.choices, default=Status.OFFLINE
  )
  message = models.CharField(
      max_length=255, blank=True, null=True
  )  # e.g., "In lecture till 3 PM"
  updated_at = models.DateTimeField(auto_now=True)

  def __str__(self):
    return f'{self.faculty.username} - {self.status}'


class FacultyPresence(models.Model):
    """Optional campus presence from the faculty member's phone.

    Privacy by design: only an inside/outside answer and its time are stored. Coordinates
    are checked against the campus zones when they arrive and then thrown away. Sharing is
    opt-in and can be switched off at any time (which also erases the last answer).
    """

    faculty = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='presence'
    )
    share_location = models.BooleanField(default=False)
    last_ping_at = models.DateTimeField(null=True, blank=True)
    last_inside = models.BooleanField(default=False)

    def __str__(self):
        return f'{self.faculty.username} presence (sharing={self.share_location})'


class NoDeviceWindow(models.Model):
    """A period when phones are not allowed (exams, evaluations). Declared by an admin.

    During a window nobody is treated as absent because their phone is silent, faculty are
    shown as busy, and the server refuses to record any location.
    """

    name = models.CharField(max_length=120)  # e.g. "Mid-term exams"
    start = models.DateTimeField()
    end = models.DateTimeField()
    department = models.CharField(
        max_length=100, blank=True,
        help_text='Leave empty for the whole campus; otherwise only that department.',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['start']
        constraints = [
            models.CheckConstraint(condition=models.Q(end__gt=models.F('start')), name='nodevice_end_after_start'),
        ]

    def __str__(self):
        return f'{self.name} ({self.start:%d %b %H:%M} - {self.end:%H:%M})'
