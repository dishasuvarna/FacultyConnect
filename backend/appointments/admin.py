from django.contrib import admin

from .models import Appointment


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = ('token', 'student', 'faculty', 'requested_time', 'status', 'queue_position', 'checked_in_at')
    list_filter = ('status',)
    readonly_fields = ('token',)
