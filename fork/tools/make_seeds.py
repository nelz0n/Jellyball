#!/usr/bin/env python3
"""Build Jellyball opt-in league seeds (league_seeds/<key>.json) from saved ESPN team directories.

Usage: make_seeds.py <dir with <espn_league>.json captures> <repo>/Jellyball/league_seeds [date]

Captures: curl -s --compressed "https://site.api.espn.com/apis/site/v2/sports/soccer/<league>/teams?limit=1000"

Aliases per team, in order, de-duplicated (case-insensitive) and never equal to the name:
  1. the aliases an existing soccer seed (epl/ucl/mls) already gives the same ESPN id, so one club reads the same everywhere;
  2. ESPN's shortDisplayName, unless it is an abbreviation like "C Palace";
  3. EXTRA_ALIASES below (common spellings in English listings and native names).
optional_leagues.py still drops every alias that is unsafe at load time (generic words, names of other teams).
"""

import json
import re
import sys
from pathlib import Path

LEAGUES = {
    # key: (ESPN league, source label)
    "laliga": "esp.1",
    "bundesliga": "ger.1",
    "seriea": "ita.1",
    "ligue1": "fra.1",
    "uel": "uefa.europa",
    "uecl": "uefa.europa.conf",
}

EXTRA_ALIASES = {
    # LaLiga
    "93": ["Athletic Bilbao"],
    "85": ["Celta", "RC Celta"],
    "90": ["Deportivo La Coruna", "Deportivo de La Coruna", "RC Deportivo"],
    "96": ["Deportivo Alaves"],  # its full name; lets the matcher keep it away from "Deportivo"
    "88": ["RCD Espanyol"],
    "99": ["Malaga CF"],
    "97": ["CA Osasuna"],
    "244": ["Real Betis Balompie"],
    "243": ["Sevilla FC"],
    "94": ["Valencia CF"],
    "102": ["Villarreal CF"],
    "1538": ["Levante UD"],
    "2922": ["Getafe CF"],
    "3751": ["Elche CF"],
    # Bundesliga
    "131": ["Bayer 04 Leverkusen"],
    "124": ["BVB"],
    "268": ["Monchengladbach", "Borussia M'gladbach"],
    "122": ["1. FC Koln", "FC Koln", "Koln"],
    "127": ["Hamburger SV", "HSV"],
    "2950": ["Mainz 05", "FSV Mainz 05"],
    "133": ["FC Schalke 04"],
    "7911": ["1899 Hoffenheim"],
    "137": ["SV Werder Bremen"],
    # Serie A
    "111": ["Juve"],
    "112": ["SS Lazio"],
    "109": ["ACF Fiorentina"],
    "3263": ["Genoa CFC"],
    "239": ["Torino FC"],
    "17530": ["Venezia FC"],
    "3997": ["US Sassuolo"],
    # Ligue 1
    "6997": ["Stade Brestois"],
    "3236": ["Le Havre"],
    "166": ["LOSC"],
    "273": ["FC Lorient"],
    "167": ["Olympique Lyonnais", "Olympique Lyon"],
    "176": ["Olympique de Marseille", "Olympique Marseille"],
    "2502": ["OGC Nice"],
    "169": ["Stade Rennes"],
    "180": ["RC Strasbourg"],
    "179": ["Toulouse FC"],
    # Europa League
    "441": ["RSC Anderlecht"],
    "1929": ["SL Benfica"],
    "597": ["GNK Dinamo Zagreb"],
    "622": ["Ferencvarosi TC"],
    "13083": ["Hapoel Beer Sheva", "Hapoel Be'er Sheva"],
    "987": ["Lillestrom SK"],
    "3362": ["Celje"],
    "435": ["Olympiakos"],
    "2790": ["Red Bull Salzburg", "Salzburg"],
    "433": ["Sparta Praha", "AC Sparta Praha"],
    "11706": ["Viktoria Plzeň", "FC Viktoria Plzen", "Plzen"],
    "5807": ["Union Saint-Gilloise", "Royale Union Saint-Gilloise"],
    # Conference League
    "7853": ["AGF Aarhus"],
    "2994": ["SC Braga", "Sporting Braga"],
    "909": ["FC Copenhagen", "Copenhagen", "FC Kobenhavn", "Kobenhavn"],
    "7672": ["Lugano"],
    "3101": ["Nordsjaelland", "FC Nordsjaelland"],
    "3024": ["Thun"],
    "152": ["Twente"],
    "262": ["Heart of Midlothian"],
    "20703": ["Inter Club d'Escaldes"],
    "7922": ["FK Jablonec"],
    "3611": ["Gent"],
    "2528": ["Kairat"],
    "20028": ["Zalgiris Kaunas"],
    "22281": ["Pafos FC"],
    "2290": ["Crvena Zvezda"],
    "620": ["Brann"],
    "936": ["Sint-Truiden"],
}

# ESPN short names that are too ambiguous to search for on their own.
DROP_ALIASES = {
    "433": {"Sparta"},  # Sparta Rotterdam
    "87": {"Racing"},  # Racing Club (Argentina), "Sky Sports Racing"
}

SOCCER_SEEDS = {"epl", "ucl", "mls"}

ABBREVIATED = re.compile(r"^[A-Z]\.? ")  # "C Palace"


def _existing_aliases(seed_dir: Path) -> dict:
    by_id: dict = {}
    for path in sorted(seed_dir.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        # Only soccer seeds share ESPN's soccer team ids (CFL "83" is not Barcelona "83").
        if data["league"] in LEAGUES or data["league"] not in SOCCER_SEEDS:
            continue
        for team in data["teams"]:
            by_id.setdefault(team["id"], [])
            by_id[team["id"]] += [a for a in team["aliases"] if a not in by_id[team["id"]]]
    return by_id


def build(capture_dir: Path, seed_dir: Path, captured: str) -> None:
    existing = _existing_aliases(seed_dir)
    for key, espn_league in LEAGUES.items():
        league = json.loads((capture_dir / f"{espn_league}.json").read_text(encoding="utf-8"))["sports"][0]["leagues"][0]
        teams = []
        for item in league["teams"]:
            team = item["team"]
            team_id, name = str(team["id"]), team["displayName"].strip()
            candidates = [*existing.get(team_id, [])]
            short = (team.get("shortDisplayName") or "").strip()
            if short and not ABBREVIATED.match(short):
                candidates.append(short)
            candidates += EXTRA_ALIASES.get(team_id, [])
            seen, aliases = {name.casefold()}, []
            for alias in candidates:
                if alias.casefold() in seen or alias in DROP_ALIASES.get(team_id, ()):
                    continue
                seen.add(alias.casefold())
                aliases.append(alias)
            teams.append({"id": team_id, "name": name, "aliases": aliases})
        teams.sort(key=lambda t: int(t["id"]))
        seed = {
            "league": key,
            "source": f"Team ids and names: ESPN site API soccer/{espn_league}/teams, captured {captured}.",
            "teams": teams,
        }
        (seed_dir / f"{key}.json").write_text(json.dumps(seed, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"{key}: {len(teams)} teams")


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3] if len(sys.argv) > 3 else "2026-12-21")
