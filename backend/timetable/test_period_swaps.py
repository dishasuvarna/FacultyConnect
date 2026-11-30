from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from .models import TimetableEntry

User = get_user_model()


class FacultyPeriodSwapTests(TestCase):
    def setUp(self):
        self.first = User.objects.create_user(
            username="swap_first", password="x", role="FACULTY", department="CSE"
        )
        self.second = User.objects.create_user(
            username="swap_second", password="x", role="FACULTY", department="CSE"
        )
        self.client = APIClient()
        self.day = timezone.localdate() + timedelta(days=1)
        self.first_entry = TimetableEntry.objects.create(
            faculty=self.first, weekday=self.day.weekday(), start_time="09:00",
            end_time="10:00", entry_type="CLASS", title="Algorithms",
        )
        self.second_entry = TimetableEntry.objects.create(
            faculty=self.second, weekday=self.day.weekday(), start_time="10:00",
            end_time="11:00", entry_type="CLASS", title="Database Systems",
        )

    def test_exchange_requires_peer_approval_and_updates_both_effective_timetables(self):
        self.client.force_authenticate(self.first)
        created = self.client.post(
            "/api/timetable/period-swaps/",
            {"date": self.day.isoformat(), "peer": self.second.id,
             "requester_entry": self.first_entry.id, "peer_entry": self.second_entry.id,
             "reason": "Mutual schedule adjustment"}, format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual(created.data["status"], "PENDING")

        before = self.client.get(
            f"/api/timetable/faculty/{self.first.id}/", {"date": self.day.isoformat()}
        )
        self.assertEqual([x["title"] for x in before.data], ["Algorithms"])

        self.client.force_authenticate(self.second)
        accepted = self.client.patch(
            f"/api/timetable/period-swaps/{created.data['id']}/",
            {"action": "accept"}, format="json",
        )
        self.assertEqual(accepted.status_code, 200, accepted.data)
        self.assertEqual(accepted.data["status"], "ACCEPTED")

        first_effective = self.client.get(
            f"/api/timetable/faculty/{self.first.id}/", {"date": self.day.isoformat()}
        )
        self.assertEqual(len(first_effective.data), 1)
        self.assertEqual(first_effective.data[0]["title"], "Database Systems")
        self.assertTrue(first_effective.data[0]["is_period_swap"])

        second_effective = self.client.get(
            f"/api/timetable/faculty/{self.second.id}/", {"date": self.day.isoformat()}
        )
        self.assertEqual(len(second_effective.data), 1)
        self.assertEqual(second_effective.data[0]["title"], "Algorithms")
        self.assertTrue(second_effective.data[0]["is_period_swap"])

        self.client.force_authenticate(self.first)
        blocked_edit = self.client.patch(
            f"/api/timetable/me/{self.first_entry.id}/", {"title": "Changed"}, format="json"
        )
        self.assertEqual(blocked_edit.status_code, 409)

    def test_suggestions_return_only_feasible_peer_periods(self):
        self.client.force_authenticate(self.first)
        response = self.client.get(
            "/api/timetable/period-swaps/suggestions/",
            {"date": self.day.isoformat(), "requester_entry": self.first_entry.id},
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(len(response.data["suggestions"]), 1)
        self.assertEqual(response.data["suggestions"][0]["peer_id"], self.second.id)
        self.assertEqual(response.data["suggestions"][0]["peer_entry_id"], self.second_entry.id)

    def test_exchange_rejected_when_incoming_period_conflicts_with_existing_block(self):
        TimetableEntry.objects.create(
            faculty=self.first, weekday=self.day.weekday(), start_time="10:00",
            end_time="11:00", entry_type="MEETING", title="Department meeting",
        )
        self.client.force_authenticate(self.first)
        response = self.client.post(
            "/api/timetable/period-swaps/",
            {"date": self.day.isoformat(), "peer": self.second.id,
             "requester_entry": self.first_entry.id, "peer_entry": self.second_entry.id},
            format="json",
        )
        self.assertEqual(response.status_code, 409)

    def test_non_faculty_cannot_create_exchange(self):
        student = User.objects.create_user(username="swap_student", password="x")
        self.client.force_authenticate(student)
        response = self.client.post("/api/timetable/period-swaps/", {}, format="json")
        self.assertEqual(response.status_code, 403)
