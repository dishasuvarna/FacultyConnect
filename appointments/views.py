from rest_framework import generics, permissions
from .models import Appointment
from .serializers import AppointmentSerializer


class AppointmentListCreateView(generics.ListCreateAPIView):
  serializer_class = AppointmentSerializer
  permission_classes = [permissions.IsAuthenticated]

  def get_queryset(self):
    user = self.request.user
    if user.role == 'FACULTY':
      return Appointment.objects.filter(faculty=user)
    elif user.role == 'STUDENT':
      return Appointment.objects.filter(student=user)
    return Appointment.objects.all()  # Admin can see all


class AppointmentDetailView(generics.RetrieveUpdateDestroyAPIView):
  queryset = Appointment.objects.all()
  serializer_class = AppointmentSerializer
  permission_classes = [permissions.IsAuthenticated]