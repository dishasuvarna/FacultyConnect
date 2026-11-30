from datetime import date
import os
import threading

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
from . import handling, queueing
from .services import delay_projection, faculty_warnings, recompute_queue, refresh_delays
from .allocator import earliest_slot, insert_time, rebalance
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

    def create(self, request, *args, **kwargs):
        response = super().create(request, *args, **kwargs)
        if response.status_code == 201 and response.data.get('is_emergency'):
            # Same emergency guidance the old "intelligent request" form gave.
            from request_intelligence.models import EmergencyContact
            data = dict(response.data)
            data.update({
                'emergency': True,
                'emergency_number': '112',
                'campus_contacts': list(
                    EmergencyContact.objects.filter(active=True).values('name', 'phone', 'role')
                ),
            })
            response.data = data
        return response

    @transaction.atomic
    def perform_create(self, serializer):
        user = self.request.user
        if user.role != User.Role.STUDENT:
            raise PermissionDenied('Only students can request appointments.')
        faculty = serializer.validated_data['faculty']
        # Lock faculty + student first (this is the first statement of the transaction),
        # then re-check: two simultaneous requests for the same slot cannot both pass.
        lock_users(faculty.pk, user.pk)
        duration = serializer.validated_data.get(
            'duration_minutes', Appointment.DEFAULT_DURATION_MINUTES
        )
        requested = serializer.validated_data.get('requested_time')
        if requested is None:
            # "Earliest available": the system picks a free slot inside the timetable.
            from request_intelligence.services import emergency_signal
            requested = earliest_slot(
                faculty, user, duration,
                preempt=bool(emergency_signal(serializer.validated_data.get('reason') or '')),
            )
            if requested is None:
                raise ValidationError({
                    'detail': 'No free slot in the next two weeks. Please try another faculty member.'
                })
            extra = {
                'requested_time': insert_time(faculty, requested, user.pk),
                'time_mode': Appointment.TimeMode.AUTO,
            }
        else:
            validate_booking(faculty, user, requested, duration)
            extra = {'time_mode': Appointment.TimeMode.CHOSEN}
        appointment = serializer.save(
            student=user, original_time=extra.get('requested_time', requested), **extra
        )
        from .ai_triage import analyze_appointment, process_appointment_ai
        analyze_appointment(appointment, use_llm=False)
        # Priority is known now: let the planner place this request among the tentative ones
        # (without telling the student their first time "changed").
        rebalance(appointment.faculty, silent_pks=[appointment.pk])
        recompute_queue(appointment.faculty)
        appointment.refresh_from_db()
        broadcast_appointment_created(appointment)
        from notifications import triggers
        triggers.new_request(appointment)
        if appointment.is_emergency:
            transaction.on_commit(lambda appointment_id=appointment.id: threading.Thread(
                target=_notify_responders, args=(appointment_id,), daemon=True
            ).start())
        if os.getenv("OPENAI_API_KEY") and not appointment.is_emergency:
            transaction.on_commit(lambda appointment_id=appointment.id: threading.Thread(
                target=process_appointment_ai, args=(appointment_id,), daemon=True
            ).start())


def _notify_responders(appointment_id):
    """Optional campus-responder webhook (same CAMPUS_EMERGENCY_WEBHOOK the request inbox used)."""
    url = os.getenv("CAMPUS_EMERGENCY_WEBHOOK")
    if not url:
        return
    try:
        import json
        import urllib.request
        from django.db import close_old_connections
        close_old_connections()
        a = Appointment.objects.get(pk=appointment_id)
        payload = json.dumps({
            "appointment_id": a.id, "category": "SAFETY", "message": (a.reason or "")[:1000],
            "student_id": a.student_id, "created_at": a.created_at.isoformat(),
        }).encode()
        urllib.request.urlopen(urllib.request.Request(
            url, data=payload, headers={"Content-Type": "application/json"}), timeout=5).read()
    except Exception:
        pass  # never blocks the 112 guidance shown to the student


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
        lock_users(instance.faculty_id, instance.student_id)
        instance.refresh_from_db()  # re-read under the lock: statuses may have just changed
        old_status = instance.status
        old_reason = instance.reason
        # PUT behaves like PATCH: only the fields this role may edit exist.
        serializer = self.get_serializer(instance, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        appointment = serializer.save()
        if request.user.role == User.Role.STUDENT and appointment.reason != old_reason:
            from .ai_triage import analyze_appointment
            analyze_appointment(appointment, use_llm=False)
            needs_ai_refinement = bool(os.getenv("OPENAI_API_KEY") and not appointment.is_emergency)
        else:
            needs_ai_refinement = False
        recompute_queue(appointment.faculty)
        appointment.refresh_from_db()
        broadcast_appointment_updated(appointment)
        if needs_ai_refinement:
            from .ai_triage import process_appointment_ai
            transaction.on_commit(lambda appointment_id=appointment.id: threading.Thread(
                target=process_appointment_ai, args=(appointment_id,), daemon=True
            ).start())

        # Trigger targeted student notifications on status transitions
        if old_status != appointment.status:
            try:
                from notifications.models import Notification
                from notifications.services import send_notification
                fac = appointment.faculty
                fac_name = fac.get_full_name() or fac.username
                if appointment.status == Appointment.Status.APPROVED:
                    send_notification(
                        recipient=appointment.student,
                        actor=fac,
                        category=Notification.Category.STATUS_CHANGE,
                        title='Appointment Approved',
                        message=f'Your visit request with {fac_name} has been approved. Token: {appointment.token}.',
                        appointment=appointment,
                    )
                elif appointment.status == Appointment.Status.REJECTED:
                    send_notification(
                        recipient=appointment.student,
                        actor=fac,
                        category=Notification.Category.STATUS_CHANGE,
                        title='Appointment Declined',
                        message=f'Your visit request with {fac_name} was declined. Reason: {appointment.faculty_response_reason or "Please review your request history."}',
                        appointment=appointment,
                    )
                elif appointment.status == Appointment.Status.COMPLETED:
                    from notifications import triggers
                    triggers.completed(appointment)
                elif appointment.status == Appointment.Status.NO_SHOW:
                    from notifications import triggers
                    triggers.skipped(appointment)
            except Exception:
                pass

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
        if role == User.Role.STUDENT and instance.status == Appointment.Status.SERVING:
            raise PermissionDenied('You are being served right now and cannot cancel.')
        faculty = instance.faculty
        if instance.status in Appointment.ACTIVE_STATUSES:
            from notifications import triggers
            triggers.cancelled(instance, 'STUDENT' if role == User.Role.STUDENT else 'ADMIN')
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

        # Nothing happens on its own when a consultation runs over, so whoever opens the
        # queue triggers the "running late" check (cheap: no-op unless the delay grew).
        refresh_delays(faculty)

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
                'warnings': faculty_warnings(faculty),
                'queue': AppointmentSerializer(
                    active, many=True, context={'request': request}
                ).data,
            })

        mine = active.filter(student=user).first()
        delay = delay_projection(faculty).get(mine.pk) if mine else None
        prediction = None
        if mine:
            try:
                from .prediction import predict_waiting_time
                prediction = predict_waiting_time(faculty, mine.queue_position, appointment=mine)
            except Exception:
                pass

        return Response({
            'faculty': faculty.pk,
            'queue_length': active.count(),
            'my_position': mine.queue_position if mine else None,
            'my_appointment_id': mine.pk if mine else None,
            'estimated_wait_minutes': prediction['estimated_minutes'] if prediction else None,
            'estimated_wait_text': prediction['display_text'] if prediction else None,
            'expected_start_time': delay[0].isoformat() if delay else None,
            'delay_minutes': delay[1] if delay else 0,
            'estimated_wait_range': f"{prediction['min_minutes']}–{prediction['max_minutes']} mins" if prediction else None,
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


class _AppointmentActionView(APIView):
    """POST /appointments/<id>/<action>/ : subclasses set ``allowed_roles`` and ``run``."""

    permission_classes = [permissions.IsAuthenticated]
    allowed_roles = ()

    def run(self, appointment):
        raise NotImplementedError

    def post(self, request, pk):
        if request.user.role not in self.allowed_roles:
            raise PermissionDenied('You cannot do this.')
        self.request = request
        appointment = get_object_or_404(visible_appointments(request.user), pk=pk)
        updated = self.run(appointment)
        return Response(AppointmentSerializer(updated, context={'request': request}).data)


class CheckInView(_AppointmentActionView):
    """Student: tell the faculty you have arrived (opens 30 minutes before the slot)."""

    allowed_roles = (User.Role.STUDENT,)

    def run(self, appointment):
        return queueing.check_in(appointment)


class CancelView(_AppointmentActionView):
    """Student/admin: cancel a waiting appointment but keep it in the history."""

    allowed_roles = (User.Role.STUDENT, User.Role.ADMIN)

    def run(self, appointment):
        return queueing.cancel(appointment, self.request.user.role)


class SkipView(_AppointmentActionView):
    """Faculty/admin: student absent when called. 1st skip -> back of queue, 2nd -> no-show."""

    allowed_roles = (User.Role.FACULTY, User.Role.ADMIN)

    def run(self, appointment):
        return queueing.skip(appointment)


class ExtendView(_AppointmentActionView):
    """Faculty/admin: the consultation in progress needs more time (POST {"minutes": 10})."""

    allowed_roles = (User.Role.FACULTY, User.Role.ADMIN)

    def run(self, appointment):
        return queueing.extend(appointment, self.request.data.get('minutes', 10))


class HoldView(_AppointmentActionView):
    """Student: leave and be called shortly before the turn (POST {"hold": true|false})."""

    allowed_roles = (User.Role.STUDENT,)

    def run(self, appointment):
        hold = self.request.data.get('hold', True)
        if not isinstance(hold, bool):
            raise ValidationError({'hold': 'Send true or false.'})
        return handling.set_hold(appointment, hold)


class MoveToNextSlotView(_AppointmentActionView):
    """Student: the faculty member is running late, move my visit to the next free slot."""

    allowed_roles = (User.Role.STUDENT,)

    def run(self, appointment):
        return handling.move_to_next_slot(appointment)


class FollowUpView(_AppointmentActionView):
    """Faculty/admin: end this consultation and book a continuation (POST {"minutes", "note"}).

    Responds with the new follow-up appointment."""

    allowed_roles = (User.Role.FACULTY, User.Role.ADMIN)

    def run(self, appointment):
        return handling.follow_up(
            appointment,
            self.request.data.get('minutes'),
            str(self.request.data.get('note', '')),
        )


class DurationHintView(APIView):
    """GET /duration-hint/?faculty=<id>&reason=<text>: a suggested booking length."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        faculty_id = request.query_params.get('faculty', '')
        if not faculty_id.isdigit():
            raise ValidationError({'faculty': 'Provide ?faculty=<faculty id>.'})
        faculty = get_object_or_404(User, pk=int(faculty_id), role=User.Role.FACULTY)
        from .duration_hint import suggest_minutes
        from .prediction import get_faculty_consultation_stats
        stats = get_faculty_consultation_stats(faculty)
        hint = suggest_minutes(
            stats['avg_minutes'], stats['count'], request.query_params.get('reason', '')[:1000]
        )
        return Response({
            'suggested_minutes': hint['minutes'],
            'basis': hint['basis'],
            'min_minutes': MIN_DURATION,
            'max_minutes': MAX_DURATION,
        })


class CallNextView(APIView):
    """Faculty: call the next checked-in student (they become SERVING)."""

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        if request.user.role != User.Role.FACULTY:
            raise PermissionDenied('Only faculty can call the next student.')
        appointment = queueing.call_next(request.user)
        return Response(AppointmentSerializer(appointment, context={'request': request}).data)


class TokenCheckInView(APIView):
    """Check in using the 6-character appointment token (e.g. from QR scan)."""

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        token = str(request.data.get('token', '')).strip().upper()
        if not token:
            raise ValidationError({'token': 'Token is required.'})
        appointment = get_object_or_404(Appointment, token=token)
        if request.user.role == User.Role.STUDENT and appointment.student_id != request.user.id:
            raise PermissionDenied('This token belongs to another student.')
        if request.user.role == User.Role.FACULTY and appointment.faculty_id != request.user.id:
            raise PermissionDenied('This token is for another faculty member.')
        updated = queueing.check_in(appointment)
        return Response(AppointmentSerializer(updated, context={'request': request}).data)


class FeedbackView(APIView):
    """Submit rating (1-5) and feedback for a completed appointment."""

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk):
        appointment = get_object_or_404(Appointment, pk=pk)
        if request.user.role != User.Role.STUDENT or appointment.student_id != request.user.id:
            raise PermissionDenied('Only the student who attended can review this visit.')
        if appointment.status != Appointment.Status.COMPLETED:
            raise ValidationError({'detail': 'Feedback can only be submitted for completed consultations.'})
        if hasattr(appointment, 'feedback'):
            raise ValidationError({'detail': 'Feedback has already been submitted for this visit.'})

        rating = request.data.get('rating', 5)
        try:
            rating = int(rating)
            if not 1 <= rating <= 5:
                raise ValueError()
        except (ValueError, TypeError):
            raise ValidationError({'rating': 'Rating must be an integer between 1 and 5.'})

        comments = str(request.data.get('comments', '')).strip()
        from .models import AppointmentFeedback
        fb = AppointmentFeedback.objects.create(
            appointment=appointment,
            student=request.user,
            rating=rating,
            comments=comments,
        )
        return Response({
            'id': fb.id,
            'appointment': appointment.id,
            'rating': fb.rating,
            'comments': fb.comments,
            'created_at': fb.created_at.isoformat(),
        }, status=201)


class AnalyticsView(APIView):
    """Department-wide and faculty-specific appointment analytics."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        if request.user.role not in (User.Role.ADMIN, User.Role.FACULTY):
            raise PermissionDenied('Only faculty and administrators can view analytics.')

        from django.db.models import Avg, Count
        qs = Appointment.objects.all()
        if request.user.role == User.Role.FACULTY:
            qs = qs.filter(faculty=request.user)

        total = qs.count()
        by_status = {}
        for s, _ in Appointment.Status.choices:
            by_status[s] = qs.filter(status=s).count()

        completed = qs.filter(
            status=Appointment.Status.COMPLETED,
            started_at__isnull=False,
            finished_at__isnull=False,
        )
        durations = []
        for c in completed:
            dur = (c.finished_at - c.started_at).total_seconds() / 60.0
            if 1 <= dur <= 120:
                durations.append(dur)
        avg_duration = round(sum(durations) / len(durations), 1) if durations else 15.0

        peak_hours = {}
        for h in range(9, 17):
            peak_hours[f'{h:02d}:00'] = qs.filter(requested_time__hour=h).count()

        workload = (
            Appointment.objects.filter(status=Appointment.Status.COMPLETED)
            .values('faculty__first_name', 'faculty__username', 'faculty__cabin_number')
            .annotate(completed_count=Count('id'))
            .order_by('-completed_count')[:10]
        )

        from .models import AppointmentFeedback
        fb_qs = AppointmentFeedback.objects.all()
        if request.user.role == User.Role.FACULTY:
            fb_qs = fb_qs.filter(appointment__faculty=request.user)
        avg_rating = fb_qs.aggregate(Avg('rating'))['rating__avg'] or 5.0

        return Response({
            'total_appointments': total,
            'status_breakdown': by_status,
            'avg_duration_minutes': avg_duration,
            'peak_hours': peak_hours,
            'top_faculty_workload': list(workload),
            'avg_student_rating': round(avg_rating, 2),
            'total_feedback_count': fb_qs.count(),
        })