"""Import OpenFootball JSON fixtures/results without inventing kickoff times."""
import json
from datetime import date
from urllib.request import Request, urlopen

def parse_openfootball_payload(payload, league_code, season, source_id="openfootball_football_json"):
    matches = payload.get("matches")
    if not isinstance(matches, list):
        raise ValueError("payload must contain a matches list")
    rows = []
    for index, item in enumerate(matches):
        match_date = date.fromisoformat(item["date"]).isoformat()
        score = item.get("score") or {}
        ft = score.get("ft") if isinstance(score, dict) else score
        hg = ag = ""
        status = "scheduled"
        if isinstance(ft, list) and len(ft) == 2 and all(v is not None for v in ft):
            hg, ag, status = int(ft[0]), int(ft[1]), "finished"
        rows.append({
            "match_id": f"{source_id}:{league_code}:{season}:{index}:{match_date}",
            "source_id": source_id, "league_code": league_code, "season": season,
            "match_date": match_date, "home_team": item["team1"].strip(),
            "away_team": item["team2"].strip(), "home_goals": hg, "away_goals": ag,
            "status": status, "round": item.get("round", ""),
            "local_time": item.get("time", ""), "kickoff_utc": "", "kickoff_time_known": "false"
        })
    return rows

def fetch_openfootball_season(url, timeout=30):
    if not url.startswith("https://raw.githubusercontent.com/openfootball/football.json/"):
        raise ValueError("only the official OpenFootball football.json raw-content host is allowed")
    request = Request(url, headers={"User-Agent":"Football-AGI-research/1.0"})
    with urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))
