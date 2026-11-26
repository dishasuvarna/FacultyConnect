from datetime import date, datetime, time, timedelta

from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework.test import APITestCase

from accounts.models import User
from appointments.models import Appointment
from timetable.models import TimetableEntry

PW = 'Str0ng-Passw0rd!'


def next_monday():
    today = date.today()
    return today + timedelta(days=(7 - today.weekday()) % 7 or 7)


class SlotBase(APITestCase):
    def setUp(self):
        self.monday = next_monday()
        self.prof = User.objects.create_user(
            'prof', password=PW, role='FACULTY', department='CSE', first_name='Dr Prof'
        )
        self.plain = User.objects.create_user('plain', password=PW, role='FACULTY', department='CSE')
        self.s1 = User.objects.create_user('s1', password=PW)
        self.s2 = User.objects.create_user('s2', password=PW)
        # Monday: class 09:00-11:00, meeting 14:10-15:00
        self.add_entry('CLASS', (9, 0), (11, 0), title='DBMS')
        self.add_entry('MEETING', (14, 10), (15, 0), title='Dept meeting')

    def add_entry(self, kind, start, end, faculty=None, **extra):
        return TimetableEntry.objects.create(
            faculty=faculty or self.prof, weekday=0, entry_type=kind,
            start_time=time(*start), end_time=time(*end), **extra,
        )

    def at(self, hour, minute=0):
        return timezone.make_aware(datetime.combine(self.monday, time(hour, minute)))

    def book(self, student, hour, minute=0, faculty=None, **extra):
        self.client.force_authenticate(student)
        data = {
            'faculty': (faculty or self.prof).id,
            'requested_time': self.at(hour, minute).isoformat(),
            'reason': 'Doubt about assignment',
        }
        data.update(extra)
        return self.client.post(reverse('appointment-list-create'), data, format='json')

    def local_hhmm(self, iso):
        return timezone.localtime(parse_datetime(iso)).strftime('%H:%M')


class BookingRuleTests(SlotBase):
    def test_booking_during_class_is_rejected_with_suggestions(self):
        r = self.book(self.s1, 10, 30)
        self.assertEqual(r.status_code, 400)
        self.assertIn('busy', str(r.data['detail']))
        self.assertEqual(self.local_hhmm(r.data['suggested_slots'][0]), '11:00')

    def test_booking_in_free_time_succeeds(self):
        self.assertEqual(self.book(self.s1, 11, 0).status_code, 201)

    def test_booking_during_meeting_is_rejected(self):
        self.assertEqual(self.book(self.s1, 14, 30).status_code, 400)

    def test_lunch_break_is_rejected(self):
        self.assertEqual(self.book(self.s1, 13, 30).status_code, 400)

    def test_slot_must_finish_before_end_of_day(self):
        self.assertEqual(self.book(self.s1, 16, 30).status_code, 400)  # would end 16:45
        self.assertEqual(self.book(self.s1, 16, 15).status_code, 201)  # ends 16:30

    def test_faculty_without_timetable_is_not_restricted(self):
        self.assertEqual(self.book(self.s1, 7, 0, faculty=self.plain).status_code, 201)

    def test_same_slot_cannot_be_double_booked(self):
        self.assertEqual(self.book(self.s1, 11, 0).status_code, 201)
        r = self.book(self.s2, 11, 0)
        self.assertEqual(r.status_code, 400)
        starts = [self.local_hhmm(s) for s in r.data['suggested_slots']]
        self.assertNotIn('11:00', starts)
        self.assertEqual(starts[0], '11:15')

    def test_partial_overlap_is_rejected(self):
        self.book(self.s1, 11, 0)
        self.assertEqual(self.book(self.s2, 11, 10).status_code, 400)
        self.assertEqual(self.book(self.s2, 11, 15).status_code, 201)

    def test_student_cannot_be_in_two_places_at_once(self):
        self.book(self.s1, 11, 0)
        r = self.book(self.s1, 11, 0, faculty=self.plain)
        self.assertEqual(r.status_code, 400)
        self.assertIn('another appointment', str(r.data['detail']))

    def test_rejected_appointment_frees_the_slot(self):
        appt = self.book(self.s1, 11, 0).data['id']
        self.client.force_authenticate(self.prof)
        self.client.patch(reverse('appointment-detail', args=[appt]), {'status': 'REJECTED', 'faculty_response_reason': 'Unable to meet at the requested time; please choose another available slot.'}, format='json')
        self.assertEqual(self.book(self.s2, 11, 0).status_code, 201)

    def test_declared_consultation_hours_restrict_bookings(self):
        self.add_entry('CONSULTATION', (15, 0), (16, 0))
        self.assertEqual(self.book(self.s1, 11, 0).status_code, 400)
        self.assertEqual(self.book(self.s1, 15, 0).status_code, 201)

    def test_duration_is_validated_and_used_for_overlap(self):
        self.assertEqual(self.book(self.s1, 11, 0, duration_minutes=7).status_code, 400)
        self.assertEqual(self.book(self.s1, 11, 0, duration_minutes=30).status_code, 201)
        self.assertEqual(self.book(self.s2, 11, 20).status_code, 400)  # inside the 30-min slot
        self.assertEqual(self.book(self.s2, 11, 30).status_code, 201)

    def test_database_blocks_identical_active_start_times(self):
        from django.db import IntegrityError, transaction
        Appointment.objects.create(student=self.s1, faculty=self.prof, requested_time=self.at(11))
        with self.assertRaises(IntegrityError), transaction.atomic():
            Appointment.objects.create(student=self.s2, faculty=self.prof, requested_time=self.at(11))

    def test_student_cannot_move_pending_appointment_into_class_time(self):
        appt = self.book(self.s1, 11, 0).data['id']
        self.client.force_authenticate(self.s1)
        url = reverse('appointment-detail', args=[appt])
        bad = self.client.patch(url, {'requested_time': self.at(10, 0).isoformat()}, format='json')
        self.assertEqual(bad.status_code, 400)
        ok = self.client.patch(url, {'requested_time': self.at(12, 0).isoformat()}, format='json')
        self.assertEqual(ok.status_code, 200)

    def test_student_can_keep_own_slot_when_only_reason_changes(self):
        appt = self.book(self.s1, 11, 0).data['id']
        self.client.force_authenticate(self.s1)
        r = self.client.patch(
            reverse('appointment-detail', args=[appt]),
            {'requested_time': self.at(11, 0).isoformat(), 'reason': 'Updated reason here'},
            format='json',
        )
        self.assertEqual(r.status_code, 200)


class SlotsEndpointTests(SlotBase):
    def get(self, student=None, **params):
        self.client.force_authenticate(student or self.s1)
        params.setdefault('faculty', self.prof.id)
        params.setdefault('date', self.monday.isoformat())
        return self.client.get(reverse('appointment-slots'), params)

    def labels(self, response):
        return [s['label'] for s in response.data['slots']]

    def test_slots_skip_class_meeting_and_lunch(self):
        labels = self.labels(self.get())
        self.assertEqual(labels[0], '11:00')
        self.assertNotIn('10:45', labels)
        self.assertNotIn('13:15', labels)  # lunch
        self.assertNotIn('14:30', labels)  # meeting
        self.assertIn('15:00', labels)
        self.assertEqual(labels[-1], '16:15')

    def test_booked_slots_disappear(self):
        self.book(self.s2, 11, 0)
        self.assertNotIn('11:00', self.labels(self.get()))

    def test_own_other_appointments_hide_slots_for_the_student_only(self):
        self.book(self.s1, 11, 0, faculty=self.plain)
        self.assertNotIn('11:00', self.labels(self.get(student=self.s1)))
        self.assertIn('11:00', self.labels(self.get(student=self.s2)))

    def test_custom_duration(self):
        r = self.get(duration=30)
        self.assertEqual(r.data['duration_minutes'], 30)
        self.assertEqual(self.labels(r)[:2], ['11:00', '11:30'])

    def test_bad_parameters(self):
        self.assertEqual(self.get(date='23-11-2026').status_code, 400)
        self.assertEqual(self.get(duration=7).status_code, 400)
        self.assertEqual(self.get(faculty='abc').status_code, 400)
        self.assertEqual(self.get(faculty=self.s2.id).status_code, 404)
