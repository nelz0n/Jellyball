"""External XMLTV guides (EXTERNAL_XMLTV_URLS) for always-live channels:
streamed parse of plain or gzip XMLTV keeping only the wanted channels inside
the guide window, caching, and TVGuide-shaped output the guide code uses."""

import asyncio
import gzip
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import epg
import external_epg

NOW = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
_PARSE = external_epg.parse_xmltv  # the real parser, for patches that pin "now"

XMLTV = b"""<?xml version="1.0" encoding="UTF-8"?>
<tv>
  <channel id="CT.sport.cz"><display-name>CT sport</display-name></channel>
  <channel id="Other.cz"><display-name>Other</display-name></channel>
  <programme start="20261221130000 +0100" stop="20261221150000 +0100" channel="CT.sport.cz">
    <title lang="cs">Biatlon: SP Hochfilzen</title><desc lang="cs">Stihaci zavod muzu</desc>
  </programme>
  <programme start="20261221090000 +0100" stop="20261221110000 +0100" channel="CT.sport.cz">
    <title>Rano</title>
  </programme>
  <programme start="20261201090000 +0100" stop="20261201110000 +0100" channel="CT.sport.cz">
    <title>Old</title>
  </programme>
  <programme start="20270201090000 +0100" stop="20270201110000 +0100" channel="CT.sport.cz">
    <title>Too far</title>
  </programme>
  <programme start="20261221130000 +0100" stop="20261221150000 +0100" channel="Other.cz">
    <title>Not wanted</title>
  </programme>
  <programme start="20261221150000" stop="20261221160000" channel="CT.sport.cz"><title>No zone</title></programme>
  <programme start="bad" stop="20261221160000 +0100" channel="CT.sport.cz"><title>Bad time</title></programme>
</tv>
"""


class ParseTests(unittest.TestCase):
    def test_keeps_wanted_channels_in_the_window_sorted(self):
        result = external_epg.parse_xmltv(XMLTV, frozenset({"CT.sport.cz"}), NOW)
        self.assertEqual(set(result), {"CT.sport.cz"})
        titles = [p["title"] for p in result["CT.sport.cz"]]
        # "Rano" ended over an hour before NOW, "Old"/"Too far" are outside the window.
        self.assertEqual(titles, ["Biatlon: SP Hochfilzen", "No zone"])
        biathlon = result["CT.sport.cz"][0]
        self.assertEqual(biathlon["startTime"], int(datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc).timestamp()))
        self.assertEqual(biathlon["description"], "Stihaci zavod muzu")
        self.assertEqual(result["CT.sport.cz"][1]["startTime"],
                         int(datetime(2026, 12, 21, 15, 0, tzinfo=timezone.utc).timestamp()))

    def test_gzip_is_read_like_plain(self):
        wanted = frozenset({"CT.sport.cz"})
        self.assertEqual(external_epg.parse_xmltv(gzip.compress(XMLTV), wanted, NOW),
                         external_epg.parse_xmltv(XMLTV, wanted, NOW))

    def test_nothing_wanted_nothing_kept(self):
        self.assertEqual(external_epg.parse_xmltv(XMLTV, frozenset({"Nope"}), NOW), {})


class ScheduleTests(unittest.TestCase):
    def setUp(self):
        external_epg._CACHE.update(schedules={}, wanted=frozenset(), loaded_at=0.0, attempt_at=0.0)
        self.addCleanup(external_epg._CACHE.update, schedules={}, wanted=frozenset(), loaded_at=0.0, attempt_at=0.0)

    def _run(self, wanted, urls=("https://epg.example/cz.xml.gz",), data=XMLTV):
        download = AsyncMock(return_value=gzip.compress(data) if data else None)
        with patch.object(external_epg, "EXTERNAL_XMLTV_URLS", list(urls)), \
                patch.object(external_epg, "_download", download), \
                patch.object(external_epg, "parse_xmltv", lambda d, w, now=None, icons=None: _PARSE(d, w, NOW, icons)), \
                patch.object(external_epg.LOGGER, "info"):
            return asyncio.run(external_epg.schedules_for(wanted)), download.await_count

    def test_off_without_urls_or_wanted_channels(self):
        self.assertEqual(self._run(["CT.sport.cz"], urls=())[0], {})
        self.assertEqual(self._run([""])[0], {})

    def test_loads_once_and_serves_from_cache(self):
        first, calls = self._run(["CT.sport.cz"])
        self.assertEqual(set(first), {"CT.sport.cz"})
        self.assertEqual(calls, 1)
        again, calls = self._run(["CT.sport.cz"])
        self.assertEqual((set(again), calls), ({"CT.sport.cz"}, 0))

    def test_a_new_channel_waits_for_the_retry_spacing(self):
        self._run(["CT.sport.cz"])
        _, calls = self._run(["CT.sport.cz", "Other.cz"])
        self.assertEqual(calls, 0)  # inside NEW_CHANNEL_RETRY_SECONDS
        external_epg._CACHE["attempt_at"] = 0.0
        result, calls = self._run(["CT.sport.cz", "Other.cz"])
        self.assertEqual((set(result), calls), ({"CT.sport.cz", "Other.cz"}, 1))

    def test_a_failed_download_keeps_the_last_guide(self):
        self._run(["CT.sport.cz"])
        external_epg._CACHE.update(loaded_at=0.0, attempt_at=0.0)
        result, calls = self._run(["CT.sport.cz"], data=None)
        self.assertEqual((set(result), calls), ({"CT.sport.cz"}, 1))


class GuideTests(unittest.TestCase):
    def test_an_always_live_channel_uses_the_external_programmes(self):
        programmes = external_epg.parse_xmltv(XMLTV, frozenset({"CT.sport.cz"}), NOW)
        data = {"name": "CT sport", "always_live": True, "category": "special", "tvg_id": "CT.sport.cz",
                "catalog_key": "special:czsk_ct_sport", "content_type": "channel"}
        with patch.object(epg, "_channel_is_off_season", return_value=False):
            blocks = epg._channel_programmes("special_czsk_ct_sport", data, NOW - timedelta(hours=1),
                                             NOW + timedelta(days=1), programmes)
        self.assertEqual([b["title"] for b in blocks], ["Biatlon: SP Hochfilzen", "No zone"])
        self.assertTrue(all(b["category"] == "Sports" for b in blocks))


if __name__ == "__main__":
    unittest.main()


ALIASED = b"""<?xml version="1.0" encoding="UTF-8"?>
<tv>
  <programme start="20261221130000 +0000" stop="20261221150000 +0000" channel="Sky.Sports.Main.Event.HD.ie">
    <title>Premier League: Arsenal v Liverpool</title>
  </programme>
  <programme start="20261221130000 +0000" stop="20261221150000 +0000" channel="Sky.Sports.Football.HD.ie">
    <title>From the Irish guide</title>
  </programme>
  <programme start="20261221130000 +0000" stop="20261221150000 +0000" channel="Sky.Sports.Football.HD.uk">
    <title>From the UK guide</title>
  </programme>
</tv>
"""


class AliasTests(unittest.TestCase):
    def setUp(self):
        external_epg._CACHE.update(schedules={}, wanted=frozenset(), loaded_at=0.0, attempt_at=0.0)
        self.addCleanup(external_epg._CACHE.update, schedules={}, wanted=frozenset(), loaded_at=0.0, attempt_at=0.0)

    def _run(self, wanted):
        with patch.object(external_epg, "EXTERNAL_XMLTV_URLS", ["https://epg.example/ie.xml.gz"]), \
                patch.object(external_epg, "_download", AsyncMock(return_value=ALIASED)), \
                patch.object(external_epg, "parse_xmltv", lambda d, w, now=None, icons=None: _PARSE(d, w, NOW, icons)), \
                patch.object(external_epg.LOGGER, "info"):
            return asyncio.run(external_epg.schedules_for(wanted))

    def test_uk_channels_take_the_guides_ids_for_the_same_feed(self):
        result = self._run(["SkySportsMainEvent.uk", "SkySportsFootball.uk", "TNTSports1.uk"])
        self.assertEqual(set(result), {"SkySportsMainEvent.uk", "SkySportsFootball.uk"})
        self.assertEqual(result["SkySportsMainEvent.uk"][0]["title"], "Premier League: Arsenal v Liverpool")
        # The UK guide's id comes before the Irish one.
        self.assertEqual(result["SkySportsFootball.uk"][0]["title"], "From the UK guide")

    def test_every_uk_sports_channel_has_aliases(self):
        from sports_catalog import OPTIONAL_SPECIAL_CHANNELS

        for channel in OPTIONAL_SPECIAL_CHANNELS:
            with self.subTest(channel=channel.tvg_id):
                self.assertTrue(external_epg.EPG_ALIASES.get(channel.tvg_id))
