from django.contrib import admin

from .models import FacultyAvailability, FacultyPresence, NoDeviceWindow


@admin.register(FacultyAvailability)
class FacultyAvailabilityAdmin(admin.ModelAdmin):
    list_display = ('faculty', 'status', 'message', 'updated_at')
    list_filter = ('status',)


@admin.register(NoDeviceWindow)
class NoDeviceWindowAdmin(admin.ModelAdmin):
    list_display = ('name', 'start', 'end', 'department')


@admin.register(FacultyPresence)
class FacultyPresenceAdmin(admin.ModelAdmin):
    list_display = ('faculty', 'share_location', 'last_inside', 'last_ping_at')
