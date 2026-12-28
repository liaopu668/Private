# Football AGI

Research-grade football forecasting scaffold. V47.1 strengthens identity resolution, market snapshot alignment and timestamp quality gates. This remains an engineering baseline, not a validated betting system.

## Implemented

- CSV match/odds ingestion and timezone-aware UTC parsing.
- OpenFootball season JSON importer for fixtures and final results.
- Source registry with licence eligibility flags.
- Unicode-safe team-name normalization and explicit, auditable aliases.
- Odds snapshots aligned by selection key rather than array position.
- Odds capture timestamps must be timezone-aware and strictly before kickoff when kickoff is known.
- Match and odds data quality audits.
- Prior-match-only team form features with same-calendar-day leakage prevention.
- Time-decayed team ratings, market movement, lineup timestamp gate.
- Dixon-Coles score model, model/market probability blend, Monte Carlo sampling.
- Chronological walk-forward evaluation and GitHub Actions CI.

## Data source and licence policy

OpenFootball describes its football.json fixtures/results data as CC0/public domain. It does not provide a comprehensive historical odds archive. Verify league and season coverage before import.

Football-Data.co.uk offers historical results, odds and match statistics, but its fair-use policy excludes commercial and AI data-training projects without permission. It is marked `allowed_for_model_training: false`; do not use it for model training without explicit written permission covering the intended use.

Sources:
- https://github.com/openfootball/football.json
- https://github.com/openfootball/world
- https://football-data.co.uk/contact.php

## Import and audit

```bash
PYTHONPATH=. python scripts/import_openfootball.py \
  --url https://raw.githubusercontent.com/openfootball/football.json/master/2025-26/en.1.json \
  --league en.1 --season 2025-26 --out data/england_premier_league_2025_26.csv
PYTHONPATH=. python scripts/audit_dataset.py --matches data/england_premier_league_2025_26.csv
PYTHONPATH=. pytest -q
```

The importer preserves match date and leaves `kickoff_utc` blank if the source provides no kickoff time. It never fabricates kickoff times.

## Team identity and odds snapshots

Use `football_agi.team_names.TeamNameResolver` with `data/team_aliases.json`. Bundled aliases are a starter set, not a complete global registry. Unknown names remain unchanged for manual review; fuzzy matching is deliberately disabled to avoid merging distinct clubs.

Every odds snapshot needs explicit selection labels (e.g. H/D/A) paired with decimal prices. Opening-to-latest movement aligns by selection label. Snapshots must share match, market and bookmaker identifiers.

When kickoff is known, each odds capture must be strictly earlier than kickoff. Date-only fixtures cannot support this temporal check and should not be used for timestamp-sensitive odds evaluation until a verified kickoff timestamp is available.

## Training and evaluation limitations

No real historical dataset has been imported into this repository yet. OpenFootball provides results/fixtures, not opening/live/closing odds history. Player lineups, injuries, xG and weather require separately sourced, timestamped and licence-cleared datasets.

The feature builder uses prior completed matches and excludes all same-day results when exact kickoff ordering is unavailable. It is a baseline feature builder, not a trained model. No accuracy, ROI, profitability or model improvement is claimed.

Use chronological train/validation/test splits, reserve a final untouched test period, and report 1X2 accuracy, Log Loss, Brier score, calibration error, scoreline Top-1/Top-3 and market-specific metrics. Fit blend weights and calibration parameters only on training/validation windows.

## V48.0 SQLite data warehouse

V48 adds an append-only SQLite store for normalized match records and bookmaker odds snapshots, plus a candidate catalog for five European top-flight leagues. The catalog lists likely OpenFootball paths; it is not a guarantee that every league-season file exists. Verify each URL and record import counts before treating coverage as complete.

Build the match store from the normalized CSV produced by the OpenFootball importer:

```bash
PYTHONPATH=. python scripts/build_data_store.py \
  --db data/football.sqlite \
  --matches data/england_premier_league_2025_26.csv
```

Import odds only after the source licence has been reviewed and explicitly cleared for the intended use:

```bash
PYTHONPATH=. python scripts/build_data_store.py \
  --db data/football.sqlite \
  --matches data/england_premier_league_2025_26.csv \
  --odds data/odds_normalized.csv \
  --odds-source-id licensed_provider_x \
  --confirm-odds-license-cleared
```

The odds store is idempotent for repeated imports, retains snapshot capture times and phase labels, separates each selection into its own row, rejects unknown match IDs, and enforces pre-kickoff capture when kickoff is known. The licence flag is an operator attestation, not an automated legal determination. Do not set it without documented permission.

No odds have been downloaded or imported as part of this code change. The database file is created locally by the user when running the command; no fabricated sample history is included.


## V48.1 batch competition importer

The batch importer reads the candidate league catalog and attempts every requested league/season file. It writes a normalized CSV and a JSON report listing imported files, missing/failed files and row counts. A failed file is not silently treated as zero fixtures.

```bash
PYTHONPATH=. python scripts/import_openfootball_batch.py \
  --seasons 2024-25 2025-26 \
  --out data/matches_batch.csv \
  --report data/import_report.json
```

Limit to selected catalog IDs, for example:

```bash
PYTHONPATH=. python scripts/import_openfootball_batch.py \
  --seasons 2025-26 --competitions ENG1 GER1 ESP1 \
  --out data/matches_2025_26.csv --report data/import_report_2025_26.json
```

The odds CSV header template is in `data/odds_normalized_template.csv`. Required fields are match_id, captured_at_utc (timezone-aware), bookmaker, market, phase, selection and decimal_odds. Keep one row per selection per snapshot. Only import odds from a source whose licence has been reviewed and cleared; the CLI's explicit confirmation flag is an operator assertion, not legal advice.

The catalog is a set of candidate file paths, not a guarantee of historical coverage. OpenFootball states that the latest-season datasets are auto-updated daily, while upstream Football.TXT inputs are not necessarily updated daily. Check the per-run report and source coverage before modelling.

