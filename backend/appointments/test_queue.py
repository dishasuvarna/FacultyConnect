from datetime import timedelta
from unittest.mock import patch

from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from accounts.models import User
from appointments.models import Appointment
from appointments.services import recompute_queue

PW = 'Str0ng-Passw0rd!'


class QueueBase(APITestCase):
    def setUp(self):
        self.prof = User.objects.create_user(
            'prof', password=PW, role='FACULTY', department='CSE', first_name='Dr Prof'
        )
        self.prof2 = User.objects.create_user('prof2', password=PW, role='FACULTY', department='CSE')
        self.s1 = User.objects.create_user('s1', password=PW)
        self.s2 = User.objects.create_user('s2', password=PW)
        self.s3 = User.objects.create_user('s3', password=PW)
        self.n = 0

    def make(self, student, status='APPROVED', minutes=10, faculty=None, checked_in=False):
        """Create an appointment directly (slots are spaced 20 minutes apart)."""
        self.n += 1
        appt = Appointment.objects.create(
            student=student, faculty=faculty or self.prof, status=status,
            requested_time=timezone.now() + timedelta(minutes=minutes + 20 * self.n),
            reason='Doubt about assignment',
        )
        if checked_in:
            appt.checked_in_at = timezone.now()
            appt.save(update_fields=['checked_in_at'])
        recompute_queue(appt.faculty)
        appt.refresh_from_db()
        return appt

    def post(self, user, name, *args):
        self.client.force_authenticate(user)
        return self.client.post(reverse(name, args=args), format='json')

    def patch_status(self, user, appt, status):
        self.client.force_authenticate(user)
        return self.client.patch(reverse('appointment-detail', args=[appt.id]), {'status': status}, format='json')

    def reload(self, appt):
        appt.refresh_from_db()
        return appt


class QueueBroadcastTests(QueueBase):
    def test_each_appointment_position_is_broadcast_even_for_same_student(self):
        first = self.make(self.s1)
        second = self.make(self.s1)
        with patch('appointments.services.broadcast_queue_updated') as broadcast:
            recompute_queue(self.prof)
        positions = broadcast.call_args.args[2]
        self.assertEqual(len(positions), 2)
        self.assertEqual({item[1]['appointment_id'] for item in positions}, {first.id, second.id})
        self.assertTrue(all(item[0] == self.s1.id for item in positions))


class TokenTests(QueueBase):
    def test_every_appointment_gets_a_unique_token(self):
        tokens = {self.make(s).token for s in (self.s1, self.s2, self.s3)}
        self.assertEqual(len(tokens), 3)
        self.assertTrue(all(t and len(t) == 6 for t in tokens))

    def test_token_is_returned_by_the_api(self):
        self.client.force_authenticate(self.s1)
        r = self.client.post(reverse('appointment-list-create'), {
            'faculty': self.prof.id,
            'requested_time': (timezone.now() + timedelta(days=1)).isoformat(),
            'reason': 'Doubt about assignment',
        }, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(len(r.data['token']), 6)


class CheckInTests(QueueBase):
    def test_check_in_inside_the_window(self):
        a = self.make(self.s1, minutes=0)  # slot starts in ~20 minutes
        r = self.post(self.s1, 'appointment-check-in', a.id)
        self.assertEqual(r.status_code, 200, r.data)
        self.assertIsNotNone(self.reload(a).checked_in_at)

    def test_check_in_too_early_is_rejected(self):
        a = self.make(self.s1, minutes=180)
        r = self.post(self.s1, 'appointment-check-in', a.id)
        self.assertEqual(r.status_code, 400)
        self.assertIn('Check-in opens', str(r.data['detail']))

    def test_pending_cannot_check_in(self):
        a = self.make(self.s1, status='PENDING', minutes=0)
        self.assertEqual(self.post(self.s1, 'appointment-check-in', a.id).status_code, 400)

    def test_cannot_check_in_twice(self):
        a = self.make(self.s1, minutes=0)
        self.post(self.s1, 'appointment-check-in', a.id)
        self.assertEqual(self.post(self.s1, 'appointment-check-in', a.id).status_code, 400)

    def test_only_the_owner_student_can_check_in(self):
        a = self.make(self.s1, minutes=0)
        self.assertEqual(self.post(self.s2, 'appointment-check-in', a.id).status_code, 404)
        self.assertEqual(self.post(self.prof, 'appointment-check-in', a.id).status_code, 403)


class CallNextTests(QueueBase):
    def test_nobody_checked_in(self):
        self.make(self.s1)
        self.assertEqual(self.post(self.prof, 'queue-call-next').status_code, 404)

    def test_calls_first_checked_in_not_first_approved(self):
        a1 = self.make(self.s1)                       # approved, not here
        a2 = self.make(self.s2, checked_in=True)      # here
        r = self.post(self.prof, 'queue-call-next')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['id'], a2.id)
        self.assertEqual(r.data['status'], 'SERVING')
        self.assertIsNotNone(self.reload(a2).started_at)
        # being served is always position 1
        self.assertEqual(self.reload(a2).queue_position, 1)
        self.assertEqual(self.reload(a1).queue_position, 2)

    def test_cannot_call_next_while_serving(self):
        self.make(self.s1, checked_in=True)
        self.make(self.s2, checked_in=True)
        self.post(self.prof, 'queue-call-next')
        r = self.post(self.prof, 'queue-call-next')
        self.assertEqual(r.status_code, 400)

    def test_students_and_other_roles_cannot_call_next(self):
        self.make(self.s1, checked_in=True)
        self.assertEqual(self.post(self.s1, 'queue-call-next').status_code, 403)

    def test_one_faculty_cannot_call_another_faculty_students(self):
        self.make(self.s1, checked_in=True, faculty=self.prof2)
        self.assertEqual(self.post(self.prof, 'queue-call-next').status_code, 404)

    def test_turn_called_event_goes_to_the_student(self):
        a = self.make(self.s1, checked_in=True)
        with patch('appointments.queueing.broadcast_turn_event') as event:
            self.post(self.prof, 'queue-call-next')
        event.assert_called_once()
        args = event.call_args[0]
        self.assertEqual((args[0], args[1]), (self.s1.id, 'turn_called'))
        self.assertEqual(args[2]['appointment_id'], a.id)


class CompleteTests(QueueBase):
    def test_complete_records_duration_and_next_can_be_called(self):
        a1 = self.make(self.s1, checked_in=True)
        a2 = self.make(self.s2, checked_in=True)
        self.post(self.prof, 'queue-call-next')
        r = self.patch_status(self.prof, a1, 'COMPLETED')
        self.assertEqual(r.status_code, 200, r.data)
        a1 = self.reload(a1)
        self.assertEqual(a1.status, 'COMPLETED')
        self.assertIsNotNone(a1.started_at)
        self.assertGreaterEqual(a1.finished_at, a1.started_at)
        self.assertEqual(a1.queue_position, 0)
        self.assertEqual(self.reload(a2).queue_position, 1)
        self.assertEqual(self.post(self.prof, 'queue-call-next').data['id'], a2.id)

    def test_serving_cannot_be_set_by_patch(self):
        a = self.make(self.s1, checked_in=True)
        self.assertEqual(self.patch_status(self.prof, a, 'SERVING').status_code, 400)


class SkipAndNoShowTests(QueueBase):
    def test_first_skip_sends_student_to_the_back(self):
        a1 = self.make(self.s1, checked_in=True)
        a2 = self.make(self.s2, checked_in=True)
        a3 = self.make(self.s3, checked_in=True)
        self.post(self.prof, 'queue-call-next')           # a1 serving
        r = self.post(self.prof, 'appointment-skip', a1.id)
        self.assertEqual(r.status_code, 200, r.data)
        a1 = self.reload(a1)
        self.assertEqual((a1.status, a1.skip_count), ('APPROVED', 1))
        self.assertIsNone(a1.checked_in_at)
        self.assertIsNone(a1.started_at)
        self.assertEqual(
            [self.reload(a).queue_position for a in (a2, a3, a1)], [1, 2, 3]
        )

    def test_second_skip_is_a_no_show(self):
        a1 = self.make(self.s1, checked_in=True)
        self.post(self.prof, 'queue-call-next')
        self.post(self.prof, 'appointment-skip', a1.id)   # skip 1
        a1 = self.reload(a1)
        a1.checked_in_at = timezone.now()                 # student arrives again
        a1.save(update_fields=['checked_in_at'])
        self.post(self.prof, 'queue-call-next')
        self.post(self.prof, 'appointment-skip', a1.id)   # skip 2
        a1 = self.reload(a1)
        self.assertEqual(a1.status, 'NO_SHOW')
        self.assertIsNotNone(a1.finished_at)
        self.assertEqual(a1.queue_position, 0)

    def test_no_show_via_patch(self):
        a = self.make(self.s1)
        r = self.patch_status(self.prof, a, 'NO_SHOW')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(self.reload(a).queue_position, 0)

    def test_only_the_students_own_faculty_can_skip(self):
        a = self.make(self.s1, checked_in=True)
        self.assertEqual(self.post(self.prof2, 'appointment-skip', a.id).status_code, 404)
        self.assertEqual(self.post(self.s1, 'appointment-skip', a.id).status_code, 403)


class CancelTests(QueueBase):
    def test_student_cancels_and_history_is_kept(self):
        a1 = self.make(self.s1)
        a2 = self.make(self.s2)
        r = self.post(self.s1, 'appointment-cancel', a1.id)
        self.assertEqual(r.status_code, 200, r.data)
        a1 = self.reload(a1)
        self.assertEqual((a1.status, a1.queue_position), ('CANCELLED', 0))
        self.assertEqual(self.reload(a2).queue_position, 1)

    def test_cannot_cancel_while_serving(self):
        a = self.make(self.s1, checked_in=True)
        self.post(self.prof, 'queue-call-next')
        self.assertEqual(self.post(self.s1, 'appointment-cancel', a.id).status_code, 400)
        self.client.force_authenticate(self.s1)
        r = self.client.delete(reverse('appointment-detail', args=[a.id]))
        self.assertEqual(r.status_code, 403)

    def test_cancelled_slot_can_be_booked_again(self):
        a = self.make(self.s1)
        self.post(self.s1, 'appointment-cancel', a.id)
        self.client.force_authenticate(self.s2)
        r = self.client.post(reverse('appointment-list-create'), {
            'faculty': self.prof.id,
            'requested_time': a.requested_time.isoformat(),
            'reason': 'Doubt about assignment',
        }, format='json')
        self.assertEqual(r.status_code, 201, r.data)

    def test_other_student_and_faculty_cannot_cancel(self):
        a = self.make(self.s1)
        self.assertEqual(self.post(self.s2, 'appointment-cancel', a.id).status_code, 404)
        self.assertEqual(self.post(self.prof, 'appointment-cancel', a.id).status_code, 403)


class ApproachingEventTests(QueueBase):
    def test_students_moving_to_the_front_are_told(self):
        a1 = self.make(self.s1)
        self.make(self.s2)
        self.make(self.s3)
        with patch('appointments.services.broadcast_turn_event') as event:
            self.post(self.s1, 'appointment-cancel', a1.id)
        notified = {call[0][0] for call in event.call_args_list}
        self.assertEqual(notified, {self.s2.id, self.s3.id})
        self.assertTrue(all(call[0][1] == 'turn_approaching' for call in event.call_args_list))

    def test_new_bookings_do_not_trigger_approaching(self):
        with patch('appointments.services.broadcast_turn_event') as event:
            self.make(self.s1)
            self.make(self.s2)
        event.assert_not_called()


class QueueViewTests(QueueBase):
    def test_serving_student_is_listed_first_for_faculty(self):
        self.make(self.s1)
        a2 = self.make(self.s2, checked_in=True)
        self.post(self.prof, 'queue-call-next')
        self.client.force_authenticate(self.prof)
        data = self.client.get(reverse('queue-own')).data
        self.assertEqual(data['queue'][0]['id'], a2.id)
        self.assertEqual(data['queue'][0]['status'], 'SERVING')
        self.assertEqual(data['queue_length'], 2)
