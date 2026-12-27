# Football AGI

Research-grade football forecasting scaffold (V46.1 pipeline expansion). This repository is an engineering baseline, not a validated betting system. No accuracy or profitability claim is made without a leakage-safe out-of-sample evaluation.

## Implemented pipeline

1. **Historical data ingestion** — CSV loaders for match results and odds snapshots; timezone-aware UTC parsing.
2. **Odds and market movement** — overround-adjusted implied probabilities and opening-to-latest probability movement.
3. **Team strength** — exponentially time-decayed attack/defence estimates with prior shrinkage; expected-goal rate construction.
4. **Lineup and absence features** — publication-time gate rejects information released at/after kickoff; optional player importance weights.
5. **Probability fusion and score simulation** — configurable model/market blend and seeded Monte Carlo scoreline sampling.
6. **Evaluation and CI** — expanding-window walk-forward metrics and GitHub Actions pytest workflow.

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
PYTHONPATH=. pytest -q
```

## Package layout

- `football_agi/schema.py`: typed match, odds, prediction records.
- `football_agi/data_io.py`: match/odds CSV ingestion and pre-kickoff snapshot selection.
- `football_agi/odds_normalizer.py`, `market_features.py`: de-vigging and market movement.
- `football_agi/team_strength.py`: time-decayed team ratings and expected goals.
- `football_agi/lineup_features.py`: timestamp-safe lineup/absence features.
- `football_agi/poisson_dc.py`: Poisson/Dixon-Coles score matrix.
- `football_agi/ensemble.py`: market/model probability blend.
- `football_agi/simulation.py`: Monte Carlo scoreline simulation.
- `football_agi/metrics.py`, `backtest.py`, `calibration.py`: evaluation, walk-forward and calibration transform.
- `data/*_template.*`: import templates.
- `.github/workflows/tests.yml`: automated tests on push and pull request.

## Data and modelling safeguards

- Store raw source snapshots and their source, capture time, and licence.
- A feature must have been publicly available strictly before kickoff.
- Never use final score, closing odds captured after the prediction timestamp, or post-match reports as pre-match features.
- Use chronological splits; never tune model parameters on the final test window.
- Estimate blend weights, Dixon-Coles rho, decay rates and calibration temperature on training/validation data only.
- Data providers' free-use terms may prohibit commercial use or AI training. Verify the licence before ingestion.

## Current limitations

- No real historical dataset has been imported yet.
- Team ratings are transparent baseline estimates, not a fitted hierarchical model.
- The lineup module requires a curated player-importance table and timestamped input.
- Market movement assumes selections are aligned in the same order between snapshots.
- The blend weight and calibration temperature are caller-supplied; they are not automatically fitted.
- Monte Carlo sampling reproduces the supplied score matrix; it does not add information or improve the underlying forecast.

## Next research milestones

1. Import a licence-cleared multi-season dataset with odds snapshots.
2. Add league-specific baselines and fitted attack/defence parameters.
3. Add data-quality and missingness reports.
4. Tune on rolling validation windows and reserve a final untouched test period.
5. Report 1X2 accuracy, Log Loss, Brier, calibration error, scoreline Top-1/Top-3, totals metrics, and benchmark comparisons by league/season.
