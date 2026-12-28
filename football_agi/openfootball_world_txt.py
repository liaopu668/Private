"""Parse OpenFootball World Football.TXT match schedules/results.

The source format may include local kickoff clock times but not a reliable timezone.
This importer preserves the clock string separately and never invents UTC.
"""
import re
from datetime import date


_DATE_LINE = re.compile(
    r"^\s{2,}(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)\s+"
    r"([A-Z][a-z]{2})\s+(\d{1,2})(?:\s+(\d{4}))?\s*$"
)
_MATCH_LINE = re.compile(
    r"^\s{4,}(?:(\d{1,2}:\d{2})\s+)?(.+?)\s+v\s+(.+?)\s*$"
)
_ROUND_LINE = re.compile(r"^\\s*▪\\s*(Matchday\\s+\\d+|Round\\s+\\d+)\\s*$", re.I)
_SCORE_END = re.compile(r"\s+(\d{1,2})-(\d{1,2})(?:\s+\([^)]*\))?\s*$")
_MONTHS = {name: number for number, name in enumerate(
    ("Jan", "Feb", "Mar", "Apr", "May", "Jun",
     "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"), start=1)}


def parse_football_txt(text, league_code, season, source_id="openfootball_world"):
    """Convert a Football.TXT season file into normalized match rows."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Football.TXT content is empty")
    try:
        default_year = int(str(season)[:4])
    except ValueError as exc:
        raise ValueError("World Football.TXT seasons must start with a calendar year") from exc

    current_date = None
    current_round = ""
    rows = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        round_match = _ROUND_LINE.match(line)
        if round_match:
            current_round = round_match.group(1)
            continue
        date_match = _DATE_LINE.match(line)
        if date_match:
            month_name, day, year = date_match.groups()
            if month_name not in _MONTHS:
                raise ValueError(f"unknown month on line {line_number}: {month_name}")
            current_date = date(
                int(year) if year else default_year,
                _MONTHS[month_name], int(day)
            )
            continue

        if " v " not in line:
            continue
        match = _MATCH_LINE.match(line)
        if not match:
            continue
        local_time, home, away = match.groups()
        home, away = home.strip(), away.strip()
        if not home or not away or current_date is None:
            continue

        status = "scheduled"
        home_goals = away_goals = ""
        score = _SCORE_END.search(away)
        if score:
            home_goals, away_goals = int(score.group(1)), int(score.group(2))
            away = away[:score.start()].strip()
            status = "finished"
        elif re.search(r"\[(?:postponed|postp\.?|cancelled|abandoned)\]", away, re.I):
            marker = re.search(r"\[(postponed|postp\.?|cancelled|abandoned)\]", away, re.I)
            status = "postponed" if marker.group(1).lower().startswith("postp") else marker.group(1).lower()
            away = away[:marker.start()].strip()

        if not away:
            continue
        index = len(rows)
        rows.append({
            "match_id": f"{source_id}:{league_code}:{season}:{index}:{current_date.isoformat()}",
            "source_id": source_id,
            "league_code": league_code,
            "season": str(season),
            "match_date": current_date.isoformat(),
            "home_team": home,
            "away_team": away,
            "home_goals": home_goals,
            "away_goals": away_goals,
            "status": status,
            "round": current_round,
            "local_time": local_time or "",
            "kickoff_utc": "",
            "kickoff_time_known": "false",
            "source_line": line_number,
        })
    if not rows:
        raise ValueError("no match rows parsed; source format may have changed")
    return rows
