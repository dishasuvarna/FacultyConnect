"""API-level tests for the unified request flow (auto slots, priority reshuffle, queue order).

Run with:  python manage.py test appointments.test_allocator
FREEZE_MINUTES is patched to 0 so the tests do not depend on the time of day they run.
"""
from datetime import timedelta
from unittest.mock import patch

from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from accounts.models import User
from appointments.allocator import earliest_slot
from appointments.models import Appointment
from appointments.test_queue import QueueBase
from notifications.models import Notification

PW = 'Str0ng-Passw0rd!'
ROUTINE = 'I have a routine doubt about the course.'
URGENT = 'My exam is today and I cannot access my hall ticket.'
EMERGENCY = 'My friend is unconscious and not responding.'


@patch('appointments.allocator.FREEZE_MINUTES', 0)
class UnifiedFlowTests(APITestCase):
    def setUp(self):
        self.prof = User.objects.create_user('prof', password=PW, role='FACULTY', department='CSE')
        self.s = [User.objects.create_user(f's{i}', password=PW) for i in range(1, 5)]

    def auto(self, student, reason, **extra):
        self.client.force_authenticate(student)
        data = {'faculty': self.prof.id, 'auto_assign': True, 'reason': reason}
        data.update(extra)
        r = self.client.post(reverse('appointment-list-create'), data, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        return r

    def chosen(self, student, when, reason=ROUTINE):
        self.client.force_authenticate(student)
        r = self.client.post(reverse('appointment-list-create'), {
            'faculty': self.prof.id, 'requested_time': when.isoformat(), 'reason': reason,
        }, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        return r

    def fresh(self, response):
        return Appointment.objects.get(pk=response.data['id'])

    def test_time_is_required_unless_earliest_is_requested(self):
        self.client.force_authenticate(self.s[0])
        r = self.client.post(reverse('appointment-list-create'),
                             {'faculty': self.prof.id, 'reason': ROUTINE}, format='json')
        self.assertEqual(r.status_code, 400)

    def test_auto_requests_get_distinct_slots(self):
        responses = [self.auto(s, ROUTINE) for s in self.s]
        times = {self.fresh(r).requested_time for r in responses}
        self.assertEqual(len(times), 4)
        self.assertTrue(all(self.fresh(r).time_mode == 'AUTO' for r in responses))

    def test_higher_priority_request_arriving_later_gets_the_earlier_tentative_slot(self):
        low = self.auto(self.s[0], ROUTINE)
        high = self.auto(self.s[1], URGENT)
        low_a, high_a = self.fresh(low), self.fresh(high)
        self.assertLess(high_a.requested_time, low_a.requested_time)
        self.assertEqual(low_a.reschedule_count, 1)       # moved and told
        self.assertEqual(high_a.reschedule_count, 0)      # first placement is not a "change"
        self.assertTrue(Notification.objects.filter(
            recipient=self.s[0], title='Your visit time changed').exists())

    def test_approved_slot_is_fixed(self):
        first = self.auto(self.s[0], ROUTINE)
        self.client.force_authenticate(self.prof)
        self.client.patch(reverse('appointment-detail', args=[first.data['id']]),
                          {'status': 'APPROVED'}, format='json')
        locked_time = self.fresh(first).requested_time
        urgent = self.auto(self.s[1], URGENT)
        self.assertEqual(self.fresh(first).requested_time, locked_time)
        self.assertGreater(self.fresh(urgent).requested_time, locked_time)

    def test_student_chosen_slot_is_not_moved_by_a_normal_urgent_request(self):
        when = earliest_slot(self.prof, self.s[0], 15)
        chosen = self.chosen(self.s[0], when)
        self.auto(self.s[1], URGENT)
        self.assertEqual(self.fresh(chosen).requested_time, when)

    def test_emergency_takes_the_earliest_slot_and_displaced_student_is_told(self):
        when = earliest_slot(self.prof, self.s[0], 15)
        chosen = self.chosen(self.s[0], when)
        emergency = self.auto(self.s[1], EMERGENCY)
        self.assertEqual(emergency.data['emergency_number'], '112')
        self.assertEqual(self.fresh(emergency).requested_time, when)
        moved = self.fresh(chosen)
        self.assertGreater(moved.requested_time, when)
        self.assertEqual(moved.reschedule_count, 1)

    def test_freed_slot_pulls_tentative_requests_earlier(self):
        first = self.auto(self.s[0], ROUTINE)
        second = self.auto(self.s[1], ROUTINE)
        before = self.fresh(second).requested_time
        self.client.force_authenticate(self.s[0])
        self.client.post(reverse('appointment-cancel', args=[first.data['id']]))
        self.assertLess(self.fresh(second).requested_time, before)

    def test_typed_deadline_raises_priority(self):
        plain = self.auto(self.s[0], ROUTINE)
        soon = self.auto(self.s[1], ROUTINE,
                         deadline=(timezone.now() + timedelta(hours=5)).isoformat())
        self.assertGreater(self.fresh(soon).priority_score, self.fresh(plain).priority_score)

    def test_past_deadline_is_rejected(self):
        self.client.force_authenticate(self.s[0])
        r = self.client.post(reverse('appointment-list-create'), {
            'faculty': self.prof.id, 'auto_assign': True, 'reason': ROUTINE,
            'deadline': (timezone.now() - timedelta(hours=1)).isoformat(),
        }, format='json')
        self.assertEqual(r.status_code, 400)


class QueueOrderTests(QueueBase):
    def test_normal_students_are_called_in_slot_order(self):
        late = self.make(self.s1, checked_in=True)    # created first, later slot
        early = self.make(self.s2, checked_in=True)
        Appointment.objects.filter(pk=early.pk).update(requested_time=late.requested_time - timedelta(minutes=40))
        r = self.post(self.prof, 'queue-call-next')
        self.assertEqual(r.data['id'], early.id)

    def test_urgent_student_is_called_before_earlier_slots(self):
        early = self.make(self.s1, checked_in=True)
        urgent = self.make(self.s2, checked_in=True)
        Appointment.objects.filter(pk=urgent.pk).update(priority_score=85)
        r = self.post(self.prof, 'queue-call-next')
        self.assertEqual(r.data['id'], urgent.id)
