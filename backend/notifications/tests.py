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
