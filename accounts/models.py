from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
  class Role(models.TextChoices):
    STUDENT = 'STUDENT', 'Student'
    FACULTY = 'FACULTY', 'Faculty'
    ADMIN = 'ADMIN', 'Admin'

  role = models.CharField(
      max_length=20, choices=Role.choices, default=Role.STUDENT
  )
  department = models.CharField(max_length=100, blank=True, null=True)
  cabin_number = models.CharField(max_length=50, blank=True, null=True)

  def __str__(self):
    return f'{self.username} ({self.role})'