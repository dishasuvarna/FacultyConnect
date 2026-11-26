from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from .models import TimetableEntry, FacultySubstitution

User = get_user_model()


class FacultySubstitutionTests(TestCase):
    def setUp(self):
        self.original = User.objects.create_user(
            username="original_faculty", password="x", role="FACULTY", department="CSE"
        )
        self.substitute = User.objects.create_user(
            username="substitute_faculty", password="x", role="FACULTY", department="CSE"
        )
        self.client = APIClient()

    def test_substitution_requires_acceptance_and_updates_effective_schedule(self):
        on_date = timezone.localdate() + timedelta(days=1)
        entry = TimetableEntry.objects.create(
            faculty=self.original, weekday=on_date.weekday(),
            start_time="10:00", end_time="11:00", entry_type="CLASS",
            title="Data Structures",
        )
        self.client.force_authenticate(self.original)
        created = self.client.post(
            "/api/timetable/substitutions/",
            {"date": on_date.isoformat(), "substitute_faculty": self.substitute.id,
             "timetable_entry": entry.id, "reason": "Faculty on leave"},
            format="json",
        )
        self.assertEqual(created.status_code, 201)
        substitution_id = created.data["id"]
        self.assertEqual(created.data["status"], "PENDING")

        self.client.force_authenticate(self.substitute)
        accepted = self.client.patch(
            f"/api/timetable/substitutions/{substitution_id}/",
            {"action": "accept"}, format="json",
        )
        self.assertEqual(accepted.status_code, 200)
        self.assertEqual(accepted.data["status"], "ACCEPTED")

        effective = self.client.get(
            f"/api/timetable/faculty/{self.substitute.id}/",
            {"date": on_date.isoformat()},
        )
        self.assertEqual(effective.status_code, 200)
        self.assertEqual(len(effective.data), 1)
        self.assertTrue(effective.data[0]["is_substitution"])
        self.assertEqual(effective.data[0]["title"], "Data Structures")

    def test_substitute_with_timetable_conflict_is_rejected(self):
        on_date = timezone.localdate() + timedelta(days=1)
        TimetableEntry.objects.create(
            faculty=self.original, weekday=on_date.weekday(),
            start_time="10:00", end_time="11:00", entry_type="CLASS", title="Original",
        )
        TimetableEntry.objects.create(
            faculty=self.substitute, weekday=on_date.weekday(),
            start_time="10:30", end_time="11:30", entry_type="CLASS", title="Conflict",
        )
        self.client.force_authenticate(self.original)
        response = self.client.post(
            "/api/timetable/substitutions/",
            {"date": on_date.isoformat(), "substitute_faculty": self.substitute.id},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_faculty_with_pending_full_day_absence_cannot_be_selected_as_substitute(self):
        on_date = timezone.localdate() + timedelta(days=1)
        third = User.objects.create_user(
            username="third_faculty", password="x", role="FACULTY", department="CSE"
        )
        TimetableEntry.objects.create(
            faculty=self.original, weekday=on_date.weekday(),
            start_time="10:00", end_time="11:00", entry_type="CLASS", title="Original class",
        )
        # The proposed substitute has already declared a full-day absence.
        FacultySubstitution.objects.create(
            date=on_date, original_faculty=self.substitute, substitute_faculty=third,
            timetable_entry=None, status=FacultySubstitution.Status.PENDING,
        )
        self.client.force_authenticate(self.original)
        response = self.client.post(
            "/api/timetable/substitutions/",
            {"date": on_date.isoformat(), "substitute_faculty": self.substitute.id},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("full-day absence", str(response.data).lower())

    def _weekday_after_today(self):
        day = timezone.localdate() + timedelta(days=1)
        while day.weekday() > 4:  # skip the weekend so the default college day applies
            day += timedelta(days=1)
        return day

    def _accepted_cover(self, on_date, entry=None):
        return FacultySubstitution.objects.create(
            date=on_date, original_faculty=self.original, substitute_faculty=self.substitute,
            timetable_entry=entry, status=FacultySubstitution.Status.ACCEPTED,
        )

    def test_substitute_is_not_bookable_while_covering_a_class(self):
        from .services import bookable_windows

        on_date = self._weekday_after_today()
        entry = TimetableEntry.objects.create(
            faculty=self.original, weekday=on_date.weekday(),
            start_time="10:00", end_time="11:00", entry_type="CLASS", title="Data Structures",
        )
        _, before = bookable_windows(self.substitute, on_date)
        self.assertTrue(any(s <= 600 and e >= 660 for s, e in before))
        self._accepted_cover(on_date, entry)
        _, after = bookable_windows(self.substitute, on_date)
        self.assertFalse(any(s < 660 and e > 600 for s, e in after))

    def test_faculty_on_full_day_cover_is_not_bookable(self):
        from .services import bookable_windows

        on_date = self._weekday_after_today()
        TimetableEntry.objects.create(
            faculty=self.original, weekday=on_date.weekday(),
            start_time="10:00", end_time="11:00", entry_type="CLASS", title="Data Structures",
        )
        self._accepted_cover(on_date)
        mode, windows = bookable_windows(self.original, on_date)
        self.assertEqual(mode, "absent")
        self.assertEqual(windows, [])

    def test_original_can_withdraw_an_accepted_substitution(self):
        on_date = self._weekday_after_today()
        entry = TimetableEntry.objects.create(
            faculty=self.original, weekday=on_date.weekday(),
            start_time="10:00", end_time="11:00", entry_type="CLASS", title="Data Structures",
        )
        sub = self._accepted_cover(on_date, entry)
        self.client.force_authenticate(self.original)
        response = self.client.patch(
            f"/api/timetable/substitutions/{sub.id}/", {"action": "cancel"}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "CANCELLED")

