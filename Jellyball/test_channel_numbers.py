"""CHANNEL_NUMBERS: stable tvg-chno per channel group, so clients sorting by
number keep Czech & Slovak, UK, 24/7, motorsport and team channels in blocks."""

import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import channel_numbers
import epg
import state
from state import new_channel_state


def _special(key, name):
    return new_channel_state(name=name, catalog_key=f"special:{key}", category="special", always_live=True)


CHANNELS = {
    "special_czsk_ct_sport": _special("czsk_ct_sport", "ČT sport"),
    "special_czsk_sport1": _special("czsk_sport1", "Sport1"),
    "special_uk_sky_sports_main_event": _special("uk_sky_sports_main_event", "Sky Sports Main Event"),
    "special_espn": _special("espn", "ESPN"),
    "series_f1": new_channel_state(name="Formula 1", category="f1", catalog_key="series:f1"),
    "nba_mia": new_channel_state(name="Miami Heat", category="nba"),
    "nba_den": new_channel_state(name="Denver Nuggets", category="nba"),
    "ucl_86": new_channel_state(name="Real Madrid (Champions League)", category="ucl"),
    "custom_x": new_channel_state(name="My Stream", category="custom"),
    "multiview_auto": {"name": "Multi-View", "type": "multiview"},
}


class NumberTests(unittest.TestCase):
    def test_groups_get_their_blocks(self):
        numbers = channel_numbers.channel_numbers(CHANNELS)
        self.assertEqual(numbers["multiview_auto"], "1")
        self.assertEqual(numbers["special_czsk_ct_sport"], "101")
        self.assertEqual(numbers["special_czsk_sport1"], "102")
        self.assertEqual(numbers["special_uk_sky_sports_main_event"], "201")
        self.assertTrue(300 < int(numbers["special_espn"]) < 400)
        self.assertEqual(numbers["series_f1"], "401")
        self.assertEqual(int(numbers["custom_x"]), 9001)
        nba = sorted((int(numbers["nba_den"]), int(numbers["nba_mia"])))
        self.assertEqual(nba[1] - nba[0], 1)  # by name within the league block
        self.assertLess(int(numbers["nba_den"]), int(numbers["nba_mia"]))
        self.assertGreaterEqual(min(nba), 500)
        self.assertNotEqual(int(numbers["ucl_86"]) // 100, min(nba) // 100)  # its own league block
        self.assertEqual(len(set(numbers.values())), len(numbers))

    def test_a_channel_keeps_its_number_when_others_come_and_go(self):
        everything = channel_numbers.channel_numbers(CHANNELS)
        fewer = {k: v for k, v in CHANNELS.items() if k not in ("special_czsk_sport1", "special_espn", "series_f1")}
        self.assertEqual({k: v for k, v in everything.items() if k in fewer}, channel_numbers.channel_numbers(fewer))


class PlaylistTests(unittest.TestCase):
    def _m3u(self, enabled):
        request = SimpleNamespace(headers={"host": "jellyball:8000"}, url=SimpleNamespace(scheme="http"))
        with patch.dict(state.stream_state, {"special_czsk_ct_sport": CHANNELS["special_czsk_ct_sport"]}, clear=True), \
                patch.object(channel_numbers, "ENABLED", enabled), \
                patch.object(epg, "_channel_listed", return_value=True):
            response = asyncio.run(epg.generate_m3u(request))
        return response if isinstance(response, str) else response.body.decode()

    def test_the_playlist_carries_tvg_chno_only_when_enabled(self):
        self.assertIn('tvg-chno="101"', self._m3u(True))
        self.assertNotIn("tvg-chno", self._m3u(False))


if __name__ == "__main__":
    unittest.main()
