"""Square channel logos for the guide's programme images.

Channel logos are wide ("CANAL+ SPORT"). Jellyfin clients show a programme's
image in a square or poster box with centre crop (Moonfin's guide header showed
"NAL SPO"), while the channel list shows the channel image itself, where a wide
logo fits. So channels keep their logo, and every programme that would use it
as its image gets /logo/<channel>.png instead: the same logo with transparent
borders trimmed, centred on a transparent square with a margin.

Only the logos of Jellyball's own channels are served (looked up by channel
id, never a URL from the request), fetched through safe_get and cached.
"""

import asyncio
import io
import time
import urllib.parse
from typing import Dict, Optional, Tuple

import httpx
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from catalog import _channel_logo_url
from config import LOGGER
from network_safety import safe_get
import state
from state import stream_state

router = APIRouter()

SIZE = 512
MARGIN = 0.12  # of the square's side, on every edge
MAX_SOURCE_BYTES = 5 * 1024 * 1024
CACHE_SECONDS = 24 * 3600.0
_CACHE: Dict[str, Tuple[float, bytes]] = {}  # source logo URL -> (rendered at, PNG)
_CACHE_MAX = 300


def square_logo_path(team_id: str) -> str:
    return f"/logo/{urllib.parse.quote(team_id, safe='')}.png"


def render_square(data: bytes, size: int = SIZE, margin: float = MARGIN) -> bytes:
    """The image centred on a transparent size x size PNG, scaled to fit inside
    the margin, with its own transparent borders trimmed first."""
    from PIL import Image

    with Image.open(io.BytesIO(data)) as source:
        logo = source.convert("RGBA")
    bbox = logo.getchannel("A").getbbox()
    if bbox:
        logo = logo.crop(bbox)
    inner = max(1, int(size * (1 - 2 * margin)))
    scale = min(inner / logo.width, inner / logo.height)
    logo = logo.resize((max(1, round(logo.width * scale)), max(1, round(logo.height * scale))), Image.LANCZOS)
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    canvas.paste(logo, ((size - logo.width) // 2, (size - logo.height) // 2), logo)
    out = io.BytesIO()
    canvas.save(out, format="PNG", optimize=True)
    return out.getvalue()


async def _fetch(url: str) -> Optional[bytes]:
    owns = state.SHARED_HTTP_CLIENT is None
    client = state.SHARED_HTTP_CLIENT or httpx.AsyncClient(timeout=10.0, follow_redirects=False)
    try:
        response = await safe_get(client, url, timeout=10.0)
    finally:
        if owns:
            await client.aclose()
    if response is None or response.status_code != 200 or len(response.content) > MAX_SOURCE_BYTES:
        return None
    return response.content


@router.api_route("/logo/{team_id}.png", methods=["GET", "HEAD"])
async def square_logo(team_id: str):
    data = stream_state.get(team_id)
    url = _channel_logo_url(data) if data is not None else ""
    if not url:
        raise HTTPException(status_code=404)
    cached = _CACHE.get(url)
    if cached is None or time.monotonic() - cached[0] > CACHE_SECONDS:
        source = await _fetch(url)
        if source is None:
            raise HTTPException(status_code=404)
        try:
            png = await asyncio.to_thread(render_square, source)
        except Exception as exc:  # noqa: BLE001 - a broken logo must not break the guide
            LOGGER.info("Square logo failed channel=%s: %s", team_id, type(exc).__name__)
            raise HTTPException(status_code=404)
        if len(_CACHE) >= _CACHE_MAX:
            _CACHE.pop(next(iter(_CACHE)))
        cached = _CACHE[url] = (time.monotonic(), png)
    return Response(cached[1], media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})
