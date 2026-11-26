from datetime import timedelta

from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from accounts.models import User
from appointments.models import Appointment

PW = 'Str0ng-Passw0rd!'


def future(hours=24):
    return (timezone.now() + timedelta(hours=hours)).isoformat()


class AppointmentBase(APITestCase):
    def setUp(self):
        self.prof = User.objects.create_user('prof', password=PW, role='FACULTY', department='CSE')
        self.prof2 = User.objects.create_user('prof2', password=PW, role='FACULTY', department='CSE')
        self.s1 = User.objects.create_user('s1', password=PW)
        self.s2 = User.objects.create_user('s2', password=PW)
        self.s3 = User.objects.create_user('s3', password=PW)
        self.admin = User.objects.create_superuser('root', password=PW)
        self._slot = 0

    def book(self, student, faculty=None, **extra):
        self.client.force_authenticate(student)
        # Each call gets its own hour: overlapping bookings are rejected by design.
        self._slot += 1
        data = {
            'faculty': (faculty or self.prof).id,
            'requested_time': future(24 + self._slot),
            'reason': 'Doubt',
        }
        data.update(extra)
        return self.client.post(reverse('appointment-list-create'), data, format='json')

    def patch(self, user, appt_id, data):
        self.client.force_authenticate(user)
        return self.client.patch(reverse('appointment-detail', args=[appt_id]), data, format='json')


class CreateTests(AppointmentBase):
    def test_student_creates_and_queue_positions_increment(self):
        r1 = self.book(self.s1)
        r2 = self.book(self.s2)
        self.assertEqual(r1.status_code, 201)
        self.assertEqual(r1.data['queue_position'], 1)
        self.assertEqual(r1.data['status'], 'PENDING')
        self.assertEqual(r2.data['queue_position'], 2)

    def test_queues_are_per_faculty(self):
        self.book(self.s1, self.prof)
        r = self.book(self.s2, self.prof2)
        self.assertEqual(r.data['queue_position'], 1)

    def test_faculty_cannot_create(self):
        r = self.book(self.prof, self.prof2)
        self.assertEqual(r.status_code, 403)

    def test_cannot_book_non_faculty(self):
        r = self.book(self.s1, self.s2)
        self.assertEqual(r.status_code, 400)

    def test_cannot_book_past_time(self):
        r = self.book(self.s1, requested_time=future(-5))
        self.assertEqual(r.status_code, 400)

    def test_no_duplicate_active_booking_with_same_faculty(self):
        self.book(self.s1)
        r = self.book(self.s1)
        self.assertEqual(r.status_code, 400)

    def test_student_cannot_set_status_on_create(self):
        r = self.book(self.s1, status='APPROVED', queue_position=99)
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.data['status'], 'PENDING')
        self.assertEqual(r.data['queue_position'], 1)

    def test_ai_priority_reorders_appointment_queue_by_actual_request_context(self):
        routine = self.book(self.s1, reason='I have a routine doubt about the course.')
        urgent = self.book(self.s2, reason='My exam is today and I cannot access my hall ticket.')
        self.assertEqual(routine.status_code, 201, routine.data)
        self.assertEqual(urgent.status_code, 201, urgent.data)
        routine = Appointment.objects.get(pk=routine.data['id'])
        urgent = Appointment.objects.get(pk=urgent.data['id'])
        self.assertEqual(urgent.priority, 'HIGH')
        self.assertGreaterEqual(urgent.priority_score, 70)
        self.assertEqual(urgent.queue_position, 1)
        self.assertEqual(routine.queue_position, 2)

    def test_emergency_appointment_is_flagged_and_not_waiting_for_llm(self):
        response = self.book(self.s1, reason='My friend is unconscious and not responding.')
        self.assertEqual(response.status_code, 201, response.data)
        self.assertTrue(response.data['is_emergency'])
        self.assertEqual(response.data['priority'], 'CRITICAL')
        self.assertEqual(response.data['priority_score'], 100)
        self.client.force_authenticate(self.prof)
        downgrade = self.client.patch(
            reverse('appointment-detail', args=[response.data['id']]),
            {'faculty_priority_override': 'LOW', 'faculty_override_reason': 'Test downgrade'},
            format='json',
        )
        self.assertEqual(downgrade.status_code, 400)

    def test_repeated_declined_appointment_is_tracked_for_same_student_and_issue(self):
        first = self.book(self.s1, reason='The exam portal is blocked and I cannot submit my registration form.')
        self.assertEqual(first.status_code, 201, first.data)
        declined = self.patch(self.prof, first.data['id'], {
            'status': 'REJECTED',
            'faculty_response_reason': 'I am unavailable during this slot; please book another time.',
        })
        self.assertEqual(declined.status_code, 200, declined.data)
        second = self.book(self.s1, reason='I cannot submit the registration form because the exam portal is blocked.')
        self.assertEqual(second.status_code, 201, second.data)
        self.assertGreaterEqual(second.data['ai_analysis']['recurrence_count'], 1)
        self.assertGreaterEqual(second.data['ai_analysis']['previous_declines'], 1)
        self.assertGreater(second.data['ai_analysis']['recurrence_bonus'], 0)
        self.assertGreaterEqual(second.data['priority_score'], 40)
        self.assertEqual(second.data['priority'], 'MEDIUM')

    def test_faculty_priority_override_reorders_queue_and_requires_reason(self):
        first = self.book(self.s1, reason='Routine doubt about the course.')
        second = self.book(self.s2, reason='My exam is today and I cannot access my hall ticket.')
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 201)
        self.client.force_authenticate(self.prof)
        no_reason = self.client.patch(
            reverse('appointment-detail', args=[first.data['id']]),
            {'faculty_priority_override': 'CRITICAL'}, format='json',
        )
        self.assertEqual(no_reason.status_code, 400)
        adjusted = self.client.patch(
            reverse('appointment-detail', args=[first.data['id']]),
            {'faculty_priority_override': 'CRITICAL', 'faculty_override_reason': 'Verified deadline and unresolved academic blocker.'},
            format='json',
        )
        self.assertEqual(adjusted.status_code, 200, adjusted.data)
        self.assertEqual(adjusted.data['priority'], 'CRITICAL')
        self.assertEqual(Appointment.objects.get(pk=first.data['id']).queue_position, 1)


class VisibilityAndPermissionTests(AppointmentBase):
    def setUp(self):
        super().setUp()
        self.appt = self.book(self.s1).data['id']

    def test_other_student_cannot_see_or_modify(self):
        self.client.force_authenticate(self.s2)
        url = reverse('appointment-detail', args=[self.appt])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.patch(url, {'reason': 'x'}, format='json').status_code, 404)
        self.assertEqual(self.client.delete(url).status_code, 404)

    def test_other_faculty_cannot_approve(self):
        r = self.patch(self.prof2, self.appt, {'status': 'APPROVED'})
        self.assertEqual(r.status_code, 404)

    def test_lists_are_scoped_by_role(self):
        self.book(self.s2, self.prof2)
        self.client.force_authenticate(self.s1)
        self.assertEqual(len(self.client.get(reverse('appointment-list-create')).data), 1)
        self.client.force_authenticate(self.prof)
        self.assertEqual(len(self.client.get(reverse('appointment-list-create')).data), 1)
        self.client.force_authenticate(self.admin)
        self.assertEqual(len(self.client.get(reverse('appointment-list-create')).data), 2)

    def test_faculty_cannot_delete(self):
        self.client.force_authenticate(self.prof)
        r = self.client.delete(reverse('appointment-detail', args=[self.appt]))
        self.assertEqual(r.status_code, 403)


class ApprovalFlowTests(AppointmentBase):
    def setUp(self):
        super().setUp()
        self.a1 = self.book(self.s1).data['id']
        self.a2 = self.book(self.s2).data['id']
        self.a3 = self.book(self.s3).data['id']

    def pos(self, appt_id):
        return Appointment.objects.get(pk=appt_id).queue_position

    def test_faculty_approves(self):
        r = self.patch(self.prof, self.a1, {'status': 'APPROVED'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data['status'], 'APPROVED')
        self.assertEqual(self.pos(self.a1), 1)

    def test_rejecting_moves_everyone_up(self):
        r = self.patch(self.prof, self.a1, {'status': 'REJECTED', 'faculty_response_reason': 'Unable to meet at the requested time; please choose another available slot.'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data['queue_position'], 0)
        self.assertEqual(self.pos(self.a2), 1)
        self.assertEqual(self.pos(self.a3), 2)

    def test_completing_moves_everyone_up(self):
        self.patch(self.prof, self.a1, {'status': 'APPROVED'})
        self.patch(self.prof, self.a1, {'status': 'COMPLETED'})
        self.assertEqual(self.pos(self.a1), 0)
        self.assertEqual(self.pos(self.a2), 1)
        self.assertEqual(self.pos(self.a3), 2)

    def test_invalid_transitions_rejected(self):
        self.assertEqual(self.patch(self.prof, self.a1, {'status': 'COMPLETED'}).status_code, 400)
        self.patch(self.prof, self.a1, {'status': 'REJECTED', 'faculty_response_reason': 'Unable to meet at the requested time; please choose another available slot.'})
        self.assertEqual(self.patch(self.prof, self.a1, {'status': 'APPROVED'}).status_code, 400)

    def test_unknown_status_rejected(self):
        self.assertEqual(self.patch(self.prof, self.a1, {'status': 'MAYBE'}).status_code, 400)

    def test_faculty_cannot_edit_other_fields(self):
        r = self.patch(self.prof, self.a1, {'status': 'APPROVED', 'reason': 'hacked'})
        self.assertEqual(r.status_code, 400)

    def test_student_cannot_change_status(self):
        r = self.patch(self.s1, self.a1, {'status': 'APPROVED'})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(Appointment.objects.get(pk=self.a1).status, 'PENDING')

    def test_student_can_edit_reason_while_pending_only(self):
        r = self.patch(self.s1, self.a1, {'reason': 'Updated reason'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data['reason'], 'Updated reason')
        self.patch(self.prof, self.a1, {'status': 'APPROVED'})
        r = self.patch(self.s1, self.a1, {'reason': 'Too late'})
        self.assertEqual(r.status_code, 400)

    def test_student_cancel_recomputes_queue(self):
        self.client.force_authenticate(self.s1)
        r = self.client.delete(reverse('appointment-detail', args=[self.a1]))
        self.assertEqual(r.status_code, 204)
        self.assertEqual(self.pos(self.a2), 1)
        self.assertEqual(self.pos(self.a3), 2)

    def test_student_cannot_delete_finished_appointment(self):
        self.patch(self.prof, self.a1, {'status': 'REJECTED', 'faculty_response_reason': 'Unable to meet at the requested time; please choose another available slot.'})
        self.client.force_authenticate(self.s1)
        r = self.client.delete(reverse('appointment-detail', args=[self.a1]))
        self.assertEqual(r.status_code, 403)

    def test_admin_can_delete_any(self):
        self.client.force_authenticate(self.admin)
        r = self.client.delete(reverse('appointment-detail', args=[self.a2]))
        self.assertEqual(r.status_code, 204)
        self.assertEqual(self.pos(self.a3), 2)

    def test_since_filter(self):
        self.client.force_authenticate(self.prof)
        far = (timezone.now() + timedelta(hours=1)).strftime('%Y-%m-%dT%H:%M:%SZ')
        r = self.client.get(reverse('appointment-list-create'), {'since': far})
        self.assertEqual(len(r.data), 0)
        near = (timezone.now() - timedelta(hours=1)).strftime('%Y-%m-%dT%H:%M:%SZ')
        r = self.client.get(reverse('appointment-list-create'), {'since': near})
        self.assertEqual(len(r.data), 3)


class QueueEndpointTests(AppointmentBase):
    def setUp(self):
        super().setUp()
        self.book(self.s1)
        self.a2 = self.book(self.s2).data['id']

    def test_faculty_sees_full_queue(self):
        self.client.force_authenticate(self.prof)
        r = self.client.get(reverse('queue-own'))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data['queue_length'], 2)
        self.assertEqual([a['student_username'] for a in r.data['queue']], ['s1', 's2'])

    def test_student_sees_only_length_and_own_position(self):
        self.client.force_authenticate(self.s2)
        r = self.client.get(reverse('queue-faculty', args=[self.prof.id]))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data['queue_length'], 2)
        self.assertEqual(r.data['my_position'], 2)
        self.assertEqual(r.data['my_appointment_id'], self.a2)
        self.assertNotIn('queue', r.data)

    def test_student_not_in_queue_gets_none(self):
        self.client.force_authenticate(self.s3)
        r = self.client.get(reverse('queue-faculty', args=[self.prof.id]))
        self.assertIsNone(r.data['my_position'])

    def test_admin_sees_full_queue(self):
        self.client.force_authenticate(self.admin)
        r = self.client.get(reverse('queue-faculty', args=[self.prof.id]))
        self.assertEqual(len(r.data['queue']), 2)

    def test_queue_own_requires_faculty(self):
        self.client.force_authenticate(self.s1)
        self.assertEqual(self.client.get(reverse('queue-own')).status_code, 400)

    def test_unknown_faculty_404(self):
        self.client.force_authenticate(self.s1)
        self.assertEqual(self.client.get(reverse('queue-faculty', args=[self.s2.id])).status_code, 404)


class AIPredictionAndFeaturesTests(AppointmentBase):
    def test_waiting_time_prediction(self):
        from appointments.prediction import evaluate_prediction_accuracy, predict_waiting_time

        # Prediction for position 1 without active serving
        p1 = predict_waiting_time(self.prof, 1)
        self.assertEqual(p1['estimated_minutes'], 0)

        # Prediction for position 2 (1 ahead)
        p2 = predict_waiting_time(self.prof, 2)
        self.assertGreater(p2['estimated_minutes'], 0)
        self.assertIn('mins', p2['display_text'])

        # Evaluation metrics calculation
        test_data = [(15.0, 14.0), (10.0, 12.0), (20.0, 18.0)]
        eval_metrics = evaluate_prediction_accuracy(test_data)
        self.assertGreater(eval_metrics['accuracy_rate'], 50.0)
        self.assertIn('mae', eval_metrics)
        self.assertIn('rmse', eval_metrics)

    def test_token_check_in(self):
        book_res = self.book(self.s1)
        appt = Appointment.objects.get(id=book_res.data['id'])
        appt.status = Appointment.Status.APPROVED
        appt.requested_time = timezone.now() + timedelta(minutes=10)
        appt.save()

        self.client.force_authenticate(self.s1)
        res = self.client.post(reverse('appointment-token-check-in'), {'token': appt.token}, format='json')
        self.assertEqual(res.status_code, 200)
        appt.refresh_from_db()
        self.assertIsNotNone(appt.checked_in_at)

    def test_feedback_on_completed_appointment(self):
        book_res = self.book(self.s1)
        appt = Appointment.objects.get(id=book_res.data['id'])
        appt.status = Appointment.Status.COMPLETED
        appt.save()

        self.client.force_authenticate(self.s1)
        res = self.client.post(
            reverse('appointment-feedback', args=[appt.id]),
            {'rating': 5, 'comments': 'Very helpful consultation!'},
            format='json',
        )
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data['rating'], 5)

    def test_analytics_endpoint(self):
        self.client.force_authenticate(self.admin)
        res = self.client.get(reverse('appointment-analytics'))
        self.assertEqual(res.status_code, 200)
        self.assertIn('total_appointments', res.data)
        self.assertIn('avg_duration_minutes', res.data)
        self.assertIn('peak_hours', res.data)

        # Student cannot view analytics
        self.client.force_authenticate(self.s1)
        res_stu = self.client.get(reverse('appointment-analytics'))
        self.assertEqual(res_stu.status_code, 403)

