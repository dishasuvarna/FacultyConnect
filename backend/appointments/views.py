from datetime import date

from django.contrib.auth import get_user_model
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import generics, permissions
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from config.utils import parse_since

from .models import Appointment
from .serializers import (
    AppointmentSerializer,
    AppointmentStatusUpdateSerializer,
    AppointmentStudentUpdateSerializer,
)
from .services import recompute_queue
from .slots import MAX_DURATION, MIN_DURATION, lock_users, slots_for_day, validate_booking
from realtime.events import (
    broadcast_appointment_created,
    broadcast_appointment_updated,
    broadcast_appointment_deleted,
)

User = get_user_model()


def visible_appointments(user):
    """Students see their own, faculty see ones addressed to them, admins see all."""
    queryset = Appointment.objects.select_related('student', 'faculty')
    if user.role == User.Role.FACULTY:
        return queryset.filter(faculty=user)
    if user.role == User.Role.STUDENT:
        return queryset.filter(student=user)
    return queryset


class AppointmentListCreateView(generics.ListCreateAPIView):
    """GET filters: ?status=PENDING, ?faculty=<id> (admin), ?since=<ISO datetime>"""

    serializer_class = AppointmentSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        queryset = visible_appointments(self.request.user).order_by(
            'faculty_id', 'queue_position', 'id'
        )
        params = self.request.query_params
        status_value = params.get('status')
        if status_value:
            queryset = queryset.filter(status=status_value.upper())
        faculty_id = params.get('faculty')
        if faculty_id and faculty_id.isdigit():
            queryset = queryset.filter(faculty_id=int(faculty_id))
        since = parse_since(self.request)
        if since:
            queryset = queryset.filter(updated_at__gt=since)
        return queryset

    @transaction.atomic
    def perform_create(self, serializer):
        if self.request.user.role != User.Role.STUDENT:
            raise PermissionDenied('Only students can request appointments.')
        faculty = serializer.validated_data['faculty']
        # Lock faculty + student, then re-check: two simultaneous requests for the same
        # slot cannot both pass validation.
        lock_users(faculty.pk, self.request.user.pk)
        validate_booking(
            faculty,
            self.request.user,
            serializer.validated_data['requested_time'],
            serializer.validated_data.get('duration_minutes', Appointment.DEFAULT_DURATION_MINUTES),
        )
        appointment = serializer.save(student=self.request.user)
        recompute_queue(appointment.faculty)
        appointment.refresh_from_db()
        broadcast_appointment_created(appointment)


class AppointmentDetailView(generics.RetrieveUpdateDestroyAPIView):
    """
    GET     - anyone involved in the appointment.
    PATCH   - faculty/admin: change ``status`` (PENDING->APPROVED/REJECTED,
              APPROVED->COMPLETED/REJECTED). Student: edit reason/time while PENDING.
    DELETE  - student: cancel own active appointment. Admin: delete any.
              Faculty cannot delete (reject instead).
    """

    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return visible_appointments(self.request.user)

    def get_serializer_class(self):
        if self.request.method in ('PUT', 'PATCH'):
            if self.request.user.role == User.Role.STUDENT:
                return AppointmentStudentUpdateSerializer
            return AppointmentStatusUpdateSerializer
        return AppointmentSerializer

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        if request.user.role == User.Role.STUDENT:
            lock_users(instance.faculty_id, instance.student_id)
        # PUT behaves like PATCH: only the fields this role may edit exist.
        serializer = self.get_serializer(instance, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        appointment = serializer.save()
        recompute_queue(appointment.faculty)
        appointment.refresh_from_db()
        broadcast_appointment_updated(appointment)
        return Response(
            AppointmentSerializer(appointment, context=self.get_serializer_context()).data
        )

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        role = request.user.role
        if role == User.Role.FACULTY:
            raise PermissionDenied(
                'Faculty cannot delete appointments; reject them instead.'
            )
        if role == User.Role.STUDENT and instance.status not in Appointment.ACTIVE_STATUSES:
            raise PermissionDenied('Only active appointments can be cancelled.')
        faculty = instance.faculty
        appt_id = instance.id
        student_id = instance.student_id
        faculty_id = faculty.id
        instance.delete()
        recompute_queue(faculty)
        broadcast_appointment_deleted(appt_id, faculty_id, student_id)
        return Response(status=204)


class QueueView(APIView):
    """
    GET /queue/                -> faculty: their own full queue.
    GET /queue/<faculty_id>/   -> that faculty's queue.
        * the faculty member or an admin: full ordered list
        * a student: queue length plus their own position only (privacy)
    """

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, faculty_id=None):
        user = request.user
        if faculty_id is None:
            if user.role != User.Role.FACULTY:
                raise ValidationError(
                    {'faculty_id': 'Provide a faculty id: /queue/<faculty_id>/'}
                )
            faculty = user
        else:
            faculty = get_object_or_404(User, pk=faculty_id, role=User.Role.FACULTY)

        active = (
            Appointment.objects.filter(
                faculty=faculty, status__in=Appointment.ACTIVE_STATUSES
            )
            .select_related('student', 'faculty')
            .order_by('queue_position', 'id')
        )

        if user.role == User.Role.ADMIN or user.pk == faculty.pk:
            return Response({
                'faculty': faculty.pk,
                'queue_length': active.count(),
                'queue': AppointmentSerializer(
                    active, many=True, context={'request': request}
                ).data,
            })

        mine = active.filter(student=user).first()
        return Response({
            'faculty': faculty.pk,
            'queue_length': active.count(),
            'my_position': mine.queue_position if mine else None,
            'my_appointment_id': mine.pk if mine else None,
        })


class SlotsView(APIView):
    """GET /slots/?faculty=<id>&date=YYYY-MM-DD[&duration=15]

    Free, bookable slots for that faculty member on that day: inside their declared
    timetable, not overlapping their other appointments or yours.
    """

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        params = request.query_params
        faculty_id = params.get('faculty', '')
        if not faculty_id.isdigit():
            raise ValidationError({'faculty': 'Provide ?faculty=<faculty id>.'})
        faculty = get_object_or_404(User, pk=int(faculty_id), role=User.Role.FACULTY)
        try:
            day = date.fromisoformat(params['date']) if params.get('date') else date.today()
        except ValueError:
            raise ValidationError({'date': 'Use the format YYYY-MM-DD.'})
        duration = params.get('duration', str(Appointment.DEFAULT_DURATION_MINUTES))
        if not duration.isdigit() or not MIN_DURATION <= int(duration) <= MAX_DURATION or int(duration) % 5:
            raise ValidationError(
                {'duration': f'Use a multiple of 5 between {MIN_DURATION} and {MAX_DURATION}.'}
            )
        student = request.user if request.user.role == User.Role.STUDENT else None
        mode, slots = slots_for_day(faculty, student, day, int(duration))
        return Response({
            'faculty': faculty.pk,
            'date': day.isoformat(),
            'duration_minutes': int(duration),
            'mode': mode,
            'slots': slots,
        })
