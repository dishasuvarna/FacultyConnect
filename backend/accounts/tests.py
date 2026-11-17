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


class AdminUserManagementTests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser('admin_user', password=STRONG)
        self.student = User.objects.create_user('student_user', password=STRONG, role=User.Role.STUDENT)
        self.faculty = User.objects.create_user(
            '4CBCS0003227', password='160278660114', role=User.Role.FACULTY,
            vtu_id='4CBCS0003227', aadhaar_number='160278660114', department='CSE'
        )

    def test_non_admin_cannot_manage_users(self):
        self.client.force_authenticate(self.student)
        res = self.client.get(reverse('admin-user-list-create'))
        self.assertEqual(res.status_code, 403)
        res_post = self.client.post(reverse('admin-user-list-create'), {'name': 'X'}, format='json')
        self.assertEqual(res_post.status_code, 403)

    def test_admin_can_list_users(self):
        self.client.force_authenticate(self.admin)
        res = self.client.get(reverse('admin-user-list-create'))
        self.assertEqual(res.status_code, 200)
        # Should include student and faculty, exclude superuser
        usernames = [u['username'] for u in res.data]
        self.assertIn('4CBCS0003227', usernames)
        self.assertIn('student_user', usernames)
        self.assertNotIn('admin_user', usernames)

    def test_admin_creates_faculty_and_can_login_immediately(self):
        self.client.force_authenticate(self.admin)
        res = self.client.post(reverse('admin-user-list-create'), {
            'role': 'FACULTY',
            'name': 'Dr. Demian A. D’Mello',
            'vtu_id': '4CBCS0009999',
            'aadhaar_number': '1602 7866 0114',
            'designation': 'Professor',
            'cabin_number': 'CSE-103',
            'department': 'Computer Science & Engineering',
        }, format='json')
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data['vtu_id'], '4CBCS0009999')
        self.assertEqual(res.data['aadhaar_number'], '160278660114')
        self.assertTrue(FacultyAvailability.objects.filter(faculty__username='4CBCS0009999').exists())

        # Faculty logs in with VTU ID (lowercase) and space-formatted Aadhaar
        login_res = self.client.post(reverse('token_obtain_pair'), {
            'username': '4cbcs0009999',
            'password': '1602 7866 0114',
        }, format='json')
        self.assertEqual(login_res.status_code, 200)
        self.assertIn('access', login_res.data)
        self.assertEqual(login_res.data['user']['role'], 'FACULTY')

    def test_admin_creates_student_and_can_login_immediately(self):
        self.client.force_authenticate(self.admin)
        res = self.client.post(reverse('admin-user-list-create'), {
            'role': 'STUDENT',
            'name': 'Abhinav Ravindra',
            'usn': '4cb24cs999',
            'aadhaar_number': '0879 7309 1141',
            'sem': 5,
        }, format='json')
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data['username'], '4CB24CS999')
        self.assertEqual(res.data['sem'], 5)

        # Student logs in immediately with USN and Aadhaar
        login_res = self.client.post(reverse('token_obtain_pair'), {
            'username': '4cb24cs999',
            'password': '087973091141',
        }, format='json')
        self.assertEqual(login_res.status_code, 200)
        self.assertEqual(login_res.data['user']['role'], 'STUDENT')

    def test_admin_edits_user_and_updates_password(self):
        self.client.force_authenticate(self.admin)
        url = reverse('admin-user-detail', args=[self.faculty.id])
        res = self.client.patch(url, {
            'name': 'Dr. Demian Updated',
            'cabin_number': 'CSE-999',
            'aadhaar_number': '999988887777',
        }, format='json')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['name'], 'Dr. Demian Updated')

        # Old password no longer works
        old_login = self.client.post(reverse('token_obtain_pair'), {
            'username': '4CBCS0003227',
            'password': '160278660114',
        }, format='json')
        self.assertEqual(old_login.status_code, 401)

        # New password works immediately
        new_login = self.client.post(reverse('token_obtain_pair'), {
            'username': '4CBCS0003227',
            'password': '999988887777',
        }, format='json')
        self.assertEqual(new_login.status_code, 200)

    def test_admin_deletes_user(self):
        self.client.force_authenticate(self.admin)
        url = reverse('admin-user-detail', args=[self.student.id])
        res = self.client.delete(url)
        self.assertEqual(res.status_code, 204)
        self.assertFalse(User.objects.filter(id=self.student.id).exists())

    def test_cannot_delete_admin_account(self):
        self.client.force_authenticate(self.admin)
        url = reverse('admin-user-detail', args=[self.admin.id])
        res = self.client.delete(url)
        self.assertEqual(res.status_code, 403)

