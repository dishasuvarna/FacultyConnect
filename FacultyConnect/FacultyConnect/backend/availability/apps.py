from django.apps import AppConfig


class AvailabilityConfig(AppConfig):
    name = 'availability'

    def ready(self):
        from . import signals  # noqa: F401
