"""Parse the department timetable workbook. Pure Python (openpyxl only), no Django.

Reads the ``Master_Schedule_Data`` sheet, merges rows that share the same teacher/day/slot
(combined sessions such as NSS across 3A+3B+3C) and joins back-to-back slots of the same
session (a 3-hour lab becomes one block).
"""
import re
from collections import OrderedDict
from datetime import time

import openpyxl

SHEET_NAME = 'Master_Schedule_Data'

DAYS = {
    'monday': 0, 'tuesday': 1, 'wednesday': 2,
    'thursday': 3, 'friday': 4, 'saturday': 5, 'sunday': 6,
}

# The sheet writes 12-hour times without AM/PM, so map every period explicitly.
SLOT_MAP = {
    '09.00-10.00': (time(9, 0), time(10, 0)),
    '10.00-11.00': (time(10, 0), time(11, 0)),
    '11.20-12.20': (time(11, 20), time(12, 20)),
    '12.20-1.15': (time(12, 20), time(13, 15)),
    '1.15-2.10': (time(13, 15), time(14, 10)),
    '2.10-3.00': (time(14, 10), time(15, 0)),
    '3.00-3.45': (time(15, 0), time(15, 45)),
    '3.45-4.35': (time(15, 45), time(16, 35)),
}

TITLES = {'dr', 'mr', 'mrs', 'ms', 'prof'}


def normalize_name(name):
    """Order- and punctuation-insensitive key: 'Dr. Nagesh Shenoy H' == 'Dr. H Nagesh Shenoy'."""
    s = str(name).replace('\u2019', "'").lower().replace("'", '')
    s = re.sub(r'[^a-z0-9\s]', ' ', s)
    tokens = [t for t in s.split() if t not in TITLES]
    return ' '.join(sorted(tokens))


# Sheet spelling -> spelling used in seed_users.py, where the two differ by more than
# titles/punctuation/word order.
_ALIAS_PAIRS = [
    ("Dr. Demian Antony D'Mello", 'Dr. Demian A. D\u2019Mello'),
    ('Dr. Gurudeva S Hiremath', 'Dr. Gurudeva Shastri Hiremath'),
    ('Mr. Kishor Shivathaya', 'Mr. Kishor Shivattaya S'),
    ('Ms. Verdine Saviola Noronha', 'Mrs. Verdine Noronha'),
]
ALIASES = {normalize_name(a): normalize_name(b) for a, b in _ALIAS_PAIRS}

# Removed from the project completely: never imported, never seeded, and any existing
# account is deleted by `seed_users`. Matching ignores titles, punctuation and word order.
REMOVED_FACULTY = [
    'Mr. P Guruprasad Upadhya',
    'Ms. Raksha Salian',
    'Ms. Rashmi G S',
    'Mrs. Sukshma Shetty',
]
DEFAULT_EXCLUDED = REMOVED_FACULTY  # kept for import_timetable


def is_removed(name):
    return normalize_name(name) in {normalize_name(n) for n in REMOVED_FACULTY}


def read_rows(path):
    """Return (rows, errors). Each row is a dict; errors lists unusable rows."""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    if SHEET_NAME not in wb.sheetnames:
        raise ValueError(f'Sheet "{SHEET_NAME}" not found in {path}')
    rows, errors = [], []
    for number, r in enumerate(wb[SHEET_NAME].iter_rows(values_only=True), start=1):
        if not r or not r[0]:
            continue
        teacher, day, slot, section, room, subject, category = (
            (str(c).strip() if c is not None else '') for c in r[:7]
        )
        if teacher == 'Teacher' or day.lower() not in DAYS:
            continue  # title row or (repeated) header row
        if slot not in SLOT_MAP:
            errors.append(f'Row {number}: unknown time slot "{slot}" for {teacher}')
            continue
        rows.append({
            'teacher': teacher, 'weekday': DAYS[day.lower()], 'slot': slot,
            'section': section, 'room': room, 'title': subject, 'category': category,
        })
    wb.close()
    return rows, errors


def _unique(values):
    return list(OrderedDict.fromkeys(v for v in values if v))


def build_blocks(rows):
    """Group rows into timetable blocks: {teacher: [block, ...]}."""
    grouped = OrderedDict()
    for r in rows:
        grouped.setdefault((r['teacher'], r['weekday'], r['slot']), []).append(r)

    per_teacher = OrderedDict()
    for (teacher, weekday, slot), items in grouped.items():
        start, end = SLOT_MAP[slot]
        only_mentoring = all(i['category'] == 'Mentoring' for i in items)
        per_teacher.setdefault((teacher, weekday), []).append({
            'weekday': weekday, 'start_time': start, 'end_time': end,
            'title': ' / '.join(_unique(i['title'] for i in items)),
            'section': ', '.join(sorted(_unique(i['section'] for i in items))),
            'room': ', '.join(_unique(i['room'] for i in items)),
            'entry_type': 'MEETING' if only_mentoring else 'CLASS',
        })

    blocks = OrderedDict()
    for (teacher, weekday), items in per_teacher.items():
        items.sort(key=lambda b: b['start_time'])
        merged = []
        for b in items:
            prev = merged[-1] if merged else None
            same = prev and all(
                prev[k] == b[k] for k in ('title', 'section', 'room', 'entry_type')
            )
            if same and prev['end_time'] == b['start_time']:
                prev['end_time'] = b['end_time']
            else:
                merged.append(dict(b))
        blocks.setdefault(teacher, []).extend(merged)
    return blocks