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
from django.core.management import call_command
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
    ('Mrs. Sukshma Shetty', '4SHCS0017415', '498104638731', 'Assistant Professor'),
    ('Mrs. Sowmya K', '4SNCS0003309', '663038238205', 'Assistant Professor'),
    ('Mrs. Aruna Kumari G K', '4JKIS0016209', '630256961054', 'Assistant Professor'),
    ('Ms. Kavya A M', '4SFCS0013867', '403848526487', 'Assistant Professor'),
    ('Mr. Adithya M', '4CBCS0026418', '979312681448', 'Assistant Professor'),
    ('Ms. Bhavana D', '4CBCS0027813', '832669436050', 'Assistant Professor'),
    ('Mr. Rajgopal K.T.', '4CBCS0003203', '792566738281', 'Professor & HOD'),
]

KNOWN_DESIGNATIONS = {item[1]: item[3] for item in DEFAULT_FACULTY_DATA}

DEFAULT_STUDENT_DATA = [
    ('A Jathish Krishna K S', '4CB24CS001', '015881399869', 5),
    ('Abhinav Ravindra', '4CB24CS002', '087973091141', 5),
    ('Abhiram P.S', '4CB24CS003', '070753645568', 5),
    ('Adarsh Naik', '4CB24CS004', '015188447294', 5),
    ('Aditya Nagesh Harikantra', '4CB24CS005', '005576169871', 5),
    ('Ajedh Prakasan N V', '4CB24CS006', '068976846978', 5),
    ('Akshay', '4CB24CS007', '080932081967', 5),
    ('Amulya', '4CB24CS008', '027317784864', 5),
    ('Ananya K', '4CB24CS009', '088766344002', 5),
    ('Ananya N', '4CB24CS010', '097875347787', 5),
    ('Ananya S Nayak', '4CB24CS011', '068045717847', 5),
    ('Andrea Gonsalves', '4CB24CS012', '026714751362', 5),
    ('Ankitha K V', '4CB24CS013', '070107981933', 5),
    ('Anujna K', '4CB24CS014', '019084520599', 5),
    ('Anup', '4CB24CS015', '072837929841', 5),
    ('Anushree Arun Shetti', '4CB24CS016', '062294866283', 5),
    ('Anvitha S', '4CB24CS017', '060161055008', 5),
    ('Arpitha A', '4CB24CS018', '075475177992', 5),
    ('Ashwini Prabhu B', '4CB24CS019', '029836957931', 5),
    ('Athira P Shetty', '4CB24CS020', '086032080737', 5),
    ('Athul Nayak', '4CB24CS021', '002838222646', 5),
    ('B Rachitha R Pai', '4CB24CS022', '086164252477', 5),
    ('Bhagyashree Nayak K', '4CB24CS023', '064725877188', 5),
    ('Bhavish R Anchan', '4CB24CS024', '041330175682', 5),
    ('Blani Joystan Dcunha', '4CB24CS025', '005258983194', 5),
    ('Chaithra S', '4CB24CS026', '089394948214', 5),
    ('Chaithra S Ucchil', '4CB24CS027', '016210521854', 5),
    ('Chathurthi H V', '4CB24CS028', '091452441064', 5),
    ('Chinthan C Naik', '4CB24CS029', '060013041189', 5),
    ('Damodar Hegde', '4CB24CS030', '055799065939', 5),
    ('Deeksha Nayak', '4CB24CS031', '076158464506', 5),
    ('Deeksha T R', '4CB24CS032', '004541465908', 5),
    ('Deepak Keshav Moger', '4CB24CS033', '053801291102', 5),
    ('Devashree D Salunke', '4CB24CS034', '085940692566', 5),
    ('Devishree', '4CB24CS035', '063632280886', 5),
    ('Dhanush', '4CB24CS036', '042300487645', 5),
    ('Dhanush Pai', '4CB24CS037', '029128084585', 5),
    ('Dhanyshree', '4CB24CS038', '000370382653', 5),
    ('Dharmesh R G', '4CB24CS039', '084535577879', 5),
    ('Dilna Jyothish', '4CB24CS040', '043262705860', 5),
    ('Disha G', '4CB24CS041', '021458421083', 5),
    ('Drishti Hegde', '4CB24CS042', '094906688281', 5),
    ('G K Deeksha', '4CB24CS043', '012658440932', 5),
    ('G S Nikhil', '4CB24CS044', '044845263097', 5),
    ('Gautham Prabhu B', '4CB24CS045', '065828025822', 5),
    ('Gayathri', '4CB24CS046', '001805154382', 5),
    ('Gourav Poojary', '4CB24CS047', '099321571164', 5),
    ('Gowthami P', '4CB24CS048', '094157718835', 5),
    ('Hanshika Vijetha Shetty', '4CB24CS049', '079511174432', 5),
    ('Harsha Vipin', '4CB24CS050', '056885576523', 5),
    ('Harshitha M D', '4CB24CS051', '073556963279', 5),
    ('Himamshu S', '4CB24CS052', '026451547428', 5),
    ('Hosadurg Pavan Bhat', '4CB24CS053', '043528144976', 5),
    ('Ishith Kumar', '4CB24CS054', '060856517883', 5),
    ('J Anagha Bhat', '4CB24CS055', '065506204842', 5),
    ('Janani', '4CB24CS056', '059967750031', 5),
    ('Jeevitha', '4CB24CS057', '045037849518', 5),
    ('Jeevitha', '4CB24CS058', '038012537392', 5),
    ('Kiran', '4CB25CS400', '041968982104', 5),
    ('Moses S', '4CB25CS401', '060288375555', 5),
    ('Rakshith', '4CB25CS402', '097475407207', 5),
    ('Shalya A', '4CB25CS403', '054735486439', 5),
    ('Shivakumar Kapali', '4CB25CS404', '006188479188', 5),
    ('Shreevidhya S', '4CB25CS405', '095755521824', 5),
    ('Sonal Chinchankar', '4CB25CS406', '088619307336', 5),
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
        match = [i for i, h in enumerate(header) if any(w in h for w in word.split('|'))]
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


def read_named_section_roster(path, section):
    """Read a roster with a header row; detect USN column even if headers are swapped."""
    if not Path(path).exists():
        return []
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    sheet = workbook.active
    rows = list(sheet.iter_rows(values_only=True))
    if not rows:
        workbook.close()
        return []
    header = [clean(value).lower() for value in rows[0]]
    usn_idx = next((i for i, value in enumerate(header) if "usn" in value), None)
    name_idx = next((i for i, value in enumerate(header) if "name" in value), None)
    # Some supplied sheets have NAME/USN headers but the data columns are reversed.
    sample = rows[1:min(len(rows), 8)]
    if sample:
        for i in range(max(len(row) for row in sample)):
            matches = sum(1 for row in sample if i < len(row) and re.fullmatch(r'4CB\d{2}CS\d{3}', clean(row[i]).upper()))
            if matches >= max(1, len(sample) // 2):
                usn_idx = i
                name_idx = 1 - i if len(header) >= 2 else None
                break
    if usn_idx is None or name_idx is None or usn_idx == name_idx:
        workbook.close()
        raise CommandError(f"{section}-section roster must contain student names and USNs.")
    output, seen = [], set()
    for row in rows[1:]:
        if max(name_idx, usn_idx) >= len(row):
            continue
        name, usn = clean(row[name_idx]), clean(row[usn_idx]).upper()
        if not name or not re.fullmatch(r'4CB\d{2}CS\d{3}', usn) or usn in seen:
            continue
        seen.add(usn)
        output.append({'usn': usn, 'name': name})
    workbook.close()
    return output


def read_section_roster(path):
    """Read the supplied headerless two-column B-section roster safely."""
    if not Path(path).exists():
        return []
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    sheet = workbook.active
    output, seen = [], set()
    for row_number, row in enumerate(sheet.iter_rows(values_only=True), start=1):
        if not row or len(row) < 2:
            continue
        usn = clean(row[0]).upper()
        name = clean(row[1])
        if not usn or not name:
            continue
        # Ignore a possible header row, but reject malformed identifiers.
        if usn in {'USN', 'STUDENT USN'}:
            continue
        if not re.fullmatch(r'4CB\d{2}CS\d{3}', usn):
            continue
        if usn in seen:
            continue
        seen.add(usn)
        output.append({'usn': usn, 'name': name})
    workbook.close()
    return output



def read_dummy_aadhaar_rosters(path):
    """Read B/C section rosters with USN, name and dummy Aadhaar columns."""
    result = {'B': [], 'C': []}
    if not Path(path).exists():
        return result
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        for sheet in workbook.worksheets:
            title = clean(sheet.title).lower()
            section = 'B' if 'b' in title else 'C' if 'c' in title else None
            if section not in result:
                continue
            rows = sheet.iter_rows(values_only=True)
            header = next(rows, None)
            if not header:
                continue
            headers = [clean(value).lower() for value in header]
            usn_idx = next((i for i, value in enumerate(headers) if 'usn' in value), None)
            name_idx = next((i for i, value in enumerate(headers) if 'name' in value), None)
            aadhaar_idx = next((i for i, value in enumerate(headers) if 'aadhaar' in value or 'aadhar' in value), None)
            if None in (usn_idx, name_idx, aadhaar_idx):
                raise CommandError(f"{sheet.title} must contain USN, Name and Dummy Aadhaar No columns.")
            seen = set()
            for row in rows:
                if not row or max(usn_idx, name_idx, aadhaar_idx) >= len(row):
                    continue
                usn = clean(row[usn_idx]).upper()
                name = clean(row[name_idx])
                aadhaar = digits(row[aadhaar_idx])
                if not usn and not name and not aadhaar:
                    continue
                if not re.fullmatch(r'4CB\d{2}CS\d{3}', usn):
                    raise CommandError(f"Invalid USN in {sheet.title}: {usn!r}")
                if len(aadhaar) != 12:
                    raise CommandError(f"Invalid dummy Aadhaar number for {usn}.")
                if not name:
                    raise CommandError(f"Missing student name for {usn}.")
                if usn in seen:
                    raise CommandError(f"Duplicate USN in {sheet.title}: {usn}")
                seen.add(usn)
                result[section].append({'usn': usn, 'name': name, 'aadhaar': aadhaar})
    finally:
        workbook.close()
    return result



class Command(BaseCommand):
    help = 'Create student, faculty and admin accounts from the Excel sheets or built-in verified records.'

    def add_arguments(self, parser):
        base = Path(settings.BASE_DIR) / 'seed_data'
        parser.add_argument('--faculty', default=str(base / 'faculty.xlsx'))
        parser.add_argument('--students', default=str(base / 'students.xlsx'))
        parser.add_argument('--students-b', default=str(base / 'students_b.xlsx'),
                            help='B-section roster: USN and student name (no passwords supplied).')
        parser.add_argument('--students-c', default=str(base / 'students_c.xlsx'),
                            help='C-section roster with NAME and USN columns (no passwords supplied).')
        parser.add_argument('--students-bc-aadhaar', default=str(base / 'students_b_c_dummy_aadhaar.xlsx'),
                            help='Combined B/C roster with dummy Aadhaar numbers; used as initial passwords for accounts without a usable password.')
        parser.add_argument('--demo', action='store_true',
                            help='Add sample availability statuses and appointments.')
        parser.add_argument('--reset-passwords', action='store_true',
                            help='Reset existing accounts back to their Aadhaar password.')
        parser.add_argument('--skip-timetable', action='store_true',
                            help='Do not import the faculty class timetables.')
        parser.add_argument('--export', metavar='FILE',
                            help='Write a CSV of login IDs.')

    def handle(self, *args, **opts):
        rng = random.Random(20260)
        reset = opts['reset_passwords']
        login_ids = []

        # ---- Faculty -------------------------------------------------------
        faculty_rows = read_sheet(
            opts['faculty'],
            {'name': 'name', 'vtu_id': 'vtu', 'aadhaar': 'adhar|aadhaar', 'designation': 'designation'},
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
            desig = clean(row.get('designation') or KNOWN_DESIGNATIONS.get(vtu_id) or 'Assistant Professor')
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
            {'usn': 'usn', 'name': 'name', 'aadhaar': 'adhar|aadhaar', 'sem': 'sem'},
            optional=['sem'],
        )
        # Fallback to the built-in CSE student list when students.xlsx is not provided
        if not student_rows:
            student_rows = [
                {'name': n, 'usn': u, 'aadhaar': a, 'sem': sem,
                 'section': 'A' if u.startswith('4CB24CS') and 1 <= int(u[-3:]) <= 58 else ''}
                for n, u, a, sem in DEFAULT_STUDENT_DATA
            ]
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
                department=DEPARTMENT, sem=sem_val, section=clean(row.get('section') or ''),
                aadhaar_number=aadhaar,
            )
            student_users.append(user)
            login_ids.append(('STUDENT', usn, name, f'Sem {sem_val} / Section {user.section or "-"}'))

        # ---- B/C Section rosters ------------------------------------------
        # The combined workbook is authoritative for B/C dummy Aadhaar numbers.
        # Legacy name/USN-only files remain available as a fallback.
        bc_credentials = read_dummy_aadhaar_rosters(opts['students_bc_aadhaar'])
        b_rows = bc_credentials['B'] or read_section_roster(opts['students_b'])
        b_created = 0
        for row in b_rows:
            usn = row['usn']
            name = row['name']
            aadhaar = digits(row.get('aadhaar') or '')
            existing = User.objects.filter(username=usn).first()
            if existing and existing.role != User.Role.STUDENT:
                self.stderr.write(f'Skipped B-section student {usn}: username belongs to a non-student.')
                continue
            if existing is None:
                user = User(
                    username=usn, role=User.Role.STUDENT,
                    first_name=name, last_name='',
                    department=DEPARTMENT, sem=5, section='B',
                    aadhaar_number=aadhaar or None,
                )
                if aadhaar:
                    user.set_password(aadhaar)
                else:
                    user.set_unusable_password()
                user.save()
                b_created += 1
            else:
                existing.first_name = name
                existing.department = DEPARTMENT
                existing.sem = existing.sem or 5
                existing.section = 'B'
                if aadhaar:
                    existing.aadhaar_number = aadhaar
                    if reset or not existing.has_usable_password():
                        existing.set_password(aadhaar)
                existing.save()
                user = existing
            student_users.append(user)
            login_ids.append(('STUDENT', usn, name, 'Sem 5 / Section B (dummy Aadhaar initial password)' if aadhaar else 'Sem 5 / Section B (credential setup required)'))

        # ---- C Section roster ---------------------------------------------
        c_rows = bc_credentials['C'] or read_named_section_roster(opts['students_c'], 'C')
        c_created = 0
        for row in c_rows:
            usn, name = row['usn'], row['name']
            aadhaar = digits(row.get('aadhaar') or '')
            existing = User.objects.filter(username=usn).first()
            if existing and existing.role != User.Role.STUDENT:
                self.stderr.write(f'Skipped C-section student {usn}: username belongs to a non-student.')
                continue
            if existing is None:
                user = User(username=usn, role=User.Role.STUDENT, first_name=name, last_name='',
                            department=DEPARTMENT, sem=5, section='C', aadhaar_number=aadhaar or None)
                if aadhaar:
                    user.set_password(aadhaar)
                else:
                    user.set_unusable_password()
                user.save()
                c_created += 1
            else:
                existing.first_name = name
                existing.department = DEPARTMENT
                existing.sem = existing.sem or 5
                existing.section = 'C'
                if aadhaar:
                    existing.aadhaar_number = aadhaar
                    if reset or not existing.has_usable_password():
                        existing.set_password(aadhaar)
                existing.save()
                user = existing
            student_users.append(user)
            login_ids.append(('STUDENT', usn, name, 'Sem 5 / Section C (dummy Aadhaar initial password)' if aadhaar else 'Sem 5 / Section C (credential setup required)'))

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

        # Load every faculty member's weekly class timetable so booking rules work.
        if not opts['skip_timetable']:
            try:
                call_command('import_timetable', stdout=self.stdout)
            except CommandError as exc:
                self.stderr.write(f'Timetable import skipped: {exc}')

        if opts['demo']:
            self._demo(rng, faculty_users, student_users)

        if opts['export']:
            with open(opts['export'], 'w', newline='', encoding='utf-8') as fh:
                writer = csv.writer(fh)
                writer.writerow(['Role', 'Login ID', 'Name', 'Designation / Sem'])
                writer.writerows(login_ids)

        self.stdout.write(self.style.SUCCESS(
            f'{len(faculty_users)} faculty, {len(student_users)} students (B roster: {len(b_rows)}, C roster: {len(c_rows)}; {b_created + c_created} new B/C accounts need credentials), 1 admin ready.'
        ))
        self.stdout.write(f'Admin login ->  ID: {admin_id}   Password: {admin_number}')
        self.stdout.write('Faculty log in with VTU ID + Aadhaar number.')
        self.stdout.write('Students with credentials log in with USN + Aadhaar number.')
        if b_rows or c_rows:
            self.stdout.write(self.style.WARNING(
                'B/C dummy Aadhaar values are used as initial passwords for new accounts and accounts with unusable passwords. Existing usable passwords are preserved unless --reset-passwords is supplied. Students should change initial passwords after login.'
            ))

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