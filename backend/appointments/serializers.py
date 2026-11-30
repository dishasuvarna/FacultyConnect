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
    expected_start_time = serializers.SerializerMethodField()
    delay_minutes = serializers.SerializerMethodField()
    overrun_minutes = serializers.SerializerMethodField()
    minutes_left = serializers.SerializerMethodField()
    grace_expired = serializers.SerializerMethodField()
    rebook_suggested = serializers.SerializerMethodField()
    priority = serializers.SerializerMethodField()
    recommended_priority = serializers.CharField(source='priority', read_only=True)
    # Write-only switch: "give me the earliest available slot" (requested_time is then ignored).
    auto_assign = serializers.BooleanField(write_only=True, required=False, default=False)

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
            'auto_assign',
            'time_mode',
            'deadline',
            'original_time',
            'reschedule_count',
            'duration_minutes',
            'status',
            'queue_position',
            'estimated_wait_minutes',
            'estimated_wait_text',
            'expected_start_time',
            'delay_minutes',
            'overrun_minutes',
            'minutes_left',
            'grace_expired',
            'rebook_suggested',
            'hold_place',
            'follow_up_of',
            'token',
            'checked_in_at',
            'started_at',
            'finished_at',
            'skip_count',
            'reason',
            'faculty_response_reason',
            'priority',
            'recommended_priority',
            'priority_score',
            'faculty_priority_override',
            'faculty_override_reason',
            'ai_analysis',
            'ai_source',
            'is_emergency',
            'created_at',
            'updated_at',
        ]
        read_only_fields = [
            'student', 'status', 'queue_position', 'token', 'checked_in_at',
            'started_at', 'finished_at', 'skip_count', 'created_at', 'updated_at',
            'estimated_wait_minutes', 'estimated_wait_text', 'priority', 'recommended_priority',
            'expected_start_time', 'delay_minutes', 'overrun_minutes',
            'minutes_left', 'grace_expired', 'rebook_suggested', 'hold_place', 'follow_up_of',
            'priority_score', 'faculty_priority_override', 'faculty_override_reason', 'faculty_response_reason',
            'ai_analysis', 'ai_source', 'is_emergency',
            'time_mode', 'original_time', 'reschedule_count',
        ]
        extra_kwargs = {'requested_time': {'required': False}}

    def get_priority(self, obj):
        return obj.faculty_priority_override or obj.priority

    def _delay(self, obj):
        """(expected start, delay minutes) for an approved appointment, else None.

        One queue load per faculty member per serializer run (cached in the context).
        """
        if obj.status != Appointment.Status.APPROVED:
            return None
        cache = self.context.setdefault('_delay_cache', {})
        if obj.faculty_id not in cache:
            from .services import delay_projection
            try:
                cache[obj.faculty_id] = delay_projection(obj.faculty)
            except Exception:
                cache[obj.faculty_id] = {}
        return cache[obj.faculty_id].get(obj.pk)

    def get_expected_start_time(self, obj):
        found = self._delay(obj)
        return found[0].isoformat() if found else None

    def get_delay_minutes(self, obj):
        found = self._delay(obj)
        return found[1] if found else 0

    def get_overrun_minutes(self, obj):
        from .overrun import overrun_minutes
        return overrun_minutes(obj, timezone.now())

    def get_minutes_left(self, obj):
        from .overrun import minutes_left
        return minutes_left(obj, timezone.now())

    def get_grace_expired(self, obj):
        from .overrun import grace_expired
        return grace_expired(obj, timezone.now())

    def get_rebook_suggested(self, obj):
        from .overrun import rebook_suggested
        found = self._delay(obj)
        return bool(found and rebook_suggested(found[1]))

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

    def validate_deadline(self, value):
        if value is not None and value <= timezone.now():
            raise serializers.ValidationError('The deadline must be in the future.')
        return value

    def validate_duration_minutes(self, value):
        if not MIN_DURATION <= value <= MAX_DURATION or value % 5:
            raise serializers.ValidationError(
                f'Duration must be a multiple of 5 between {MIN_DURATION} and {MAX_DURATION} minutes.'
            )
        return value

    def validate(self, attrs):
        request = self.context.get('request')
        faculty = attrs.get('faculty')
        auto = attrs.pop('auto_assign', False)
        if auto:
            attrs.pop('requested_time', None)
        elif attrs.get('requested_time') is None:
            raise serializers.ValidationError({
                'requested_time': 'Pick a time, or choose "earliest available".'
            })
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
            if not auto:
                # Early, friendly check with suggested slots. The create view repeats it
                # under a lock, and automatic requests are placed there.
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

    def update(self, instance, validated_data):
        if 'requested_time' in validated_data:
            validated_data['time_mode'] = Appointment.TimeMode.CHOSEN  # the planner leaves it alone
        return super().update(instance, validated_data)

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
    """Faculty can update status or apply a reasoned priority override."""

    faculty_priority_override = serializers.ChoiceField(
        choices=[("", "Clear override"), ("LOW", "Low"), ("MEDIUM", "Medium"),
                 ("HIGH", "High"), ("CRITICAL", "Critical")],
        required=False, allow_blank=True,
    )
    faculty_override_reason = serializers.CharField(required=False, allow_blank=True, max_length=500)
    faculty_response_reason = serializers.CharField(required=False, allow_blank=True, max_length=1000)

    class Meta:
        model = Appointment
        fields = ['status', 'faculty_priority_override', 'faculty_override_reason', 'faculty_response_reason']
        extra_kwargs = {'status': {'required': False}}

    def update(self, instance, validated_data):
        if validated_data.get('status') in ('COMPLETED', 'NO_SHOW'):
            instance.finished_at = timezone.now()
        return super().update(instance, validated_data)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if not attrs:
            raise serializers.ValidationError('Provide a status change or priority adjustment.')
        if 'faculty_priority_override' in attrs:
            reason = str(attrs.get('faculty_override_reason', '')).strip()
            if not reason:
                raise serializers.ValidationError({'faculty_override_reason': 'A reason is required for every priority override.'})
            if self.instance.status not in Appointment.ACTIVE_STATUSES:
                raise serializers.ValidationError({'faculty_priority_override': 'Only active appointments can be reprioritized.'})
            if self.instance.is_emergency and attrs.get('faculty_priority_override') not in ('', 'CRITICAL'):
                raise serializers.ValidationError({'faculty_priority_override': 'A potential emergency cannot be downgraded by a manual override.'})
        elif 'faculty_override_reason' in attrs:
            raise serializers.ValidationError({'faculty_override_reason': 'Provide a priority adjustment with its reason.'})
        if attrs.get('status') == Appointment.Status.REJECTED and not str(attrs.get('faculty_response_reason', '')).strip():
            raise serializers.ValidationError({'faculty_response_reason': 'Explain why the request is being declined so the student knows what to do next.'})
        if 'faculty_response_reason' in attrs and attrs.get('status') != Appointment.Status.REJECTED:
            raise serializers.ValidationError({'faculty_response_reason': 'A response reason can only be set when declining an appointment.'})
        return attrs

    def validate_status(self, value):
        allowed = TRANSITIONS.get(self.instance.status, set())
        if value not in allowed:
            names = ', '.join(sorted(allowed)) or 'none'
            raise serializers.ValidationError(
                f'Cannot change status from {self.instance.status} to {value}. '
                f'Allowed: {names}.'
            )
        return value
