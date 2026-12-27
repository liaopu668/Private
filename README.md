# Football AGI

Research-grade football forecasting scaffold. V47.0 adds licensed-source governance, OpenFootball result ingestion, dataset audits and leakage-aware training-row construction. This remains an engineering baseline, not a validated betting system.

## Implemented

- CSV match/odds ingestion and UTC parsing for timestamped odds.
- OpenFootball season JSON importer for fixtures and final results.
- Source registry with licence eligibility flags.
- Match and odds data quality audits.
- Prior-match-only team form features for 1X2 training rows.
- Time-decayed team ratings, market movement, lineup timestamp gate.
- Dixon-Coles score model, model/market probability blend, Monte Carlo sampling.
- Chronological walk-forward evaluation and GitHub Actions CI.

## Data source and licence policy

The repository includes `data/source_registry.json`. The current free results source is OpenFootball, whose project describes its football.json data as CC0/public domain. It supplies fixtures/results, not a comprehensive odds history. The world repository lists selected Asian competitions including China and Japan.

Football-Data.co.uk offers historical results, odds and match statistics, but its current fair-use policy excludes commercial and AI data-training projects without permission. It is explicitly marked `allowed_for_model_training: false` in our registry. Do not use it to train this model unless the provider grants the required permission.

Sources:
- https://github.com/openfootball/football.json
- https://github.com/openfootball/world
- https://football-data.co.uk/contact.php

## Import a season

Use an official raw URL for the league and season, for example the OpenFootball JSON path convention:

```bash
PYTHONPATH=. python scripts/import_openfootball.py \
  --url https://raw.githubusercontent.com/openfootball/football.json/master/2025-26/en.1.json \
  --league en.1 --season 2025-26 --out data/england_premier_league_2025_26.csv
```

The importer preserves the match date and leaves `kickoff_utc` blank when the source does not provide a kickoff time. It does not fabricate a time from a date-only record.

Audit normalized data:

```bash
PYTHONPATH=. python scripts/audit_dataset.py --matches data/england_premier_league_2025_26.csv
PYTHONPATH=. pytest -q
```

## Training data preparation

`football_agi/training_dataset.py` constructs simple 1X2 training rows from each team's prior completed matches. It creates target-match features before adding that match's result to team history. This avoids direct target-result leakage, but it is a baseline feature builder, not a complete model trainer.

## Important limitations

- No real historical dataset has been imported into this repository yet.
- OpenFootball result data does not provide the required historical opening/live/closing odds snapshots.
- Do not infer precise kickoff times where the source only provides dates.
- Player lineups, injuries, xG and weather require separately sourced, timestamped and licence-cleared datasets.
- The current baseline feature builder uses date ordering and prior completed results; simultaneous fixtures on the same date need kickoff timestamps or a conservative same-day exclusion rule before rigorous evaluation.
- No trained parameters, model-vs-market performance comparison, profitability or accuracy improvement is claimed.

## Reproducibility and evaluation

Run:

```bash
pip install -r requirements.txt
PYTHONPATH=. pytest -q
```

Use chronological splits, reserve a final untouched test period, and report 1X2 accuracy, Log Loss, Brier, calibration error, scoreline Top-1/Top-3, totals-market metrics and benchmarks by league/season. Fit all blend weights and calibration parameters only on training/validation windows.
