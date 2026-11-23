from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework import serializers

from .models import Appointment
from .slots import MAX_DURATION, MIN_DURATION, validate_booking

User = get_user_model()

# Allowed status transitions (anything else is rejected).
# SERVING is never set here: only "Call Next" (appointments.queueing) can start a consultation.
TRANSITIONS = {
    'PENDING': {'APPROVED', 'REJECTED'},
    'APPROVED': {'COMPLETED', 'REJECTED', 'NO_SHOW'},
    'SERVING': {'COMPLETED', 'NO_SHOW'},
    'REJECTED': set(),
    'COMPLETED': set(),
    'CANCELLED': set(),
    'NO_SHOW': set(),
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
    estimated_wait_minutes = serializers.SerializerMethodField()
    estimated_wait_text = serializers.SerializerMethodField()

    class Meta:
        model = Appointment
        # The DB constraint guards identical start times; validate_booking gives the
        # friendly error plus suggested slots, so skip DRF's auto-generated check.
        validators = []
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
            'duration_minutes',
            'status',
            'queue_position',
            'estimated_wait_minutes',
            'estimated_wait_text',
            'token',
            'checked_in_at',
            'started_at',
            'finished_at',
            'skip_count',
            'reason',
            'created_at',
            'updated_at',
        ]
        read_only_fields = [
            'student', 'status', 'queue_position', 'token', 'checked_in_at',
            'started_at', 'finished_at', 'skip_count', 'created_at', 'updated_at',
            'estimated_wait_minutes', 'estimated_wait_text',
        ]

    def get_estimated_wait_minutes(self, obj):
        if obj.status in Appointment.ACTIVE_STATUSES and obj.queue_position > 0:
            try:
                from .prediction import predict_waiting_time
                pred = predict_waiting_time(obj.faculty, obj.queue_position, appointment=obj)
                return pred['estimated_minutes']
            except Exception:
                return (obj.queue_position - 1) * 15
        return 0

    def get_estimated_wait_text(self, obj):
        if obj.status in Appointment.ACTIVE_STATUSES and obj.queue_position > 0:
            try:
                from .prediction import predict_waiting_time
                pred = predict_waiting_time(obj.faculty, obj.queue_position, appointment=obj)
                return pred['display_text']
            except Exception:
                pass
        return ''

    def validate_faculty(self, value):
        if value.role != User.Role.FACULTY:
            raise serializers.ValidationError('Selected user is not a faculty member.')
        return value

    def validate_requested_time(self, value):
        return _check_future(value)

    def validate_duration_minutes(self, value):
        if not MIN_DURATION <= value <= MAX_DURATION or value % 5:
            raise serializers.ValidationError(
                f'Duration must be a multiple of 5 between {MIN_DURATION} and {MAX_DURATION} minutes.'
            )
        return value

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
            validate_booking(
                faculty,
                request.user,
                attrs['requested_time'],
                attrs.get('duration_minutes', Appointment.DEFAULT_DURATION_MINUTES),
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
        if 'requested_time' in attrs:
            validate_booking(
                self.instance.faculty,
                self.instance.student,
                attrs['requested_time'],
                self.instance.duration_minutes,
                exclude_pk=self.instance.pk,
            )
        return attrs


class AppointmentStatusUpdateSerializer(_StrictUpdateMixin, serializers.ModelSerializer):
    """Faculty (for their own appointments) and admins change the status."""

    class Meta:
        model = Appointment
        fields = ['status']
        extra_kwargs = {'status': {'required': True}}

    def update(self, instance, validated_data):
        if validated_data.get('status') in ('COMPLETED', 'NO_SHOW'):
            instance.finished_at = timezone.now()
        return super().update(instance, validated_data)

    def validate_status(self, value):
        allowed = TRANSITIONS.get(self.instance.status, set())
        if value not in allowed:
            names = ', '.join(sorted(allowed)) or 'none'
            raise serializers.ValidationError(
                f'Cannot change status from {self.instance.status} to {value}. '
                f'Allowed: {names}.'
            )
        return value
