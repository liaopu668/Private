"""Batch-import OpenFootball JSON, World Football.TXT and UEFA competition seasons."""
from datetime import datetime, timezone
from urllib.request import Request, urlopen
from .openfootball_ingest import fetch_openfootball_season, parse_openfootball_payload
from .openfootball_world_txt import parse_football_txt
from .openfootball_uefa import parse_uefa_champions_league

def build_season_url(base_url, season, filename):
    if not base_url.startswith("https://raw.githubusercontent.com/openfootball/football.json/"):
        raise ValueError("base URL must point to official OpenFootball football.json raw content")
    return f"{base_url.rstrip('/')}/{season}/{filename}.json"

def build_competition_url(catalog, competition, season):
    fmt = competition.get("format", "football_json")
    if fmt in ("football_txt", "football_uefa_txt"):
        if fmt == "football_uefa_txt":
            default_base = "https://raw.githubusercontent.com/openfootball/champions-league/master"
            allowed = "https://raw.githubusercontent.com/openfootball/champions-league/"
        else:
            default_base = "https://raw.githubusercontent.com/openfootball/world/master"
            allowed = "https://raw.githubusercontent.com/openfootball/world/"
        base = competition.get("base_url", default_base)
        if not base.startswith(allowed):
            raise ValueError("Football.TXT base URL must point to the configured official OpenFootball repository")
        path = competition["path_template"].format(season=season)
        if path.startswith("/") or ".." in path.split("/"):
            raise ValueError("unsafe source path template")
        return f"{base.rstrip('/')}/{path}"
    return build_season_url(competition.get("base_url", catalog["base_url"]), season, competition["openfootball_file"])

def _fetch_world_text(url, timeout=30):
    if not url.startswith("https://raw.githubusercontent.com/openfootball/world/"):
        raise ValueError("only official OpenFootball World raw content is allowed")
    request = Request(url, headers={"User-Agent": "Football-AGI-research/1.0"})
    with urlopen(request, timeout=timeout) as response:
        return response.read().decode("utf-8")

def _fetch_uefa_text(url, timeout=30):
    if not url.startswith("https://raw.githubusercontent.com/openfootball/champions-league/"):
        raise ValueError("only official OpenFootball Champions League raw content is allowed")
    request = Request(url, headers={"User-Agent": "Football-AGI-research/1.0"})
    with urlopen(request, timeout=timeout) as response:
        return response.read().decode("utf-8")


def import_competitions(catalog, seasons, competition_ids=None, fetcher=None,
                        text_fetcher=_fetch_world_text, uefa_text_fetcher=_fetch_uefa_text):
    selected, rows, report = set(competition_ids or []), [], []
    for competition in catalog.get("competitions", []):
        if selected and competition["competition_id"] not in selected:
            continue
        for season in seasons:
            verified_seasons = competition.get("verified_seasons")
            if verified_seasons is not None and str(season) not in {str(x) for x in verified_seasons}:
                report.append({
                    "competition_id": competition["competition_id"], "season": season,
                    "status": "skipped_unverified_season", "rows": 0,
                    "reason": "season is not listed in this competition's verified_seasons catalog"
                })
                continue
            fmt = competition.get("format", "football_json")
            item = {"competition_id": competition["competition_id"], "season": season}
            try:
                url = build_competition_url(catalog, competition, season)
                item["url"] = url
                if fetcher is not None:
                    payload = fetcher(url)
                elif fmt == "football_txt":
                    payload = text_fetcher(url)
                elif fmt == "football_uefa_txt":
                    payload = uefa_text_fetcher(url)
                else:
                    payload = fetch_openfootball_season(url)
                if fmt == "football_txt":
                    imported = parse_football_txt(payload, competition["openfootball_file"], season,
                        source_id=competition.get("source_id", "openfootball_world"))
                elif fmt == "football_uefa_txt":
                    imported, metadata = parse_uefa_champions_league(payload, season,
                        source_id=competition.get("source_id", "openfootball_champions_league"))
                    item.update(metadata)
                else:
                    imported = parse_openfootball_payload(payload, competition["openfootball_file"], season,
                        source_id=competition.get("source_id", catalog.get("source_id", "openfootball_football_json")))
                for row in imported:
                    row["competition_id"] = competition["competition_id"]
                    row["league_code"] = competition["openfootball_file"]
                rows.extend(imported)
                item.update({"status":"imported","rows":len(imported)})
            except Exception as exc:
                item.update({"status":"failed","rows":0,"error":f"{type(exc).__name__}: {exc}"})
            report.append(item)
    return rows, {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "requested_seasons": list(seasons), "requested_competitions": sorted(selected),
        "total_rows": len(rows), "files_attempted": len(report),
        "files_imported": sum(x["status"] == "imported" for x in report),
        "files_failed": sum(x["status"] == "failed" for x in report), "items": report
    }
