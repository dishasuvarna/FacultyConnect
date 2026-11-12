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