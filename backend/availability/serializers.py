from rest_framework import serializers

from .models import FacultyAvailability, NoDeviceWindow
from .services import presence_for


class FacultyAvailabilitySerializer(serializers.ModelSerializer):
    faculty_name = serializers.CharField(source='faculty.get_full_name', read_only=True)
    faculty_username = serializers.CharField(source='faculty.username', read_only=True)
    department = serializers.CharField(source='faculty.department', read_only=True)
    cabin_number = serializers.CharField(source='faculty.cabin_number', read_only=True)
    designation = serializers.CharField(source='faculty.designation', read_only=True)
    effective_status = serializers.SerializerMethodField()
    presence = serializers.SerializerMethodField()

    class Meta:
        model = FacultyAvailability
        fields = [
            'id',
            'faculty',
            'faculty_name',
            'faculty_username',
            'department',
            'cabin_number',
            'designation',
            'status',
            'effective_status',
            'presence',
            'message',
            'updated_at',
        ]
        read_only_fields = ['faculty', 'updated_at']

    def _presence(self, obj):
        cache = self.context.setdefault('_presence_cache', {})
        if obj.pk not in cache:
            try:
                cache[obj.pk] = presence_for(obj.faculty, manual_status=obj.status)
            except Exception:
                cache[obj.pk] = None
        return cache[obj.pk]

    def get_effective_status(self, obj):
        found = self._presence(obj)
        return found['effective_status'] if found else obj.status

    def get_presence(self, obj):
        """What students may see: a state, a label and why. Never a location."""
        found = self._presence(obj)
        if not found or found['state'] == 'NOT_SHARING':
            return None
        return {k: found[k] for k in ('state', 'label', 'reason', 'confidence')}


class NoDeviceWindowSerializer(serializers.ModelSerializer):
    class Meta:
        model = NoDeviceWindow
        fields = ['id', 'name', 'start', 'end', 'department', 'created_at']
        read_only_fields = ['created_at']

    def validate(self, attrs):
        start = attrs.get('start', getattr(self.instance, 'start', None))
        end = attrs.get('end', getattr(self.instance, 'end', None))
        if start and end and end <= start:
            raise serializers.ValidationError({'end': 'The window must end after it starts.'})
        return attrs
