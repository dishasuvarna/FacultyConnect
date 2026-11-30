from django.test import TestCase
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from .models import StudentRequest
from .services import deterministic_score, emergency_signal

User=get_user_model()

class PriorityTests(TestCase):
    def test_deterministic_priority(self):
        facts={"urgency":5,"immediacy":5,"consequence":5,"academic_impact":5,"distress":5}
        a=deterministic_score(facts,None)
        b=deterministic_score(facts,None)
        self.assertEqual(a,b)
        self.assertEqual(a[1],"CRITICAL")
        self.assertEqual(a[0],100)

    def test_priority_score_bands_have_clear_floor_values(self):
        from .services import deterministic_score
        self.assertEqual(deterministic_score({"urgency":0}, None)[1], "LOW")
        self.assertEqual(deterministic_score({"urgency":4,"consequence":4}, None)[1], "MEDIUM")
        self.assertEqual(deterministic_score({"urgency":5,"immediacy":5,"consequence":4,"academic_impact":2}, None)[1], "HIGH")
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

    def test_repeated_declined_same_reason_increases_priority_context(self):
        from .services import process_request
        old = StudentRequest.objects.create(
            student=self.student, faculty=self.faculty,
            original_message="The portal is blocked and I cannot submit my exam registration",
            status="DECLINED",
        )
        current = StudentRequest.objects.create(
            student=self.student, faculty=self.faculty,
            original_message="I cannot submit my exam registration because the portal is blocked",
        )
        current, _ = process_request(current, allow_ai=False)
        self.assertGreaterEqual(current.recurrence_count, 1)
        self.assertGreaterEqual(current.previous_declines, 1)
        self.assertGreater(current.recurrence_bonus, 0)

    def test_simultaneous_student_requests_remain_independent_records(self):
        created = []
        for index in range(5):
            response = self.client.post(
                "/api/requests/",
                {"message": f"Please review my project report number {index}", "faculty": self.faculty.id},
                format="json",
                HTTP_IDEMPOTENCY_KEY=f"simultaneous-{index}",
            )
            self.assertEqual(response.status_code, 201)
            created.append(response.data["request"]["id"])
        self.assertEqual(len(set(created)), 5)
        self.assertEqual(StudentRequest.objects.filter(student=self.student).count(), 5)

    def test_offline_similar_reports_share_issue_group(self):
        from .services import process_request
        first = StudentRequest.objects.create(
            student=self.student, faculty=self.faculty,
            original_message="The exam registration portal is blocked and I cannot submit the form",
        )
        second_student = User.objects.create_user(
            username="student2", password="x", role="STUDENT", department="CSE"
        )
        second = StudentRequest.objects.create(
            student=second_student, faculty=self.faculty,
            original_message="I cannot submit the exam registration form because the portal is blocked",
        )
        first, _ = process_request(first, allow_ai=False)
        second, _ = process_request(second, allow_ai=False)
        self.assertIsNotNone(first.group_id)
        self.assertEqual(first.group_id, second.group_id)

    def test_faculty_list_respects_manual_priority_override(self):
        low = StudentRequest.objects.create(
            student=self.student, faculty=self.faculty, original_message="Routine question",
            priority="LOW", score=20,
        )
        medium = StudentRequest.objects.create(
            student=self.student, faculty=self.faculty, original_message="Assessment issue",
            priority="MEDIUM", score=55,
        )
        low.override_priority = "HIGH"
        low.save(update_fields=["override_priority"])
        self.client.force_authenticate(self.faculty)
        response = self.client.get("/api/requests/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data[0]["id"], low.id)


from django.test import SimpleTestCase


class OfflineAnalysisTests(SimpleTestCase):
    def test_calm_wording_lowers_urgency(self):
        from .services import _fallback_extract
        calm = _fallback_extract("Could you explain the exam pattern whenever you are free, no rush")
        urgent = _fallback_extract("Exam tomorrow and my hall ticket is not available on the portal")
        self.assertLessEqual(calm["urgency"], 2)
        self.assertEqual(calm["immediacy"], 0)
        self.assertGreaterEqual(urgent["urgency"], 5)
        self.assertEqual(urgent["category"], "URGENT_ACADEMIC")

    def test_fallback_reports_verifiable_evidence(self):
        from .services import _fallback_extract
        text = "Exam tomorrow and my hall ticket is not available on the portal"
        facts = _fallback_extract(text)
        self.assertTrue(facts["evidence"])
        for phrase in facts["evidence"]:
            self.assertIn(phrase.lower(), text.lower())

    def test_word_boundaries_avoid_false_matches(self):
        from .services import _fallback_extract
        facts = _fallback_extract("Please share an example of a good report")
        self.assertEqual(facts["evidence"], [])

    def test_relative_deadline_inference(self):
        from django.utils import timezone
        from .services import _infer_deadline
        now = timezone.now()
        self.assertGreater(_infer_deadline("submission is tomorrow", now), now)
        self.assertAlmostEqual((_infer_deadline("in 3 hours", now) - now).total_seconds(), 3 * 3600, delta=5)
        self.assertIsNone(_infer_deadline("sometime later", now))

    def test_model_evidence_must_appear_in_message(self):
        from .services import verify_extraction
        text = "My exam registration portal is blocked"
        good = {"urgency": 4, "immediacy": 3, "consequence": 4, "academic_impact": 3,
                "confidence": 0.8, "evidence": ["Portal is BLOCKED"]}
        self.assertEqual(verify_extraction(good, text)["evidence"], ["Portal is BLOCKED"])
        bad = dict(good, evidence=["student threatened to quit"])
        with self.assertRaises(ValueError):
            verify_extraction(bad, text)

    def test_expertise_matching_uses_stems_and_ignores_generic_words(self):
        from .services import _expertise_stems
        self.assertTrue(_expertise_stems("doubt in sorting algorithms") & _expertise_stems("Algorithm design"))
        self.assertFalse(_expertise_stems("I have a doubt in the assignment") & _expertise_stems("assignment exam"))
