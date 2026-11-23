from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import FacultyAvailability


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def ensure_availability_for_faculty(sender, instance, **kwargs):
    """Every faculty user always has an availability record."""
    if instance.role == 'FACULTY':
        FacultyAvailability.objects.get_or_create(faculty=instance)
