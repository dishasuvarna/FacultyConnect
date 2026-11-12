from rest_framework import generics, permissions
from .models import FacultyAvailability
from .serializers import FacultyAvailabilitySerializer


class FacultyAvailabilityListView(generics.ListAPIView):
  queryset = FacultyAvailability.objects.all()
  serializer_class = FacultyAvailabilitySerializer
  permission_classes = [permissions.IsAuthenticated]


class FacultyAvailabilityUpdateView(generics.RetrieveUpdateAPIView):
  queryset = FacultyAvailability.objects.all()
  serializer_class = FacultyAvailabilitySerializer
  permission_classes = [permissions.IsAuthenticated]

  def get_object(self):
    # Faculty can only view/update their own availability record
    obj, created = FacultyAvailability.objects.get_or_create(
        faculty=self.request.user
    )
    return obj