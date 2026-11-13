from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework import serializers

from .models import Appointment

User = get_user_model()

# Allowed status transitions (anything else is rejected).
TRANSITIONS = {
    'PENDING': {'APPROVED', 'REJECTED'},
    'APPROVED': {'COMPLETED', 'REJECTED'},
    'REJECTED': set(),
    'COMPLETED': set(),
}


def _check_future(value):
    if value <= timezone.now():
        raise serializers.ValidationError('Requested time must be in the future.')
    return value


class AppointmentSerializer(serializers.ModelSerializer):
    """Read representation + create for students."""

    student_username = serializers.CharField(source='student.username', read_only=True)
    faculty_username = serializers.CharField(source='faculty.username', read_only=True)
    student_name = serializers.CharField(source='student.get_full_name', read_only=True)
    faculty_name = serializers.CharField(source='faculty.get_full_name', read_only=True)
    faculty_designation = serializers.CharField(source='faculty.designation', read_only=True)
    faculty_department = serializers.CharField(source='faculty.department', read_only=True)
    faculty_cabin = serializers.CharField(source='faculty.cabin_number', read_only=True)

    class Meta:
        model = Appointment
        fields = [
            'id',
            'student',
            'student_username',
            'faculty',
            'faculty_username',
            'student_name',
            'faculty_name',
            'faculty_designation',
            'faculty_department',
            'faculty_cabin',
            'requested_time',
            'status',
            'queue_position',
            'reason',
            'created_at',
            'updated_at',
        ]
        read_only_fields = [
            'student', 'status', 'queue_position', 'created_at', 'updated_at',
        ]

    def validate_faculty(self, value):
        if value.role != User.Role.FACULTY:
            raise serializers.ValidationError('Selected user is not a faculty member.')
        return value

    def validate_requested_time(self, value):
        return _check_future(value)

    def validate(self, attrs):
        request = self.context.get('request')
        faculty = attrs.get('faculty')
        if request and faculty:
            if faculty.pk == request.user.pk:
                raise serializers.ValidationError('You cannot book yourself.')
            already_waiting = Appointment.objects.filter(
                student=request.user,
                faculty=faculty,
                status__in=Appointment.ACTIVE_STATUSES,
            ).exists()
            if already_waiting:
                raise serializers.ValidationError(
                    'You already have an active appointment with this faculty member.'
                )
        return attrs


class _StrictUpdateMixin:
    """Reject fields the caller is not allowed to change instead of ignoring them."""

    def validate(self, attrs):
        forbidden = set(getattr(self, 'initial_data', {}).keys()) - set(self.fields)
        if forbidden:
            raise serializers.ValidationError(
                {name: 'This field cannot be modified.' for name in sorted(forbidden)}
            )
        return attrs


class AppointmentStudentUpdateSerializer(_StrictUpdateMixin, serializers.ModelSerializer):
    """Students may edit reason/time, and only while the request is PENDING."""

    class Meta:
        model = Appointment
        fields = ['reason', 'requested_time']

    def validate_requested_time(self, value):
        return _check_future(value)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if self.instance.status != Appointment.Status.PENDING:
            raise serializers.ValidationError('Only pending appointments can be edited.')
        return attrs


class AppointmentStatusUpdateSerializer(_StrictUpdateMixin, serializers.ModelSerializer):
    """Faculty (for their own appointments) and admins change the status."""

    class Meta:
        model = Appointment
        fields = ['status']
        extra_kwargs = {'status': {'required': True}}

    def validate_status(self, value):
        allowed = TRANSITIONS.get(self.instance.status, set())
        if value not in allowed:
            names = ', '.join(sorted(allowed)) or 'none'
            raise serializers.ValidationError(
                f'Cannot change status from {self.instance.status} to {value}. '
                f'Allowed: {names}.'
            )
        return value
