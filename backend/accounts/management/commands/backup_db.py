"""Create a timestamped backup copy of the database.

Usage:
    python manage.py backup_db
    python manage.py backup_db --destination backups/
"""
import shutil
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = 'Create a timestamped backup copy of the database.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--destination',
            default=str(settings.BASE_DIR / 'backups'),
            help='Directory to store the backup file.',
        )

    def handle(self, *args, **options):
        db_path = settings.DATABASES['default'].get('NAME')
        if not db_path or not Path(db_path).exists():
            self.stdout.write(self.style.WARNING(f'Database file {db_path} does not exist or is remote.'))
            return

        dest_dir = Path(options['destination'])
        dest_dir.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        backup_name = f'db_backup_{timestamp}.sqlite3'
        backup_path = dest_dir / backup_name

        shutil.copy2(db_path, backup_path)
        self.stdout.write(self.style.SUCCESS(f'Successfully backed up database to: {backup_path}'))
