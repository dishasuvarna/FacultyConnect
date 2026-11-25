from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APITestCase

from .models import Notification, NotificationPreference
from .services import send_notification

User = get_user_model()


class NotificationTests(APITestCase):
    def setUp(self):
        self.student = User.objects.create_user('stu_notif', password='StrongPass123!')
        self.faculty = User.objects.create_user('fac_notif', password='StrongPass123!', role=User.Role.FACULTY, department='CSE')

    def test_unauthenticated_cannot_access_notifications(self):
        res = self.client.get(reverse('notification-list'))
        self.assertEqual(res.status_code, 401)

    def test_list_notifications_and_unread_count(self):
        self.client.force_authenticate(self.student)
        Notification.objects.create(
            recipient=self.student,
            actor=self.faculty,
            title='Test 1',
            message='Message 1',
            is_read=False,
        )
        Notification.objects.create(
            recipient=self.student,
            actor=self.faculty,
            title='Test 2',
            message='Message 2',
            is_read=True,
        )
        res = self.client.get(reverse('notification-list'))
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['unread_count'], 1)
        self.assertEqual(len(res.data['results']), 2)

    def test_mark_single_notification_read(self):
        self.client.force_authenticate(self.student)
        notif = Notification.objects.create(
            recipient=self.student,
            title='To Read',
            message='Read this',
            is_read=False,
        )
        res = self.client.post(reverse('notification-mark-read', args=[notif.id]))
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.data['is_read'])
        notif.refresh_from_db()
        self.assertTrue(notif.is_read)
        self.assertIsNotNone(notif.read_at)

    def test_mark_all_notifications_read(self):
        self.client.force_authenticate(self.student)
        Notification.objects.create(recipient=self.student, title='1', message='1', is_read=False)
        Notification.objects.create(recipient=self.student, title='2', message='2', is_read=False)
        res = self.client.post(reverse('notification-mark-all-read'))
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['marked_read'], 2)
        self.assertEqual(Notification.objects.filter(recipient=self.student, is_read=False).count(), 0)

    def test_duplicate_notification_prevention(self):
        n1 = send_notification(self.student, 'Duplicate Test', 'Identical body', send_email=False)
        n2 = send_notification(self.student, 'Duplicate Test', 'Identical body', send_email=False)
        self.assertEqual(n1.id, n2.id)
        self.assertEqual(Notification.objects.filter(recipient=self.student).count(), 1)

    def test_notification_preferences(self):
        self.client.force_authenticate(self.student)
        res = self.client.get(reverse('notification-preferences'))
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.data['email_on_approved'])

        patch_res = self.client.patch(reverse('notification-preferences'), {'email_on_cancelled': True}, format='json')
        self.assertEqual(patch_res.status_code, 200)
        self.assertTrue(patch_res.data['email_on_cancelled'])
        pref = NotificationPreference.objects.get(user=self.student)
        self.assertTrue(pref.email_on_cancelled)


class NotificationTriggerTests(APITestCase):
    """Workflow events create the right in-app notifications for the right person."""

    def setUp(self):
        from datetime import timedelta

        from django.utils import timezone

        from appointments.models import Appointment

        self.student = User.objects.create_user('trig_stu', password='StrongPass123!')
        self.faculty = User.objects.create_user(
            'trig_fac', password='StrongPass123!', role=User.Role.FACULTY, department='CSE'
        )
        self.appt = Appointment.objects.create(
            student=self.student,
            faculty=self.faculty,
            requested_time=timezone.now() + timedelta(days=1),
            reason='Doubt',
        )

    def titles(self, user):
        return set(Notification.objects.filter(recipient=user).values_list('title', flat=True))

    def test_new_request_notifies_faculty(self):
        from . import triggers
        triggers.new_request(self.appt)
        self.assertIn('New visit request', self.titles(self.faculty))
        self.assertEqual(Notification.objects.filter(recipient=self.student).count(), 0)

    def test_check_in_notifies_faculty(self):
        from . import triggers
        triggers.student_checked_in(self.appt)
        self.assertIn('Student arrived', self.titles(self.faculty))

    def test_cancel_by_student_notifies_faculty_and_by_admin_notifies_student(self):
        from . import triggers
        triggers.cancelled(self.appt, 'STUDENT')
        self.assertIn('Appointment cancelled', self.titles(self.faculty))
        triggers.cancelled(self.appt, 'ADMIN')
        self.assertIn('Appointment cancelled', self.titles(self.student))

    def test_skip_and_completed_notify_student(self):
        from . import triggers
        self.appt.status = 'APPROVED'
        triggers.skipped(self.appt)
        triggers.completed(self.appt)
        self.assertEqual(self.titles(self.student), {'You were skipped', 'Consultation completed'})

    def test_in_app_disabled_still_stores_notification(self):
        from . import triggers
        NotificationPreference.objects.create(user=self.faculty, in_app_enabled=False)
        triggers.new_request(self.appt)
        self.assertEqual(Notification.objects.filter(recipient=self.faculty).count(), 1)

    def test_different_appointments_are_not_deduplicated(self):
        n1 = send_notification(self.student, 'Appointment Approved', 'First', send_email=False)
        n2 = send_notification(self.student, 'Appointment Approved', 'Second', send_email=False)
        self.assertNotEqual(n1.id, n2.id)
