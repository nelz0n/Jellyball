"""Stable channel numbers (tvg-chno) that keep the channel groups together.

Jellyfin sorts channels without a number by name, which interleaves
"Barcelona (Champions League)", "CBS", "Canal+ Sport" and "ČT sport". With
CHANNEL_NUMBERS=1 every channel gets a number from its group, so a client set
to sort by channel number shows the groups in blocks:

    1-9      Multi-View
    100-199  Czech & Slovak Sports (catalog order: ČT sport 101, Sport1 102, ...)
    200-299  UK Sports Channels (catalog order)
    300-399  24/7 Sports (catalog order)
    400-499  Motorsport series (F1 401)
    500+     team channels, one block of 100 per league, by name within it
    9000+    anything else (custom channels), by name

A channel's number depends only on its own definition (and, for teams, on the
other teams of its league), never on which channels are listed right now, so a
channel keeps its number when game-day listing hides and shows it. The number
is display order only: Jellyfin identifies an M3U channel by its tvg-id.
"""

import os
from typing import Dict, Mapping

from leagues import CATALOG_CATEGORIES, OPTIONAL_LEAGUES, SERIES
from sports_catalog import OPTIONAL_SPECIAL_GROUPS, SPECIAL_CHANNELS

ENABLED = os.getenv("CHANNEL_NUMBERS", "0").strip().lower() in ("1", "true", "yes", "on")

_GROUP_BLOCKS = {"cz_sk_sports": 100, "uk_sports": 200}
_SPECIAL_SLOTS: Dict[str, int] = {}
for _group, _base in _GROUP_BLOCKS.items():
    for _index, _channel in enumerate(OPTIONAL_SPECIAL_GROUPS.get(_group, ())):
        _SPECIAL_SLOTS[_channel.key] = _base + 1 + _index
for _index, _channel in enumerate(SPECIAL_CHANNELS):
    _SPECIAL_SLOTS.setdefault(_channel.key, 300 + 1 + _index)
_SERIES_SLOTS = {series.key: 400 + 1 + index for index, series in enumerate(SERIES)}
_LEAGUE_ORDER = [*CATALOG_CATEGORIES, *(league.key for league in OPTIONAL_LEAGUES)]
_LEAGUE_BLOCKS = {key: 500 + 100 * index for index, key in enumerate(_LEAGUE_ORDER)}


def channel_numbers(channels: Mapping[str, dict]) -> Dict[str, str]:
    """{channel id: number} for every channel in `channels` (stream_state)."""
    numbers: Dict[str, str] = {}
    by_block: Dict[int, list] = {}
    for team_id, data in channels.items():
        catalog_key = str(data.get("catalog_key") or "")
        category = str(data.get("category") or "")
        if data.get("type") == "multiview":
            block = 0
        elif catalog_key.startswith("special:") and catalog_key[len("special:"):] in _SPECIAL_SLOTS:
            numbers[team_id] = str(_SPECIAL_SLOTS[catalog_key[len("special:"):]])
            continue
        elif category in _SERIES_SLOTS:
            numbers[team_id] = str(_SERIES_SLOTS[category])
            continue
        elif category in _LEAGUE_BLOCKS:
            block = _LEAGUE_BLOCKS[category]
        else:
            block = 9000
        by_block.setdefault(block, []).append((str(data.get("name") or team_id).casefold(), team_id))
    for block, members in by_block.items():
        # Multi-View: 1..9; a league block holds 99 teams, the rest overflow upward.
        for rank, (_, team_id) in enumerate(sorted(members), start=1):
            numbers[team_id] = str(block + rank)
    return numbers
