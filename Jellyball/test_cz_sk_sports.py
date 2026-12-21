"""Opt-in Czech & Slovak sports channels and the official Česká televize provider.

Each channel's terms take exactly its own IPTV listings (the names below are
copied from iptv-org's sports playlist, December 2026) and never another
country's channel of the same name; the ČT provider turns ČT's public live API
answer into one candidate and nothing else."""

import asyncio
import socket
import unittest
from unittest.mock import patch

import httpx

import catalog
import plugins
from leagues import CZ_SK_SPORTS_GROUP_KEY, OPTIONAL_GROUP_KEYS
from network_safety import clear_dns_cache
from scrapers import _channel_term_matches
from sports_catalog import CZ_SK_SPORTS_CHANNELS, OPTIONAL_SPECIAL_CHANNELS, OPTIONAL_SPECIAL_GROUPS, SPECIAL_CHANNELS
from test_optional_leagues import _entries

LISTINGS = [
    "Arena Sport 1", "Arena Sport 1 Premium", "Arena Sport 2", "Arena Sport Premium M1", "CT Sport (720p)",
    "Canal+ Foot", "Canal+ Sport 2 SK", "Canal+ Sport 3 SK", "Canal+ Sport 4 SK", "Canal+ Sport 5 SK",
    "Canal+ Sport 6 SK", "Canal+ Sport 7 SK", "Canal+ Sport 8 SK", "Canal+ Sport SK", "Digi Sport 2 (1080i)",
    "Eurosport 1 Czechia", "Eurosport 1 Germany", "Eurosport 2 Czechia", "Eurosport 2 Polska (1080p)",
    "Golf Channel (Czech Republic)", "Golf Channel (United States) (576p)", "Max Sport 2 (720p)",
    "Prima Sport 1 (576p)", "Prima Sport Czechia", "Sport (Slovakia) (1080p)", "Sport 1 (Hungary)",
    "Sport 1 (Slovakia)", "Sport 2 (Hungary)", "Sport 2 (Slovakia)", "Sport1 (Czech Republic)",
    "Sport1 (Czech Republic) HD", "Sport1 (Germany) (540p)", "Sport2", "Sport2 HD", "Sporty TV",
    "Sky Sports Football", "TNT Sports 2 UK", "ESPN", "Ziggo Sport 2 (1080p)", "Eurosport 4K Czechia",
]
EXPECTED = {
    "czsk_ct_sport": ["CT Sport (720p)"],
    "czsk_sport1": ["Sport 1 (Slovakia)", "Sport1 (Czech Republic)", "Sport1 (Czech Republic) HD"],
    "czsk_sport2": ["Sport 2 (Slovakia)", "Sport2", "Sport2 HD"],
    "czsk_canal_plus_sport": ["Canal+ Sport SK"],
    **{f"czsk_canal_plus_sport_{n}": [f"Canal+ Sport {n} SK"] for n in range(2, 9)},
    "czsk_arena_sport_1": ["Arena Sport 1"],
    "czsk_arena_sport_2": ["Arena Sport 2"],
    "czsk_eurosport_1": ["Eurosport 1 Czechia"],
    "czsk_eurosport_2": ["Eurosport 2 Czechia"],
    "czsk_prima_sport": ["Prima Sport Czechia"],
    "czsk_stvr_sport": ["Sport (Slovakia) (1080p)"],
    "czsk_golf_channel": ["Golf Channel (Czech Republic)"],
    "czsk_sporty_tv": ["Sporty TV"],
}


class ChannelTests(unittest.TestCase):
    def test_each_channel_takes_exactly_its_own_listings(self):
        self.assertEqual({c.key for c in CZ_SK_SPORTS_CHANNELS}, set(EXPECTED))
        for channel in CZ_SK_SPORTS_CHANNELS:
            with self.subTest(channel=channel.key):
                hits = sorted(n for n in LISTINGS if _channel_term_matches(n, list(channel.search_terms)))
                self.assertEqual(hits, sorted(EXPECTED[channel.key]))

    def test_no_other_special_channel_takes_a_czech_or_slovak_listing(self):
        czsk = {n for names in EXPECTED.values() for n in names}
        for channel in (*SPECIAL_CHANNELS, *OPTIONAL_SPECIAL_CHANNELS):
            with self.subTest(channel=channel.key):
                self.assertFalse([n for n in czsk if _channel_term_matches(n, list(channel.search_terms))])

    def test_keys_tvg_ids_and_group(self):
        keys = [c.key for c in CZ_SK_SPORTS_CHANNELS]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertEqual(len({c.tvg_id for c in CZ_SK_SPORTS_CHANNELS}), len(keys))
        self.assertTrue(all(c.group_title == "Czech & Slovak Sports" for c in CZ_SK_SPORTS_CHANNELS))
        self.assertIs(OPTIONAL_SPECIAL_GROUPS[CZ_SK_SPORTS_GROUP_KEY], CZ_SK_SPORTS_CHANNELS)
        self.assertIn(CZ_SK_SPORTS_GROUP_KEY, OPTIONAL_GROUP_KEYS)

    def test_the_group_adds_its_channels_to_the_catalog_only_when_on(self):
        off = {e["catalog_key"] for e in _entries(())}
        on = {e["catalog_key"]: e for e in _entries((CZ_SK_SPORTS_GROUP_KEY,))}
        added = {k: e for k, e in on.items() if k not in off}
        self.assertEqual(set(added), {f"special:{c.key}" for c in CZ_SK_SPORTS_CHANNELS})
        sport = added["special:czsk_ct_sport"]
        self.assertEqual((sport["name"], sport["tvg_id"], sport["catalog_group"]),
                         ("ČT sport", "ČT.sport.cz", CZ_SK_SPORTS_GROUP_KEY))
        self.assertEqual(catalog._channel_group_title(sport), "Czech & Slovak Sports")
        self.assertTrue(sport["always_live"])


def _provider():
    return next(r.instance for r in plugins.get_plugin_records() if r.name == "Česká televize")


def _public_getaddrinfo(host, port, *args, **kwargs):
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]


def _search(terms, handler):
    seen = []

    def recording(request):
        seen.append(request)
        return handler(request)

    async def go():
        clear_dns_cache()
        async with httpx.AsyncClient(transport=httpx.MockTransport(recording)) as client:
            with patch.object(socket, "getaddrinfo", side_effect=_public_getaddrinfo):
                return await _provider().search(terms, http_client=client)

    return asyncio.run(go()), seen


CDN = "https://ivys-nw-cdn.o2tv.cz/cdn/uri/get/?token=abc&contentId=402&streamType=hls&quality=1080p"


def _api(main=CDN, blocked=False, status=200):
    return lambda request: httpx.Response(
        status, json={"id": 402, "streamUrls": {"main": main, "isBlocked": blocked}}, request=request)


class CeskaTelevizeProviderTests(unittest.TestCase):
    def test_ct_sport_gets_the_official_stream(self):
        results, seen = _search(["čt sport", "ct sport"], _api())
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen[0].url.path, "/video/v1/playlist-live/v1/stream-data/channel/CH_4")
        self.assertEqual(seen[0].url.params["streamType"], "hls")
        self.assertEqual(seen[0].url.params["canPlayDrm"], "false")
        self.assertEqual(len(results), 1)
        self.assertEqual((results[0]["url"], results[0]["provider"], results[0]["match_title"]),
                         (CDN, "Česká televize", "ČT sport"))
        self.assertEqual(results[0]["referer"], "https://www.ceskatelevize.cz/")
        # The engine's quality ranking reads "quality" as a dict it fills itself.
        self.assertNotIn("quality", results[0])
        from stream_extractor import extract_stream_quality  # noqa: F401 - the consumer of that dict
        import scrapers
        merged, _ = __import__("failover")._merge_stream_candidates([], 0, results, keep_active=False)
        self.assertEqual(merged[0]["url"], CDN)
        self.assertIsNotNone(scrapers)

    def test_other_channels_make_no_request(self):
        for terms in (["sky sports football"], ["espn"], ["sport1 (czech republic)"], ["buffalo bills"]):
            with self.subTest(terms=terms):
                results, seen = _search(terms, _api())
                self.assertEqual((results, seen), ([], []))

    def test_ct24_maps_to_its_own_channel(self):
        _, seen = _search(["ct24"], _api())
        self.assertTrue(str(seen[0].url).split("?")[0].endswith("/channel/CH_24"))

    def test_blocked_failed_or_foreign_answers_give_nothing(self):
        for handler in (_api(blocked=True), _api(status=500), _api(main="https://evil.example/x.m3u8"),
                        lambda r: httpx.Response(200, text="not json", request=r)):
            with self.subTest(handler=handler):
                results, _ = _search(["ct sport"], handler)
                self.assertEqual(results, [])


if __name__ == "__main__":
    unittest.main()
