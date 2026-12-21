"""Print every opt-in team's surviving search terms as JSON (run inside the image, cwd = Jellyball/)."""
import json, sys
sys.path.insert(0, ".")
import catalog, optional_leagues
from leagues import OPTIONAL_LEAGUES
out = {}
for league in OPTIONAL_LEAGUES:
    for r in optional_leagues.optional_records(league.key):
        out[f"{league.key}:{r.team_id}"] = {"name": r.display_name, "terms": sorted(catalog._catalog_search_terms(r, r.team_id))}
print(json.dumps(out, ensure_ascii=False, indent=0, sort_keys=True))
