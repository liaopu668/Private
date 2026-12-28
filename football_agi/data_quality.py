"""Data quality checks for match and odds datasets."""
from collections import defaultdict
from datetime import date, datetime

def _parse_aware_timestamp(value):
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None: raise ValueError("timezone required")
    return parsed

def _parse_match_date(value):
    return date.fromisoformat(str(value))

def _valid_nonnegative_integer(value):
    if value in (None, ""): return False
    try: number = int(value)
    except (TypeError, ValueError, OverflowError): return False
    return str(value).strip() in (str(number), f"{number}.0") and number >= 0

def audit_match_rows(rows):
    issues, seen_ids, seen_fixtures = [], set(), {}
    allowed_statuses = {"finished", "finished_extra_time", "finished_penalties", "scheduled", "postponed", "cancelled", "abandoned"}
    for i, row in enumerate(rows):
        match_id = str(row.get("match_id", "")).strip()
        if not match_id: issues.append({"row":i,"code":"missing_match_id"})
        elif match_id in seen_ids: issues.append({"row":i,"code":"duplicate_match_id","match_id":match_id})
        seen_ids.add(match_id)
        league = str(row.get("league_code", row.get("league", ""))).strip()
        if not league: issues.append({"row":i,"code":"missing_league"})
        match_date = str(row.get("match_date", "")).strip()
        try: parsed_date = _parse_match_date(match_date)
        except (TypeError, ValueError):
            parsed_date = None
            issues.append({"row":i,"code":"invalid_match_date","value":match_date})
        home, away = str(row.get("home_team","")).strip(), str(row.get("away_team","")).strip()
        if not home or not away: issues.append({"row":i,"code":"missing_team"})
        elif home.casefold() == away.casefold(): issues.append({"row":i,"code":"same_home_away_team"})
        status = str(row.get("status","")).strip().lower()
        if status not in allowed_statuses: issues.append({"row":i,"code":"unknown_match_status","status":status})
        hg, ag = row.get("home_goals"), row.get("away_goals")
        if status == "finished":
            if not _valid_nonnegative_integer(hg) or not _valid_nonnegative_integer(ag):
                issues.append({"row":i,"code":"invalid_final_score"})
            elif int(hg)>20 or int(ag)>20:
                issues.append({"row":i,"code":"extreme_final_score","home_goals":int(hg),"away_goals":int(ag)})
        elif hg not in ("",None) or ag not in ("",None):
            issues.append({"row":i,"code":"score_present_for_unfinished_match"})
        if parsed_date and league and home and away:
            key=(league.casefold(),parsed_date.isoformat(),home.casefold(),away.casefold())
            if key in seen_fixtures: issues.append({"row":i,"code":"duplicate_fixture","first_row":seen_fixtures[key]})
            else: seen_fixtures[key]=i
        kickoff=str(row.get("kickoff_utc","") or "").strip()
        if kickoff:
            try: _parse_aware_timestamp(kickoff)
            except (TypeError,ValueError): issues.append({"row":i,"code":"invalid_or_timezone_missing_kickoff_timestamp"})
    return {"rows":len(rows),"issues":issues,"passed":not issues}

def summarize_match_coverage(rows, catalog=None):
    """Expected totals are null unless explicitly configured per competition-season."""
    groups=defaultdict(list)
    for row in rows:
        league=str(row.get("competition_id") or row.get("league_code") or row.get("league") or "").strip() or "UNKNOWN"
        season=str(row.get("season","")).strip() or "UNKNOWN"
        groups[(league,season)].append(row)
    expected={}
    for comp in (catalog or {}).get("competitions",[]):
        for season,count in (comp.get("expected_matches_by_season") or {}).items():
            expected[(comp.get("competition_id"),str(season))]=int(count)
    summaries=[]
    for (league,season),items in sorted(groups.items()):
        dates,teams,rounds=[],set(),defaultdict(int)
        finished=extra_time=penalties=scheduled=postponed=missing_rounds=0
        unique_fixtures=set()
        for row in items:
            try: dates.append(_parse_match_date(row.get("match_date")))
            except (TypeError,ValueError): pass
            for key in ("home_team","away_team"):
                if row.get(key): teams.add(str(row[key]).strip())
            status=str(row.get("status","")).lower()
            if status=="finished": finished+=1
            elif status=="finished_extra_time": extra_time+=1
            elif status=="finished_penalties": penalties+=1
            elif status=="scheduled": scheduled+=1
            elif status=="postponed": postponed+=1
            if row.get("match_date") and row.get("home_team") and row.get("away_team"):
                unique_fixtures.add((str(row["match_date"]),str(row["home_team"]),str(row["away_team"])))
            label=str(row.get("round","") or "").strip()
            if label: rounds[label]+=1
            else: missing_rounds+=1
        expected_count=expected.get((league,season))
        expected_teams = None
        for comp in (catalog or {}).get("competitions",[]):
            if comp.get("competition_id")==league:
                configured=(comp.get("expected_teams_by_season") or {}).get(season)
                expected_teams=int(configured) if configured is not None else None
                break
        summaries.append({
            "league":league,"season":season,"rows":len(items),"finished_matches":finished,
            "extra_time_results":extra_time,"penalty_results":penalties,
            "completed_results":finished+extra_time+penalties,
            "regular_time_eligible_results":finished,
            "scheduled_matches":scheduled,"postponed_matches":postponed,
            "unique_fixtures":len(unique_fixtures),
            "unique_teams":len(teams),"expected_teams":expected_teams,
            "team_count_complete":(len(teams)==expected_teams if expected_teams is not None else None),"date_start":min(dates).isoformat() if dates else None,
            "date_end":max(dates).isoformat() if dates else None,"distinct_match_dates":len(set(dates)),
            "round_coverage_available":bool(rounds),"reported_rounds":len(rounds),
            "round_match_counts":dict(sorted(rounds.items())),
            "matches_without_round_label":missing_rounds,"expected_matches":expected_count,
            "coverage_ratio":(finished+extra_time+penalties)/expected_count if expected_count else None})
    return summaries

def audit_odds_rows(rows):
    issues,grouped=[],defaultdict(list)
    for i,row in enumerate(rows):
        try:
            if float(row["decimal_odds"])<=1: raise ValueError
        except (KeyError,TypeError,ValueError): issues.append({"row":i,"code":"invalid_decimal_odds"})
        captured=None
        try: captured=_parse_aware_timestamp(row.get("captured_at_utc",""))
        except (TypeError,ValueError): issues.append({"row":i,"code":"invalid_or_timezone_missing_capture_timestamp"})
        kickoff_value=row.get("kickoff_utc")
        if kickoff_value and captured is not None:
            try:
                if captured>=_parse_aware_timestamp(kickoff_value): issues.append({"row":i,"code":"odds_not_strictly_pre_kickoff"})
            except (TypeError,ValueError): issues.append({"row":i,"code":"invalid_or_timezone_missing_kickoff_timestamp"})
        if not row.get("selection"): issues.append({"row":i,"code":"missing_selection"})
        key=(row.get("match_id"),row.get("market"),row.get("captured_at_utc"),row.get("bookmaker"))
        grouped[key].append(row.get("selection"))
    for key,selections in grouped.items():
        if len(selections)!=len(set(selections)): issues.append({"group":key,"code":"duplicate_market_selection"})
    return {"rows":len(rows),"issues":issues,"passed":not issues}
