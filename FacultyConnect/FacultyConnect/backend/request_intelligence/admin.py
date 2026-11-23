from django.contrib import admin
from .models import StudentRequest, IssueGroup, RequestAudit, EmergencyContact, FacultyExpertise
admin.site.register(StudentRequest)
admin.site.register(IssueGroup)
admin.site.register(RequestAudit)
admin.site.register(EmergencyContact)
admin.site.register(FacultyExpertise)
