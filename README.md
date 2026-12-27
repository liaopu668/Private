# Football AGI

Research-grade football forecasting scaffold. The project separates data ingestion, market-implied probabilities, team-strength modelling, scoreline modelling, calibration, and chronological evaluation.

## Status
- Initial V46.0 scaffold.
- Core implementation is an engineering baseline, not a validated betting model.
- No claim of improved predictive accuracy is made until leakage-safe, out-of-sample backtests are run.
- Use only datasets whose licences permit the intended research and model-training use.

## Quick start
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
PYTHONPATH=. pytest -q
```

## Package layout
- `football_agi/schema.py`: typed records and validation.
- `football_agi/odds_normalizer.py`: decimal-odds normalization and overround.
- `football_agi/poisson_dc.py`: Poisson/Dixon-Coles score matrix.
- `football_agi/metrics.py`: accuracy, log loss, Brier score.
- `football_agi/backtest.py`: chronological walk-forward evaluation.
- `football_agi/calibration.py`: temperature scaling utility.
- `tests/`: unit tests.

## Data discipline
Every feature must be timestamped and must have been available before kickoff. Store raw snapshots immutably. Split by time, not randomly. Keep training labels separate from target-match features. Record model version and prediction timestamp for every forecast.

## Roadmap
1. Add licensed historical match and odds ingestion.
2. Add team attack/defence estimation with time decay.
3. Add lineup/injury features with publication timestamps.
4. Fit calibration parameters on a dedicated validation window.
5. Run rolling-origin evaluation by league and season.
6. Report Log Loss, Brier, calibration error, 1X2 accuracy, scoreline Top-1/Top-3, totals-market metrics, and closing-line value only where reliable licensed odds exist.
