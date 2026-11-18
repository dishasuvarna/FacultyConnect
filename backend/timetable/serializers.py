from rest_framework import serializers

from .models import TimetableEntry


class TimetableEntrySerializer(serializers.ModelSerializer):
    weekday_display = serializers.CharField(source='get_weekday_display', read_only=True)
    entry_type_display = serializers.CharField(source='get_entry_type_display', read_only=True)
    blocks_booking = serializers.BooleanField(read_only=True)

    class Meta:
        model = TimetableEntry
        fields = [
            'id', 'faculty', 'weekday', 'weekday_display', 'start_time', 'end_time',
            'entry_type', 'entry_type_display', 'title', 'section', 'room',
            'blocks_booking', 'source', 'updated_at',
        ]
        read_only_fields = ['id', 'faculty', 'source', 'updated_at']

    def validate(self, attrs):
        instance = self.instance
        start = attrs.get('start_time', getattr(instance, 'start_time', None))
        end = attrs.get('end_time', getattr(instance, 'end_time', None))
        weekday = attrs.get('weekday', getattr(instance, 'weekday', None))
        if start is None or end is None or weekday is None:
            return attrs  # field-level "required" errors are reported by DRF
        if end <= start:
            raise serializers.ValidationError({'end_time': 'End time must be after start time.'})
        faculty = instance.faculty if instance else self.context['request'].user
        clash = TimetableEntry.overlapping(
            faculty.id, weekday, start, end, exclude_pk=instance.pk if instance else None
        ).first()
        if clash:
            raise serializers.ValidationError(
                f'Overlaps with {clash.get_entry_type_display().lower()} '
                f'{clash.start_time:%H:%M}-{clash.end_time:%H:%M} on {clash.get_weekday_display()}.'
            )
        return attrs
