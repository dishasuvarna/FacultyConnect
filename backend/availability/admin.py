from django.contrib import admin

from .models import FacultyAvailability


@admin.register(FacultyAvailability)
class FacultyAvailabilityAdmin(admin.ModelAdmin):
    list_display = ('faculty', 'status', 'message', 'updated_at')
    list_filter = ('status',)
