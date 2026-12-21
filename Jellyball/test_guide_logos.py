"""Square programme images (guide_logos) and channel icons from external guides.

Clients crop a programme's image to a square/poster box, so programmes get the
channel logo centred on a transparent square instead of the wide logo itself;
a channel with no logo of its own takes the icon an external XMLTV guide gives it."""

import asyncio
import io
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
from PIL import Image

import catalog
import epg
import external_epg
import guide_logos
import main
import state
from http_hardening import is_playback_path
from state import new_channel_state

LOGO = "https://logos.example.test/canal-plus-sport.png"


def _wide_logo() -> bytes:
    image = Image.new("RGBA", (600, 200), (0, 0, 0, 0))
    image.paste((255, 255, 255, 255), (50, 40, 550, 160))  # 500x120 opaque, transparent border
    out = io.BytesIO()
    image.save(out, format="PNG")
    return out.getvalue()


class RenderTests(unittest.TestCase):
    def test_the_logo_is_trimmed_and_centred_on_a_transparent_square(self):
        result = Image.open(io.BytesIO(guide_logos.render_square(_wide_logo())))
        self.assertEqual(result.size, (512, 512))
        self.assertEqual(result.mode, "RGBA")
        left, top, right, bottom = result.getchannel("A").getbbox()
        margin = int(512 * guide_logos.MARGIN)
        self.assertGreaterEqual(left, margin - 1)
        self.assertLessEqual(right, 512 - margin + 1)
        self.assertLess(abs((left + right) / 2 - 256), 2)
        self.assertLess(abs((top + bottom) / 2 - 256), 2)
        self.assertGreater(right - left, 512 - 2 * margin - 4)  # the wide logo fills the width


class EndpointTests(unittest.TestCase):
    def setUp(self):
        self.saved = dict(state.stream_state)
        guide_logos._CACHE.clear()
        self.addCleanup(self._restore)
        state.stream_state.clear()
        state.stream_state["special_czsk_canal_plus_sport"] = new_channel_state(
            name="Canal+ Sport", logo_url=LOGO, always_live=True, content_type="channel")
        state.stream_state["special_nologo"] = new_channel_state(name="No Logo", always_live=True)

    def _restore(self):
        state.stream_state.clear()
        state.stream_state.update(self.saved)
        guide_logos._CACHE.clear()

    def _get(self, path):
        async def go():
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://jellyball:8000") as c:
                return await c.get(path)
        return asyncio.run(go())

    def test_a_channel_logo_is_served_square_and_cached(self):
        fetch = AsyncMock(return_value=_wide_logo())
        with patch.object(guide_logos, "_fetch", fetch), \
                patch.object(catalog.external_epg, "icon_for", return_value=""):
            first = self._get("/logo/special_czsk_canal_plus_sport.png")
            second = self._get("/logo/special_czsk_canal_plus_sport.png")
        self.assertEqual((first.status_code, first.headers["content-type"]), (200, "image/png"))
        self.assertEqual(Image.open(io.BytesIO(first.content)).size, (512, 512))
        self.assertEqual(second.content, first.content)
        fetch.assert_awaited_once_with(LOGO)

    def test_unknown_channels_and_channels_without_a_logo_are_404(self):
        with patch.object(guide_logos, "_fetch", AsyncMock(return_value=_wide_logo())), \
                patch.object(catalog.external_epg, "icon_for", return_value=""):
            self.assertEqual(self._get("/logo/nope.png").status_code, 404)
            self.assertEqual(self._get("/logo/special_nologo.png").status_code, 404)
        with patch.object(guide_logos, "_fetch", AsyncMock(return_value=None)):
            self.assertEqual(self._get("/logo/special_czsk_canal_plus_sport.png").status_code, 404)
        with patch.object(guide_logos, "_fetch", AsyncMock(return_value=b"not an image")):
            self.assertEqual(self._get("/logo/special_czsk_canal_plus_sport.png").status_code, 404)

    def test_the_square_logo_is_a_playback_path(self):
        self.assertTrue(is_playback_path("/logo/special_espn.png"))

    def test_programmes_use_the_square_logo_and_channels_keep_theirs(self):
        request = SimpleNamespace(headers={"host": "jellyball:8000"}, url=SimpleNamespace(scheme="http"))
        with patch.object(epg, "_channel_is_off_season", return_value=False), \
                patch.object(epg, "_fetch_tvguide_epg", AsyncMock(return_value={})), \
                patch.object(external_epg, "schedules_for", AsyncMock(return_value={})), \
                patch.object(catalog.external_epg, "icon_for", return_value=""), \
                patch.dict("os.environ", {"PUBLIC_BASE_URL": ""}):
            guide = asyncio.run(epg.generate_xmltv(request))
        self.assertIn(f'<icon src="{LOGO}" />', guide)  # the channel element
        self.assertIn('<icon src="http://jellyball:8000/logo/special_czsk_canal_plus_sport.png" />', guide)


class ExternalIconTests(unittest.TestCase):
    XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<tv>
  <channel id="Canal+.Sport.3.cz"><display-name>Canal+ Sport 3</display-name>
    <icon src="https://www.sms.cz/kategorie/televize/bmp/loga/velka/canalsport3.png" /></channel>
  <channel id="Other.cz"><display-name>Other</display-name><icon src="https://x.example/o.png" /></channel>
  <channel id="Bad.cz"><display-name>Bad</display-name><icon src="javascript:alert(1)" /></channel>
</tv>"""

    def test_wanted_channels_keep_their_guide_icon(self):
        icons = {}
        external_epg.parse_xmltv(self.XML, frozenset({"Canal+.Sport.3.cz", "Bad.cz"}), icons=icons)
        self.assertEqual(icons, {"Canal+.Sport.3.cz": "https://www.sms.cz/kategorie/televize/bmp/loga/velka/canalsport3.png"})

    def test_a_channel_without_a_logo_takes_the_guide_icon(self):
        data = new_channel_state(name="Canal+ Sport 3", tvg_id="CANAL+.Sport.3.HD.sk", always_live=True)
        with patch.dict(external_epg._ICONS, {"CANAL+.Sport.3.HD.sk": "https://icons.example/c3.png"}, clear=True):
            self.assertEqual(catalog._channel_logo_url(data), "https://icons.example/c3.png")
        with patch.dict(external_epg._ICONS, {}, clear=True):
            self.assertEqual(catalog._channel_logo_url(data), "")
        with patch.dict(external_epg._ICONS, {"CANAL+.Sport.3.HD.sk": "https://www.sms.cz/loga/velka/c3.png"}, clear=True):
            # www.sms.cz refuses modern TLS ("dh key too small"); its plain HTTP works.
            self.assertEqual(catalog._channel_logo_url(data), "http://www.sms.cz/loga/velka/c3.png")
        data["logo_url"] = LOGO  # an own logo always wins
        with patch.dict(external_epg._ICONS, {"CANAL+.Sport.3.HD.sk": "https://icons.example/c3.png"}, clear=True):
            self.assertEqual(catalog._channel_logo_url(data), LOGO)


if __name__ == "__main__":
    unittest.main()
