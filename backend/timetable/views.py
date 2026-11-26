from datetime import date

from django.contrib.auth import get_user_model
from django.shortcuts import get_object_or_404
from rest_framework import generics, permissions
from rest_framework.exceptions import ValidationError, APIException
from rest_framework.response import Response
from django.db import models, transaction
from rest_framework.views import APIView
from django.utils import timezone

from accounts.permissions import IsFaculty

from .models import TimetableEntry, FacultySubstitution, FacultyPeriodSwap
from .serializers import TimetableEntrySerializer
from .services import get_free_slots
from request_intelligence.models import FacultyExpertise, StudentRequest
from appointments.models import Appointment

User = get_user_model()


def _filter_weekday(queryset, request):
    weekday = request.query_params.get('weekday')
    if weekday is not None:
        if not weekday.isdigit() or not 0 <= int(weekday) <= 6:
            raise ValidationError({'weekday': 'Use a number from 0 (Monday) to 6 (Sunday).'})
        queryset = queryset.filter(weekday=int(weekday))
    return queryset


class FacultyTimetableView(generics.ListAPIView):
    """Weekly schedule, or date-effective schedule with accepted substitutions."""

    serializer_class = TimetableEntrySerializer
    permission_classes = [permissions.IsAuthenticated]
    pagination_class = None

    def get_queryset(self):
        faculty = get_object_or_404(User, pk=self.kwargs['faculty_id'], role=User.Role.FACULTY)
        qs = TimetableEntry.objects.filter(faculty=faculty)
        raw_date = self.request.query_params.get('date')
        if raw_date:
            try:
                on_date = date.fromisoformat(raw_date)
            except ValueError:
                raise ValidationError({'date': 'Use the format YYYY-MM-DD.'})
            qs = qs.filter(weekday=on_date.weekday())
        return _filter_weekday(qs, self.request)

    def list(self, request, *args, **kwargs):
        data = super().list(request, *args, **kwargs)
        raw_date = request.query_params.get('date')
        if not raw_date:
            return data
        on_date = date.fromisoformat(raw_date)
        faculty_id = int(self.kwargs['faculty_id'])
        substitutions = FacultySubstitution.objects.filter(
            date=on_date, status=FacultySubstitution.Status.ACCEPTED
        ).select_related('original_faculty', 'substitute_faculty', 'timetable_entry')
        own_entries = list(self.get_queryset())
        hidden_ids = set()
        additions = []
        for sub in substitutions:
            if sub.original_faculty_id == faculty_id:
                if sub.timetable_entry_id:
                    hidden_ids.add(sub.timetable_entry_id)
                else:
                    hidden_ids.update(
                        TimetableEntry.objects.filter(faculty_id=faculty_id, weekday=on_date.weekday())
                        .values_list('id', flat=True)
                    )
            if sub.substitute_faculty_id == faculty_id:
                source_entries = [sub.timetable_entry] if sub.timetable_entry_id else list(
                    TimetableEntry.objects.filter(
                        faculty_id=sub.original_faculty_id, weekday=on_date.weekday()
                    )
                )
                for entry in source_entries:
                    if entry:
                        item = dict(TimetableEntrySerializer(entry).data)
                        item.update({
                            "faculty": faculty_id,
                            "is_substitution": True,
                            "substituted_for": sub.original_faculty_id,
                            "substituted_for_name": sub.original_faculty.get_full_name() or sub.original_faculty.username,
                            "substitution_id": sub.id,
                        })
                        additions.append(item)
        base = [
            dict(TimetableEntrySerializer(entry).data)
            for entry in own_entries if entry.id not in hidden_ids
        ]
        # Accepted peer exchanges replace both original periods for this date only.
        swaps = FacultyPeriodSwap.objects.filter(
            date=on_date, status=FacultyPeriodSwap.Status.ACCEPTED
        ).select_related("requester", "peer", "requester_entry", "peer_entry")
        for swap in swaps:
            if faculty_id not in (swap.requester_id, swap.peer_id):
                continue
            if swap.requester_id == faculty_id:
                own_entry, incoming_entry = swap.requester_entry, swap.peer_entry
                other_name = _faculty_name(swap.peer)
            else:
                own_entry, incoming_entry = swap.peer_entry, swap.requester_entry
                other_name = _faculty_name(swap.requester)
            hidden_ids.add(own_entry.id)
            item = dict(TimetableEntrySerializer(incoming_entry).data)
            item.update({
                "faculty": faculty_id,
                "is_period_swap": True,
                "swapped_with_name": other_name,
                "period_swap_id": swap.id,
            })
            additions.append(item)
        base = [
            dict(TimetableEntrySerializer(entry).data)
            for entry in own_entries if entry.id not in hidden_ids
        ]
        return Response(sorted(base + additions, key=lambda row: row.get("start_time", "")))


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
        entry = serializer.save(faculty=self.request.user, source=TimetableEntry.Source.MANUAL)
        from datetime import datetime, timedelta
        today = timezone.localdate()
        days_ahead = (entry.weekday - today.weekday()) % 7
        _notify_timetable_change([self.request.user.id], today + timedelta(days=days_ahead), "BLOCK_CREATED")


class ScheduleChangeConflict(APIException):
    status_code = 409
    default_detail = "This timetable block is part of a pending or accepted schedule change. Resolve that change before editing or deleting the block."
    default_code = "schedule_change_conflict"


class MyTimetableDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = TimetableEntrySerializer
    permission_classes = [IsFaculty]

    def get_queryset(self):
        return TimetableEntry.objects.filter(faculty=self.request.user)

    def _ensure_no_active_change(self, entry):
        swap_exists = FacultyPeriodSwap.objects.filter(
            models.Q(requester_entry=entry) | models.Q(peer_entry=entry),
            status__in=[FacultyPeriodSwap.Status.PENDING, FacultyPeriodSwap.Status.ACCEPTED],
        ).exists()
        substitution_exists = FacultySubstitution.objects.filter(
            timetable_entry=entry,
            status__in=[FacultySubstitution.Status.PENDING, FacultySubstitution.Status.ACCEPTED],
        ).exists()
        full_day_substitutions = FacultySubstitution.objects.filter(
            original_faculty=entry.faculty, date__gte=timezone.localdate(),
            timetable_entry__isnull=True,
            status__in=[FacultySubstitution.Status.PENDING, FacultySubstitution.Status.ACCEPTED],
        )
        full_day_exists = any(x.date.weekday() == entry.weekday for x in full_day_substitutions)
        if swap_exists or substitution_exists or full_day_exists:
            raise ScheduleChangeConflict()

    def perform_update(self, serializer):
        current = self.get_object()
        self._ensure_no_active_change(current)
        entry = serializer.save()
        from datetime import timedelta
        today = timezone.localdate()
        _notify_timetable_change([self.request.user.id], today + timedelta(days=(entry.weekday - today.weekday()) % 7), "BLOCK_UPDATED")

    def perform_destroy(self, instance):
        self._ensure_no_active_change(instance)
        weekday = instance.weekday
        instance.delete()
        from datetime import timedelta
        today = timezone.localdate()
        _notify_timetable_change([self.request.user.id], today + timedelta(days=(weekday - today.weekday()) % 7), "BLOCK_DELETED")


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




def _lock_faculty_pair(*faculty_ids):
    """Serialize overlapping schedule-change operations in a stable lock order."""
    ids = sorted({int(value) for value in faculty_ids if value is not None})
    list(User.objects.select_for_update().filter(pk__in=ids).order_by("pk").values_list("pk", flat=True))


def _date_is_past(on_date):
    return on_date < timezone.localdate()


def _period_already_ended(on_date, entries):
    if on_date != timezone.localdate() or not entries:
        return False
    now_time = timezone.localtime().time()
    return any(entry.end_time <= now_time for entry in entries)

def _faculty_name(user):
    return user.get_full_name() or user.username


def _notify_timetable_change(faculty_ids, on_date, change_type):
    try:
        from realtime.events import broadcast_timetable_updated
        broadcast_timetable_updated(faculty_ids, on_date, change_type)
    except Exception:
        # Schedule persistence must not depend on WebSocket availability.
        pass


def _substitution_payload(item):
    return {
        "id": item.id,
        "date": item.date,
        "original_faculty": item.original_faculty_id,
        "original_faculty_name": _faculty_name(item.original_faculty),
        "substitute_faculty": item.substitute_faculty_id,
        "substitute_faculty_name": _faculty_name(item.substitute_faculty),
        "timetable_entry": item.timetable_entry_id,
        "class_title": item.timetable_entry.title if item.timetable_entry_id else "Full-day absence",
        "reason": item.reason,
        "status": item.status,
        "created_at": item.created_at,
    }


def _has_schedule_conflict(substitute, on_date, entries, exclude_id=None):
    for entry in entries:
        if TimetableEntry.overlapping(
            substitute.id, on_date.weekday(), entry.start_time, entry.end_time
        ).filter(entry_type__in=TimetableEntry.BLOCKING_TYPES).exists():
            return True, f"Conflicts with {entry.title or entry.get_entry_type_display()} in the substitute's timetable."
        clash = FacultySubstitution.objects.filter(
            date=on_date, substitute_faculty=substitute,
            status__in=[FacultySubstitution.Status.PENDING, FacultySubstitution.Status.ACCEPTED],
        ).exclude(timetable_entry__isnull=True)
        if exclude_id:
            clash = clash.exclude(pk=exclude_id)
        for other in clash.select_related("timetable_entry"):
            if other.timetable_entry and (
                other.timetable_entry.start_time < entry.end_time
                and other.timetable_entry.end_time > entry.start_time
            ):
                return True, "Conflicts with another accepted substitution."
    full_day_qs = FacultySubstitution.objects.filter(
        date=on_date, substitute_faculty=substitute,
        status__in=[FacultySubstitution.Status.PENDING, FacultySubstitution.Status.ACCEPTED],
        timetable_entry__isnull=True,
    )
    if exclude_id:
        full_day_qs = full_day_qs.exclude(pk=exclude_id)
    full_day = full_day_qs.exists()
    if full_day:
        return True, "The substitute already has a full-day substitution."
    # A faculty member who has already requested full-day cover is not available
    # to take another class on that date, even while their request is pending.
    original_full_day = FacultySubstitution.objects.filter(
        date=on_date, original_faculty=substitute, timetable_entry__isnull=True,
        status__in=[FacultySubstitution.Status.PENDING, FacultySubstitution.Status.ACCEPTED],
    ).exclude(pk=exclude_id or 0)
    if original_full_day.exists():
        return True, "This faculty member has a pending or accepted full-day absence on that date."
    # A specific period already handed over by this faculty member cannot be
    # double-booked as substitute cover at the same time.
    original_cover = FacultySubstitution.objects.filter(
        date=on_date, original_faculty=substitute,
        status__in=[FacultySubstitution.Status.PENDING, FacultySubstitution.Status.ACCEPTED],
    ).exclude(timetable_entry__isnull=True).exclude(pk=exclude_id or 0).select_related("timetable_entry")
    for existing in original_cover:
        block = existing.timetable_entry
        if block and any(block.start_time < entry.end_time and block.end_time > entry.start_time for entry in entries):
            return True, "This faculty member has already handed over an overlapping period."
    active_swaps = FacultyPeriodSwap.objects.filter(
        date=on_date, status__in=[FacultyPeriodSwap.Status.PENDING, FacultyPeriodSwap.Status.ACCEPTED]
    ).filter(models.Q(requester=substitute) | models.Q(peer=substitute)).select_related(
        "requester_entry", "peer_entry"
    )
    for swap in active_swaps:
        incoming = swap.peer_entry if swap.requester_id == substitute.pk else swap.requester_entry
        if any(incoming.start_time < entry.end_time and incoming.end_time > entry.start_time for entry in entries):
            return True, "The substitute has a pending or accepted period exchange during this time."
    return False, ""


class SubstitutionSuggestionsView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        if getattr(request.user, "role", "") != "FACULTY":
            return Response({"detail": "Faculty access required."}, status=403)
        try:
            on_date = date.fromisoformat(request.query_params.get("date", ""))
        except ValueError:
            return Response({"detail": "Provide date=YYYY-MM-DD."}, status=400)
        if _date_is_past(on_date):
            return Response({"detail": "Choose today or a future date."}, status=400)
        entry_id = request.query_params.get("entry_id")
        if entry_id:
            entry = get_object_or_404(TimetableEntry, pk=entry_id, faculty=request.user)
            if entry.weekday != on_date.weekday():
                return Response({"detail": "The selected timetable block does not belong to this date's weekday."}, status=400)
            entries = [entry]
        else:
            entries = list(TimetableEntry.objects.filter(faculty=request.user, weekday=on_date.weekday()))
        if not entries:
            return Response({"suggestions": []})
        if _period_already_ended(on_date, entries):
            return Response({"suggestions": [], "detail": "All selected timetable blocks have already ended today."})

        tokens = set((request.query_params.get("subject", "") + " " + " ".join(
            x.title for x in entries
        )).lower().replace("/", " ").split())
        candidates = User.objects.filter(role=User.Role.FACULTY).exclude(pk=request.user.pk)
        if request.user.department:
            candidates = candidates.filter(department__iexact=request.user.department)
        ranked = []
        stop_words = {"the", "and", "for", "class", "lab", "lecture", "period", "subject"}
        tokens = {x.strip(".,:;()[]{}") for x in tokens if len(x.strip(".,:;()[]{}")) > 2}
        tokens -= stop_words
        for candidate in candidates:
            conflict, _ = _has_schedule_conflict(candidate, on_date, entries)
            if conflict:
                continue
            profile = FacultyExpertise.objects.filter(faculty=candidate).first()
            expertise = []
            if profile:
                expertise = profile.subjects + profile.courses + profile.keywords
            terms = {x.strip(".,:;()[]{}") for x in " ".join(str(x) for x in expertise).lower().replace("/", " ").split()}
            match = len(tokens & terms)
            workload = StudentRequest.objects.filter(
                faculty=candidate, status__in=["NEW", "REVIEWING", "INFO", "ACCEPTED"]
            ).count() + Appointment.objects.filter(
                faculty=candidate, status__in=Appointment.ACTIVE_STATUSES
            ).count()
            if profile and workload >= profile.max_open_requests:
                continue
            # Transparent fit score: subject match (up to 60), remaining capacity (up to 40).
            expertise_score = min(60, match * 15)
            covers_that_day = FacultySubstitution.objects.filter(
                date=on_date, substitute_faculty=candidate,
                status__in=[FacultySubstitution.Status.PENDING, FacultySubstitution.Status.ACCEPTED],
            ).count()
            # Spread cover fairly: each cover already agreed for that day costs 10 points.
            capacity_score = max(0, 40 - min(40, workload * 2) - min(20, covers_that_day * 10))
            fit_score = expertise_score + capacity_score
            reasons = []
            if match:
                reasons.append(f"{match} subject/keyword match(es)")
            elif not profile:
                reasons.append("No expertise profile recorded; review subject suitability")
            else:
                reasons.append("No exact expertise keyword match; faculty review recommended")
            reasons.append(f"{workload} open intelligent request(s)")
            if covers_that_day:
                reasons.append(f"Already covering {covers_that_day} other substitution(s) that day")
            reasons.append("No timetable conflict detected for the requested period")
            ranked.append((fit_score, match, -workload, candidate.id, candidate, reasons))
        ranked.sort(reverse=True, key=lambda row: (row[0], row[1], row[2], -row[3]))
        return Response({"suggestions": [
            {"id": row[4].id, "name": _faculty_name(row[4]),
             "department": row[4].department, "expertise_match": row[1],
             "open_requests": -row[2], "recommendation_score": row[0],
             "reasons": row[5]}
            for row in ranked[:5]
        ]})


class SubstitutionCollectionView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        qs = FacultySubstitution.objects.select_related(
            "original_faculty", "substitute_faculty", "timetable_entry"
        )
        if getattr(request.user, "role", "") == "FACULTY":
            qs = qs.filter(
                models.Q(original_faculty=request.user) | models.Q(substitute_faculty=request.user)
            )
        elif getattr(request.user, "role", "") == "STUDENT":
            faculty_id = request.query_params.get("faculty")
            if not faculty_id:
                return Response([])
            qs = qs.filter(
                models.Q(original_faculty_id=faculty_id) | models.Q(substitute_faculty_id=faculty_id),
                status=FacultySubstitution.Status.ACCEPTED,
            )
        else:
            qs = qs.none()
        return Response([_substitution_payload(x) for x in qs.order_by("-date", "-created_at")[:100]])

    @transaction.atomic
    def post(self, request):
        if getattr(request.user, "role", "") != "FACULTY":
            return Response({"detail": "Only faculty can request a substitution."}, status=403)
        try:
            on_date = date.fromisoformat(str(request.data.get("date", "")))
        except ValueError:
            return Response({"detail": "Provide date in YYYY-MM-DD format."}, status=400)
        if _date_is_past(on_date):
            return Response({"detail": "Substitution date cannot be in the past."}, status=400)
        substitute = get_object_or_404(User, pk=request.data.get("substitute_faculty"), role=User.Role.FACULTY)
        if substitute.pk == request.user.pk:
            return Response({"detail": "Choose another faculty member."}, status=400)
        _lock_faculty_pair(request.user.pk, substitute.pk)
        if request.user.department and substitute.department != request.user.department:
            return Response({"detail": "Choose a faculty member from the same department."}, status=400)

        entry_id = request.data.get("timetable_entry")
        if entry_id:
            entry = get_object_or_404(
                TimetableEntry, pk=entry_id, faculty=request.user, weekday=on_date.weekday()
            )
            entries = [entry]
        else:
            entry = None
            entries = list(TimetableEntry.objects.filter(
                faculty=request.user, weekday=on_date.weekday()
            ))
        if not entries:
            return Response({"detail": "No timetable blocks exist for that date."}, status=400)
        if _period_already_ended(on_date, entries):
            return Response({"detail": "The selected timetable blocks have already ended today; choose a future period or date."}, status=400)
        entry_ids = [x.id for x in entries]
        swapped_period = FacultyPeriodSwap.objects.filter(
            date=on_date, status__in=[FacultyPeriodSwap.Status.PENDING, FacultyPeriodSwap.Status.ACCEPTED]
        ).filter(models.Q(requester_entry_id__in=entry_ids) | models.Q(peer_entry_id__in=entry_ids)).exists()
        if swapped_period:
            return Response({"detail": "One of these periods already has a pending or accepted exchange."}, status=409)
        active_for_original = FacultySubstitution.objects.filter(
            original_faculty=request.user, date=on_date,
            status__in=[FacultySubstitution.Status.PENDING, FacultySubstitution.Status.ACCEPTED],
        ).select_related("timetable_entry")
        for existing in active_for_original:
            if existing.timetable_entry_id is None or entry is None or existing.timetable_entry_id == entry.id:
                return Response({"detail": "An active substitution request already covers this date or timetable block."}, status=409)
        conflict, message = _has_schedule_conflict(substitute, on_date, entries)
        if conflict:
            return Response({"detail": message}, status=400)
        item = FacultySubstitution.objects.create(
            date=on_date, original_faculty=request.user, substitute_faculty=substitute,
            timetable_entry=entry, reason=str(request.data.get("reason", "")).strip(),
        )
        try:
            from notifications.models import Notification
            from notifications.services import send_notification
            send_notification(
                recipient=substitute, actor=request.user, category=Notification.Category.TIMETABLE,
                title="Faculty substitution request",
                message=f"{_faculty_name(request.user)} requested cover on {on_date.isoformat()}. Please review your timetable.",
            )
        except Exception:
            pass
        return Response(_substitution_payload(item), status=201)


class SubstitutionDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @transaction.atomic
    def patch(self, request, pk):
        item = get_object_or_404(
            FacultySubstitution.objects.select_for_update().select_related("original_faculty", "substitute_faculty", "timetable_entry"),
            pk=pk,
        )
        _lock_faculty_pair(item.original_faculty_id, item.substitute_faculty_id)
        action = request.data.get("action")
        was_accepted = False
        if request.user.pk == item.substitute_faculty_id and item.status == FacultySubstitution.Status.PENDING:
            if action == "accept":
                if _date_is_past(item.date):
                    return Response({"detail": "This substitution date has already passed."}, status=409)
                entries = [item.timetable_entry] if item.timetable_entry_id else list(
                    TimetableEntry.objects.filter(
                        faculty=item.original_faculty_id, weekday=item.date.weekday()
                    )
                )
                if _period_already_ended(item.date, entries):
                    return Response({"detail": "The covered timetable blocks have already ended today."}, status=409)
                conflict, message = _has_schedule_conflict(item.substitute_faculty, item.date, entries, exclude_id=item.id)
                if conflict:
                    return Response({"detail": message}, status=409)
                item.status = FacultySubstitution.Status.ACCEPTED
            elif action == "decline":
                item.status = FacultySubstitution.Status.DECLINED
            else:
                return Response({"detail": "Use accept or decline."}, status=400)
        elif request.user.pk == item.original_faculty_id and action == "cancel" and item.status in (
            FacultySubstitution.Status.PENDING, FacultySubstitution.Status.ACCEPTED
        ):
            if item.status == FacultySubstitution.Status.ACCEPTED:
                # An agreed cover can still be withdrawn, but only before the class happens.
                if _date_is_past(item.date):
                    return Response({"detail": "This substitution date has already passed."}, status=409)
                covered = [item.timetable_entry] if item.timetable_entry_id else list(
                    TimetableEntry.objects.filter(faculty=item.original_faculty_id, weekday=item.date.weekday())
                )
                if _period_already_ended(item.date, covered):
                    return Response({"detail": "The covered timetable blocks have already ended today."}, status=409)
                was_accepted = True
            item.status = FacultySubstitution.Status.CANCELLED
        else:
            return Response({"detail": "You cannot update this substitution."}, status=403)
        item.save(update_fields=["status", "updated_at"])
        if item.status == FacultySubstitution.Status.ACCEPTED:
            _notify_timetable_change([item.original_faculty_id, item.substitute_faculty_id], item.date, "SUBSTITUTION_ACCEPTED")
        elif was_accepted:
            _notify_timetable_change([item.original_faculty_id, item.substitute_faculty_id], item.date, "SUBSTITUTION_CANCELLED")
        try:
            from notifications.models import Notification
            from notifications.services import send_notification
            recipient = item.original_faculty if request.user.pk == item.substitute_faculty_id else item.substitute_faculty
            send_notification(
                recipient=recipient, actor=request.user, category=Notification.Category.TIMETABLE,
                title="Faculty substitution updated",
                message=f"{_faculty_name(request.user)} {item.status.lower()} the substitution for {item.date.isoformat()}.",
            )
        except Exception:
            pass
        return Response(_substitution_payload(item))


def _period_swap_payload(item):
    return {
        "id": item.id, "date": item.date, "requester": item.requester_id,
        "requester_name": _faculty_name(item.requester), "peer": item.peer_id,
        "peer_name": _faculty_name(item.peer),
        "requester_entry": item.requester_entry_id,
        "requester_title": item.requester_entry.title or item.requester_entry.get_entry_type_display(),
        "requester_time": f"{item.requester_entry.start_time:%H:%M}-{item.requester_entry.end_time:%H:%M}",
        "peer_entry": item.peer_entry_id,
        "peer_title": item.peer_entry.title or item.peer_entry.get_entry_type_display(),
        "peer_time": f"{item.peer_entry.start_time:%H:%M}-{item.peer_entry.end_time:%H:%M}",
        "reason": item.reason, "status": item.status, "created_at": item.created_at,
    }


def _swap_conflict(faculty, incoming_entry, date_value, excluded_entry_id, exclude_swap_id=None):
    """Check that taking the incoming period will not overlap another local block."""
    clashes = TimetableEntry.objects.filter(
        faculty=faculty, weekday=date_value.weekday(),
        start_time__lt=incoming_entry.end_time, end_time__gt=incoming_entry.start_time,
    ).exclude(pk=excluded_entry_id)
    if clashes.exists():
        clash = clashes.first()
        return f"{_faculty_name(faculty)} already has {clash.title or clash.get_entry_type_display()} during {clash.start_time:%H:%M}-{clash.end_time:%H:%M}."
    # Do not accept an exchange that overlaps an already accepted exchange.
    active_swaps = FacultyPeriodSwap.objects.filter(
        date=date_value, status__in=[FacultyPeriodSwap.Status.PENDING, FacultyPeriodSwap.Status.ACCEPTED]
    ).filter(models.Q(requester=faculty) | models.Q(peer=faculty)).select_related(
        "requester_entry", "peer_entry"
    )
    if exclude_swap_id:
        active_swaps = active_swaps.exclude(pk=exclude_swap_id)
    if active_swaps.filter(models.Q(requester_entry_id=excluded_entry_id) | models.Q(peer_entry_id=excluded_entry_id)).exists():
        return "This source period already has a pending or accepted exchange."
    for swap in active_swaps:
        occupied = swap.peer_entry if swap.requester_id == faculty.pk else swap.requester_entry
        if occupied.start_time < incoming_entry.end_time and occupied.end_time > incoming_entry.start_time:
            return "This faculty member already has an accepted period exchange during the proposed time."
    # A full-day or overlapping accepted substitution also makes this exchange unsafe.
    substitutions = FacultySubstitution.objects.filter(
        date=date_value, status__in=[FacultySubstitution.Status.PENDING, FacultySubstitution.Status.ACCEPTED]
    ).filter(models.Q(substitute_faculty=faculty) | models.Q(original_faculty=faculty)).select_related("timetable_entry")
    for substitution in substitutions:
        if substitution.original_faculty_id == faculty.pk and (
            substitution.timetable_entry_id is None or substitution.timetable_entry_id == excluded_entry_id
        ):
            return "This period is already part of a pending or accepted substitution."
        if substitution.substitute_faculty_id == faculty.pk:
            if substitution.timetable_entry_id is None:
                return "This faculty member is already covering a full day on that date."
            block = substitution.timetable_entry
            if block.start_time < incoming_entry.end_time and block.end_time > incoming_entry.start_time:
                return "This faculty member already has a substitution during the proposed time."
    return ""


class PeriodSwapSuggestionsView(APIView):
    """Recommend feasible two-way exchanges using expertise, capacity and hard constraints."""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        if getattr(request.user, "role", "") != "FACULTY":
            return Response({"detail": "Faculty access required."}, status=403)
        try:
            on_date = date.fromisoformat(request.query_params.get("date", ""))
        except ValueError:
            return Response({"detail": "Provide date=YYYY-MM-DD."}, status=400)
        if on_date < timezone.localdate():
            return Response({"detail": "Choose today or a future date."}, status=400)
        entry_id = request.query_params.get("requester_entry")
        if not entry_id or not str(entry_id).isdigit():
            return Response({"detail": "Provide requester_entry=<your timetable block id>."}, status=400)
        own_entry = get_object_or_404(
            TimetableEntry, pk=int(entry_id), faculty=request.user, weekday=on_date.weekday()
        )
        if _period_already_ended(on_date, [own_entry]):
            return Response({"suggestions": [], "detail": "This period has already ended today."})
        def terms(values):
            return {x.strip(".,:;()[]{}") for x in " ".join(str(v) for v in values).lower().replace("/", " ").split() if len(x) > 2}
        own_profile = FacultyExpertise.objects.filter(faculty=request.user).first()
        own_expertise = terms((own_profile.subjects + own_profile.courses + own_profile.keywords) if own_profile else [])
        candidates = User.objects.filter(role=User.Role.FACULTY).exclude(pk=request.user.pk)
        if request.user.department:
            candidates = candidates.filter(department__iexact=request.user.department)
        suggestions = []
        for peer in candidates:
            profile = FacultyExpertise.objects.filter(faculty=peer).first()
            peer_expertise = terms((profile.subjects + profile.courses + profile.keywords) if profile else [])
            workload = StudentRequest.objects.filter(
                faculty=peer, status__in=["NEW", "REVIEWING", "INFO", "ACCEPTED"]
            ).count() + Appointment.objects.filter(
                faculty=peer, status__in=Appointment.ACTIVE_STATUSES
            ).count()
            if profile and workload >= profile.max_open_requests:
                continue
            for peer_entry in TimetableEntry.objects.filter(faculty=peer, weekday=on_date.weekday()):
                conflict = _swap_conflict(request.user, peer_entry, on_date, own_entry.id)
                conflict = conflict or _swap_conflict(peer, own_entry, on_date, peer_entry.id)
                if conflict:
                    continue
                requester_subject = terms([own_entry.title])
                peer_subject = terms([peer_entry.title])
                peer_can_cover = len(requester_subject & peer_expertise)
                requester_can_cover = len(peer_subject & own_expertise)
                expertise_matches = peer_can_cover + requester_can_cover
                capacity_score = max(0, 40 - min(40, workload * 2))
                fit_score = min(100, expertise_matches * 15 + capacity_score)
                reasons = ["Both faculty members are free at the exchanged period times", f"{workload} active student request(s)/appointments for the colleague"]
                if peer_can_cover:
                    reasons.append("Colleague expertise matches your period")
                elif not profile:
                    reasons.append("Colleague expertise profile is not configured; verify subject suitability")
                if requester_can_cover:
                    reasons.append("Your expertise matches the colleague's period")
                suggestions.append({
                    "peer_id": peer.id, "peer_name": _faculty_name(peer),
                    "peer_entry_id": peer_entry.id, "peer_title": peer_entry.title or peer_entry.get_entry_type_display(),
                    "peer_start_time": f"{peer_entry.start_time:%H:%M}",
                    "peer_end_time": f"{peer_entry.end_time:%H:%M}",
                    "expertise_matches": expertise_matches, "open_requests": workload,
                    "recommendation_score": fit_score, "reasons": reasons,
                })
        suggestions.sort(key=lambda x: (-x["recommendation_score"], -x["expertise_matches"], x["open_requests"], x["peer_name"]))
        return Response({"date": on_date.isoformat(), "requester_entry": own_entry.id, "suggestions": suggestions[:10]})


class PeriodSwapCollectionView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        if getattr(request.user, "role", "") != "FACULTY":
            return Response({"detail": "Faculty access required."}, status=403)
        qs = FacultyPeriodSwap.objects.filter(
            models.Q(requester=request.user) | models.Q(peer=request.user)
        ).select_related("requester", "peer", "requester_entry", "peer_entry")
        return Response([_period_swap_payload(x) for x in qs[:100]])

    @transaction.atomic
    def post(self, request):
        if getattr(request.user, "role", "") != "FACULTY":
            return Response({"detail": "Only faculty can request a period exchange."}, status=403)
        try:
            on_date = date.fromisoformat(str(request.data.get("date", "")))
        except ValueError:
            return Response({"detail": "Provide date in YYYY-MM-DD format."}, status=400)
        if on_date < timezone.localdate():
            return Response({"detail": "A period exchange cannot be scheduled in the past."}, status=400)
        peer = get_object_or_404(User, pk=request.data.get("peer"), role=User.Role.FACULTY)
        if peer.pk == request.user.pk:
            return Response({"detail": "Choose another faculty member."}, status=400)
        if request.user.department and peer.department != request.user.department:
            return Response({"detail": "Choose a peer from the same department."}, status=400)
        _lock_faculty_pair(request.user.pk, peer.pk)
        entry_ids = [request.data.get("requester_entry"), request.data.get("peer_entry")]
        locked_entries = {x.pk: x for x in TimetableEntry.objects.select_for_update().filter(
            pk__in=entry_ids
        ).order_by("pk")}
        requester_entry = locked_entries.get(int(entry_ids[0])) if str(entry_ids[0] or "").isdigit() else None
        peer_entry = locked_entries.get(int(entry_ids[1])) if str(entry_ids[1] or "").isdigit() else None
        if not requester_entry or requester_entry.faculty_id != request.user.pk or requester_entry.weekday != on_date.weekday():
            return Response({"detail": "Choose a valid period from your timetable for that date."}, status=400)
        if not peer_entry or peer_entry.faculty_id != peer.pk or peer_entry.weekday != on_date.weekday():
            return Response({"detail": "Choose a valid period from the colleague's timetable for that date."}, status=400)
        if requester_entry.pk == peer_entry.pk:
            return Response({"detail": "Choose two different timetable blocks."}, status=400)
        if _period_already_ended(on_date, [requester_entry, peer_entry]):
            return Response({"detail": "One or both periods have already ended today. Choose future periods or another date."}, status=400)
        conflict = _swap_conflict(request.user, peer_entry, on_date, requester_entry.pk)
        conflict = conflict or _swap_conflict(peer, requester_entry, on_date, peer_entry.pk)
        if conflict:
            return Response({"detail": conflict}, status=409)
        active = FacultyPeriodSwap.objects.filter(
            date=on_date, status__in=[FacultyPeriodSwap.Status.PENDING, FacultyPeriodSwap.Status.ACCEPTED]
        ).filter(models.Q(requester_entry=requester_entry) | models.Q(peer_entry=requester_entry) |
                 models.Q(requester_entry=peer_entry) | models.Q(peer_entry=peer_entry))
        if active.exists():
            return Response({"detail": "One of these periods already has a pending or accepted exchange."}, status=409)
        reason = str(request.data.get("reason", "")).strip()
        item = FacultyPeriodSwap.objects.create(
            date=on_date, requester=request.user, peer=peer,
            requester_entry=requester_entry, peer_entry=peer_entry, reason=reason,
        )
        try:
            from notifications.models import Notification
            from notifications.services import send_notification
            send_notification(
                recipient=peer, actor=request.user, category=Notification.Category.TIMETABLE,
                title="Period exchange request",
                message=f"{_faculty_name(request.user)} proposed exchanging {requester_entry.title or 'a period'} ({requester_entry.start_time:%H:%M}-{requester_entry.end_time:%H:%M}) with {peer_entry.title or 'your period'} on {on_date.isoformat()}."
            )
        except Exception:
            pass
        return Response(_period_swap_payload(item), status=201)


class PeriodSwapDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @transaction.atomic
    def patch(self, request, pk):
        item = get_object_or_404(
            FacultyPeriodSwap.objects.select_for_update().select_related(
                "requester", "peer", "requester_entry", "peer_entry"
            ), pk=pk
        )
        action = request.data.get("action")
        _lock_faculty_pair(item.requester_id, item.peer_id)
        if request.user.pk == item.peer_id and item.status == FacultyPeriodSwap.Status.PENDING and action in ("accept", "decline"):
            if action == "accept":
                if _date_is_past(item.date):
                    return Response({"detail": "This exchange date has already passed."}, status=409)
                # Lock both source blocks in a stable order and revalidate immediately before activation.
                locked_entries = {x.pk: x for x in TimetableEntry.objects.select_for_update().filter(
                    pk__in=sorted([item.requester_entry_id, item.peer_entry_id])
                ).order_by("pk")}
                if len(locked_entries) != 2:
                    return Response({"detail": "One of the timetable blocks no longer exists. Please create a new exchange."}, status=409)
                item.requester_entry = locked_entries[item.requester_entry_id]
                item.peer_entry = locked_entries[item.peer_entry_id]
                if _period_already_ended(item.date, [item.requester_entry, item.peer_entry]):
                    return Response({"detail": "One or both periods have already ended today; the exchange was not activated."}, status=409)
                error = _swap_conflict(item.requester, item.peer_entry, item.date, item.requester_entry_id, item.id)
                error = error or _swap_conflict(item.peer, item.requester_entry, item.date, item.peer_entry_id, item.id)
                if error:
                    return Response({"detail": error + " The exchange was not activated; edit the schedules or propose another period."}, status=409)
                item.status = FacultyPeriodSwap.Status.ACCEPTED
            else:
                item.status = FacultyPeriodSwap.Status.DECLINED
        elif request.user.pk == item.requester_id and item.status == FacultyPeriodSwap.Status.PENDING and action == "cancel":
            item.status = FacultyPeriodSwap.Status.CANCELLED
        else:
            return Response({"detail": "You cannot update this exchange."}, status=403)
        item.save(update_fields=["status", "updated_at"])
        if item.status == FacultyPeriodSwap.Status.ACCEPTED:
            _notify_timetable_change([item.requester_id, item.peer_id], item.date, "PERIOD_SWAP_ACCEPTED")
        recipient = item.requester if request.user.pk == item.peer_id else item.peer
        try:
            from notifications.models import Notification
            from notifications.services import send_notification
            send_notification(
                recipient=recipient, actor=request.user, category=Notification.Category.TIMETABLE,
                title="Period exchange updated",
                message=f"{_faculty_name(request.user)} {item.status.lower()} your period exchange for {item.date.isoformat()}."
            )
        except Exception:
            pass
        return Response(_period_swap_payload(item))
