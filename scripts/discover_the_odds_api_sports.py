"""Discover active soccer sport keys from The Odds API v4."""
import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from football_agi.odds_collection import build_soccer_sport_catalogue


def fetch_sports(api_key, include_inactive=False, timeout=30):
    url = "https://api.the-odds-api.com/v4/sports" + ("?all=true" if include_inactive else "")
    request = Request(url, headers={"x-api-key": api_key, "Accept": "application/json",
                                    "User-Agent": "FootballAGI-research/1.0"})
    try:
        with urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8")), {
                "http_status": response.status,
                "x_requests_remaining": response.headers.get("x-requests-remaining"),
                "x_requests_used": response.headers.get("x-requests-used"),
                "retrieved_at_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            }
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"provider HTTP {exc.code}: {detail[:1000]}") from exc
    except URLError as exc:
        raise RuntimeError(f"provider connection failed: {exc}") from exc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--all", action="store_true", help="include inactive/off-season sports")
    parser.add_argument("--out", default="data/odds_snapshots/the_odds_api/soccer_sports_catalogue.json")
    args = parser.parse_args()
    api_key = os.environ.get("THE_ODDS_API_KEY")
    if not api_key:
        raise SystemExit("Set THE_ODDS_API_KEY in the environment; never put API keys in source files or CLI args.")
    sports, metadata = fetch_sports(api_key, args.all)
    catalogue = build_soccer_sport_catalogue(sports, metadata["retrieved_at_utc"])
    report = {
        "provider": "the_odds_api_v4",
        "endpoint": "/v4/sports" + ("?all=true" if args.all else ""),
        "retrieval": metadata,
        "soccer_sport_keys": catalogue,
        "count": len(catalogue),
        "note": "Current provider response only; active does not guarantee odds coverage for every market or bookmaker.",
    }
    output = Path(args.out)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
