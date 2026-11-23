from django.test import TestCase
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from .models import StudentRequest
from .services import deterministic_score, emergency_signal

User=get_user_model()

class PriorityTests(TestCase):
    def test_deterministic_priority(self):
        facts={"urgency":5,"consequence":5,"academic_impact":5}
        a=deterministic_score(facts,None)
        b=deterministic_score(facts,None)
        self.assertEqual(a,b)
        self.assertEqual(a[1],"CRITICAL")
    def test_deadline_increases_score(self):
        import datetime
        from django.utils import timezone
        facts={"urgency":1,"consequence":1,"academic_impact":1}
        near=deterministic_score(facts,timezone.now()+datetime.timedelta(hours=1))[0]
        far=deterministic_score(facts,timezone.now()+datetime.timedelta(days=20))[0]
        self.assertGreater(near,far)
    def test_emergency_context_patterns(self):
        self.assertTrue(emergency_signal("My friend is unconscious and not responding"))
        self.assertTrue(emergency_signal("ಉಸಿರಾಡಲು ಆಗುತ್ತಿಲ್ಲ"))
        self.assertFalse(emergency_signal("I need help with my assignment"))

class RequestApiTests(TestCase):
    def setUp(self):
        self.student=User.objects.create_user(username="student1",password="x",role="STUDENT",department="CSE")
        self.faculty=User.objects.create_user(username="faculty1",password="x",role="FACULTY",department="CSE")
        self.client=APIClient()
        self.client.force_authenticate(self.student)
    def test_submit_is_persisted_even_without_ai_key(self):
        res=self.client.post("/api/requests/",{"message":"Need help with assignment","faculty":self.faculty.id},format="json",HTTP_IDEMPOTENCY_KEY="once")
        self.assertEqual(res.status_code,201)
        self.assertEqual(StudentRequest.objects.count(),1)
    def test_idempotent_replay(self):
        data={"message":"Need help with assignment","faculty":self.faculty.id}
        a=self.client.post("/api/requests/",data,format="json",HTTP_IDEMPOTENCY_KEY="same")
        b=self.client.post("/api/requests/",data,format="json",HTTP_IDEMPOTENCY_KEY="same")
        self.assertEqual(StudentRequest.objects.count(),1)
        self.assertEqual(b.status_code,200)
    def test_emergency_response_contains_112(self):
        res=self.client.post("/api/requests/",{"message":"My friend is unconscious and not responding","faculty":self.faculty.id},format="json")
        self.assertEqual(res.status_code,201)
        self.assertEqual(res.data["emergency_number"],"112")
        self.assertEqual(res.data["request"]["priority"],"CRITICAL")
    def test_student_cannot_read_another_request(self):
        r=StudentRequest.objects.create(student=self.student,faculty=self.faculty,original_message="x")
        other=User.objects.create_user(username="other",password="x",role="STUDENT")
        self.client.force_authenticate(other)
        self.assertEqual(self.client.get(f"/api/requests/{r.id}/").status_code,404)
    def test_equal_priority_order_uses_server_time_then_database_id(self):
        from django.utils import timezone
        now=timezone.now()
        a=StudentRequest.objects.create(student=self.student,faculty=self.faculty,original_message="A",created_at=now,score=40)
        b=StudentRequest.objects.create(student=self.student,faculty=self.faculty,original_message="B",created_at=now,score=40)
        ordered=list(StudentRequest.objects.filter(pk__in=[a.pk,b.pk]).order_by("-score","created_at","id"))
        self.assertEqual([x.id for x in ordered],[a.id,b.id])
    def test_faculty_override_requires_reason(self):
        r=StudentRequest.objects.create(student=self.student,faculty=self.faculty,original_message="x")
        self.client.force_authenticate(self.faculty)
        res=self.client.patch(f"/api/requests/{r.id}/",{"action":"review","priority":"HIGH"},format="json")
        self.assertEqual(res.status_code,400)
        res=self.client.patch(f"/api/requests/{r.id}/",{"action":"review","priority":"HIGH","reason":"Verified imminent submission deadline"},format="json")
        self.assertEqual(res.status_code,200)
        r.refresh_from_db()
        self.assertEqual(r.override_priority,"HIGH")
