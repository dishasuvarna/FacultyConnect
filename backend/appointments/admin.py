from django.contrib import admin

from .models import Appointment


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = ('student', 'faculty', 'requested_time', 'status', 'queue_position')
    list_filter = ('status',)
