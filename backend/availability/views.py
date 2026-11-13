from django.contrib.auth import get_user_model
from django.shortcuts import get_object_or_404
from rest_framework import generics, permissions

from accounts.permissions import IsFaculty
from config.utils import parse_since

from .models import FacultyAvailability
from .serializers import FacultyAvailabilitySerializer

User = get_user_model()


class FacultyAvailabilityListView(generics.ListAPIView):
    """All faculty availability.

    Filters: ?department=, ?status=AVAILABLE, ?since=<ISO datetime>
    (``since`` returns only records changed after that moment - use it for polling).
    """

    serializer_class = FacultyAvailabilitySerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        # Backfill records for faculty created before the signal existed
        missing = User.objects.filter(role=User.Role.FACULTY, availability__isnull=True)
        if missing.exists():
            FacultyAvailability.objects.bulk_create(
                [FacultyAvailability(faculty=user) for user in missing]
            )

        queryset = FacultyAvailability.objects.select_related('faculty').filter(
            faculty__role=User.Role.FACULTY
        ).order_by('faculty__first_name', 'faculty__username')

        params = self.request.query_params
        department = params.get('department')
        if department:
            queryset = queryset.filter(faculty__department__icontains=department)
        status_value = params.get('status')
        if status_value:
            queryset = queryset.filter(status=status_value.upper())
        since = parse_since(self.request)
        if since:
            queryset = queryset.filter(updated_at__gt=since)
        return queryset


class FacultyAvailabilityDetailView(generics.RetrieveAPIView):
    """Availability of one faculty member, looked up by the faculty user's id."""

    serializer_class = FacultyAvailabilitySerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self):
        faculty = get_object_or_404(
            User, pk=self.kwargs['faculty_id'], role=User.Role.FACULTY
        )
        obj, _ = FacultyAvailability.objects.get_or_create(faculty=faculty)
        return obj


class FacultyAvailabilityUpdateView(generics.RetrieveUpdateAPIView):
    """Faculty-only: view/update your own status."""

    serializer_class = FacultyAvailabilitySerializer
    permission_classes = [IsFaculty]

    def get_object(self):
        obj, _ = FacultyAvailability.objects.get_or_create(faculty=self.request.user)
        return obj
