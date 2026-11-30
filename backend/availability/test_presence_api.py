"""API behaviour of optional presence sharing (needs the Django test runner)."""
from datetime import timedelta

from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from accounts.models import User
from availability.models import FacultyPresence, NoDeviceWindow

PW = 'Str0ng-Passw0rd!'
CAMPUS = [(12.9716, 77.5946, 300.0)]
INSIDE = {'lat': 12.9717, 'lng': 77.5947, 'accuracy': 20}
OUTSIDE = {'lat': 13.2, 'lng': 77.9, 'accuracy': 20}


@override_settings(CAMPUS_GEOFENCES=CAMPUS)
class PresenceApiTests(APITestCase):
    def setUp(self):
        self.prof = User.objects.create_user('prof', password=PW, role='FACULTY', department='CSE')
        self.student = User.objects.create_user('stu', password=PW)
        self.url = reverse('availability-presence')
        self.client.force_authenticate(self.prof)

    def opt_in(self):
        self.client.patch(self.url, {'share_location': True}, format='json')

    def test_ping_rejected_until_opted_in(self):
        self.assertEqual(self.client.post(self.url, INSIDE, format='json').status_code, 400)

    def test_inside_ping_marks_on_campus_and_stores_no_coordinates(self):
        self.opt_in()
        res = self.client.post(self.url, INSIDE, format='json')
        self.assertTrue(res.data['recorded'] and res.data['inside'])
        self.assertFalse(hasattr(FacultyPresence, 'lat'))
        self.assertEqual(self.client.get(self.url).data['state'], 'ON_CAMPUS')

    def test_outside_ping(self):
        self.opt_in()
        self.client.post(self.url, OUTSIDE, format='json')
        self.assertEqual(self.client.get(self.url).data['state'], 'OFF_CAMPUS')

    def test_ping_is_ignored_during_no_device_window(self):
        self.opt_in()
        now = timezone.now()
        NoDeviceWindow.objects.create(name='Mid-term exams', start=now - timedelta(hours=1), end=now + timedelta(hours=1))
        res = self.client.post(self.url, INSIDE, format='json')
        self.assertFalse(res.data['recorded'])
        self.assertIsNone(FacultyPresence.objects.get(faculty=self.prof).last_ping_at)
        data = self.client.get(self.url).data
        self.assertEqual((data['state'], data['effective_status']), ('NO_PHONE_ZONE', 'BUSY'))

    def test_window_for_another_department_does_not_apply(self):
        self.opt_in()
        now = timezone.now()
        NoDeviceWindow.objects.create(name='ECE exams', department='ECE', start=now - timedelta(hours=1), end=now + timedelta(hours=1))
        self.assertTrue(self.client.post(self.url, INSIDE, format='json').data['recorded'])

    def test_opting_out_erases_last_answer(self):
        self.opt_in()
        self.client.post(self.url, INSIDE, format='json')
        self.client.patch(self.url, {'share_location': False}, format='json')
        rec = FacultyPresence.objects.get(faculty=self.prof)
        self.assertIsNone(rec.last_ping_at)

    def test_poor_accuracy_ignored(self):
        self.opt_in()
        res = self.client.post(self.url, {**INSIDE, 'accuracy': 900}, format='json')
        self.assertFalse(res.data['recorded'])

    def test_only_admin_creates_windows(self):
        body = {'name': 'Exams', 'start': (timezone.now()).isoformat(), 'end': (timezone.now() + timedelta(hours=2)).isoformat()}
        url = reverse('no-device-windows')
        self.assertEqual(self.client.post(url, body, format='json').status_code, 403)

    def test_students_never_see_coordinates_or_unshared_state(self):
        self.client.force_authenticate(self.student)
        res = self.client.get(reverse('availability-list'))
        item = res.data['results'][0] if isinstance(res.data, dict) else res.data[0]
        self.assertIsNone(item['presence'])
        self.assertNotIn('lat', item)
