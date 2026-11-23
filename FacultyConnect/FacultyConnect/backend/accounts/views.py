from django.contrib.auth import get_user_model
from django.db.models import Q
from rest_framework import generics, permissions, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView

from .permissions import IsAdmin
from .serializers import (
    AdminUserSerializer,
    ChangePasswordSerializer,
    FacultyPublicSerializer,
    LoginSerializer,
    ProfileSerializer,
    RegisterSerializer,
)

User = get_user_model()


class LoginView(TokenObtainPairView):
    serializer_class = LoginSerializer


class RegisterView(generics.CreateAPIView):
    queryset = User.objects.all()
    permission_classes = [permissions.AllowAny]
    serializer_class = RegisterSerializer


class ProfileView(generics.RetrieveUpdateAPIView):
    serializer_class = ProfileSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self):
        return self.request.user


class ChangePasswordView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        serializer = ChangePasswordSerializer(
            data=request.data, context={'request': request}
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({'detail': 'Password updated.'}, status=status.HTTP_200_OK)


class FacultyListView(generics.ListAPIView):
    """List faculty. Optional filters: ?department=<text>&search=<name/username>"""

    serializer_class = FacultyPublicSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        queryset = (
            User.objects.filter(role=User.Role.FACULTY)
            .select_related('availability')
            .order_by('first_name', 'username')
        )
        params = self.request.query_params
        department = params.get('department')
        if department:
            queryset = queryset.filter(department__icontains=department)
        search = params.get('search')
        if search:
            queryset = queryset.filter(
                Q(username__icontains=search)
                | Q(vtu_id__icontains=search)
                | Q(first_name__icontains=search)
                | Q(last_name__icontains=search)
            )
        return queryset


class AdminUserListCreateView(generics.ListCreateAPIView):
    """
    Admin-only endpoint to list all students and faculty or add new ones.
    Query filters: ?role=STUDENT / ?role=FACULTY, ?search=..., ?sem=...
    """

    serializer_class = AdminUserSerializer
    permission_classes = [IsAdmin]

    def get_queryset(self):
        queryset = User.objects.exclude(is_superuser=True).order_by(
            'role', 'first_name', 'username'
        )
        role = self.request.query_params.get('role')
        if role:
            queryset = queryset.filter(role=role.upper())

        sem = self.request.query_params.get('sem')
        if sem and sem.isdigit():
            queryset = queryset.filter(sem=int(sem))

        search = self.request.query_params.get('search')
        if search:
            queryset = queryset.filter(
                Q(username__icontains=search)
                | Q(vtu_id__icontains=search)
                | Q(first_name__icontains=search)
                | Q(last_name__icontains=search)
                | Q(cabin_number__icontains=search)
            )
        return queryset


class AdminUserDetailView(generics.RetrieveUpdateDestroyAPIView):
    """
    Admin-only endpoint to view, update, or remove a faculty member or student.
    """

    serializer_class = AdminUserSerializer
    permission_classes = [IsAdmin]
    queryset = User.objects.all()

    def perform_destroy(self, instance):
        if instance.is_superuser or instance.pk == self.request.user.pk:
            raise PermissionDenied('Cannot delete an administrator account.')
        instance.delete()
