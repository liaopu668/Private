"""Fetch one The Odds API v4 live/upcoming snapshot and normalize it offline."""
import argparse
import csv
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from football_agi.odds_provider_adapters import normalize_the_odds_api_payload
from football_agi.odds_collection import deduplicate_observation_rows


def fetch_snapshot(sport, regions, markets, api_key, timeout=30):
    query = urlencode({"regions": regions, "markets": markets, "oddsFormat": "decimal"})
    url = f"https://api.the-odds-api.com/v4/sports/{sport}/odds?{query}"
    request = Request(url, headers={"x-api-key": api_key, "Accept": "application/json",
                                    "User-Agent": "FootballAGI-research/1.0"})
    try:
        with urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8")
            return json.loads(body), {
                "http_status": response.status,
                "x_requests_remaining": response.headers.get("x-requests-remaining"),
                "x_requests_used": response.headers.get("x-requests-used"),
                "x_requests_last": response.headers.get("x-requests-last"),
                "retrieved_at_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                "request_url_redacted": f"https://api.the-odds-api.com/v4/sports/{sport}/odds?regions={regions}&markets={markets}&oddsFormat=decimal",
            }
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"provider HTTP {exc.code}: {detail[:1000]}") from exc
    except URLError as exc:
        raise RuntimeError(f"provider connection failed: {exc}") from exc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sport", required=True, help="The Odds API sport key, e.g. soccer_epl")
    parser.add_argument("--regions", default="uk,eu")
    parser.add_argument("--markets", default="h2h,spreads,totals")
    parser.add_argument("--event-map", required=True, help="JSON mapping provider event IDs to internal match IDs")
    parser.add_argument("--out-dir", default="data/odds_snapshots/the_odds_api")
    args = parser.parse_args()
    api_key = os.environ.get("THE_ODDS_API_KEY")
    if not api_key:
        raise SystemExit("Set THE_ODDS_API_KEY in the environment; never put API keys in source files or CLI args.")
    mapping = json.loads(Path(args.event_map).read_text(encoding="utf-8"))
    events, usage = fetch_snapshot(args.sport, args.regions, args.markets, api_key)
    retrieved = usage["retrieved_at_utc"]
    normalized = normalize_the_odds_api_payload(events, mapping, retrieved)
    deduped = deduplicate_observation_rows(normalized["rows"])
    normalized["rows"] = deduped["rows"]
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    stamp = retrieved.replace(":", "").replace("-", "")
    raw_path = out / f"{args.sport}_{stamp}_raw.json"
    rows_path = out / f"{args.sport}_{stamp}_normalized.csv"
    report_path = out / f"{args.sport}_{stamp}_report.json"
    raw_path.write_text(json.dumps(events, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = ["match_id", "source_id", "provider_event_id", "retrieved_at_utc", "kickoff_utc",
              "captured_at_utc", "bookmaker", "market", "phase", "selection", "decimal_odds"]
    with rows_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in normalized["rows"]:
            writer.writerow({key: row.get(key, "") for key in fields})
    report = {
        "provider": "the_odds_api_v4", "sport": args.sport,
        "regions": args.regions, "markets": args.markets,
        "usage": usage, "events_received": len(events),
        "mapped_events": len(normalized["event_metadata"]),
        "unmapped_events": normalized["unmapped_events"],
        "normalized_selection_rows": len(normalized["rows"]),
        "duplicate_observations_dropped": deduped["duplicates_dropped"],
        "same_timestamp_conflicts": deduped["conflicts"],
        "issues": normalized["issues"],
        "raw_file": str(raw_path), "normalized_file": str(rows_path),
        "phase_policy": "observed only; no inferred official opening/live/closing labels",
        "license_status": "published_terms_reviewed_2026-12-28; storage and statistical/ML training permitted subject to no raw-data resale or redistribution",
    }
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
