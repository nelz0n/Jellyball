"""LISTING_DAY_START_HOUR: the "On game day" day can start in the morning, so a
night game (a US game at 01:30 in Europe) is listed the evening before instead
of from midnight. 0 (the default) keeps calendar days."""

import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import catalog
from catalog import xmltv_ts
from state import new_channel_state

UTC = timezone.utc


def _team(start):
    return new_channel_state(name="Chicago Bulls at Miami Heat", category="nba", schedule_status="scheduled",
                             start_time=xmltv_ts(start), stop_time=xmltv_ts(start + timedelta(hours=3)))


class DayStartTests(unittest.TestCase):
    GAME = datetime(2026, 12, 22, 0, 30, tzinfo=UTC)

    def _listed(self, now, hour):
        with patch.object(catalog, "LISTING_DAY_START_HOUR", hour), \
                patch.object(catalog, "_local_date", lambda m, h=hour: (m.astimezone(UTC) - timedelta(hours=h)).date()):
            return catalog._channel_has_game_today(_team(self.GAME), now)

    def test_calendar_days_by_default(self):
        self.assertFalse(self._listed(datetime(2026, 12, 21, 20, 0, tzinfo=UTC), 0))
        self.assertTrue(self._listed(datetime(2026, 12, 22, 0, 5, tzinfo=UTC), 0))

    def test_a_night_game_belongs_to_the_evening_before_with_a_six_oclock_day(self):
        self.assertTrue(self._listed(datetime(2026, 12, 21, 20, 0, tzinfo=UTC), 6))
        self.assertTrue(self._listed(datetime(2026, 12, 22, 2, 0, tzinfo=UTC), 6))   # during the game
        self.assertFalse(self._listed(datetime(2026, 12, 21, 5, 0, tzinfo=UTC), 6))  # still the day before

    def test_the_real_helper_shifts_by_the_hour(self):
        moment = datetime(2026, 12, 22, 3, 0, tzinfo=UTC)
        with patch.object(catalog, "LISTING_DAY_START_HOUR", 6):
            shifted = catalog._local_date(moment)
        with patch.object(catalog, "LISTING_DAY_START_HOUR", 0):
            plain = catalog._local_date(moment)
        self.assertEqual(plain - shifted, timedelta(days=1) if moment.astimezone().hour < 6 else timedelta(0))


if __name__ == "__main__":
    unittest.main()
