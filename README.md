# Football AGI

Research-grade football forecasting scaffold. V58.0 adds filename-based season fallback for registry audits and makes explicit alias resolution semantics testable. V54.0 adds verified European league and UEFA Champions League source ingestion, season staging and extra-time/penalty result separation. V53.0 adds canonical fixture identity, Unicode-safe team normalization and season coverage audits. V51.0 strengthens match integrity auditing, league-season coverage reporting and optional team-alias review. This remains an engineering baseline, not a validated betting system.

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





## V84.0 provider terms and live-odds readiness

The Odds API published Terms and Conditions (updated 2026-08-31) permit indefinite storage and statistical/ML training, and permit commercial user-facing analytics provided raw odds are not resold or redistributed as a standalone feed. The provider registry records this permission with the no-raw-redistribution restriction. The free Starter plan advertises 500 credits/month and no historical odds; live odds cost 1 credit per region per market, while historical odds cost 10 credits per region per market and require a paid plan.

Candidate sport keys are recorded for ENG1, GER1, ESP1, ITA1, FRA1 and UEFA_CL, but must be confirmed from an authenticated runtime `/sports` response. The provider's public bookmaker directory reviewed 2026-12-28 does not list Crown. Therefore this source can support multi-bookmaker comparison but is not a Crown odds feed. No API key is currently configured and no live odds have yet been collected. Add `THE_ODDS_API_KEY` under repository Settings → Secrets and variables → Actions, then manually run the `Discover The Odds API soccer coverage` workflow. It stores the current authenticated `/sports` response as an artifact without consuming odds quota. Review actual active sport keys and bookmaker coverage before creating the event map or collecting odds; never commit the key.

## V83.0 historical model evaluation

V83 adds registry-gated historical evaluation for five European domestic leagues and the UEFA Champions League. Each competition is fitted independently with a time-decayed Dixon-Coles model. Temperature calibration is fitted on the validation period only; all reported test metrics use a later untouched chronological period. The report also compares against a smoothed outcome-frequency baseline estimated from training data only.

The current CI run successfully evaluated all five domestic leagues and the Champions League. The Champions League fit uses stronger shrinkage and a larger optimizer evaluation budget because its team population is substantially more heterogeneous across seasons. A competition can still be reported as failed rather than silently omitted.

This remains a result-only evaluation. Historical bookmaker odds, verified lineups, injuries, tactical event feeds and in-play state data are not included in this evaluation. The model-vs-baseline comparison does not establish an advantage over bookmaker markets or profitability. CI stores the JSON evaluation report as the `football-historical-evaluation` artifact.

## League-wise historical evaluation

After the source-registry audit and eligible training-set build, run the chronological Dixon-Coles evaluation separately for each competition:

```bash
PYTHONPATH=. python scripts/run_historical_league_evaluation.py \
  --registry data/source_registry.json \
  --aliases data/team_aliases.json \
  --competitions ENG1 GER1 ESP1 ITA1 FRA1 UEFA_CL \
  --minimum-successes 5 --allow-partial \
  --out artifacts/football_historical_evaluation.json
```

Each competition is fitted independently. Training uses the oldest chronological block, temperature calibration is fitted on validation only, and metrics are reported on the untouched latest test block. The report includes optimizer diagnostics, split boundaries and sample sizes. The workflow does not evaluate bookmaker odds, betting edge or ROI. A failed competition is reported explicitly; the five domestic leagues are required to complete for the CI evaluation gate, while UEFA Champions League is reported separately because its participant count and competition format differ across seasons.

## Source registry audit

Before building training datasets, run the repository source-registry audit. It checks source IDs, recorded training permissions, file-level eligibility, staged-file existence and CSV readability. It does not independently determine legal rights; the recorded licence review remains an operator responsibility.

```bash
PYTHONPATH=. python scripts/audit_source_registry.py --registry data/source_registry.json --root .
PYTHONPATH=. pytest -q
```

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

Verified match-result and fixture snapshots are staged under `data/staging/europe/`: five European top flights for 2025-26 and 2026-27, plus UEFA Champions League 2025-26. The 2025-26 top-flight seasons are complete source snapshots except one Ligue 1 fixture still marked scheduled; 2026-27 is an in-progress snapshot. The China/Japan 2025 Football.TXT files remain research-only because file-level provenance review is pending. OpenFootball does not provide opening/live/closing odds history. Player lineups, injuries, xG and weather require separately sourced, timestamped and licence-cleared datasets.

The feature builder uses prior completed matches and excludes all same-day results when exact kickoff ordering is unavailable. UEFA extra-time and penalty decisions are stored separately; only regulation-time results are eligible for standard 1X2 and scoreline targets. It is a baseline feature builder, not a trained model. No accuracy, ROI, profitability or model improvement is claimed.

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



## V49.0 fitted training baseline

V49 adds a date-only normalized-match loader, calendar-date grouped chronological splits, and a fitted independent-Poisson attack/defence baseline. The loader preserves an unknown kickoff as `None`; it never converts a date-only fixture into midnight UTC. The date-grouped split keeps every match on one calendar date in exactly one of train, validation or test.

Install dependencies and run tests:

```bash
pip install -r requirements.txt
PYTHONPATH=. pytest -q
```

Example training flow (after importing and quality-auditing the normalized match CSV):

```python
from football_agi.data_io import load_normalized_matches_csv
from football_agi.temporal_split import chronological_date_split
from football_agi.poisson_fit import fit_poisson_model, predict_goal_rates
from football_agi.poisson_dc import score_matrix, summarize_1x2

matches = load_normalized_matches_csv("data/matches_batch.csv")
finished = [m for m in matches if m["status"] == "finished"]
splits = chronological_date_split(finished, 0.70, 0.15)
model = fit_poisson_model(splits["train"])
home_rate, away_rate = predict_goal_rates(model, "Home FC", "Away FC")
matrix = score_matrix(home_rate, away_rate, max_goals=8)
print(summarize_1x2(matrix))
```

Important: the fitted model above is an independent-Poisson baseline, not yet the full Dixon-Coles likelihood. Use the validation period for model selection and calibration; keep the test period untouched until final evaluation. A date-only source cannot support intraday ordering or reliable odds-to-kickoff time gates. Do not merge date-only matches with timestamped odds as if exact kickoff times were known. SciPy's `minimize` interface is used for regularized maximum-likelihood fitting; optimizer success and sample size are returned with the fitted parameters. See the [SciPy optimization documentation](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.minimize.html).

No real match data was imported and no out-of-sample performance or betting return is claimed by this release.


## V49.1 Dixon-Coles fitting and validation-only tuning

V49.1 adds a regularized maximum-likelihood Dixon-Coles estimator for team attack/defence, home advantage and low-score dependence parameter `rho`. It uses the four standard low-score correction cases (0-0, 0-1, 1-0, 1-1); invalid/non-positive correction factors are rejected by the objective. The estimator requires at least 20 completed matches and should be fitted within a compatible competition/scoring environment. It does not yet implement time-decay weighting or hierarchical cross-league priors.

Validation-only utilities now fit:
- Scalar probability temperature by minimizing validation multiclass Log Loss.
- Model/market blend weight by minimizing validation Log Loss, including pure-market and pure-model endpoints.
- Expected calibration error and scoreline Top-k accuracy.

Example:

```python
from football_agi.poisson_fit import fit_dixon_coles_model, predict_goal_rates
from football_agi.poisson_dc import score_matrix, summarize_1x2

model = fit_dixon_coles_model(splits["train"])
home_rate, away_rate = predict_goal_rates(model, "Home FC", "Away FC")
matrix = score_matrix(home_rate, away_rate, rho=model["rho"])
print(summarize_1x2(matrix), "rho=", model["rho"])
```

Fit temperature and blend weight using only `splits["validation"]` forecasts and labels. Do not use the final test period to choose either parameter. After tuning, evaluate once on the untouched test period and report sample count alongside Log Loss, Brier, accuracy, ECE and scoreline Top-1/Top-3. The synthetic tests validate software behavior only; they are not evidence of real-world predictive skill or profitability.


### V49.1 end-to-end chronological training command

The CLI filters to one competition, splits completed fixtures by calendar date, fits Dixon-Coles only on the training period, fits scalar temperature only on validation forecasts, and evaluates once on the untouched test period:

```bash
PYTHONPATH=. python scripts/train_model.py \
  --matches data/matches_batch.csv \
  --league ENG1 \
  --model-out artifacts/eng1_dc_model.json \
  --report-out artifacts/eng1_test_report.json
```

The command requires at least 60 completed matches in the selected competition and at least 20 matches in both train and validation splits. It reports test 1X2 accuracy, Log Loss, Brier, ECE and scoreline Top-1/Top-3, with sample counts and split date boundaries. The scoreline matrix is not temperature-adjusted; temperature calibration is applied to 1X2 probabilities. This is an initial research pipeline: it does not yet include market odds, rolling-origin re-training, time-decay weighting, hierarchical league priors or a separate scoreline calibration layer.


## V50.0 time-decayed Dixon-Coles and rolling-origin folds

V50.0 adds exponential recency weighting to the Dixon-Coles weighted log-likelihood. The default decay rate is 0.003 per calendar day; weights are normalized to mean one so the ridge penalty remains on a comparable scale. The reference date defaults to the latest training match date, or can be set explicitly to a training cutoff. Date-only records remain calendar dates; no synthetic kickoff time is introduced. Set `decay_rate_per_day=0` for the unweighted estimator. The fitted artifact records the decay rate, reference date and effective sample size. The decay rate is a model-selection parameter: choose it using rolling validation only, never the final holdout.

A rolling-origin splitter creates expanding training windows and forward test windows, strictly enforcing training dates before test start and keeping same-date fixtures together:

```python
from football_agi.temporal_split import rolling_origin_splits
folds = rolling_origin_splits(
    matches,
    test_start_dates=["2025-01-01", "2025-02-01", "2025-03-01"],
    test_window_days=28,
    min_train_matches=20,
)
```

These folds are a leakage-control primitive. A valid performance claim still requires real, identity-resolved historical data, pre-match timestamps for market features, and evaluation over multiple untouched forward windows. The default decay rate is a starting hyperparameter, not a claimed optimum.


Run an expanding-window evaluation using explicit forward test starts (use non-overlapping starts if each match should be counted once):

```bash
PYTHONPATH=. python scripts/rolling_backtest.py \
  --matches data/matches_batch.csv \
  --league ENG1 \
  --test-starts 2025-01-01 2025-02-01 2025-03-01 \
  --window-days 28 --min-train 60 \
  --decay-rate-per-day 0.003 \
  --out artifacts/eng1_rolling_report.json
```

The rolling report stores each fold's date boundaries, training/test counts, effective sample size and forecast metrics. Overlapping test windows can double-count fixtures; the report explicitly warns about this. The current CLI does not optimize the decay rate: compare candidate rates on validation folds, then lock the choice before a final untouched evaluation.


## V51.0 data integrity and coverage audit

V51 expands the normalized match audit to detect missing league identifiers, invalid calendar dates, unknown statuses, duplicate match IDs, duplicate league/date/home/away fixtures, same-team fixtures, malformed or negative final scores, implausibly extreme score values and malformed timezone-aware kickoff timestamps. The audit emits machine-readable issue codes and exits non-zero when match or odds integrity checks fail.

Coverage summaries are grouped by league and season and include total rows, completed matches, unique teams, first/last match dates and distinct match dates. Optionally review unresolved team names against the explicit alias registry:

```bash
PYTHONPATH=. python scripts/audit_dataset.py \
  --matches data/matches_batch.csv \
  --odds data/odds_normalized.csv \
  --aliases data/team_aliases.json
```

Unknown team names are reported for manual review; fuzzy matching is not used and unresolved aliases do not silently merge clubs. Coverage statistics describe the file supplied and do not prove complete season coverage. The current audit does not infer postponed/rescheduled fixture identity across different dates, nor does it verify source provenance automatically. Keep the source ID, licence evidence and import report with each dataset.


## V52.0 Asian league source adapter

V52 adds an importer for OpenFootball World Football.TXT schedules/results alongside the existing JSON importer. The catalog includes China Super League (CSL1; calendar-year paths observed for 2018–2025) and Japan J1 League (JPN1; 2019–2025). Example 2025 files:
- China: https://github.com/openfootball/world/blob/master/asia/china/2025_cn1.txt
- Japan: https://github.com/openfootball/world/blob/master/asia/japan/2025_jp1.txt

Import Asian calendar-year seasons separately from European YYYY-YY seasons:

```bash
PYTHONPATH=. python scripts/import_openfootball_batch.py \
  --competitions CSL1 JPN1 \
  --seasons 2019 2020 2021 2022 2023 2024 2025 \
  --out data/asian_matches_2019_2025.csv \
  --report data/asian_import_report_2019_2025.json
```

The catalog records observed paths, not guaranteed completeness. Each file is fetched and reported independently. Football.TXT local clock times are preserved in `local_time`; `kickoff_utc` remains blank and `kickoff_time_known=false` because no verified timezone conversion is supplied. JSON local time is also retained without treating it as UTC.

The World repository README declares a public-domain dedication, but file-level source provenance may still need review. The source registry therefore marks `openfootball_world` as not cleared for production model training pending provenance review. Importing/staging data is not equivalent to permission to train. See https://github.com/openfootball/help/issues/80.

The parser imports match dates, teams, local clock strings, full-time scores and postponed/scheduled status. It does not parse halftime scores, venues, referees or events.


## V53.0 canonical fixture identity and season coverage

V53 adds deterministic cross-source fixture keys based on competition, calendar date, home team and away team. Keys are independent of provider match IDs and source row order. Only exact normalized names and explicitly configured aliases are resolved; fuzzy club merging and automatic postponed/rescheduled matching are disabled. Original source match IDs remain intact, and duplicate canonical fixtures are reported rather than silently deleted.

The team-name normalizer preserves Unicode letters and digits, including Chinese and Japanese club names. The audit report adds canonical fixture collision checks, observed round labels/counts and missing-round-label counts. Expected match totals and coverage ratios remain null unless an operator explicitly configures `expected_matches_by_season` in the competition catalog; no generic league format is assumed.

Run:

```bash
PYTHONPATH=. python scripts/audit_dataset.py \
  --matches data/matches_batch.csv \
  --aliases data/team_aliases.json \
  --catalog data/competition_catalog.json
```

The identity key does not infer that a postponed fixture and its later rescheduled date are the same event. Review source IDs and rescheduling evidence manually before consolidating those records. A duplicate identity is an audit finding, not an instruction to discard a row.


### V53 source completeness warning for 2025 Asian seasons

A direct scan of the upstream 2025 Football.TXT files found all declared fixture rows (CSL 240; J1 380), but only 79 CSL fixtures and 136 J1 fixtures currently contain full-time scores in those files; the remaining entries are largely schedule-only. These files therefore must not be treated as complete historical result seasons or used as a full-season training set. The catalog records the declared season totals so the audit can expose result coverage ratios after import. This is a source snapshot observation. The two CSV files are staged under `data/staging/` with an import report; they are not approved for model training.


### Staged 2025 Asian datasets

- `data/staging/openfootball_world_csl1_2025.csv`: 240 fixtures; 79 finished, 160 scheduled, 1 postponed; 32.92% result coverage.
- `data/staging/openfootball_world_jpn1_2025.csv`: 380 fixtures; 136 finished, 244 scheduled; 35.79% result coverage.
- `data/staging/openfootball_world_2025_import_report.json`: source blob SHAs, row counts, date spans and staging status.

Both files preserve source line numbers, matchday labels and local clock strings. UTC kickoff fields remain blank. The CI suite audits row integrity, canonical fixture uniqueness and the configured season coverage. The source registry explicitly blocks these files from model training pending file-level provenance review.


## V54.0 European and UEFA Champions League source ingestion

V54 adds the separate OpenFootball Champions League Football.TXT parser and batch-import path, alongside the five-league football.json importer. The verified staged datasets are:

- Five top flights (ENG1, GER1, ESP1, ITA1, FRA1): 2025-26 and 2026-27 snapshots.
- UEFA Champions League (UEFA_CL): 2025-26, 189 matches and 36 teams, from the dedicated `openfootball/champions-league` repository.
- Full row counts, result counts, source blob SHAs and coverage metadata: `data/staging/europe/european_2025_2027_import_report.json`.

2025-26 league snapshots contain 1,752 fixture rows; 1,751 are marked finished and one Ligue 1 row remains scheduled in the source snapshot. The 2026-27 league snapshots contain 1,752 fixture rows, of which 250 are currently marked finished and 1,502 scheduled. The UCL file contains 186 regulation-time results, two extra-time decisions and one penalty decision. Extra-time/penalty results are retained for audit but excluded from standard 90-minute targets.

All local kickoff clock strings are preserved without fabricating UTC timestamps. The current season is a snapshot and must be refreshed from the upstream source before each new modelling run. Source hashes and the exact staged paths are recorded in `data/source_registry.json`.

Run the batch importer for the five top flights and the verified UCL season:

```bash
PYTHONPATH=. python scripts/import_openfootball_batch.py \
  --seasons 2025-26 2026-27 \
  --competitions ENG1 GER1 ESP1 ITA1 FRA1 UEFA_CL \
  --out data/staging/europe/reimported_matches.csv \
  --report data/staging/europe/reimport_report.json
```

Note: only the 2025-26 UCL path was verified. A 2026-27 UCL source file was not found and is intentionally not listed as available. Do not infer its availability.


## V55.0 historical European training data expansion

V55 stages four additional historical seasons (2021-22 through 2024-25) for the five European top flights and UEFA Champions League. The 24 new CSV snapshots are stored under `data/staging/europe/`; source repository blob SHAs, fixture counts and result coverage are recorded in `data/staging/europe/european_historical_2021_2025_import_report.json`.

The five top-flight leagues contribute 7,156 fixture rows across the four seasons. The UCL files contribute 564 rows. Total historical addition: 7,720 fixtures. The 2024-25 Italian Serie A file contains 380 fixture rows but only 370 full-time scores; ten unscored rows remain scheduled and are not targets. Across UCL, extra-time and penalty decisions are retained for audit but excluded from 90-minute target labels. Match dates and local clock strings are preserved; no UTC kickoff time is fabricated.

The historical JSON datasets are declared CC0/public domain by OpenFootball. UCL Football.TXT files are from the dedicated CC0-1.0 Champions League repository. These are result/fixture data only, not bookmaker odds. No historical odds or match-level market features are inferred from them.

Run the audit tests and then build model-specific training rows:

```bash
PYTHONPATH=. pytest -q
PYTHONPATH=. python scripts/audit_dataset.py --matches data/staging/europe/eng1_2024-25.csv --catalog data/competition_catalog.json
```

A season being staged does not by itself prove model readiness. Inspect the historical staging CI checks and coverage report; team aliases, competition identity and time-ordered out-of-sample validation remain separate gates.

## V56.0 audited unified training dataset

V56 adds a reproducible dataset builder that scans staged European CSV files, applies only explicit team aliases, audits cross-file fixture identity, rejects duplicate fixtures, and constructs prior-match-only team-form features. It excludes extra-time and penalty-decision rows from regulation-time 1X2 targets. Same-calendar-day results are added to team history only after all features for that date are generated. Feature rows are then split chronologically into train, validation and test partitions.

Run:

```bash
PYTHONPATH=. python scripts/build_training_dataset.py \
  --input-dir data/staging/europe \
  --aliases data/team_aliases.json \
  --out data/processed/europe_1x2_features.csv \
  --report data/processed/europe_1x2_build_report.json
```

The report lists source-file inventory, status counts, identity audit, unresolved team names, output counts and date boundaries. Unknown team names are preserved and reported; fuzzy matching is disabled. Extend `data/team_aliases.json` only with source-verified aliases. The builder fails closed on duplicate fixtures or invalid identity rows. This release creates the reproducible pipeline, not a claim that the model has been trained or validated; actual output generation and out-of-sample evaluation must be run and reviewed separately.

## V57.0 cross-season team identity registry

V57 scans all staged competition CSVs and creates a reviewable team-name registry with normalized keys, observed source names, frequency, competitions, seasons and source IDs. Unicode/case/diacritic/punctuation normalization is deterministic; it does not prove legal club identity. Fuzzy matching and automatic translation/rename merging are prohibited. Names not explicitly covered by the alias file are placed in a review queue.

Run:

```bash
PYTHONPATH=. python scripts/audit_team_registry.py \
  --input-dir data/staging/europe \
  --aliases data/team_aliases.json \
  --out data/processed/team_identity_audit.json
```

Review `unresolved_review_queue` against source documentation before adding aliases. Then rerun the V56 dataset builder. The identity registry is an audit artifact, not an assertion that similarly named clubs are the same legal entity.


## V58.0 team registry audit hardening

V58 corrects the alias-review test semantics: a name explicitly listed in the alias registry is considered explicitly resolved, while a similar-looking name not present in that registry remains unresolved. The registry scanner now infers a missing season label only when the staged filename contains an explicit season token (for example, `eng1_2021-22.csv`); a season value in the CSV always takes precedence. No club identities are inferred from fuzzy similarity, and no source IDs or competition IDs are fabricated.

Run the audit:

```bash
PYTHONPATH=. python scripts/audit_team_registry.py \\
  --input-dir data/staging/europe \\
  --aliases data/team_aliases.json \\
  --out data/processed/team_identity_audit.json
```


## V59.0 team-by-competition-season participation audit

V59.0 adds a separate audit of each team's appearances by competition and season. It reports observed names, explicit-alias canonical name, home/away appearances, fixture statuses, date span and source files. When a CSV has no season column, the audit uses an explicit season token in the filename. Competition changes are emitted as a manual review queue only; the script does not claim promotion, relegation or legal-club continuity from competition labels alone.

Run:

```bash
PYTHONPATH=. python scripts/audit_team_seasons.py \\
  --input-dir data/staging/europe \\
  --aliases data/team_aliases.json \\
  --out data/processed/team_season_audit.json
```

Review `competition_transition_review_queue` against authoritative competition records before updating aliases or assigning promotion/relegation labels.


## V60.0 common-cohort Dixon-Coles versus market evaluation

V60 adds `scripts/compare_model_market.py`. It evaluates calibrated Dixon-Coles, a proportional no-vig 1X2 market baseline, and a model/market blend on the exact same untouched test fixtures. The market snapshot must match one explicitly selected bookmaker, market=1X2 and phase (opening/live/closing), and must have been captured strictly before a verified kickoff timestamp. Selection labels are aligned by H/D/A (1/X/2 aliases are accepted); ambiguous or incomplete snapshots are excluded.

Temperature calibration and blend weight are fitted only on the validation fixtures that also have valid odds. The final test period is used once for reporting. The market de-vig method is proportional normalization of reciprocal decimal odds; it is not Shin. Date-only fixtures without verified kickoff timestamps are not eligible for market comparison.

Example:

```bash
PYTHONPATH=. python scripts/compare_model_market.py \\
  --matches data/normalized_matches.csv \\
  --odds data/odds_normalized.csv \\
  --league ENG1 \\
  --bookmaker BOOKMAKER_ID \\
  --phase closing \\
  --out artifacts/eng1_market_comparison.json
```

The report includes train/validation/test boundaries, market coverage, validation-only tuning parameters, and test Log Loss, Brier, accuracy and ECE for all three forecasts on the common cohort. It does not calculate ROI or claim betting profitability. No market comparison can be run until timestamped odds are collected and mapped to internal fixtures.


## V61.0 multi-bookmaker odds collection adapter

V61 adds a source-neutral normalized odds adapter and an optional The Odds API v4 collection pilot. The live collector reads `THE_ODDS_API_KEY` from the environment, requests decimal prices, preserves raw JSON, exports normalized selection rows, records provider quota headers and emits a report of unmapped events. Event-to-match linking is explicit through a JSON map; no fuzzy team matching is performed.

Example:

```bash
export THE_ODDS_API_KEY="YOUR_KEY"
PYTHONPATH=. python scripts/collect_the_odds_api.py \\
  --sport soccer_epl \\
  --regions uk,eu \\
  --markets h2h,spreads,totals \\
  --event-map data/the_odds_api_event_map.json
```

Create the event map by copying `data/the_odds_api_event_map_template.json` and adding exact provider event IDs mapped to existing internal match IDs. The API's available sport keys should be discovered from its sports endpoint/account before collection; do not assume every requested league is available in every region.

The adapter maps h2h to 1X2 H/D/A, spreads to team/line selections and totals to OVER/UNDER line selections. It uses each market's `last_update` (falling back to bookmaker update only when absent) as the observed quote timestamp and separately records retrieval time in the report. Live endpoint observations are labelled `observed`; the system does not falsely call the first collected price an official opening line or the last observed price an official closing line. Repeated scheduled polling is required to build a movement series.

The Odds API currently advertises a 500-credit/month free tier without historical odds; historical snapshots are paid-plan-only. Historical featured-market snapshots are 10-minute intervals before September 2022 and 5-minute intervals thereafter. See [official plans](https://the-odds-api.com/) and [historical odds documentation](https://the-odds-api.com/historical-odds-data/). A free live pilot is therefore not a free multi-year historical archive.

Provider terms were reviewed against The Odds API's published Terms and Conditions updated 2026-08-31. Those terms permit indefinite storage and statistical/ML model training, and permit commercial user-facing analytics provided raw odds are not resold or redistributed as a standalone data product. The source registry therefore sets `allowed_for_model_training=true` for this provider subject to that restriction. The free Starter plan advertises 500 credits/month and excludes historical odds; live odds cost 1 credit per region per market, while historical odds cost 10 credits per region per market and require a paid plan. For six competitions, h2h-only in one region costs 6 credits per full polling cycle (at most 83 cycles/month before other calls). The current public bookmaker directory does not list Crown, so this provider cannot be treated as a Crown feed. Football-Data.co.uk remains separately marked restricted and must not be used for commercial or AI training without explicit written permission.

The collector only saves a local snapshot when run by the repository operator with an API key. No API key, provider data or real odds have been added to the repository by this code change. The V60 comparison CLI accepts `--phase observed` for a collected live snapshot, but opening/live/closing should only be used when their classification is supported by the source or a documented longitudinal rule.


## V62.0 provider discovery and event-link review

V62 adds a current provider sport-key discovery command, a deterministic provider-event to internal-fixture candidate generator, and timestamp-aware observation deduplication.

Discover current soccer sport keys (the endpoint is documented by The Odds API as returning in-season sports; `--all` also requests inactive/off-season entries):

```bash
export THE_ODDS_API_KEY="YOUR_KEY"
PYTHONPATH=. python scripts/discover_the_odds_api_sports.py
# Include off-season keys:
PYTHONPATH=. python scripts/discover_the_odds_api_sports.py --all
```

The output is a time-stamped local catalogue. It is a live provider response, not a guarantee that every listed competition, bookmaker or market has odds coverage. The `/v4/sports` endpoint is documented as the discovery step and does not consume odds quota; verify current coverage directly with the provider. [Official v4 documentation](https://the-odds-api.com/liveapi/guides/v4/).

Generate candidate links from a provider events JSON array and the internal normalized match CSV:

```bash
PYTHONPATH=. python scripts/build_event_map_candidates.py \\
  --events data/provider_events.json \\
  --matches data/matches_batch.csv \\
  --aliases data/team_aliases.json \\
  --tolerance-hours 6 \\
  --out data/the_odds_api_event_map_candidates.json
```

Only exact resolved home/away team identity plus a timezone-aware kickoff within the configured tolerance can produce a candidate. A single candidate is still labelled `review_required`; multiple candidates are `ambiguous`; missing kickoff timestamps remain unresolved. Copy only manually verified provider event IDs into the production event map. No fuzzy matching or automatic fixture linking is performed.

The collector now drops only repeated observations with the same match, source, bookmaker, market, phase, selection, normalized capture timestamp and identical price. Different capture timestamps are retained even if the price is unchanged. Conflicting prices for the same observation key are quarantined into the report instead of being silently overwritten. This is observation-level deduplication; it does not collapse a market's different selections.

All snapshots remain `observed`. First observed is not official opening, and last observed before kickoff is not necessarily the provider's official close. A derived closing proxy must be named and documented separately.

V62 does not fetch any provider data during CI and does not require an API key for tests. The Odds API published terms were reviewed on 2026-12-28; storage and model training are permitted subject to the no-raw-redistribution restriction. The current public bookmaker list does not include Crown. No API key is configured and no real odds were collected by this commit.


## V63.0 bookmaker market timelines and derived phase proxies

V63 adds `football_agi/odds_timeline.py` and `scripts/build_odds_timeline.py`. The provider collector CSV now also preserves source ID, provider event ID, retrieval timestamp and internal kickoff timestamp, so observations can be traced to their event and source without relying on a second manual lookup.

Build market-level time series after collecting and mapping provider events:

```bash
PYTHONPATH=. python scripts/build_odds_timeline.py \\
  --odds data/odds_snapshots/the_odds_api/normalized.csv \\
  --matches data/matches_batch.csv \\
  --near-kickoff-minutes 60 \\
  --out data/odds_snapshots/market_timelines.json
```

The output groups observations by internal match, bookmaker and market, preserving every distinct capture time and its selections. It derives:
- `first_observed_proxy`: earliest retained observation; not official bookmaker opening.
- `last_pre_kickoff_proxy`: latest observation strictly before the internal kickoff timestamp.
- `near_kickoff_last_observed_proxy`: latest pre-kickoff observation inside the configured minute window (default 60).
- `first_in_play_observed_proxy` and `last_in_play_observed_proxy`: observations at or after kickoff; timestamps alone do not prove that a provider quote is an in-play price.

The pipeline does not backfill missing kickoff times, silently merge conflicting prices, or relabel these proxies as official opening/closing lines. Missing kickoff, naive timestamps, invalid decimal prices and same-time selection conflicts are reported. A market with sparse observations may have no near-kickoff proxy; this is a coverage gap, not permission to invent a close.

No API call is made by the timeline builder. It operates only on locally collected CSV data. The Odds API is marked training-eligible under its published terms, subject to no raw-data resale or redistribution. Its published sport-key directory lists candidates for the five domestic leagues and UEFA Champions League, but runtime availability must be confirmed through the authenticated /sports endpoint. No live odds have yet been collected because an API key has not been configured.


## V64.0 descriptive bookmaker market analysis

V64 adds `football_agi/market_analysis.py` and `scripts/analyze_market_snapshots.py` for descriptive analysis of normalized, timestamped odds:

```bash
PYTHONPATH=. python scripts/analyze_market_snapshots.py \\
  --odds data/odds_snapshots/the_odds_api/normalized.csv \\
  --match-id INTERNAL_MATCH_ID \\
  --market 1x2 \\
  --out artifacts/market_analysis.json
```

Supported market labels are `1x2`, `asian_handicap` and `totals`. The analyzer:
- Calculates raw implied probabilities, proportional no-vig probabilities and overround for each snapshot.
- Compares first and last observed snapshots within the same bookmaker only when the selection set (including encoded handicap/total line) is identical.
- Reports decimal-odds percentage/absolute changes, implied-probability changes and overround changes.
- Measures cross-bookmaker probability dispersion only for matched market, exact capture timestamp and identical selection/line cohorts.
- Rejects mismatched selections, lines, timestamps and bookmaker identities rather than silently aligning unlike markets.

The de-vig method is proportional normalization, not Shin. Asian-handicap and totals prices are only compared at the exact encoded line; quarter-line settlement decomposition, push/half-win/half-loss settlement probabilities and bookmaker-specific margin allocation are not inferred. Cross-book dispersion does not identify a sharp bookmaker, informed money, market inefficiency or causal impact. These are descriptive features, not picks or staking advice.

The command reads only local files and does not make provider requests. It does not relabel observed snapshots as official opening, live or closing quotes. No live odds were fetched and no predictive performance or profitability claim is made by V64.


## V65.0 multi-bookmaker market consensus

V65 adds a multi-bookmaker 1X2 consensus path to `scripts/compare_model_market.py`. It selects the latest valid quote per bookmaker strictly before the verified kickoff, converts each book's H/D/A odds to proportional no-vig probabilities, takes the componentwise median, then renormalizes the three probabilities. The report records each contributing bookmaker, quote timestamp and quote age.

Example (use only after provider rights, event mapping and normalized odds are reviewed):

```bash
PYTHONPATH=. python scripts/compare_model_market.py \\
  --matches data/processed/europe_matches.csv \\
  --odds data/odds_snapshots/the_odds_api/normalized.csv \\
  --league ENG1 \\
  --bookmaker consensus \\
  --phase observed \\
  --min-consensus-bookmakers 3 \\
  --max-market-age-hours 24 \\
  --out artifacts/eng1_market_consensus_backtest.json
```

The same multi-book consensus procedure is applied independently to validation and test fixtures. Model temperature and blend weight are fitted on the validation common cohort only; test metrics remain untouched. The comparison requires at least 30 valid validation fixtures and at least one valid test fixture with market consensus. Date-only matches without a verified kickoff are excluded. The optional quote-age bound prevents stale quotes from entering consensus; it is measured relative to kickoff.

This is a descriptive market benchmark, not a prediction of profitable wagers. Median consensus does not identify a sharp bookmaker or guarantee unbiased probabilities. De-vig remains proportional, not Shin. Asian handicap and totals are not included in this 1X2 consensus backtest. No real provider data is collected by this command.

## V66.0 settlement-aware Asian handicap and totals

`football_agi.handicap_totals` separates quoted line changes from odds changes and derives full-win, half-win, push, half-loss and full-loss probabilities from a supplied normalized score matrix. Quarter lines are split into equal stakes on adjacent half-goal lines (for example, Over 2.75 = half Over 2.5 + half Over 3.0; Home -0.25 = half Home -0.5 + half Home 0.0).

Example:

```python
from football_agi.poisson_dc import score_matrix
from football_agi.handicap_totals import settlement_probabilities

matrix = score_matrix(1.45, 1.05, max_goals=10, rho=-0.05)
print(settlement_probabilities(matrix, "totals", "OVER", 2.75))
print(settlement_probabilities(matrix, "asian_handicap", "HOME", -0.25))
```

This is settlement accounting, not a standalone probability model: outputs inherit the supplied score matrix's calibration and truncation. It does not estimate fair odds from market prices, account for bookmaker-specific rules/voids, or establish expected value. Line movement is only compared on the same match, bookmaker and market; odds changes are computed only for identical side-and-line pairs. Do not merge prices across changed lines.

## V65/V66 operational readiness gate

The code and automated tests are not sufficient for live betting. Before any live use:
1. Obtain written data-provider permission for historical/live odds collection, retention, model training and intended commercial use; keep restricted sources disabled.
2. Supply a valid API key through THE_ODDS_API_KEY, discover active soccer sport keys, and capture timestamped observations on a scheduled collector.
3. Manually review provider-event to internal-fixture mappings; verify competition, teams, kickoff timezone and match identity.
4. Confirm that the provider actually supplies the needed bookmaker, 1X2, Asian handicap and totals markets at useful timestamps. Current API observations are labelled observed, not invented opening/live/closing.
5. Accumulate a sufficiently large, timestamped and settled dataset; audit missingness, bookmaker coverage, line/price continuity and result settlement.
6. Run rolling-origin, common-cohort out-of-sample tests; reserve a final untouched period; report Log Loss, Brier, calibration, market-specific settlement metrics and uncertainty.
7. Run shadow predictions before any stake is considered. Require stable calibration, positive net return after realistic limits/fees/odds availability across multiple future periods, and predeclared drawdown/risk limits. A backtest alone is not evidence of future profitability.

No live odds credentials, approved event map, provider-rights clearance or verified rolling odds history are currently configured in this repository. Consequently this release is research infrastructure, not a live-ready betting recommendation engine.
\n## V67.0 synchronized cross-market feature layer\n\nBuild same-match, same-bookmaker synchronized 1X2 + Asian handicap + totals features from normalized observations:\n\n```bash\nPYTHONPATH=. python scripts/build_cross_market_features.py \\\n  --odds data/odds_snapshots/the_odds_api/normalized.csv \\\n  --matches data/processed/europe_matches.csv \\\n  --max-skew-seconds 300 \\\n  --out artifacts/cross_market_features.json\n```\n\nThe latest pre-kickoff 1X2 observation is the anchor. For Asian handicap and totals, the nearest pre-kickoff observation from the same bookmaker is selected only when within the configured time tolerance. Actual timestamps and offsets are retained. Missing markets, malformed snapshots and post-kickoff rows are reported; they are not imputed or joined across bookmakers. Proportional no-vig probabilities and overround are descriptive features only.\n\nV67 does not estimate cross-market causal relationships, infer sharp-book status, or issue betting recommendations. Run only on legally usable odds data and inspect exclusions and timestamp skew before downstream modeling.\n

## V68.0 immutable prediction ledger and post-match evaluation

V68 adds an append-only JSONL ledger for pre-match forecast snapshots and separately verified results. Each prediction records its match ID, kickoff, generation time, information cutoff, model version, 1X2 probabilities, optional normalized score matrix, market inputs, risk flags and timestamped source provenance.

The ledger rejects forecasts generated at/after kickoff, data cutoffs later than generation, source observations later than the declared cutoff, invalid probability vectors, duplicate prediction IDs and duplicate result IDs. A later model revision must use a new prediction ID; prior forecast records are not overwritten. The result record is a separate append operation.

Only explicitly labelled regulation-time results enter standard 1X2 metrics. Extra-time, penalty, abandoned and postponed records are retained as excluded statuses rather than silently treated as regulation-time outcomes. The evaluator reports accuracy, Log Loss, Brier score and optional scoreline Top-3 accuracy. These are record-keeping/evaluation primitives, not evidence of predictive skill.

Example input JSON files should contain one prediction or result object matching the schema enforced by `football_agi.prediction_ledger`. Commands:

```bash
PYTHONPATH=. python scripts/manage_prediction_ledger.py add-prediction \\
  --ledger data/prediction_ledger.jsonl --input artifacts/prediction.json

PYTHONPATH=. python scripts/manage_prediction_ledger.py add-result \\
  --ledger data/prediction_ledger.jsonl --input artifacts/settled_result.json

PYTHONPATH=. python scripts/manage_prediction_ledger.py evaluate \\
  --ledger data/prediction_ledger.jsonl
```

The ledger is local to the operator and is not populated with fabricated forecasts or results by CI. The append API detects duplicates in normal single-writer use; concurrent multi-process writers should be serialized externally. V68 does not yet automatically generate predictions from the fitted model or retrieve verified outcomes.


## V69.0 shrinkage-based league goal baseline

V69 adds `football_agi/league_baseline.py` and `scripts/fit_league_baseline.py`. It estimates competition-specific home/away regulation-goal baselines, shrinks small-league samples toward pooled rates, and estimates team attack and goals-conceded multipliers shrunk toward neutral. Exponential recency weighting is optional and is computed relative to an explicit, exclusive `--as-of-date` cutoff. Matches on the cutoff date and later are excluded.

This release uses observed regulation-time goals, **not xG**. The current normalized match schema does not contain verified xG/xGA fields. Unknown teams use neutral multipliers; an unknown competition is rejected rather than silently borrowing another league's parameters. The resulting home/away rates (`lambda_home`, `lambda_away`) are inputs for a downstream scoreline model, not 1X2 probabilities by themselves.

Fit an artifact:

```bash
PYTHONPATH=. python scripts/fit_league_baseline.py \\
  --matches data/matches_batch.csv \\
  --as-of-date 2026-07-01 \\
  --prior-strength 20 \\
  --decay-rate-per-day 0.003 \\
  --model-out artifacts/v69_league_baseline.json
```

Optionally add a fixture to the report:

```bash
PYTHONPATH=. python scripts/fit_league_baseline.py \\
  --matches data/matches_batch.csv --as-of-date 2026-07-01 \\
  --league ENG1 --home-team "Home FC" --away-team "Away FC"
```

The cutoff is exclusive. Ensure the CSV's league codes and canonical team names have passed identity/coverage audits. The shrinkage strength is an explicit modeling hyperparameter and must be selected on training/validation data only. V69 does not fetch xG, injuries, lineups, weather or odds, and does not claim improved accuracy or betting returns. The fitted baseline must be evaluated on a later untouched period before use in a forecast pipeline.


## V70 — Evidence-grounded reasoning ledger

V70 introduces an auditable reasoning layer that is separate from probability
calculation. It records evidence provenance, source and observation timestamps,
confidence, reliability, match phase and scope; manages hypotheses with explicit
falsification criteria; preserves supporting and contradicting evidence; and
records inference premises and uncertainty.

Key safeguards:
- Pre-match ledgers reject lineup-phase and in-play evidence, and reject facts
  observed after the configured cutoff.
- Facts, assumptions, inferences and model outputs are distinct evidence kinds.
- Unknown or conflicting evidence is not silently converted into a fact.
- Hypothesis evaluation reports both strongest support and strongest counter-
  evidence; correlated evidence is not naively summed.
- The ledger does not mutate 1X2 probabilities and does not infer bookmaker intent.

The module is available as `football_agi.reasoning.ReasoningLedger`.


## V71–V76 — Reasoning and decision pipeline

- **V71 Tactical matchup:** pairs explicitly sourced attacking strengths and defensive vulnerabilities; unmatched or unsupported claims are excluded.
- **V72 Squad context:** separates confirmed availability/role facts from reported or rumoured information; motivation remains unknown without evidence.
- **V73 Market reasoning:** describes observed pre-match quote movement and lists alternative causes; it never infers bookmaker intent.
- **V74 Scenario analysis:** validates caller-supplied scenario weights and exposes their origin; it does not fabricate scenario probabilities.
- **V75 Adversarial review:** checks missing, stale, future-dated, conflicting and insufficiently sourced evidence; can force abstention.
- **V76 Decision report:** assembles the evidence ledger, probability input, scenarios and review gate. Statistical probabilities are passed through unchanged.

These are evidence-management and decision-audit components. They are not trained tactical models and do not claim predictive lift until validated on time-separated, licensed data.


## V77–V82 — Evidence validation and phase-isolated decision pipeline

- **V77 Evidence intake:** source registry, authority tier, storage permission and model-training permission are independent fields. Unregistered, unlicensed-for-storage, future-dated or phase-incompatible evidence is quarantined. A storage permission does not imply model-training permission.
- **V78 Hypothesis validation:** falsifiable hypothesis probabilities are evaluated against explicitly keyed historical labels using Brier score, log loss and accuracy. This is separate from match-outcome prediction.
- **V79 Market event study:** timestamped quotes are compared around a sourced event window. The result is temporal association only; simultaneous news, liquidity, margin and quote latency remain confounders.
- **V80 Paired forecast comparison:** baseline and candidate probabilities are compared on the exact same fixture set and outcomes using multiclass Brier score, log loss and accuracy. No ROI claim is made.
- **V81 Selective validation:** an abstention threshold is fitted on validation data only, with a minimum coverage constraint. Probabilities are not modified; the untouched test set must be evaluated separately.
- **V82 Phase pipeline:** every phase requires a phase-specific ledger and a newly generated prediction at or after its cutoff. Pre-match, lineup and in-play evidence cannot be silently mixed; in-play must supply a new in-play prediction.

### V77–V82 usage boundaries

These components are research and validation infrastructure, not a trained tactical or causal inference model. No real match evidence, lineup feed, licensed odds archive or historical hypothesis labels were added by these code commits. No model lift, accuracy, return or profitability is claimed. Before model-training use, each source must have an explicit documented permission flag for that purpose. Use chronological train/validation/test windows and keep the final test period untouched.
