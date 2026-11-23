from django.db.models.signals import post_save
from django.dispatch import receiver
from availability.models import FacultyAvailability
from realtime.events import broadcast_availability_updated


@receiver(post_save, sender=FacultyAvailability)
def availability_saved_handler(sender, instance, **kwargs):
    broadcast_availability_updated(instance)

