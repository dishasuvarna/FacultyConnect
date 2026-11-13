from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from rest_framework import generics, permissions
from .models import FacultyAvailability
from .serializers import AvailabilitySerializer


class AvailabilityListView(generics.ListAPIView):
  queryset = FacultyAvailability.objects.all()
  serializer_class = AvailabilitySerializer
  permission_classes = [permissions.IsAuthenticated]

  def get_queryset(self):
    queryset = FacultyAvailability.objects.all()
    department = self.request.query_params.get('department', None)
    if department:
      queryset = queryset.filter(user__department__icontains=department)
    return queryset


class AvailabilityUpdateView(generics.RetrieveUpdateAPIView):
  queryset = FacultyAvailability.objects.all()
  serializer_class = AvailabilitySerializer
  permission_classes = [permissions.IsAuthenticated]

  def get_object(self):
    obj, created = FacultyAvailability.objects.get_or_create(
        user=self.request.user
    )
    return obj

  def perform_update(self, serializer):
    instance = serializer.save()
    # Broadcast change via Channels layer
    channel_layer = get_channel_layer()
    async_to_sync(channel_layer.group_send)(
        'faculty_updates',
        {
            'type': 'availability_update',
            'data': {
                'username': instance.user.username,
                'status': instance.status,
                'message': instance.message,
            },
        },
    )