"""Built-in provider plugin: Česká televize (iVysílání).

The Czech public broadcaster streams its channels free of charge (inside the
Czech Republic) through iVysílání. The player asks ČT's public API for a live
stream, gets a CDN URL that answers with an HLS master playlist (no DRM),
valid for about an hour and bound to the requesting IP. This provider makes the
same request for the ČT channel an always-live channel searches for, so the
official stream is a candidate next to anything else; failover simply asks again
once the URL expires.
"""

import re
from typing import Dict, List, Optional

import httpx
from playwright.async_api import Browser

from config import LOGGER
from network_safety import safe_get
from plugins.sdk import Provider
from scrapers import _channel_term_matches

API_URL = "https://api.ceskatelevize.cz/video/v1/playlist-live/v1/stream-data/channel/{channel}"
API_PARAMS = {"canPlayDrm": "false", "streamType": "hls", "quality": "web", "maxQualityCount": "5"}
REFERER = "https://www.ceskatelevize.cz/"

# ČT channel id -> (display name, terms an always-live channel may search with).
CHANNELS: Dict[str, tuple] = {
    "CH_4": ("ČT sport", ("čt sport", "ct sport")),
    "CH_1": ("ČT1", ("čt1", "ct1", "čt 1", "ct 1")),
    "CH_2": ("ČT2", ("čt2", "ct2", "čt 2", "ct 2")),
    "CH_24": ("ČT24", ("čt24", "ct24", "čt 24", "ct 24")),
}
_URL_RE = re.compile(r"^https://[a-z0-9.-]+\.(o2tv|o2-tv|ceskatelevize)\.cz/", re.IGNORECASE)


def _channel_for(search_terms: List[str]) -> Optional[str]:
    """The ČT channel id whose name the search terms ask for (exactly, as the
    other linear providers match channel names), or None."""
    for channel, (name, aliases) in CHANNELS.items():
        if any(_channel_term_matches(alias, search_terms) for alias in (name, *aliases)):
            return channel
    return None


class CeskaTelevizeProvider(Provider):
    name = "Česká televize"
    # Linear channels only; it never carries a team's game under the team's name.
    carries_team_events = False

    def __init__(self):
        self.base_url = "https://www.ceskatelevize.cz"

    async def search(self, query_or_terms, browser: Optional[Browser] = None,
                     http_client: Optional[httpx.AsyncClient] = None) -> List[dict]:
        terms = list(query_or_terms) if isinstance(query_or_terms, list) else [str(query_or_terms)]
        channel = _channel_for(terms)
        if channel is None:
            return []
        owns_client = http_client is None
        client = http_client or httpx.AsyncClient(timeout=10.0, follow_redirects=False)
        try:
            response = await safe_get(client, API_URL.format(channel=channel), params=API_PARAMS,
                                      headers={"Referer": REFERER, "Origin": REFERER.rstrip("/")}, timeout=10.0)
            if response is None or response.status_code != 200:
                LOGGER.info("Česká televize: stream lookup channel=%s status=%s", channel,
                            response.status_code if response is not None else "fetch-failed")
                return []
            data = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            LOGGER.info("Česká televize: stream lookup channel=%s failed: %s", channel, type(exc).__name__)
            return []
        finally:
            if owns_client:
                await client.aclose()
        urls = data.get("streamUrls") if isinstance(data, dict) else None
        if not isinstance(urls, dict) or urls.get("isBlocked"):
            # isBlocked: no rights for the current programme online (or outside CZ).
            return []
        url = str(urls.get("main") or "")
        if not _URL_RE.match(url):
            return []
        name = CHANNELS[channel][0]
        return [{
            "url": url,
            "referer": REFERER,
            "origin": REFERER.rstrip("/"),
            "provider": self.name,
            "match_score": 100,
            "match_title": name,
            "discovery_method": "api",
            # No "quality" here: it is a dict the engine fills from the master
            # playlist when it verifies the stream (stream_extractor).
            "language": ["ces"],
        }]
