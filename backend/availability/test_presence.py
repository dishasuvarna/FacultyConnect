"""Presence rules (phone-free classes and exams). Pure Python, no database.

    python -m unittest availability.test_presence      (from the backend/ folder)
"""
import unittest
from datetime import datetime, timedelta, timezone

from availability import presence as p

T = datetime(2026, 12, 1, 11, 0, tzinfo=timezone.utc)


def at(m):
    return T + timedelta(minutes=m)


CLASS = (at(-30), at(30), 'CLASS', 'DBMS')            # 10:30-11:30
EXAM = (at(-30), at(90), 'EXAM', 'Invigilation')
WINDOW = (at(-60), at(120), 'Mid-term exams')


def res(now=T, consented=True, manual='OFFLINE', ping=None, inside=True, blocks=(), windows=()):
    return p.resolve(now, consented, manual, ping, inside, list(blocks), list(windows))


class Rules(unittest.TestCase):
    def test_not_opted_in_keeps_manual_status(self):
        r = res(consented=False, manual='AVAILABLE', blocks=[CLASS], ping=at(-1))
        self.assertEqual((r['state'], r['effective_status']), (p.NOT_SHARING, 'AVAILABLE'))

    def test_class_overrides_gps_and_silence_is_fine(self):
        r = res(blocks=[CLASS], ping=None, manual='OFFLINE')
        self.assertEqual((r['state'], r['effective_status']), (p.NO_PHONE_ZONE, 'IN_CLASS'))

    def test_class_overrides_even_an_outside_ping(self):
        r = res(blocks=[CLASS], ping=at(-1), inside=False)
        self.assertEqual(r['effective_status'], 'IN_CLASS')

    def test_exam_window_is_busy_not_offline(self):
        r = res(windows=[WINDOW], ping=at(-40), inside=True, manual='AVAILABLE')
        self.assertEqual((r['state'], r['effective_status']), (p.NO_PHONE_ZONE, 'BUSY'))
        self.assertIn('Mid-term exams', r['reason'])

    def test_exam_duty_entry(self):
        self.assertEqual(res(blocks=[EXAM])['effective_status'], 'BUSY')

    def test_window_beats_class(self):
        self.assertEqual(res(blocks=[CLASS], windows=[WINDOW])['effective_status'], 'BUSY')

    def test_carry_forward_after_class_with_no_ping(self):
        done = (at(-60), at(-5), 'CLASS', '')
        r = res(blocks=[done], ping=at(-90), manual='OFFLINE')
        self.assertEqual((r['state'], r['effective_status'], r['confidence']),
                         (p.ON_CAMPUS, 'AVAILABLE', 'LOW'))

    def test_carry_forward_expires(self):
        done = (at(-90), at(-30), 'CLASS', '')
        self.assertEqual(res(blocks=[done], ping=None)['state'], p.UNKNOWN)

    def test_fresh_ping_after_class_takes_over(self):
        done = (at(-60), at(-5), 'CLASS', '')
        r = res(blocks=[done], ping=at(-1), inside=False)
        self.assertEqual(r['state'], p.OFF_CAMPUS)

    def test_fresh_inside(self):
        r = res(ping=at(-3), inside=True, manual='OFFLINE')
        self.assertEqual((r['state'], r['effective_status']), (p.ON_CAMPUS, 'AVAILABLE'))

    def test_fresh_outside(self):
        r = res(ping=at(-3), inside=False, manual='AVAILABLE')
        self.assertEqual((r['state'], r['effective_status']), (p.OFF_CAMPUS, 'OFFLINE'))

    def test_on_campus_never_overrides_explicit_busy(self):
        self.assertEqual(res(ping=at(-1), manual='BUSY')['effective_status'], 'BUSY')

    def test_silence_never_turns_into_offline(self):
        r = res(ping=at(-120), manual='AVAILABLE')
        self.assertEqual((r['state'], r['effective_status']), (p.UNKNOWN, 'AVAILABLE'))

    def test_stale_ping_is_unknown(self):
        self.assertEqual(res(ping=at(-16))['state'], p.UNKNOWN)

    def test_phone_expected_silent(self):
        self.assertTrue(p.phone_expected_silent(T, [CLASS], []))
        self.assertTrue(p.phone_expected_silent(T, [], [WINDOW]))
        self.assertFalse(p.phone_expected_silent(at(200), [CLASS], [WINDOW]))


class Geo(unittest.TestCase):
    def test_distance(self):
        self.assertAlmostEqual(p.distance_m(12.0, 77.0, 12.0, 77.0), 0, places=3)
        self.assertAlmostEqual(p.distance_m(12.0, 77.0, 12.001, 77.0), 111.2, delta=1)

    def test_inside_any(self):
        zones = [(12.0, 77.0, 200)]
        self.assertTrue(p.inside_any(12.001, 77.0, zones))
        self.assertFalse(p.inside_any(12.01, 77.0, zones))
        self.assertFalse(p.inside_any(12.0, 77.0, []))


if __name__ == '__main__':
    unittest.main()
