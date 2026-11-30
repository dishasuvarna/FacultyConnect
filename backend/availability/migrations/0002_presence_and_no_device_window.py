import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('availability', '0001_initial'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='FacultyPresence',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('share_location', models.BooleanField(default=False)),
                ('last_ping_at', models.DateTimeField(blank=True, null=True)),
                ('last_inside', models.BooleanField(default=False)),
                ('faculty', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name='presence', to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.CreateModel(
            name='NoDeviceWindow',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=120)),
                ('start', models.DateTimeField()),
                ('end', models.DateTimeField()),
                ('department', models.CharField(blank=True, help_text='Leave empty for the whole campus; otherwise only that department.', max_length=100)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
            ],
            options={'ordering': ['start']},
        ),
        migrations.AddConstraint(
            model_name='nodevicewindow',
            constraint=models.CheckConstraint(condition=models.Q(('end__gt', models.F('start'))), name='nodevice_end_after_start'),
        ),
    ]
