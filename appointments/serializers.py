from rest_framework import serializers
from .models import Appointment


class AppointmentSerializer(serializers.ModelSerializer):
  student_username = serializers.CharField(
      source='student.username', read_only=True
  )
  faculty_username = serializers.CharField(
      source='faculty.username', read_only=True
  )

  class Meta:
    model = Appointment
    fields = [
        'id',
        'student',
        'student_username',
        'faculty',
        'faculty_username',
        'requested_time',
        'status',
        'queue_position',
        'reason',
        'created_at',
    ]
    read_only_fields = ['student', 'status', 'queue_position', 'created_at']

  def create(self, validated_data):
    request = self.context.get('request')
    validated_data['student'] = request.user
    # Automatically assign a basic queue position based on existing pending requests for that faculty
    faculty = validated_data.get('faculty')
    existing_count = Appointment.objects.filter(
        faculty=faculty, status='PENDING'
    ).count()
    validated_data['queue_position'] = existing_count + 1
    return super().create(validated_data)