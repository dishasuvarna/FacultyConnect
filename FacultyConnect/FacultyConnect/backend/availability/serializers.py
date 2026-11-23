from rest_framework import serializers

from .models import FacultyAvailability


class FacultyAvailabilitySerializer(serializers.ModelSerializer):
    faculty_name = serializers.CharField(source='faculty.get_full_name', read_only=True)
    faculty_username = serializers.CharField(source='faculty.username', read_only=True)
    department = serializers.CharField(source='faculty.department', read_only=True)
    cabin_number = serializers.CharField(source='faculty.cabin_number', read_only=True)
    designation = serializers.CharField(source='faculty.designation', read_only=True)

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
            'message',
            'updated_at',
        ]
        read_only_fields = ['faculty', 'updated_at']
