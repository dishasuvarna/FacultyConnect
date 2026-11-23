"""Import faculty class timetables from the department Excel workbook.

    python manage.py import_timetable
    python manage.py import_timetable --dry-run
    python manage.py import_timetable path\\to\\file.xlsx --exclude "Ms. Someone"

Only entries previously imported (source=IMPORTED) are replaced, so meetings and
consultation hours that faculty added themselves are never deleted.
"""
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from timetable.importer import (
    ALIASES, DEFAULT_EXCLUDED, build_blocks, normalize_name, read_rows,
)
from timetable.models import TimetableEntry

User = get_user_model()
DEFAULT_FILE = (
    Path(__file__).resolve().parents[2] / 'data' / 'CSE_Individual_Teacher_Timetables_AY2026_27.xlsx'
)


class Command(BaseCommand):
    help = 'Import faculty class timetables from the department Excel workbook.'

    def add_arguments(self, parser):
        parser.add_argument('path', nargs='?', default=str(DEFAULT_FILE))
        parser.add_argument('--dry-run', action='store_true', help='Report only; write nothing.')
        parser.add_argument('--exclude', action='append', default=[],
                            help='Extra teacher name to skip (repeatable).')

    def handle(self, *args, **opts):
        path = Path(opts['path'])
        if not path.exists():
            raise CommandError(f'File not found: {path}')

        rows, errors = read_rows(path)
        if errors:
            raise CommandError('Unusable rows, nothing imported:\n  ' + '\n  '.join(errors))

        excluded = {normalize_name(n) for n in DEFAULT_EXCLUDED + opts['exclude']}
        blocks = build_blocks(rows)

        users = {}
        for user in User.objects.filter(role=User.Role.FACULTY):
            key = normalize_name(user.first_name or user.username)
            users.setdefault(key, []).append(user)

        matched, unmatched, skipped = [], [], []
        for teacher, teacher_blocks in blocks.items():
            key = normalize_name(teacher)
            if key in excluded:
                skipped.append(teacher)
                continue
            candidates = users.get(ALIASES.get(key, key), [])
            if len(candidates) == 1:
                matched.append((teacher, candidates[0], teacher_blocks))
            else:
                reason = 'no matching faculty user' if not candidates else 'ambiguous name'
                unmatched.append(f'{teacher} ({reason})')

        total = sum(len(b) for _, _, b in matched)
        if not opts['dry_run']:
            with transaction.atomic():
                for _, user, teacher_blocks in matched:
                    TimetableEntry.objects.filter(
                        faculty=user, source=TimetableEntry.Source.IMPORTED
                    ).delete()
                    TimetableEntry.objects.bulk_create([
                        TimetableEntry(faculty=user, source=TimetableEntry.Source.IMPORTED, **b)
                        for b in teacher_blocks
                    ])

        verb = 'Would import' if opts['dry_run'] else 'Imported'
        self.stdout.write(self.style.SUCCESS(
            f'{verb} {total} timetable blocks for {len(matched)} faculty.'
        ))
        if skipped:
            self.stdout.write(f'Excluded: {", ".join(skipped)}')
        if unmatched:
            self.stdout.write(self.style.WARNING(
                'Not imported (fix the name or add an alias in timetable/importer.py):\n  '
                + '\n  '.join(unmatched)
            ))
        matched_ids = {u.id for _, u, _ in matched}
        no_timetable = [
            u.first_name or u.username
            for group in users.values() for u in group if u.id not in matched_ids
        ]
        if no_timetable:
            self.stdout.write(f'Faculty users with no timetable in the sheet: {", ".join(sorted(no_timetable))}')
