"""Suggested booking length. Pure Python: runs without a database.

    python -m unittest appointments.test_duration_hint      (from the backend/ folder)
"""
import unittest

from appointments.duration_hint import suggest_minutes


class Hint(unittest.TestCase):
    def test_default_without_history(self):
        self.assertEqual(suggest_minutes(14, 0, 'doubt in assignment')['minutes'], 15)

    def test_history_ignored_until_enough_samples(self):
        self.assertEqual(suggest_minutes(30, 2, '')['minutes'], 15)

    def test_uses_faculty_average_rounded_up_to_5(self):
        r = suggest_minutes(22.1, 10, '')
        self.assertEqual(r['minutes'], 25)
        self.assertTrue(r['basis'])

    def test_long_topic_adds_time(self):
        self.assertEqual(suggest_minutes(14, 0, 'Need to review my project report')['minutes'], 30)

    def test_clipped_to_maximum(self):
        self.assertEqual(suggest_minutes(58, 20, 'thesis viva')['minutes'], 60)

    def test_always_multiple_of_five(self):
        for avg in (10, 17.3, 31, 44.9):
            self.assertEqual(suggest_minutes(avg, 9, 'project')['minutes'] % 5, 0)


if __name__ == '__main__':
    unittest.main()
