"""Consultations that run past their booked time. Pure Python: runs without a database.

    python -m unittest appointments.test_overrun      (from the backend/ folder)
"""
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace as NS

from appointments import overrun
from appointments.planner import plan

T0 = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)


def t(m):
    return T0 + timedelta(minutes=m)


def appt(pk, start, duration=15, status='APPROVED', started=None, checked_in=None):
    a = NS(pk=pk, requested_time=t(start), duration_minutes=duration, status=status,
           started_at=t(started) if started is not None else None,
           checked_in_at=t(checked_in) if checked_in is not None else None)
    a.end_time = a.requested_time + timedelta(minutes=duration)
    return a


class BusyEnd(unittest.TestCase):
    def test_on_time_consultation_ends_at_booked_end(self):
        s = appt(1, 0, status='SERVING', started=0)
        self.assertEqual(overrun.busy_end(s, t(10)), t(15))

    def test_overrunning_consultation_keeps_blocking_ahead_of_now(self):
        s = appt(1, 0, status='SERVING', started=0)
        self.assertEqual(overrun.busy_end(s, t(25)), t(25 + overrun.OVERRUN_BUFFER_MINUTES))
        self.assertEqual(overrun.overrun_minutes(s, t(25)), 10)

    def test_late_start_is_measured_from_real_start(self):
        s = appt(1, 0, status='SERVING', started=10)   # booked 10:00, really began 10:10
        self.assertEqual(overrun.busy_end(s, t(20)), t(25))
        self.assertEqual(overrun.overrun_minutes(s, t(20)), 0)

    def test_waiting_appointments_use_booked_end(self):
        self.assertEqual(overrun.busy_end(appt(2, 15), t(100)), t(30))


class Delays(unittest.TestCase):
    def test_no_overrun_no_delay(self):
        serving = appt(1, 0, status='SERVING', started=0)
        res = overrun.project_delays(serving, [appt(2, 15), appt(3, 30)], t(10))
        self.assertEqual(res[2], (t(15), 0))
        self.assertEqual(res[3], (t(30), 0))

    def test_overrun_pushes_next_and_cascades(self):
        serving = appt(1, 0, status='SERVING', started=0)
        res = overrun.project_delays(serving, [appt(2, 15), appt(3, 30), appt(4, 60)], t(25))
        self.assertEqual(res[2], (t(30), 15))     # free at now+5 = 10:30
        self.assertEqual(res[3], (t(45), 15))     # pushed by #2's 15 minutes
        self.assertEqual(res[4], (t(60), 0))      # gap in the day absorbs it

    def test_extension_is_reflected(self):
        serving = appt(1, 0, duration=15, status='SERVING', started=0)
        serving.duration_minutes += 20
        res = overrun.project_delays(serving, [appt(2, 15)], t(10))
        self.assertEqual(res[2], (t(35), 20))

    def test_nothing_serving(self):
        self.assertEqual(overrun.project_delays(None, [appt(2, 15)], t(0))[2], (t(15), 0))


class Notify(unittest.TestCase):
    def test_small_delay_ignored(self):
        self.assertFalse(overrun.should_notify(3, 0))

    def test_first_notification(self):
        self.assertTrue(overrun.should_notify(5, 0))

    def test_only_again_when_it_grew(self):
        self.assertFalse(overrun.should_notify(8, 5))
        self.assertTrue(overrun.should_notify(10, 5))

    def test_on_time_never_notifies(self):
        self.assertFalse(overrun.should_notify(0, 10))


class Extension(unittest.TestCase):
    def test_valid(self):
        self.assertIsNone(overrun.validate_extension(appt(1, 0, status='SERVING'), 10))

    def test_any_length_is_allowed_no_steps_no_cap(self):
        s = appt(1, 0, status='SERVING')
        for m in (1, 7, 45, 90, 240):
            self.assertIsNone(overrun.validate_extension(s, m), m)
        s.duration_minutes = 300
        self.assertIsNone(overrun.validate_extension(s, 120))

    def test_only_serving(self):
        self.assertIsNotNone(overrun.validate_extension(appt(1, 0), 10))

    def test_must_be_positive(self):
        s = appt(1, 0, status='SERVING')
        for m in (0, -5):
            self.assertIsNotNone(overrun.validate_extension(s, m), m)


class Grace(unittest.TestCase):
    def test_not_expired_inside_grace(self):
        self.assertFalse(overrun.grace_expired(appt(2, 0), t(overrun.GRACE_MINUTES)))

    def test_expired_when_not_checked_in(self):
        self.assertTrue(overrun.grace_expired(appt(2, 0), t(overrun.GRACE_MINUTES + 1)))

    def test_checked_in_never_expires(self):
        self.assertFalse(overrun.grace_expired(appt(2, 0, checked_in=-5), t(60)))

    def test_only_approved(self):
        self.assertFalse(overrun.grace_expired(appt(2, 0, status='SERVING'), t(60)))

    def test_absent_student_does_not_hold_up_the_next(self):
        serving = appt(1, 0, status='SERVING', started=0)
        # #2 booked 10:15 never showed up; #3 is booked 10:30. Serving ends 10:15.
        res = overrun.project_delays(serving, [appt(2, 15), appt(3, 30)], t(40))
        self.assertEqual(res[2][1], 0)                       # absent: no delay, no chain
        self.assertEqual(res[3], (t(45), 15))               # serving overran: free at now+5

    def test_absent_student_is_skipped_in_chain(self):
        serving = appt(1, 0, status='SERVING', started=0)
        res = overrun.project_delays(serving, [appt(2, 15), appt(3, 20, checked_in=0)], t(30))
        self.assertEqual(res[3][0], t(35))                  # right after serving, not after #2


class MinutesLeft(unittest.TestCase):
    def test_counts_down(self):
        s = appt(1, 0, status='SERVING', started=0)
        self.assertEqual(overrun.minutes_left(s, t(10)), 5)
        self.assertEqual(overrun.minutes_left(s, t(13) + timedelta(seconds=30)), 2)

    def test_negative_when_over(self):
        s = appt(1, 0, status='SERVING', started=0)
        self.assertEqual(overrun.minutes_left(s, t(20)), -5)

    def test_none_when_not_serving(self):
        self.assertIsNone(overrun.minutes_left(appt(1, 0), t(10)))


class Clash(unittest.TestCase):
    def test_no_clash(self):
        self.assertIsNone(overrun.clash_warning(t(30), t(60), 'DBMS'))
        self.assertIsNone(overrun.clash_warning(t(30), None))

    def test_clash_message(self):
        msg = overrun.clash_warning(t(75), t(60), 'DBMS lecture')
        self.assertIn('15 min', msg)
        self.assertIn('DBMS lecture', msg)

    def test_cannot_be_seen(self):
        a = appt(2, 40, 15)       # booked 10:40-10:55, block at 11:00
        b = appt(3, 70, 15)       # after the block: not affected
        proj = {2: (t(50), 10), 3: (t(70), 0)}
        out = overrun.cannot_be_seen_before(proj, [a, b], t(60))
        self.assertEqual([x.pk for x in out], [2])

    def test_rebook_threshold(self):
        self.assertFalse(overrun.rebook_suggested(overrun.REBOOK_SUGGEST_MINUTES - 1))
        self.assertTrue(overrun.rebook_suggested(overrun.REBOOK_SUGGEST_MINUTES))


class PlannerDisplacesCollidingChosen(unittest.TestCase):
    def test_chosen_slot_inside_overrun_moves_to_next_free(self):
        chosen = NS(pk=9, student_id=9, time_mode='CHOSEN', requested_time=t(30),
                    duration_minutes=15, created_at=t(-60), deadline=None, is_emergency=False,
                    priority_score=40, faculty_priority_override='', skip_count=0, id=9)
        fixed = [(t(0), t(40))]  # consultation extended until 10:40

        def finder(busy, a, not_before):
            start = max(not_before, t(0))
            while any(s < start + timedelta(minutes=15) and e > start for s, e in busy):
                start += timedelta(minutes=5)
            return start

        placed = plan([chosen], fixed, finder, t(0))
        self.assertEqual(placed[9], t(40))

    def test_chosen_slot_not_colliding_is_untouched(self):
        chosen = NS(pk=9, student_id=9, time_mode='CHOSEN', requested_time=t(60),
                    duration_minutes=15, created_at=t(-60), deadline=None, is_emergency=False,
                    priority_score=40, faculty_priority_override='', skip_count=0, id=9)
        placed = plan([chosen], [(t(0), t(40))], lambda b, a, nb: t(999), t(0))
        self.assertEqual(placed[9], t(60))


if __name__ == '__main__':
    unittest.main()
