"""Create login accounts from the department Excel sheets or built-in verified records.

    python manage.py seed_users                # faculty + students + 1 admin
    python manage.py seed_users --demo         # also add sample availability + appointments
    python manage.py seed_users --export credentials.csv

Login rules:
  * Student  : username = USN (e.g. 4CB24CS001),  password = Aadhaar number
  * Faculty  : username = VTU ID (e.g. 4CBCS0003227), password = Aadhaar number
  * Admin    : username = random ID (ADM####), password = random 12-digit number
"""
import csv
import random
import re
from datetime import timedelta
from pathlib import Path

import openpyxl
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from appointments.models import Appointment
from appointments.services import recompute_queue
from availability.models import FacultyAvailability
from timetable.importer import is_removed

User = get_user_model()
DEPARTMENT = 'Computer Science & Engineering'

DEFAULT_FACULTY_DATA = [
    ('Dr. Karthik Pai B H', '4NMIS0015827', '837502685563', 'Associate Professor'),
    ('Dr. Nagesh H R', '4JKIS0008581', '293405227578', 'Professor'),
    ('Dr. Demian A. D’Mello', '4CBCS0003227', '160278660114', 'Professor'),
    ('Dr. Udaya Kumar K Shenoy', '4NMCS0016747', '798962712346', 'Professor'),
    ('Dr. Sunil Kumar B.L', '4CBIS0002248', '107088095532', 'Assistant Professor'),
    ('Dr. H Nagesh Shenoy', '4CBCS0003006', '890726236996', 'Associate Professor'),
    ('Dr. Gurudeva Shastri Hiremath', '4PMCS0005943', '766004300893', 'Associate Professor'),
    ('Dr. Pavithra D S', '4CBCS0003173', '612993702489', 'Assistant Professor'),
    ('Dr. Vinay P', '4VPEC0008878', '676492585001', 'Assistant Professor'),
    ('Dr. Rakshith M D', '4SUCS0004744', '139444124732', 'Assistant Professor'),
    ('Mr. Alok Ranjan', '4CBCS0002036', '574659971723', 'Assistant Professor'),
    ('Mrs. Verdine Noronha', '4CBCS0002672', '166093908262', 'Assistant Professor'),
    ('Ms. Annapurna M', '4CBCS0002666', '112157643353', 'Assistant Professor'),
    ('Mrs. Babitha Ganesh Kulal', '4DMIS0001224', '557869544532', 'Assistant Professor'),
    ('Mr. Shatananda Bhat P', '4CBCS0003204', '562498413605', 'Assistant Professor'),
    ('Mrs. Saritha M', '4SUCS0000125', '552606017262', 'Assistant Professor'),
    ('Mr. Ravikumar D Kodadal', '2KAIS0004856', '376603721611', 'Assistant Professor'),
    ('Ms. Saritha Suvarna', '4CBIS0009098', '280314527127', 'Assistant Professor'),
    ('Mr. Kishor Shivattaya S', '4BPCS0006278', '416469628331', 'Assistant Professor'),
    ('Mr. Janardhana Bhat K', '4SNIS0004013', '279069895809', 'Assistant Professor'),
    ('Mr. Ajay S Shet', '4CBCS0012465', '393762434820', 'Assistant Professor'),
    ('Mrs. Sushma', '4JKCS0011904', '332668812734', 'Assistant Professor'),
    ('Mrs. Sowmya K', '4SNCS0003309', '663038238205', 'Assistant Professor'),
    ('Mrs. Aruna Kumari G K', '4JKIS0016209', '630256961054', 'Assistant Professor'),
    ('Ms. Kavya A M', '4SFCS0013867', '403848526487', 'Assistant Professor'),
    ('Mr. Adithya M', '4CBCS0026418', '979312681448', 'Assistant Professor'),
    ('Ms. Bhavana D', '4CBCS0027813', '832669436050', 'Assistant Professor'),
    ('Mr. Rajgopal K.T.', '4CBCS0003203', '792566738281', 'Professor & HOD'),
]


def clean(value):
    return re.sub(r'\s+', ' ', str(value or '')).strip()


def digits(value):
    return re.sub(r'\D', '', str(value or ''))


def read_sheet(path, wanted, optional=None):
    """Return rows as dicts. `wanted` maps key -> header substring."""
    if not Path(path).exists():
        return []
    optional = optional or []
    sheet = openpyxl.load_workbook(path, read_only=True, data_only=True).active
    rows = sheet.iter_rows(values_only=True)
    header = [clean(c).lower() for c in next(rows)]
    index = {}
    for key, word in wanted.items():
        match = [i for i, h in enumerate(header) if word in h]
        if not match:
            if key in optional:
                continue
            return []
        index[key] = match[0]
    out = []
    for row in rows:
        item = {key: row[i] if i < len(row) else None for key, i in index.items()}
        if any(clean(v) for v in item.values()):
            out.append(item)
    return out


class Command(BaseCommand):
    help = 'Create student, faculty and admin accounts from the Excel sheets or built-in verified records.'

    def add_arguments(self, parser):
        base = Path(settings.BASE_DIR) / 'seed_data'
        parser.add_argument('--faculty', default=str(base / 'faculty.xlsx'))
        parser.add_argument('--students', default=str(base / 'students.xlsx'))
        parser.add_argument('--demo', action='store_true',
                            help='Add sample availability statuses and appointments.')
        parser.add_argument('--reset-passwords', action='store_true',
                            help='Reset existing accounts back to their Aadhaar password.')
        parser.add_argument('--export', metavar='FILE',
                            help='Write a CSV of login IDs.')

    def handle(self, *args, **opts):
        rng = random.Random(20260)
        reset = opts['reset_passwords']
        login_ids = []

        # ---- Faculty -------------------------------------------------------
        faculty_rows = read_sheet(
            opts['faculty'],
            {'name': 'name', 'vtu_id': 'vtu', 'aadhaar': 'adhar', 'designation': 'designation'},
            optional=['designation'],
        )

        # Fallback to built-in verified faculty data if sheet reading didn't yield VTU IDs
        if not faculty_rows or not any(r.get('vtu_id') for r in faculty_rows):
            faculty_rows = [
                {'name': item[0], 'vtu_id': item[1], 'aadhaar': item[2], 'designation': item[3]}
                for item in DEFAULT_FACULTY_DATA
            ]

        # Faculty removed from the project: skip them and delete any existing account.
        faculty_rows = [r for r in faculty_rows if not is_removed(clean(r.get('name')))]
        for user in User.objects.filter(role=User.Role.FACULTY):
            if is_removed(user.first_name or user.username):
                self.stdout.write(f'Removed faculty account: {user.first_name} ({user.username})')
                user.delete()

        faculty_users = []
        for number, row in enumerate(faculty_rows):
            vtu_id = clean(row.get('vtu_id') or '').upper()
            aadhaar = digits(row['aadhaar'])
            name = clean(row['name'])
            desig = clean(row.get('designation') or 'Assistant Professor')
            if not vtu_id or len(aadhaar) != 12:
                self.stderr.write(f'Skipped faculty "{name}": Invalid VTU ID or Aadhaar.')
                continue

            user = self._upsert(
                vtu_id, aadhaar, reset,
                role=User.Role.FACULTY, first_name=name, last_name='',
                department=DEPARTMENT, designation=desig,
                vtu_id=vtu_id, aadhaar_number=aadhaar,
                cabin_number=f'CSE-{101 + number}',
            )
            faculty_users.append(user)
            login_ids.append(('FACULTY', vtu_id, name, desig))

        # ---- Students ------------------------------------------------------
        student_rows = read_sheet(
            opts['students'],
            {'usn': 'usn', 'name': 'name', 'aadhaar': 'adhar', 'sem': 'sem'},
            optional=['sem'],
        )
        student_users = []
        for row in student_rows:
            usn = clean(row['usn']).upper()
            aadhaar = digits(row['aadhaar'])
            name = clean(row['name'])
            sem_val = int(digits(row.get('sem') or '5') or 5)
            if not usn or len(aadhaar) != 12:
                self.stderr.write(f'Skipped student "{name}" ({usn}): bad USN or Aadhaar.')
                continue
            user = self._upsert(
                usn, aadhaar, reset,
                role=User.Role.STUDENT, first_name=name, last_name='',
                department=DEPARTMENT, sem=sem_val, aadhaar_number=aadhaar,
            )
            student_users.append(user)
            login_ids.append(('STUDENT', usn, name, f'Sem {sem_val}'))

        # ---- Admin ---------------------------------------------------------
        admin_id = 'ADM2026'
        admin_number = '987654321012'
        admin = User.objects.filter(username=admin_id).first()
        if admin is None or reset:
            if admin is None:
                admin = User(username=admin_id)
            admin.first_name, admin.last_name = 'Department', 'Admin'
            admin.is_staff = admin.is_superuser = True      # save() forces ADMIN role
            admin.set_password(admin_number)
            admin.save()
        login_ids.append(('ADMIN', admin_id, 'Department Admin', 'Administrator'))

        if opts['demo']:
            self._demo(rng, faculty_users, student_users)

        if opts['export']:
            with open(opts['export'], 'w', newline='', encoding='utf-8') as fh:
                writer = csv.writer(fh)
                writer.writerow(['Role', 'Login ID', 'Name', 'Designation / Sem'])
                writer.writerows(login_ids)

        self.stdout.write(self.style.SUCCESS(
            f'{len(faculty_users)} faculty, {len(student_users)} students, 1 admin ready.'
        ))
        self.stdout.write(f'Admin login ->  ID: {admin_id}   Password: {admin_number}')
        self.stdout.write('Faculty log in with VTU ID + Aadhaar number.')
        self.stdout.write('Students log in with USN + Aadhaar number.')

    # ------------------------------------------------------------------
    def _upsert(self, username, password, reset, **fields):
        user = User.objects.filter(username=username).first()
        if user is None:
            user = User(username=username, **fields)
            user.set_password(password)
            user.save()
            if user.role == User.Role.FACULTY:
                FacultyAvailability.objects.get_or_create(faculty=user)
            return user

        for key, value in fields.items():
            setattr(user, key, value)
        if reset:
            user.set_password(password)
        user.save()
        if user.role == User.Role.FACULTY:
            FacultyAvailability.objects.get_or_create(faculty=user)
        return user

    def _demo(self, rng, faculty_users, student_users):
        notes = {
            'AVAILABLE': ['Walk in, I am free', 'Free until 1 PM', None],
            'IN_CLASS': ['In lecture, back after the bell', 'Lab session till 12:30', None],
            'IN_MEETING': ['Department meeting till 3 PM', None],
            'BUSY': ['Evaluating papers, please book a slot', None],
            'OFFLINE': [None],
        }
        weights = ['AVAILABLE'] * 8 + ['IN_CLASS'] * 6 + ['IN_MEETING'] * 4 + ['BUSY'] * 4 + ['OFFLINE'] * 5
        for user in faculty_users:
            status = rng.choice(weights)
            FacultyAvailability.objects.update_or_create(
                faculty=user, defaults={'status': status, 'message': rng.choice(notes[status])},
            )
        if not student_users or Appointment.objects.exists():
            return
        reasons = [
            'Doubt in the DBMS normalisation assignment',
            'Need guidance on the mini project topic',
            'Internal marks clarification',
            'Recommendation letter for an internship',
            'Discuss attendance shortage',
            'Review my project report draft',
        ]
        busy_faculty = rng.sample(faculty_users, min(len(faculty_users), 6))
        students = rng.sample(student_users, min(len(student_users), 18))
        now = timezone.now()
        for i, student in enumerate(students):
            faculty = busy_faculty[i % len(busy_faculty)]
            appt = Appointment.objects.create(
                student=student, faculty=faculty,
                requested_time=now + timedelta(days=1 + i % 4, hours=i % 5),
                reason=rng.choice(reasons),
            )
            if i % 4 == 1:
                appt.status = Appointment.Status.APPROVED
                appt.save(update_fields=['status', 'updated_at'])
            elif i % 7 == 6:
                appt.status = Appointment.Status.COMPLETED
                appt.save(update_fields=['status', 'updated_at'])
        for faculty in busy_faculty:
            recompute_queue(faculty)