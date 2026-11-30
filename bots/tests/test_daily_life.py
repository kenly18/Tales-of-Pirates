import statistics
import sys
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

from topbots.daily_life import (MAX_SESSION, MIN_SESSION, PlaySchedule, Session,  # noqa: E402
                                member_session, party_plan)

DAYS = [date(2026, 11, 30) + timedelta(days=i) for i in range(120)]


class PlayScheduleTests(unittest.TestCase):
    def test_evening_players_also_play_on_weekends(self):
        # Review fix: the first version never let an "evening" player play on a weekend.
        schedule = PlaySchedule(profile="evening", seed="Ayla")
        weekend_days = [d for d in DAYS if d.weekday() >= 5 and schedule.sessions_on(d)]
        self.assertGreater(len(weekend_days), 10)

    def test_start_times_and_days_off_vary_from_day_to_day(self):
        schedule = PlaySchedule(profile="evening", seed="Ayla")
        weekday_starts = [s.start.hour * 60 + s.start.minute
                          for d in DAYS if d.weekday() < 5 for s in schedule.sessions_on(d)[:1]]
        self.assertGreater(statistics.pstdev(weekday_starts), 30)      # not 18:00 sharp every day
        self.assertTrue(all(17 * 60 + 30 <= m <= 20 * 60 + 30 for m in weekday_starts))
        days_off = [d for d in DAYS if d.weekday() < 5 and not schedule.sessions_on(d)]
        self.assertTrue(days_off)

    def test_a_given_day_is_reproducible(self):
        a = PlaySchedule(profile="evening", seed="Ayla")
        b = PlaySchedule(profile="evening", seed="Ayla")
        self.assertEqual(a.sessions_on(DAYS[3]), b.sessions_on(DAYS[3]))

    def test_session_lengths_are_long_tailed_and_bounded(self):
        schedule = PlaySchedule(profile="weekend", seed="Brin")
        lengths = [s.minutes for d in DAYS for s in schedule.sessions_on(d)]
        self.assertTrue(all(MIN_SESSION.total_seconds() / 60 <= m <= MAX_SESSION.total_seconds() / 60
                            for m in lengths))
        self.assertLess(min(lengths), 45)                               # some quick check-ins
        self.assertGreater(max(lengths), 240)                           # and some long nights
        self.assertGreater(statistics.mean(lengths), statistics.median(lengths))   # right tail

    def test_night_owl_sessions_cross_midnight(self):
        schedule = PlaySchedule(profile="night_owl", seed="Cato")
        def after_midnight(s):
            return datetime.combine(s.end.date(), datetime.min.time()) + timedelta(minutes=1)
        late = next(s for d in DAYS for s in schedule.sessions_on(d)
                    if s.start.date() < s.end.date() and s.contains(after_midnight(s)))
        self.assertTrue(schedule.active_at(after_midnight(late)))

    def test_next_session_finds_the_coming_session(self):
        schedule = PlaySchedule(profile="evening", seed="Ayla")
        monday_noon = datetime(2026, 11, 30, 12, 0)
        nxt = schedule.next_session(monday_noon)
        self.assertIsNotNone(nxt)
        self.assertGreater(nxt.start, monday_noon)
        self.assertTrue(schedule.active_at(nxt.start + timedelta(minutes=1)))

    def test_always_on_is_owner_pinned(self):
        schedule = PlaySchedule(profile="evening", always_on=True)
        self.assertTrue(schedule.active_at(datetime(2026, 11, 30, 2, 0)))

    def test_afk_break_is_bounded(self):
        self.assertEqual(PlaySchedule(profile="evening").afk_bounds(), (300, 1200))


class PartyPlanTests(unittest.TestCase):
    def test_members_join_late_leave_no_later_and_sometimes_skip(self):
        lead = Session(datetime(2026, 11, 30, 19, 0), datetime(2026, 11, 30, 22, 0))
        joins, skips = [], 0
        for night in range(200):
            shifted = Session(lead.start + timedelta(days=night), lead.end + timedelta(days=night))
            mine = member_session(shifted, "Brin", "Ayla")
            if mine is None:
                skips += 1
                continue
            self.assertGreaterEqual(mine.start, shifted.start)
            self.assertLessEqual(mine.end, shifted.end)
            joins.append((mine.start - shifted.start).total_seconds())
        self.assertGreater(skips, 0)
        self.assertGreater(statistics.pstdev(joins), 300)               # staggered, not in sync

    def test_nobody_plays_without_the_leader(self):
        schedule = PlaySchedule(profile="evening", seed="Ayla")
        day = next(d for d in DAYS if schedule.sessions_on(d))
        lead = schedule.sessions_on(day)[0]
        before = lead.start - timedelta(minutes=5)
        if not schedule.active_at(before):
            plan = party_plan(schedule, "Ayla", ["Ayla", "Brin"], before)
            self.assertEqual(plan, {"Ayla": None, "Brin": None})
        inside = lead.start + timedelta(seconds=1)
        self.assertEqual(party_plan(schedule, "Ayla", ["Ayla", "Brin"], inside)["Ayla"], lead)


if __name__ == "__main__":
    unittest.main()
