"""External XMLTV guides for always-live channels TVGuide does not cover.

EXTERNAL_XMLTV_URLS lists XMLTV files (plain or gzip), for example the public
epgshare01 country guides. A channel whose tvg-id appears in one of them gets
that guide's programmes instead of a day-long "<channel> Live" block. Only the
channels Jellyball actually serves are kept, so a country guide with hundreds
of channels costs a download and a streamed parse every few hours, not memory.

The result has the shape of epg._fetch_tvguide_epg() ({tvg-id: [{startTime,
endTime, title, description}]}), so the guide code treats both alike; TVGuide
wins for a channel both cover.
"""

import asyncio
import gzip
import io
import os
import time
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from typing import Dict, FrozenSet, Iterable, List, Optional, Tuple

import httpx

from config import LOGGER, _log_failure
from network_safety import bounded_float, safe_get
import state

EXTERNAL_XMLTV_URLS: List[str] = [u.strip() for u in os.getenv("EXTERNAL_XMLTV_URLS", "").split(",") if u.strip()]
EXTERNAL_XMLTV_REFRESH_SECONDS = bounded_float(
    os.getenv("EXTERNAL_XMLTV_REFRESH_SECONDS", "21600"), 21600.0, 1800.0, 7 * 86400.0
)
# A channel turned on after the last download waits at most this long for its guide.
NEW_CHANNEL_RETRY_SECONDS = 600.0
MAX_DOWNLOAD_BYTES = 64 * 1024 * 1024
HORIZON = timedelta(days=10)

# tvg-ids whose channel the external guides list under another id, tried in
# order after the tvg-id itself. The UK sports channels keep their upstream
# tvg-ids ("SkySportsMainEvent.uk"); the public UK guide (epgshare01 UK1) has
# only a few of them, the Irish one (IE1) carries the same Sky Sports, TNT
# Sports and Premier Sports feeds with the same schedule.
_SKY_SPORTS = {
    "MainEvent": "Main.Event", "PremierLeague": "Premier.League", "Football": "Football", "Cricket": "Cricket",
    "Golf": "Golf", "F1": "F1", "Action": "Action", "Tennis": "Tennis", "Mix": "Mix", "News": "News",
    "Racing": "Racing",
}
EPG_ALIASES: Dict[str, Tuple[str, ...]] = {
    **{f"SkySports{key}.uk": (f"Sky.Sports.{name}.HD.uk", f"Sky.Sports.{name}.HD.ie", f"Sky.Sports.{name}.ie")
       for key, name in _SKY_SPORTS.items()},
    **{f"TNTSports{n}.uk": (f"TNT.Sports.{n}.HD.uk", f"TNT.Sports.{n}.HD.ie") for n in range(1, 5)},
    **{f"PremierSports{n}.uk": (f"Premier.Sports.{n}.HD.uk", f"Premier.Sports.{n}.HD.ie") for n in (1, 2)},
}

_CACHE: Dict[str, object] = {"schedules": {}, "wanted": frozenset(), "loaded_at": 0.0, "attempt_at": 0.0}
# Guide id -> channel icon URL from the guides' <channel> elements.
_ICONS: Dict[str, str] = {}


# Icon hosts whose HTTPS current TLS clients refuse (www.sms.cz, behind the
# epgshare01 CZ/SK icons, offers only a too-small DH key: "dh key too small"),
# while the same path works over plain HTTP.
HTTP_ONLY_ICON_HOSTS = frozenset({"www.sms.cz", "sms.cz"})


def _usable_icon(url: str) -> str:
    parts = urllib.parse.urlsplit(url)
    if parts.scheme == "https" and parts.hostname in HTTP_ONLY_ICON_HOSTS:
        return urllib.parse.urlunsplit(parts._replace(scheme="http"))
    return url


def icon_for(tvg_id: str) -> str:
    """The external guides' icon for a channel (under its tvg-id or an alias), or ""."""
    for guide_id in _guide_ids(tvg_id or ""):
        if _ICONS.get(guide_id):
            return _usable_icon(_ICONS[guide_id])
    return ""
_LOCK = asyncio.Lock()


def _parse_time(value: str) -> Optional[datetime]:
    text = (value or "").strip()
    for fmt in ("%Y%m%d%H%M%S %z", "%Y%m%d%H%M%S"):
        try:
            parsed = datetime.strptime(text, fmt)
        except ValueError:
            continue
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    return None


def parse_xmltv(
    data: bytes, wanted: FrozenSet[str], now: Optional[datetime] = None, icons: Optional[Dict[str, str]] = None,
) -> Dict[str, List[dict]]:
    """Programmes of the `wanted` channel ids in an XMLTV document (gzip or
    plain) that overlap the next HORIZON, sorted by start. Streamed: the
    document is never held in memory as a whole. When `icons` is given, the
    wanted channels' <icon src> (http/https only) are added to it."""
    current = now or datetime.now(timezone.utc)
    window_start, window_end = current - timedelta(hours=1), current + HORIZON
    stream = gzip.GzipFile(fileobj=io.BytesIO(data)) if data[:2] == b"\x1f\x8b" else io.BytesIO(data)
    schedules: Dict[str, List[dict]] = {}
    root = None
    for event, element in ET.iterparse(stream, events=("start", "end")):
        if event == "start":
            if root is None:
                root = element
            continue
        if element.tag != "programme":
            if element.tag == "channel":
                channel_id = element.get("id") or ""
                icon = element.find("icon")
                src = (icon.get("src") or "").strip() if icon is not None else ""
                if icons is not None and channel_id in wanted and src.startswith(("https://", "http://")):
                    icons.setdefault(channel_id, src)
                if root is not None:
                    root.clear()
            continue
        channel = element.get("channel") or ""
        if channel in wanted:
            start, stop = _parse_time(element.get("start", "")), _parse_time(element.get("stop", ""))
            title = (element.findtext("title") or "").strip()
            if start and stop and stop > start and title and stop > window_start and start < window_end:
                schedules.setdefault(channel, []).append({
                    "startTime": int(start.timestamp()),
                    "endTime": int(stop.timestamp()),
                    "title": title,
                    "description": (element.findtext("desc") or "").strip(),
                })
        if root is not None:
            root.clear()
    for programmes in schedules.values():
        programmes.sort(key=lambda p: p["startTime"])
    return schedules


async def _download(client: httpx.AsyncClient, url: str) -> Optional[bytes]:
    response = await safe_get(client, url, timeout=60.0)
    if response is None or response.status_code != 200:
        LOGGER.warning("External XMLTV download failed url=%s status=%s", url,
                       response.status_code if response is not None else "fetch-failed")
        return None
    if len(response.content) > MAX_DOWNLOAD_BYTES:
        LOGGER.warning("External XMLTV too large url=%s bytes=%d", url, len(response.content))
        return None
    return response.content


def _guide_ids(tvg_id: str) -> Tuple[str, ...]:
    return (tvg_id, *EPG_ALIASES.get(tvg_id, ()))


def _subset(schedules: Dict[str, List[dict]], wanted: FrozenSet[str]) -> Dict[str, List[dict]]:
    """The programmes of each wanted tvg-id: under its own id, else under the
    first alias a guide uses."""
    result: Dict[str, List[dict]] = {}
    for tvg_id in wanted:
        for guide_id in _guide_ids(tvg_id):
            if schedules.get(guide_id):
                result[tvg_id] = schedules[guide_id]
                break
    return result


async def schedules_for(wanted_ids: Iterable[str]) -> Dict[str, List[dict]]:
    """The external guides' programmes for these tvg-ids (cached; {} when
    EXTERNAL_XMLTV_URLS is empty or nothing matches)."""
    wanted = frozenset(i for i in wanted_ids if i)
    if not EXTERNAL_XMLTV_URLS or not wanted:
        return {}
    # The guide ids to keep while parsing: each tvg-id and its aliases.
    lookup = frozenset(guide_id for tvg_id in wanted for guide_id in _guide_ids(tvg_id))
    cached: Dict[str, List[dict]] = _CACHE["schedules"]  # type: ignore[assignment]
    now = time.monotonic()
    fresh = now - float(_CACHE["loaded_at"]) < EXTERNAL_XMLTV_REFRESH_SECONDS  # type: ignore[arg-type]
    covered = wanted <= _CACHE["wanted"]  # type: ignore[operator]
    if (fresh and covered) or now - float(_CACHE["attempt_at"]) < NEW_CHANNEL_RETRY_SECONDS:  # type: ignore[arg-type]
        return _subset(cached, wanted)
    async with _LOCK:
        if float(_CACHE["attempt_at"]) > now:  # type: ignore[arg-type]
            return _subset(_CACHE["schedules"], wanted)  # type: ignore[arg-type]
        _CACHE["attempt_at"] = time.monotonic()
        owns = state.SHARED_HTTP_CLIENT is None
        client = state.SHARED_HTTP_CLIENT or httpx.AsyncClient(timeout=60.0, follow_redirects=False)
        merged: Dict[str, List[dict]] = {}
        icons: Dict[str, str] = {}
        try:
            for url in EXTERNAL_XMLTV_URLS:
                data = await _download(client, url)
                if not data:
                    continue
                try:
                    parsed = await asyncio.to_thread(parse_xmltv, data, lookup, None, icons)
                except ET.ParseError as exc:
                    _log_failure(f"parse external XMLTV {url}", exc)
                    continue
                for channel, programmes in parsed.items():
                    merged.setdefault(channel, programmes)  # the first guide listing a channel wins
        finally:
            if owns:
                await client.aclose()
        if merged or not cached:
            _CACHE.update(schedules=merged, wanted=wanted, loaded_at=time.monotonic())
            _ICONS.update(icons)
            LOGGER.info("External XMLTV loaded channels=%d of %d wanted", len(_subset(merged, wanted)), len(wanted))
        return _subset(_CACHE["schedules"], wanted)  # type: ignore[arg-type]
