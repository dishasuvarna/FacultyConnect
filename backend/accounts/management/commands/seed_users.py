"""Create login accounts from the department Excel sheets.

    python manage.py seed_users                # faculty + students + 1 admin
    python manage.py seed_users --demo         # also add sample availability + appointments
    python manage.py seed_users --export credentials.csv

Login rules
  * Student  : username = USN from the sheet,   password = Aadhaar number
  * Faculty  : username = random ID (FAC####),  password = Aadhaar number
  * Admin    : username = random ID (ADM####),  password = random 12-digit number

Aadhaar numbers are only ever stored as hashed passwords. IDs and the admin
number are generated from a fixed seed, so running the command again gives the
same IDs and never duplicates accounts.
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

User = get_user_model()
DEPARTMENT = 'Computer Science & Engineering'


def clean(value):
    return re.sub(r'\s+', ' ', str(value or '')).strip()


def digits(value):
    return re.sub(r'\D', '', str(value or ''))


def read_sheet(path, wanted):
    """Return rows as dicts. `wanted` maps our key -> a word found in the header."""
    if not Path(path).exists():
        raise CommandError(f'File not found: {path}')
    sheet = openpyxl.load_workbook(path, read_only=True, data_only=True).active
    rows = sheet.iter_rows(values_only=True)
    header = [clean(c).lower() for c in next(rows)]
    index = {}
    for key, word in wanted.items():
        match = [i for i, h in enumerate(header) if word in h]
        if not match:
            raise CommandError(f'{path}: no column containing "{word}" in {header}')
        index[key] = match[0]
    out = []
    for row in rows:
        item = {key: row[i] for key, i in index.items()}
        if any(clean(v) for v in item.values()):
            out.append(item)
    return out


class Command(BaseCommand):
    help = 'Create student, faculty and admin accounts from the Excel sheets.'

    def add_arguments(self, parser):
        base = Path(settings.BASE_DIR) / 'seed_data'
        parser.add_argument('--faculty', default=str(base / 'faculty.xlsx'))
        parser.add_argument('--students', default=str(base / 'students.xlsx'))
        parser.add_argument('--demo', action='store_true',
                            help='Add sample availability statuses and appointments.')
        parser.add_argument('--reset-passwords', action='store_true',
                            help='Reset existing accounts back to their Aadhaar password.')
        parser.add_argument('--export', metavar='FILE',
                            help='Write a CSV of login IDs (no student/faculty Aadhaar).')

    def handle(self, *args, **opts):
        rng = random.Random(20260)
        reset = opts['reset_passwords']
        login_ids = []

        # ---- Faculty -------------------------------------------------------
        faculty_rows = read_sheet(
            opts['faculty'],
            {'name': 'name', 'designation': 'designation', 'aadhaar': 'adhar'},
        )
        used = set()

        def random_id(prefix):
            while True:
                candidate = f'{prefix}{rng.randint(1000, 9999)}'
                if candidate not in used:
                    used.add(candidate)
                    return candidate

        faculty_users = []
        for number, row in enumerate(faculty_rows):
            uid = random_id('FAC')          # drawn in sheet order -> stable IDs
            aadhaar = digits(row['aadhaar'])
            name = clean(row['name'])
            if len(aadhaar) != 12:
                self.stderr.write(f'Skipped faculty "{name}": Aadhaar is not 12 digits.')
                continue
            user = self._upsert(
                uid, aadhaar, reset,
                role=User.Role.FACULTY, first_name=name, last_name='',
                department=DEPARTMENT, designation=clean(row['designation']),
                cabin_number=f'CSE-{101 + number}',
            )
            faculty_users.append(user)
            login_ids.append(('FACULTY', uid, name, clean(row['designation'])))

        # ---- Students ------------------------------------------------------
        student_rows = read_sheet(
            opts['students'], {'usn': 'usn', 'name': 'name', 'aadhaar': 'aadhar'}
        )
        student_users = []
        for row in student_rows:
            usn = clean(row['usn']).upper()
            aadhaar = digits(row['aadhaar'])
            name = clean(row['name'])
            if not usn or len(aadhaar) != 12:
                self.stderr.write(f'Skipped student "{name}" ({usn}): bad USN or Aadhaar.')
                continue
            user = self._upsert(
                usn, aadhaar, reset,
                role=User.Role.STUDENT, first_name=name, last_name='',
                department=DEPARTMENT,
            )
            student_users.append(user)
            login_ids.append(('STUDENT', usn, name, ''))

        # ---- Admin ---------------------------------------------------------
        admin_id = random_id('ADM')
        admin_number = f'{rng.randint(2, 9)}{rng.randint(10**10, 10**11 - 1)}'
        admin = User.objects.filter(username=admin_id).first()
        if admin is None or reset:
            if admin is None:
                admin = User(username=admin_id)
            admin.first_name, admin.last_name = 'Department', 'Admin'
            admin.is_staff = admin.is_superuser = True      # save() forces ADMIN role
            admin.set_password(admin_number)
            admin.save()
        login_ids.append(('ADMIN', admin_id, 'Department Admin', ''))

        if opts['demo']:
            self._demo(rng, faculty_users, student_users)

        if opts['export']:
            with open(opts['export'], 'w', newline='', encoding='utf-8') as fh:
                writer = csv.writer(fh)
                writer.writerow(['Role', 'Login ID', 'Name', 'Designation'])
                writer.writerows(login_ids)

        self.stdout.write(self.style.SUCCESS(
            f'{len(faculty_users)} faculty, {len(student_users)} students, 1 admin ready.'
        ))
        self.stdout.write(f'Admin login ->  ID: {admin_id}   Password: {admin_number}')
        self.stdout.write('Faculty and students sign in with their ID and Aadhaar number.')

    # ------------------------------------------------------------------
    def _upsert(self, username, password, reset, **fields):
        user = User.objects.filter(username=username).first()
        if user is None:
            return User.objects.create_user(username=username, password=password, **fields)
        for key, value in fields.items():
            setattr(user, key, value)
        if reset:
            user.set_password(password)
        user.save()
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
        busy_faculty = rng.sample(faculty_users, 6)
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
