from django.contrib.auth import get_user_model
from rest_framework import generics, permissions
from .serializers import UserSerializer

User = get_user_model()


class RegisterView(generics.CreateAPIView):
  queryset = User.objects.all()
  permission_classes = [permissions.AllowAny]
  serializer_class = UserSerializer


class ProfileView(generics.RetrieveUpdateAPIView):
  serializer_class = UserSerializer
  permission_classes = [permissions.IsAuthenticated]

  def get_object(self):
    return self.request.user


class FacultyListView(generics.ListAPIView):
  serializer_class = UserSerializer
  permission_classes = [permissions.IsAuthenticated]

  def get_queryset(self):
    queryset = User.objects.filter(role=User.Role.FACULTY)
    department = self.request.query_params.get('department', None)
    if department:
      queryset = queryset.filter(department__icontains=department)
    return queryset