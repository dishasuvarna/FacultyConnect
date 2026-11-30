"""Delayed consultations: hold my place, move to next slot, follow-up, delay notices.

Needs the Django test runner:  python manage.py test appointments.test_handling
"""
from datetime import timedelta

from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from accounts.models import User
from appointments import handling
from appointments.models import Appointment
from appointments.services import faculty_warnings, refresh_delays
from notifications.models import Notification

PW = 'Str0ng-Passw0rd!'
S = Appointment.Status


class DelayedBase(APITestCase):
    """prof is 25 minutes into a 15 minute consultation; s2 was booked 1 minute ago."""

    def setUp(self):
        self.now = timezone.now()
        self.prof = User.objects.create_user('prof', password=PW, role='FACULTY', department='CSE')
        self.s1 = User.objects.create_user('s1', password=PW)
        self.s2 = User.objects.create_user('s2', password=PW)
        self.s3 = User.objects.create_user('s3', password=PW)
        self.serving = Appointment.objects.create(
            student=self.s1, faculty=self.prof, status=S.SERVING,
            requested_time=self.now - timedelta(minutes=25), duration_minutes=15,
            started_at=self.now - timedelta(minutes=25), queue_position=1,
        )
        self.waiting = Appointment.objects.create(
            student=self.s2, faculty=self.prof, status=S.APPROVED,
            requested_time=self.now - timedelta(minutes=1), duration_minutes=15,
            queue_position=2, priority='HIGH', priority_score=75,
        )

    def post(self, user, name, appt, data=None):
        self.client.force_authenticate(user)
        return self.client.post(reverse(name, args=[appt.pk]), data or {}, format='json')


class DelayNotices(DelayedBase):
    def test_waiting_student_is_told_once_and_sees_delay(self):
        refresh_delays(self.prof, self.now)
        self.waiting.refresh_from_db()
        self.assertGreaterEqual(self.waiting.notified_delay_minutes, 5)
        self.assertEqual(
            Notification.objects.filter(recipient=self.s2, title='Faculty is running late').count(), 1
        )
        refresh_delays(self.prof, self.now)  # nothing new: no second notification
        self.assertEqual(
            Notification.objects.filter(recipient=self.s2, title='Faculty is running late').count(), 1
        )

    def test_api_exposes_delay_and_minutes_left(self):
        self.client.force_authenticate(self.s2)
        res = self.client.get(reverse('appointment-detail', args=[self.waiting.pk]))
        self.assertEqual(res.status_code, 200)
        self.assertGreater(res.data['delay_minutes'], 0)
        self.client.force_authenticate(self.prof)
        res = self.client.get(reverse('appointment-detail', args=[self.serving.pk]))
        self.assertLess(res.data['minutes_left'], 0)
        self.assertGreater(res.data['overrun_minutes'], 0)

    def test_faculty_queue_has_priority_warning(self):
        self.client.force_authenticate(self.prof)
        res = self.client.get(reverse('queue-own'))
        self.assertEqual(res.status_code, 200)
        self.assertIn('priority', [w['kind'] for w in res.data['warnings']])

    def test_student_who_never_arrives_does_not_hold_up_others(self):
        self.waiting.requested_time = self.now - timedelta(minutes=30)  # grace long over
        self.waiting.save()
        self.client.force_authenticate(self.s2)
        res = self.client.get(reverse('appointment-detail', args=[self.waiting.pk]))
        self.assertEqual(res.data['delay_minutes'], 0)
        self.assertTrue(res.data['grace_expired'])


class HoldMyPlace(DelayedBase):
    def test_student_can_hold_and_release(self):
        res = self.post(self.s2, 'appointment-hold', self.waiting, {'hold': True})
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.data['hold_place'])
        res = self.post(self.s2, 'appointment-hold', self.waiting, {'hold': False})
        self.assertFalse(res.data['hold_place'])

    def test_bad_value_rejected(self):
        res = self.post(self.s2, 'appointment-hold', self.waiting, {'hold': 'maybe'})
        self.assertEqual(res.status_code, 400)

    def test_faculty_cannot_use_student_action(self):
        self.assertEqual(self.post(self.prof, 'appointment-hold', self.waiting).status_code, 403)

    def test_called_when_turn_is_near(self):
        Appointment.objects.filter(pk=self.waiting.pk).update(hold_place=True)
        refresh_delays(self.prof, self.now)
        self.waiting.refresh_from_db()
        self.assertTrue(self.waiting.hold_alerted)
        self.assertTrue(Notification.objects.filter(recipient=self.s2, title='Please head back now').exists())

    def test_only_approved_can_hold(self):
        Appointment.objects.filter(pk=self.waiting.pk).update(status=S.PENDING)
        self.assertEqual(self.post(self.s2, 'appointment-hold', self.waiting).status_code, 400)


class MoveToNextSlot(DelayedBase):
    def test_moves_later_keeps_token_and_priority(self):
        token, old_time = self.waiting.token, self.waiting.requested_time
        res = self.post(self.s2, 'appointment-move-next', self.waiting)
        self.assertEqual(res.status_code, 200, res.data)
        self.waiting.refresh_from_db()
        self.assertGreater(self.waiting.requested_time, old_time)
        self.assertGreaterEqual(self.waiting.requested_time, self.now + timedelta(minutes=15))
        self.assertEqual(self.waiting.token, token)
        self.assertEqual(self.waiting.priority_score, 75)
        self.assertEqual(self.waiting.status, S.APPROVED)
        self.assertIsNone(self.waiting.checked_in_at)
        self.assertEqual(self.waiting.reschedule_count, 1)
        self.assertTrue(Notification.objects.filter(recipient=self.s2, title='Moved to the next free slot').exists())
        self.assertTrue(Notification.objects.filter(recipient=self.prof, title='Student moved to a later slot').exists())

    def test_refused_when_not_delayed(self):
        Appointment.objects.filter(pk=self.serving.pk).update(
            requested_time=self.now - timedelta(minutes=5), started_at=self.now - timedelta(minutes=5)
        )
        Appointment.objects.filter(pk=self.waiting.pk).update(requested_time=self.now + timedelta(minutes=30))
        res = self.post(self.s2, 'appointment-move-next', self.waiting)
        self.assertEqual(res.status_code, 400)

    def test_cannot_move_someone_elses_visit(self):
        self.assertEqual(self.post(self.s3, 'appointment-move-next', self.waiting).status_code, 404)


class FollowUp(DelayedBase):
    def test_follow_up_completes_and_books_continuation(self):
        res = self.post(self.prof, 'appointment-follow-up', self.serving, {'minutes': 20, 'note': 'Chapter 3'})
        self.assertEqual(res.status_code, 200, res.data)
        self.serving.refresh_from_db()
        self.assertEqual(self.serving.status, S.COMPLETED)
        follow = Appointment.objects.get(pk=res.data['id'])
        self.assertEqual(follow.student, self.s1)
        self.assertEqual(follow.status, S.APPROVED)
        self.assertEqual(follow.duration_minutes, 20)
        self.assertEqual(follow.follow_up_of_id, self.serving.pk)
        self.assertTrue(follow.reason.startswith('Follow-up: Chapter 3'))
        self.assertGreater(follow.requested_time, self.now)
        self.assertNotEqual(follow.token, self.serving.token)
        self.assertTrue(Notification.objects.filter(recipient=self.s1, title='Follow-up booked').exists())

    def test_invalid_length_changes_nothing(self):
        res = self.post(self.prof, 'appointment-follow-up', self.serving, {'minutes': 7})
        self.assertEqual(res.status_code, 400)
        self.serving.refresh_from_db()
        self.assertEqual(self.serving.status, S.SERVING)

    def test_only_serving_and_not_by_students(self):
        self.assertEqual(self.post(self.prof, 'appointment-follow-up', self.waiting).status_code, 400)
        self.assertEqual(self.post(self.s1, 'appointment-follow-up', self.serving).status_code, 403)


class DurationHint(DelayedBase):
    def test_long_topic_gets_longer_suggestion(self):
        self.client.force_authenticate(self.s2)
        res = self.client.get(reverse('appointment-duration-hint'), {
            'faculty': self.prof.pk, 'reason': 'review of my final year project'})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['suggested_minutes'], 30)

    def test_requires_faculty(self):
        self.client.force_authenticate(self.s2)
        self.assertEqual(self.client.get(reverse('appointment-duration-hint')).status_code, 400)


class FreeEarly(DelayedBase):
    def test_checked_in_student_told_when_faculty_is_free(self):
        Appointment.objects.filter(pk=self.serving.pk).update(status=S.COMPLETED, finished_at=self.now)
        Appointment.objects.filter(pk=self.waiting.pk).update(
            requested_time=self.now + timedelta(minutes=40), checked_in_at=self.now)
        refresh_delays(self.prof, self.now)
        self.assertTrue(Notification.objects.filter(recipient=self.s2, title='Faculty is free now').exists())
        refresh_delays(self.prof, self.now)
        self.assertEqual(Notification.objects.filter(recipient=self.s2, title='Faculty is free now').count(), 1)
