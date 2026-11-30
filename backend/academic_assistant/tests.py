import os
from unittest.mock import patch
from django.test import SimpleTestCase
from .services import generate

class AcademicAssistantServiceTests(SimpleTestCase):
    @patch.dict(os.environ, {"OPENAI_API_KEY": ""})
    def test_each_generation_task_has_local_fallback(self):
        common = {"subject": "DBMS", "topic": "Normalisation"}
        tasks = ("lesson_plan", "assignment", "question_paper", "quiz")
        for task in tasks:
            with self.subTest(task=task):
                output, provider, _ = generate(task, common)
                self.assertEqual(provider, "RULES")
                self.assertIn("Normalisation", output)

    @patch.dict(os.environ, {"OPENAI_API_KEY": ""})
    def test_notes_summary_uses_supplied_source(self):
        source = ("Database normalisation organises relational tables. "
                  "It reduces redundancy and improves data integrity. "
                  "First normal form requires atomic values.")
        output, provider, _ = generate("summarize", {"subject": "DBMS", "topic": "Normalisation", "source_text": source})
        self.assertEqual(provider, "RULES")
        self.assertIn("normalisation", output.lower())

    def test_summary_requires_source_material(self):
        with self.assertRaises(ValueError):
            generate("summarize", {"subject": "DBMS", "topic": "Normalisation"})
