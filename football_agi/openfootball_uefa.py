"""Parse OpenFootball UEFA Champions League Football.TXT.

Scores decided after extra time or penalties are preserved as reported text but
are excluded from 90-minute score targets. Local kickoff clocks are not UTC.
"""
import re
from datetime import date

_MONTHS = {name: number for number, name in enumerate(
    ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"), 1)}
_DATE = re.compile(r"^\s{2,}(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)\s+([A-Z][a-z]{2})\s+(\d{1,2})(?:\s+(\d{4}))?\s*$")
_ROUND = re.compile(r"^\s*▪\s*(.+?)\s*$")
_MATCH = re.compile(r"^\s{4,}(?:(\d{1,2}:\d{2})\s+)?(.+?)\s+v\s+(.+?)\s*$")
_COUNTRY = re.compile(r"\s+\(([A-Z]{3})\)$")
_SCORE = re.compile(r"(?P<h>\d{1,2})-(?P<a>\d{1,2})(?:\s+\([^)]*\))?\s*$")
_EXTRA = re.compile(r"(?P<h>\d{1,2})-(?P<a>\d{1,2})\s+a\.e\.t\.\s+\((?P<detail>[^)]*)\)\s*$", re.I)
_PEN = re.compile(r"(?P<penh>\d{1,2})-(?P<pena>\d{1,2})\s+pen\.\s+(?P<h>\d{1,2})-(?P<a>\d{1,2})\s+a\.e\.t\.\s+\((?P<detail>[^)]*)\)\s*$", re.I)


def parse_uefa_champions_league(text, season, source_id="openfootball_champions_league"):
    if not isinstance(text, str) or not text.strip():
        raise ValueError("UEFA Football.TXT content is empty")
    start_year = int(str(season)[:4])
    current_date = None
    current_round = ""
    rows = []
    expected_matches = expected_teams = None
    for line_number, line in enumerate(text.splitlines(), 1):
        if line.startswith("# Matches"):
            found = re.search(r"(\d+)", line)
            expected_matches = int(found.group(1)) if found else None
        elif line.startswith("# Teams"):
            found = re.search(r"(\d+)", line)
            expected_teams = int(found.group(1)) if found else None

        date_match = _DATE.match(line)
        if date_match:
            month, day, year = date_match.groups()
            if month not in _MONTHS:
                raise ValueError(f"unknown month on line {line_number}: {month}")
            month_num = _MONTHS[month]
            actual_year = int(year) if year else (start_year + 1 if month_num <= 6 else start_year)
            current_date = date(actual_year, month_num, int(day))
            continue

        round_match = _ROUND.match(line)
        if round_match:
            current_round = round_match.group(1).strip()
            continue

        if " v " not in line:
            continue
        match = _MATCH.match(line)
        if not match or current_date is None:
            continue
        local_time, home, away = match.groups()
        home, away = home.strip(), away.strip()
        status, home_goals, away_goals = "scheduled", "", ""
        result_type, reported_score = "scheduled", ""
        penalty_home = penalty_away = ""
        penalty = _PEN.search(away)
        extra = _EXTRA.search(away)
        score = _SCORE.search(away)
        if penalty:
            penalty_home, penalty_away = int(penalty.group("penh")), int(penalty.group("pena"))
            reported_score = penalty.group(0)
            away = away[:penalty.start()].strip()
            status, result_type = "finished_penalties", "penalties"
        elif extra:
            reported_score = extra.group(0)
            away = away[:extra.start()].strip()
            status, result_type = "finished_extra_time", "extra_time"
        elif score:
            home_goals, away_goals = int(score.group("h")), int(score.group("a"))
            reported_score = score.group(0)
            away = away[:score.start()].strip()
            status, result_type = "finished", "regular_time"

        home_code_match = _COUNTRY.search(home)
        away_code_match = _COUNTRY.search(away)
        home_code = home_code_match.group(1) if home_code_match else ""
        away_code = away_code_match.group(1) if away_code_match else ""
        if home_code_match:
            home = home[:home_code_match.start()].strip()
        if away_code_match:
            away = away[:away_code_match.start()].strip()
        if not home or not away:
            continue

        index = len(rows)
        rows.append({
            "match_id": f"{source_id}:ucl:{season}:{index}:{current_date.isoformat()}",
            "source_id": source_id, "competition_id": "UEFA_CL", "league_code": "ucl",
            "season": str(season), "match_date": current_date.isoformat(),
            "home_team": home, "away_team": away, "home_country_code": home_code,
            "away_country_code": away_code, "home_goals": home_goals, "away_goals": away_goals,
            "status": status, "result_type": result_type, "reported_score": reported_score,
            "penalty_home_goals": penalty_home, "penalty_away_goals": penalty_away,
            "round": current_round, "local_time": local_time or "", "kickoff_utc": "",
            "kickoff_time_known": "false", "source_line": line_number,
        })
    if not rows:
        raise ValueError("no UEFA match rows parsed; source format may have changed")
    return rows, {"source_expected_matches": expected_matches, "source_expected_teams": expected_teams}
