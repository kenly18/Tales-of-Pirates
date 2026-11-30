import sys
import unittest
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

from topbots.daily_life import PlaySchedule  # noqa: E402


class PlayScheduleTests(unittest.TestCase):
    def test_evening_profile_is_weekday_only_after_six(self):
        schedule = PlaySchedule(profile="evening", seed="Ayla")
        monday_evening = datetime(2026, 11, 30, 19, 0)
        monday_afternoon = datetime(2026, 11, 30, 14, 0)
        saturday_evening = datetime(2026, 12, 5, 19, 0)
        self.assertTrue(schedule.active_at(monday_evening))
        self.assertFalse(schedule.active_at(monday_afternoon))
        self.assertFalse(schedule.active_at(saturday_evening))

    def test_always_on_is_owner_pinned(self):
        schedule = PlaySchedule(profile="evening", always_on=True)
        self.assertTrue(schedule.active_at(datetime(2026, 11, 30, 2, 0)))

    def test_session_length_is_long_tailed_and_bounded(self):
        schedule = PlaySchedule(profile="evening", seed="Ayla")
        start = datetime(2026, 11, 30, 19, 0)
        for _ in range(20):
            begin, end = schedule.session_bounds(start)
            length = (end - begin).total_seconds()
            self.assertGreaterEqual(length, 90 * 60)
            self.assertLessEqual(length, 5 * 60 * 60)

    def test_afk_break_is_bounded(self):
        schedule = PlaySchedule(profile="evening")
        minimum, maximum = schedule.afk_bounds()
        self.assertEqual((minimum, maximum), (300, 1200))

    def test_weekend_profile_rejects_weekdays(self):
        schedule = PlaySchedule(profile="weekend")
        saturday = datetime(2026, 12, 5, 12, 0)
        monday = datetime(2026, 11, 30, 12, 0)
        self.assertTrue(schedule.active_at(saturday))
        self.assertFalse(schedule.active_at(monday))
