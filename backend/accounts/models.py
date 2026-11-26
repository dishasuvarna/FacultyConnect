import re
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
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
    designation = models.CharField(max_length=100, blank=True, null=True)
    vtu_id = models.CharField(max_length=50, blank=True, null=True)
    sem = models.IntegerField(blank=True, null=True)
    section = models.CharField(max_length=10, blank=True, default='')
    aadhaar_number = models.CharField(max_length=20, blank=True, null=True)

    def clean(self):
        super().clean()
        if self.role == self.Role.FACULTY and not self.department:
            raise ValidationError(
                {'department': 'Faculty members must be assigned to a department.'}
            )

    def save(self, *args, **kwargs):
        # Superusers (created via `createsuperuser`) are always ADMIN role.
        if self.is_superuser:
            self.role = self.Role.ADMIN
        if self.role == self.Role.FACULTY:
            if self.vtu_id:
                self.vtu_id = self.vtu_id.strip().upper()
                if not self.username:
                    self.username = self.vtu_id
        if self.aadhaar_number:
            self.aadhaar_number = re.sub(r'\s+', '', str(self.aadhaar_number))

        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.username} ({self.role})'
