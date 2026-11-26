from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User

_EXTRA = ('FacultyConnect', {'fields': ('role', 'department', 'cabin_number', 'sem', 'section')})


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (_EXTRA,)
    add_fieldsets = UserAdmin.add_fieldsets + (_EXTRA,)
    list_display = UserAdmin.list_display + ('role', 'department')
    list_filter = UserAdmin.list_filter + ('role',)
