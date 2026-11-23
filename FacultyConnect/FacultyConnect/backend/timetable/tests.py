import tempfile
from datetime import date, time
from io import StringIO
from pathlib import Path

import openpyxl
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.urls import reverse
from rest_framework.test import APITestCase

from accounts.models import User
from timetable.models import TimetableEntry

PW = 'Str0ng-Passw0rd!'
MONDAY = '2026-11-23'  # a Monday
SUNDAY = '2026-11-22'


def entry(faculty, weekday=0, start=(9, 0), end=(10, 0), entry_type='CLASS', **extra):
    return TimetableEntry.objects.create(
        faculty=faculty, weekday=weekday, start_time=time(*start), end_time=time(*end),
        entry_type=entry_type, **extra,
    )


class Base(APITestCase):
    def setUp(self):
        self.prof = User.objects.create_user('prof', password=PW, role='FACULTY', department='CSE')
        self.prof2 = User.objects.create_user('prof2', password=PW, role='FACULTY', department='CSE')
        self.student = User.objects.create_user('stud', password=PW)


class ModelTests(Base):
    def test_overlap_is_rejected_by_clean(self):
        entry(self.prof, start=(9, 0), end=(10, 0))
        clash = TimetableEntry(faculty=self.prof, weekday=0, start_time=time(9, 30), end_time=time(10, 30))
        with self.assertRaises(ValidationError):
            clash.full_clean()

    def test_touching_blocks_do_not_overlap(self):
        entry(self.prof, start=(9, 0), end=(10, 0))
        ok = TimetableEntry(faculty=self.prof, weekday=0, start_time=time(10, 0), end_time=time(11, 0))
        ok.full_clean()  # no error

    def test_same_time_different_faculty_is_fine(self):
        entry(self.prof)
        entry(self.prof2)

    def test_blocks_booking_flag(self):
        self.assertTrue(entry(self.prof, entry_type='CLASS').blocks_booking)
        self.assertTrue(entry(self.prof, start=(11, 0), end=(12, 0), entry_type='MEETING').blocks_booking)
        self.assertFalse(entry(self.prof, start=(13, 0), end=(14, 0), entry_type='CONSULTATION').blocks_booking)


class ApiTests(Base):
    def payload(self, **extra):
        data = {'weekday': 0, 'start_time': '15:00', 'end_time': '16:00', 'entry_type': 'CONSULTATION'}
        data.update(extra)
        return data

    def test_faculty_creates_entry(self):
        self.client.force_authenticate(self.prof)
        r = self.client.post(reverse('timetable-me'), self.payload(), format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data['faculty'], self.prof.id)
        self.assertEqual(r.data['source'], 'MANUAL')

    def test_overlap_rejected(self):
        entry(self.prof, start=(15, 0), end=(16, 0))
        self.client.force_authenticate(self.prof)
        r = self.client.post(reverse('timetable-me'), self.payload(start_time='15:30', end_time='16:30'), format='json')
        self.assertEqual(r.status_code, 400)

    def test_end_before_start_rejected(self):
        self.client.force_authenticate(self.prof)
        r = self.client.post(reverse('timetable-me'), self.payload(start_time='16:00', end_time='15:00'), format='json')
        self.assertEqual(r.status_code, 400)

    def test_student_cannot_write(self):
        self.client.force_authenticate(self.student)
        r = self.client.post(reverse('timetable-me'), self.payload(), format='json')
        self.assertEqual(r.status_code, 403)

    def test_anonymous_rejected(self):
        r = self.client.get(reverse('timetable-faculty', args=[self.prof.id]))
        self.assertEqual(r.status_code, 401)

    def test_student_can_read_faculty_timetable_with_weekday_filter(self):
        entry(self.prof, weekday=0)
        entry(self.prof, weekday=2)
        self.client.force_authenticate(self.student)
        url = reverse('timetable-faculty', args=[self.prof.id])
        self.assertEqual(len(self.client.get(url).data), 2)
        self.assertEqual(len(self.client.get(url, {'weekday': 2}).data), 1)
        self.assertEqual(self.client.get(url, {'weekday': 9}).status_code, 400)

    def test_timetable_of_non_faculty_is_404(self):
        self.client.force_authenticate(self.student)
        r = self.client.get(reverse('timetable-faculty', args=[self.student.id]))
        self.assertEqual(r.status_code, 404)

    def test_faculty_cannot_touch_someone_elses_entry(self):
        other = entry(self.prof2)
        self.client.force_authenticate(self.prof)
        url = reverse('timetable-me-detail', args=[other.id])
        self.assertEqual(self.client.patch(url, {'title': 'x'}, format='json').status_code, 404)
        self.assertEqual(self.client.delete(url).status_code, 404)

    def test_faculty_can_update_and_delete_own_entry(self):
        mine = entry(self.prof)
        self.client.force_authenticate(self.prof)
        url = reverse('timetable-me-detail', args=[mine.id])
        r = self.client.patch(url, {'title': 'Doubt clearing'}, format='json')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.client.delete(url).status_code, 204)


class FreeSlotTests(Base):
    def slots(self, on=MONDAY, faculty=None):
        self.client.force_authenticate(self.student)
        url = reverse('timetable-free-slots', args=[(faculty or self.prof).id])
        return self.client.get(url, {'date': on})

    def windows(self, response):
        return [(w['start'], w['end']) for w in response.data['windows']]

    def test_empty_day_offers_morning_and_afternoon(self):
        r = self.slots()
        self.assertEqual(r.data['mode'], 'free_time')
        self.assertEqual(self.windows(r), [('09:00', '13:15'), ('14:10', '16:35')])

    def test_classes_and_meetings_block_time(self):
        entry(self.prof, start=(9, 0), end=(11, 0))
        entry(self.prof, start=(14, 10), end=(16, 35), entry_type='MEETING')
        self.assertEqual(self.windows(self.slots()), [('11:00', '13:15')])

    def test_declared_consultation_hours_are_the_only_windows(self):
        entry(self.prof, start=(15, 0), end=(16, 0), entry_type='CONSULTATION')
        r = self.slots()
        self.assertEqual(r.data['mode'], 'consultation_hours')
        self.assertEqual(self.windows(r), [('15:00', '16:00')])

    def test_class_inside_consultation_window_is_subtracted(self):
        entry(self.prof, start=(10, 0), end=(12, 0), entry_type='CONSULTATION')
        entry(self.prof, start=(10, 0), end=(11, 0))  # created via ORM, bypassing API validation
        self.assertEqual(self.windows(self.slots()), [('11:00', '12:00')])

    def test_other_weekday_not_affected(self):
        entry(self.prof, weekday=1, start=(9, 0), end=(16, 35))
        self.assertEqual(len(self.slots().data['windows']), 2)

    def test_sunday_is_closed(self):
        r = self.slots(on=SUNDAY)
        self.assertEqual(r.data['mode'], 'closed')
        self.assertEqual(r.data['windows'], [])

    def test_bad_date_is_400(self):
        self.assertEqual(self.slots(on='23-11-2026').status_code, 400)


class ImportCommandTests(Base):
    def make_workbook(self):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = 'Master_Schedule_Data'
        ws.append(['MASTER EXTRACTED TIMETABLE RECORDS'])
        ws.append([])
        ws.append(['Teacher', 'Day', 'Time Slot', 'Section', 'Room', 'Subject / Lab', 'Category', 'Status'])
        ws.append(['Dr. Karthik Pai B H', 'Monday', '09.00-10.00', '3A', 'LH 203', 'Git LAB (A2)', 'P', 'OK'])
        ws.append(['Dr. Karthik Pai B H', 'Monday', '10.00-11.00', '3A', 'LH 203', 'Git LAB (A2)', 'P', 'OK'])
        ws.append(['Dr. Karthik Pai B H', 'Monday', '2.10-3.00', '5A', 'LH 101', 'OS (L)', 'L', 'OK'])
        ws.append(['Ms. Rashmi G S', 'Monday', '09.00-10.00', '3C', 'LH 205', 'PDS (L)', 'L', 'OK'])
        ws.append(['Mr. Nobody Here', 'Monday', '09.00-10.00', '3C', 'LH 205', 'XX (L)', 'L', 'OK'])
        ws.append(['Time Slot', 'Day'])  # stray header row seen in the real sheet
        path = Path(tempfile.mkdtemp()) / 'tt.xlsx'
        wb.save(path)
        return str(path)

    def run_import(self, path, *args):
        out = StringIO()
        call_command('import_timetable', path, *args, stdout=out)
        return out.getvalue()

    def setUp(self):
        super().setUp()
        self.karthik = User.objects.create_user(
            'k', password=PW, role='FACULTY', department='CSE', first_name='Dr. Karthik Pai B H'
        )
        self.path = self.make_workbook()

    def test_import_merges_consecutive_slots_and_skips_excluded_and_unknown(self):
        output = self.run_import(self.path)
        blocks = list(TimetableEntry.objects.filter(faculty=self.karthik).order_by('start_time'))
        self.assertEqual(len(blocks), 2)
        self.assertEqual((blocks[0].start_time, blocks[0].end_time), (time(9, 0), time(11, 0)))
        self.assertEqual((blocks[1].start_time, blocks[1].end_time), (time(14, 10), time(15, 0)))
        self.assertTrue(all(b.source == 'IMPORTED' for b in blocks))
        self.assertEqual(TimetableEntry.objects.count(), 2)
        self.assertIn('Mr. Nobody Here', output)

    def test_import_is_repeatable_and_keeps_manual_entries(self):
        manual = entry(self.karthik, weekday=3, start=(15, 0), end=(16, 0), entry_type='CONSULTATION')
        self.run_import(self.path)
        self.run_import(self.path)
        self.assertEqual(TimetableEntry.objects.filter(faculty=self.karthik, source='IMPORTED').count(), 2)
        self.assertTrue(TimetableEntry.objects.filter(pk=manual.pk).exists())

    def test_dry_run_writes_nothing(self):
        self.run_import(self.path, '--dry-run')
        self.assertEqual(TimetableEntry.objects.count(), 0)
