from datetime import timedelta

from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from accounts.models import User
from availability.models import FacultyAvailability

PW = 'Str0ng-Passw0rd!'


class AvailabilityTests(APITestCase):
    def setUp(self):
        self.student = User.objects.create_user('stu', password=PW)
        self.prof = User.objects.create_user(
            'prof', password=PW, role='FACULTY', department='CSE'
        )

    def test_faculty_record_auto_created_with_offline_default(self):
        record = FacultyAvailability.objects.get(faculty=self.prof)
        self.assertEqual(record.status, 'OFFLINE')

    def test_student_has_no_availability_record(self):
        self.assertFalse(FacultyAvailability.objects.filter(faculty=self.student).exists())

    def test_list_includes_faculty_without_ever_calling_me(self):
        self.client.force_authenticate(self.student)
        res = self.client.get(reverse('availability-list'))
        self.assertEqual(res.status_code, 200)
        self.assertEqual([r['faculty_username'] for r in res.data], ['prof'])

    def test_list_backfills_missing_records(self):
        FacultyAvailability.objects.all().delete()
        self.client.force_authenticate(self.student)
        res = self.client.get(reverse('availability-list'))
        self.assertEqual(len(res.data), 1)

    def test_student_cannot_update_me(self):
        self.client.force_authenticate(self.student)
        res = self.client.patch(reverse('availability-manage'), {'status': 'AVAILABLE'}, format='json')
        self.assertEqual(res.status_code, 403)
        self.assertFalse(FacultyAvailability.objects.filter(faculty=self.student).exists())

    def test_faculty_can_update_own_status(self):
        self.client.force_authenticate(self.prof)
        res = self.client.patch(
            reverse('availability-manage'),
            {'status': 'IN_CLASS', 'message': 'Lecture till 3 PM'}, format='json',
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['status'], 'IN_CLASS')

    def test_invalid_status_rejected(self):
        self.client.force_authenticate(self.prof)
        res = self.client.patch(reverse('availability-manage'), {'status': 'NAPPING'}, format='json')
        self.assertEqual(res.status_code, 400)

    def test_status_filter_and_since_filter(self):
        self.client.force_authenticate(self.prof)
        self.client.patch(reverse('availability-manage'), {'status': 'AVAILABLE'}, format='json')
        self.client.force_authenticate(self.student)

        res = self.client.get(reverse('availability-list'), {'status': 'available'})
        self.assertEqual(len(res.data), 1)
        res = self.client.get(reverse('availability-list'), {'status': 'BUSY'})
        self.assertEqual(len(res.data), 0)

        future = (timezone.now() + timedelta(hours=1)).strftime('%Y-%m-%dT%H:%M:%SZ')
        res = self.client.get(reverse('availability-list'), {'since': future})
        self.assertEqual(len(res.data), 0)
        past = (timezone.now() - timedelta(hours=1)).strftime('%Y-%m-%dT%H:%M:%SZ')
        res = self.client.get(reverse('availability-list'), {'since': past})
        self.assertEqual(len(res.data), 1)

    def test_bad_since_is_400(self):
        self.client.force_authenticate(self.student)
        res = self.client.get(reverse('availability-list'), {'since': 'yesterday'})
        self.assertEqual(res.status_code, 400)

    def test_detail_by_faculty_id(self):
        self.client.force_authenticate(self.student)
        res = self.client.get(reverse('availability-detail', args=[self.prof.id]))
        self.assertEqual(res.status_code, 200)
        res = self.client.get(reverse('availability-detail', args=[self.student.id]))
        self.assertEqual(res.status_code, 404)
