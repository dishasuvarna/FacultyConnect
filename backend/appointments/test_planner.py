"""Slot planner + priority rules. Pure Python: runs without a database.

    python -m unittest appointments.test_planner      (from the backend/ folder)
"""
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace as NS

from appointments.planner import plan
from appointments.priority import tier, waiting_key

T0 = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
DAY_END = T0.replace(hour=13)


def t(minutes):
    return T0 + timedelta(minutes=minutes)


def hhmm(d):
    return d.strftime('%H:%M')


def find_slot(busy, appointment, not_before):
    """Stub of slots.find_slot: a 09:00-13:00 day cut into 15 minute steps."""
    start = max(not_before, T0.replace(hour=9))
    while start < DAY_END:
        end = start + timedelta(minutes=appointment.duration_minutes)
        if not any(b_start < end and b_end > start for b_start, b_end in busy):
            return start
        start += timedelta(minutes=15)
    return None


_n = [0]


def appt(name, score=40, mode='AUTO', at=None, created=0, emergency=False, deadline=None,
         override='', skips=0, status='APPROVED'):
    _n[0] += 1
    return NS(
        pk=_n[0], id=_n[0], name=name, student_id=_n[0], time_mode=mode,
        requested_time=at or t(0), duration_minutes=15, created_at=t(created),
        deadline=deadline, is_emergency=emergency, priority_score=score,
        faculty_priority_override=override, skip_count=skips, status=status,
    )


def order(items, placed):
    return [a.name for a in sorted(items, key=lambda a: placed[a.pk])]


class PlannerTests(unittest.TestCase):
    def test_two_now_two_later_are_ordered_by_priority(self):
        a, b = appt('A high', 75), appt('B low', 20)
        c, d = appt('C medium', 50, created=5), appt('D high', 80, created=5)
        placed = plan([a, b, c, d], [], find_slot, t(15))
        self.assertEqual(order([a, b, c, d], placed), ['D high', 'A high', 'C medium', 'B low'])
        self.assertEqual(len({placed[x.pk] for x in (a, b, c, d)}), 4)  # nobody shares a slot

    def test_plan_is_stable_when_nothing_changed(self):
        items = [appt('A', 75), appt('B', 20), appt('C', 50, created=5)]
        self.assertEqual(plan(items, [], find_slot, t(15)), plan(items, [], find_slot, t(15)))

    def test_fixed_bookings_are_worked_around(self):
        a, b = appt('A', 60), appt('B', 30)
        placed = plan([a, b], [(t(15), t(45))], find_slot, t(15))
        self.assertEqual((hhmm(placed[a.pk]), hhmm(placed[b.pk])), ('10:45', '11:00'))

    def test_earlier_deadline_wins_a_tie(self):
        a = appt('later deadline', 50, deadline=t(600), created=0)
        b = appt('sooner deadline', 50, deadline=t(120), created=1)
        placed = plan([a, b], [], find_slot, t(15))
        self.assertEqual(order([a, b], placed), ['sooner deadline', 'later deadline'])

    def test_chosen_times_never_move_for_a_merely_higher_priority_request(self):
        chosen, urgent = appt('chosen', 20, mode='CHOSEN', at=t(15)), appt('urgent', 85, created=3)
        placed = plan([chosen, urgent], [], find_slot, t(15))
        self.assertEqual((hhmm(placed[chosen.pk]), hhmm(placed[urgent.pk])), ('10:15', '10:30'))

    def test_emergency_takes_the_earliest_slot_and_displaces_only_who_it_must(self):
        x = appt('X chosen', mode='CHOSEN', at=t(15))
        y = appt('Y chosen', mode='CHOSEN', at=t(30), created=1)
        e = appt('E emergency', 100, created=9, emergency=True)
        placed = plan([x, y, e], [], find_slot, t(15))
        self.assertEqual(hhmm(placed[e.pk]), '10:15')
        self.assertEqual(hhmm(placed[y.pk]), '10:30')   # untouched
        self.assertEqual(hhmm(placed[x.pk]), '10:45')   # next free slot after its own time

    def test_full_day_keeps_the_current_time(self):
        a = appt('A', at=t(120))
        placed = plan([a], [(T0.replace(hour=9), DAY_END)], find_slot, t(15))
        self.assertEqual(placed[a.pk], t(120))


class PriorityOrderTests(unittest.TestCase):
    def key(self, **kw):
        a = appt('x', **kw)
        a.requested_time = kw.get('at') or t(0)
        return waiting_key(a)

    def test_tiers(self):
        self.assertEqual(tier(appt('e', 10, emergency=True)), 0)
        self.assertEqual(tier(appt('h', 75)), 0)
        self.assertEqual(tier(appt('m', 55)), 1)
        self.assertEqual(tier(appt('l', 55, override='LOW')), 2)
        self.assertEqual(tier(appt('o', 10, override='HIGH')), 0)

    def test_normal_requests_are_served_in_slot_order_not_score_order(self):
        early_low = appt('early', 30, at=t(15), created=5)
        late_mid = appt('late', 60, at=t(60), created=0)   # booked first, later slot
        self.assertEqual(sorted([late_mid, early_low], key=waiting_key)[0].name, 'early')

    def test_urgent_jumps_ahead_of_earlier_slots(self):
        early = appt('early', 40, at=t(15))
        urgent = appt('urgent', 80, at=t(90), created=9)
        self.assertEqual(sorted([early, urgent], key=waiting_key)[0].name, 'urgent')

    def test_skipped_student_goes_behind_unskipped_in_same_tier(self):
        skipped = appt('skipped', 40, at=t(15), skips=1)
        other = appt('other', 40, at=t(60))
        self.assertEqual(sorted([skipped, other], key=waiting_key)[0].name, 'other')

    def test_faculty_low_override_waits_behind_everyone(self):
        low = appt('low', 50, at=t(15), override='LOW')
        normal = appt('normal', 20, at=t(90))
        self.assertEqual(sorted([low, normal], key=waiting_key)[0].name, 'normal')


if __name__ == '__main__':
    unittest.main()
