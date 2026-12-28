"""Batch-import candidate OpenFootball competition/season files with an audit report."""
from datetime import datetime, timezone
from .openfootball_ingest import fetch_openfootball_season, parse_openfootball_payload


def build_season_url(base_url, season, filename):
    if not base_url.startswith("https://raw.githubusercontent.com/openfootball/football.json/"):
        raise ValueError("base URL must point to official OpenFootball football.json raw content")
    return f"{base_url.rstrip('/')}/{season}/{filename}.json"


def import_competitions(catalog, seasons, competition_ids=None, fetcher=fetch_openfootball_season):
    selected = set(competition_ids or [])
    rows, report = [], []
    for competition in catalog.get("competitions", []):
        if selected and competition["competition_id"] not in selected:
            continue
        for season in seasons:
            url = build_season_url(catalog["base_url"], season, competition["openfootball_file"])
            item = {"competition_id": competition["competition_id"], "season": season, "url": url}
            try:
                payload = fetcher(url)
                imported = parse_openfootball_payload(
                    payload, competition["openfootball_file"], season,
                    source_id=catalog.get("source_id", "openfootball_football_json"))
                for row in imported:
                    row["competition_id"] = competition["competition_id"]
                    row["league_code"] = competition["openfootball_file"]
                rows.extend(imported)
                item.update({"status": "imported", "rows": len(imported)})
            except Exception as exc:
                item.update({"status": "failed", "rows": 0, "error": f"{type(exc).__name__}: {exc}"})
            report.append(item)
    return rows, {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "requested_seasons": list(seasons),
        "requested_competitions": sorted(selected),
        "total_rows": len(rows),
        "files_attempted": len(report),
        "files_imported": sum(x["status"] == "imported" for x in report),
        "files_failed": sum(x["status"] == "failed" for x in report),
        "items": report,
    }
