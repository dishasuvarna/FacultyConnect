# Generated for FacultyConnect intelligent request workflow.
import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(name="IssueGroup", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("title", models.CharField(blank=True,max_length=240)),
            ("normalized_summary",models.TextField(blank=True)),
            ("embedding",models.JSONField(blank=True,default=list)),
            ("created_at",models.DateTimeField(auto_now_add=True)),
            ("updated_at",models.DateTimeField(auto_now=True)),
        ]),
        migrations.CreateModel(name="EmergencyContact",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("name",models.CharField(max_length=120)),("phone",models.CharField(max_length=30)),
            ("role",models.CharField(blank=True,max_length=120)),("active",models.BooleanField(default=True)),
        ]),
        migrations.CreateModel(name="FacultyExpertise",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("subjects",models.JSONField(blank=True,default=list)),("courses",models.JSONField(blank=True,default=list)),
            ("keywords",models.JSONField(blank=True,default=list)),("max_open_requests",models.PositiveSmallIntegerField(default=25)),
            ("faculty",models.OneToOneField(on_delete=django.db.models.deletion.CASCADE,related_name="request_expertise",to=settings.AUTH_USER_MODEL)),
        ]),
        migrations.CreateModel(name="StudentRequest",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("original_message",models.TextField()),("transcript",models.TextField(blank=True)),
            ("deadline",models.DateTimeField(blank=True,null=True)),
            ("kind",models.CharField(choices=[("ACADEMIC","Academic"),("URGENT_ACADEMIC","Urgent academic"),("ADMIN","Administrative emergency"),("SAFETY","Safety / medical emergency")],default="ACADEMIC",max_length=20)),
            ("priority",models.CharField(choices=[("CRITICAL","Critical"),("HIGH","High"),("MEDIUM","Medium"),("LOW","Low")],default="MEDIUM",max_length=10)),
            ("score",models.PositiveSmallIntegerField(default=0)),("ai_summary",models.TextField(blank=True)),
            ("reasoning",models.TextField(blank=True)),("extracted",models.JSONField(blank=True,default=dict)),
            ("confidence",models.FloatField(default=0)),("status",models.CharField(choices=[("NEW","New"),("REVIEWING","Reviewing"),("INFO","More information requested"),("ACCEPTED","Accepted"),("DECLINED","Declined"),("RESOLVED","Resolved"),("ESCALATED","Escalated")],default="NEW",max_length=12)),
            ("idempotency_key",models.CharField(blank=True,max_length=100,null=True)),
            ("faculty_override_reason",models.TextField(blank=True)),("override_priority",models.CharField(blank=True,max_length=10)),
            ("response_reason",models.TextField(blank=True)),("created_at",models.DateTimeField(db_index=True,default=django.utils.timezone.now,editable=False)),
            ("updated_at",models.DateTimeField(auto_now=True)),("processed_at",models.DateTimeField(blank=True,null=True)),
            ("faculty",models.ForeignKey(blank=True,null=True,on_delete=django.db.models.deletion.SET_NULL,related_name="assigned_intelligent_requests",to=settings.AUTH_USER_MODEL)),
            ("group",models.ForeignKey(blank=True,null=True,on_delete=django.db.models.deletion.SET_NULL,related_name="requests",to="request_intelligence.issuegroup")),
            ("student",models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,related_name="intelligent_requests",to=settings.AUTH_USER_MODEL)),
        ],options={"ordering":["-score","created_at","id"]}),
        migrations.CreateModel(name="RequestAudit",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("event",models.CharField(max_length=40)),("details",models.JSONField(blank=True,default=dict)),
            ("created_at",models.DateTimeField(auto_now_add=True)),
            ("actor",models.ForeignKey(blank=True,null=True,on_delete=django.db.models.deletion.SET_NULL,to=settings.AUTH_USER_MODEL)),
            ("request",models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,related_name="audit_events",to="request_intelligence.studentrequest")),
        ]),
        migrations.AddConstraint(model_name="studentrequest",constraint=models.UniqueConstraint(condition=models.Q(("idempotency_key__isnull",False)),fields=("student","idempotency_key"),name="uniq_student_request_idem")),
        migrations.AddIndex(model_name="studentrequest",index=models.Index(fields=["faculty","status","priority"],name="request_int_faculty_status_idx")),
        migrations.AddIndex(model_name="studentrequest",index=models.Index(fields=["group","created_at"],name="request_int_group_created_idx")),
    ]
