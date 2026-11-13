from django.urls import reverse
from rest_framework.test import APITestCase

from accounts.models import User
from availability.models import FacultyAvailability

STRONG = 'Str0ng-Passw0rd!'


class RegistrationTests(APITestCase):
    def test_student_can_register_and_password_not_returned(self):
        res = self.client.post(reverse('register'), {
            'username': 'stu1', 'password': STRONG,
        }, format='json')
        self.assertEqual(res.status_code, 201)
        self.assertNotIn('password', res.data)
        self.assertEqual(res.data['role'], 'STUDENT')

    def test_cannot_self_register_as_admin(self):
        res = self.client.post(reverse('register'), {
            'username': 'evil', 'password': STRONG, 'role': 'ADMIN',
        }, format='json')
        self.assertEqual(res.status_code, 400)
        self.assertFalse(User.objects.filter(username='evil').exists())

    def test_faculty_without_department_is_400_not_500(self):
        res = self.client.post(reverse('register'), {
            'username': 'prof', 'password': STRONG, 'role': 'FACULTY',
        }, format='json')
        self.assertEqual(res.status_code, 400)
        self.assertIn('department', res.data)

    def test_faculty_registration_creates_availability_record(self):
        res = self.client.post(reverse('register'), {
            'username': 'prof', 'password': STRONG,
            'role': 'FACULTY', 'department': 'CSE',
        }, format='json')
        self.assertEqual(res.status_code, 201)
        self.assertTrue(
            FacultyAvailability.objects.filter(faculty__username='prof').exists()
        )

    def test_weak_password_rejected(self):
        res = self.client.post(reverse('register'), {
            'username': 'stu2', 'password': '123',
        }, format='json')
        self.assertEqual(res.status_code, 400)

    def test_login_returns_tokens(self):
        User.objects.create_user('stu3', password=STRONG)
        res = self.client.post(reverse('token_obtain_pair'), {
            'username': 'stu3', 'password': STRONG,
        }, format='json')
        self.assertEqual(res.status_code, 200)
        self.assertIn('access', res.data)
        self.assertIn('refresh', res.data)


class ProfileTests(APITestCase):
    def setUp(self):
        self.student = User.objects.create_user('stu', password=STRONG)
        self.client.force_authenticate(self.student)

    def test_cannot_escalate_role_via_profile(self):
        res = self.client.patch(reverse('profile'), {'role': 'ADMIN'}, format='json')
        self.assertEqual(res.status_code, 200)
        self.student.refresh_from_db()
        self.assertEqual(self.student.role, 'STUDENT')

    def test_profile_update_does_not_touch_password(self):
        res = self.client.patch(reverse('profile'), {
            'first_name': 'Sam', 'password': 'plaintext-attempt',
        }, format='json')
        self.assertEqual(res.status_code, 200)
        self.student.refresh_from_db()
        self.assertEqual(self.student.first_name, 'Sam')
        self.assertTrue(self.student.check_password(STRONG))

    def test_change_password(self):
        res = self.client.post(reverse('password-change'), {
            'old_password': STRONG, 'new_password': 'An0ther-Str0ng-Pass!',
        }, format='json')
        self.assertEqual(res.status_code, 200)
        self.student.refresh_from_db()
        self.assertTrue(self.student.check_password('An0ther-Str0ng-Pass!'))

    def test_change_password_wrong_old(self):
        res = self.client.post(reverse('password-change'), {
            'old_password': 'nope', 'new_password': 'An0ther-Str0ng-Pass!',
        }, format='json')
        self.assertEqual(res.status_code, 400)

    def test_faculty_cannot_blank_department(self):
        prof = User.objects.create_user(
            'prof', password=STRONG, role='FACULTY', department='CSE'
        )
        self.client.force_authenticate(prof)
        res = self.client.patch(reverse('profile'), {'department': ''}, format='json')
        self.assertEqual(res.status_code, 400)


class FacultyListTests(APITestCase):
    def setUp(self):
        self.student = User.objects.create_user('stu', password=STRONG)
        User.objects.create_user('p1', password=STRONG, role='FACULTY', department='CSE')
        User.objects.create_user('p2', password=STRONG, role='FACULTY', department='Physics')
        self.client.force_authenticate(self.student)

    def test_lists_only_faculty_and_hides_sensitive_fields(self):
        res = self.client.get(reverse('faculty-list'))
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(res.data), 2)
        self.assertNotIn('email', res.data[0])
        self.assertNotIn('password', res.data[0])
        self.assertIn('availability_status', res.data[0])

    def test_department_filter(self):
        res = self.client.get(reverse('faculty-list'), {'department': 'phys'})
        self.assertEqual([f['username'] for f in res.data], ['p2'])
