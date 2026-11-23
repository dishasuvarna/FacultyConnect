from rest_framework.permissions import BasePermission

from .models import User


class IsFaculty(BasePermission):
    message = 'Only faculty members can perform this action.'

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user and user.is_authenticated and user.role == User.Role.FACULTY
        )


class IsAdmin(BasePermission):
    message = 'Only administrators can perform this action.'

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user and user.is_authenticated and (user.role == User.Role.ADMIN or user.is_superuser)
        )
