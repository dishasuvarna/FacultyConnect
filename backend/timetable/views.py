from datetime import date

from django.contrib.auth import get_user_model
from django.shortcuts import get_object_or_404
from rest_framework import generics, permissions
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsFaculty

from .models import TimetableEntry
from .serializers import TimetableEntrySerializer
from .services import get_free_slots

User = get_user_model()


def _filter_weekday(queryset, request):
    weekday = request.query_params.get('weekday')
    if weekday is not None:
        if not weekday.isdigit() or not 0 <= int(weekday) <= 6:
            raise ValidationError({'weekday': 'Use a number from 0 (Monday) to 6 (Sunday).'})
        queryset = queryset.filter(weekday=int(weekday))
    return queryset


class FacultyTimetableView(generics.ListAPIView):
    """Weekly timetable of one faculty member (any logged-in user). ?weekday=0-6 optional."""

    serializer_class = TimetableEntrySerializer
    permission_classes = [permissions.IsAuthenticated]
    pagination_class = None

    def get_queryset(self):
        faculty = get_object_or_404(User, pk=self.kwargs['faculty_id'], role=User.Role.FACULTY)
        return _filter_weekday(TimetableEntry.objects.filter(faculty=faculty), self.request)


class MyTimetableListCreateView(generics.ListCreateAPIView):
    """Faculty: list your own timetable or add a class/meeting/consultation block."""

    serializer_class = TimetableEntrySerializer
    permission_classes = [IsFaculty]
    pagination_class = None

    def get_queryset(self):
        return _filter_weekday(
            TimetableEntry.objects.filter(faculty=self.request.user), self.request
        )

    def perform_create(self, serializer):
        serializer.save(faculty=self.request.user, source=TimetableEntry.Source.MANUAL)


class MyTimetableDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = TimetableEntrySerializer
    permission_classes = [IsFaculty]

    def get_queryset(self):
        return TimetableEntry.objects.filter(faculty=self.request.user)


class FacultyFreeSlotsView(APIView):
    """Bookable windows for a faculty member on a date: ?date=YYYY-MM-DD (default today)."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, faculty_id):
        faculty = get_object_or_404(User, pk=faculty_id, role=User.Role.FACULTY)
        raw = request.query_params.get('date')
        try:
            on_date = date.fromisoformat(raw) if raw else date.today()
        except ValueError:
            raise ValidationError({'date': 'Use the format YYYY-MM-DD.'})
        return Response(get_free_slots(faculty, on_date))
