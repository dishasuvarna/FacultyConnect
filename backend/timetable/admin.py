from django.contrib import admin

from .models import TimetableEntry, FacultySubstitution, FacultyPeriodSwap


@admin.register(TimetableEntry)
class TimetableEntryAdmin(admin.ModelAdmin):
    list_display = ('faculty', 'weekday', 'start_time', 'end_time', 'entry_type', 'title', 'section', 'room', 'source')
    list_filter = ('entry_type', 'weekday', 'source')
    search_fields = ('faculty__first_name', 'faculty__username', 'title', 'section')

admin.site.register(FacultySubstitution)

admin.site.register(FacultyPeriodSwap)
