from rest_framework import serializers
from .models import FacultyAvailability


class AvailabilitySerializer(serializers.ModelSerializer):
  faculty_name = serializers.CharField(
      source='user.get_full_name', read_only=True
  )
  department = serializers.CharField(source='user.department', read_only=True)
  cabin_number = serializers.CharField(
      source='user.cabin_number', read_only=True
  )
  username = serializers.CharField(source='user.username', read_only=True)

  class Meta:
    model = FacultyAvailability
    fields = [
        'id',
        'username',
        'faculty_name',
        'department',
        'cabin_number',
        'status',
        'message',
        'last_updated',
    ]
    read_only_fields = [
        'id',
        'username',
        'faculty_name',
        'department',
        'cabin_number',
        'last_updated',
    ]