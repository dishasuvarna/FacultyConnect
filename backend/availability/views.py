from django.contrib.auth import get_user_model
from django.shortcuts import get_object_or_404
from rest_framework import generics, permissions

from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsAdmin, IsFaculty
from config.utils import parse_since

from . import presence as rules
from .models import FacultyAvailability, FacultyPresence, NoDeviceWindow
from .serializers import FacultyAvailabilitySerializer, NoDeviceWindowSerializer
from .services import phone_free_now, presence_for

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


def _own_presence_payload(user, record):
    found = presence_for(user)
    return {
        'share_location': record.share_location,
        'configured': bool(settings.CAMPUS_GEOFENCES),
        'state': found['state'],
        'label': found['label'],
        'reason': found['reason'],
        'effective_status': found['effective_status'],
        'phone_free_now': phone_free_now(user),
        'last_ping_at': record.last_ping_at.isoformat() if record.last_ping_at else None,
        'stale_after_minutes': rules.STALE_AFTER_MINUTES,
    }


class PresenceView(APIView):
    """Faculty: your own presence.

    GET   -> your state and whether the app should be sending locations right now.
    PATCH -> {"share_location": true|false}: opt in / out (opting out erases the last answer).
    POST  -> {"lat", "lng", "accuracy"}: one location. Reduced to inside/outside campus and
             never stored as coordinates. Ignored during classes, meetings, exam duty and
             admin-declared no-device windows ("phone_free_now" tells the app to stay quiet).
    """

    permission_classes = [IsFaculty]

    def get(self, request):
        record, _ = FacultyPresence.objects.get_or_create(faculty=request.user)
        return Response(_own_presence_payload(request.user, record))

    def patch(self, request):
        value = request.data.get('share_location')
        if not isinstance(value, bool):
            raise ValidationError({'share_location': 'Send true or false.'})
        record, _ = FacultyPresence.objects.get_or_create(faculty=request.user)
        record.share_location = value
        if not value:
            record.last_ping_at, record.last_inside = None, False
        record.save()
        return Response(_own_presence_payload(request.user, record))

    def post(self, request):
        record, _ = FacultyPresence.objects.get_or_create(faculty=request.user)
        if not record.share_location:
            raise ValidationError({'detail': 'Location sharing is switched off.'})
        if not settings.CAMPUS_GEOFENCES:
            raise ValidationError({'detail': 'Campus zones are not configured by the administrator.'})
        if phone_free_now(request.user):
            # Phones are not allowed / expected now: record nothing, and say so.
            return Response({'recorded': False, 'reason': 'phone_free_period'})
        try:
            lat = float(request.data['lat'])
            lng = float(request.data['lng'])
            accuracy = float(request.data.get('accuracy', 0))
        except (KeyError, TypeError, ValueError):
            raise ValidationError({'detail': 'Send numeric lat, lng and accuracy.'})
        if not (-90 <= lat <= 90 and -180 <= lng <= 180):
            raise ValidationError({'detail': 'Coordinates out of range.'})
        if accuracy > rules.MAX_ACCURACY_METERS:
            return Response({'recorded': False, 'reason': 'low_accuracy'})
        record.last_inside = rules.inside_any(lat, lng, settings.CAMPUS_GEOFENCES)
        record.last_ping_at = timezone.now()
        record.save(update_fields=['last_inside', 'last_ping_at'])
        return Response({'recorded': True, 'inside': record.last_inside})


class NoDeviceWindowListCreateView(generics.ListCreateAPIView):
    """Admin: declare phone-free periods (exams). Everyone signed in may read them."""

    serializer_class = NoDeviceWindowSerializer

    def get_permissions(self):
        return [IsAdmin()] if self.request.method == 'POST' else [permissions.IsAuthenticated()]

    def get_queryset(self):
        return NoDeviceWindow.objects.filter(end__gt=timezone.now() - timedelta(days=1))


class NoDeviceWindowDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = NoDeviceWindowSerializer
    permission_classes = [IsAdmin]
    queryset = NoDeviceWindow.objects.all()
