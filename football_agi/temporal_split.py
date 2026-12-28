"""Leakage-safe chronological splits grouped by calendar date."""
from collections import defaultdict


def chronological_date_split(records, train_fraction=0.70, validation_fraction=0.15,
                             date_key="match_date"):
    if not 0 < train_fraction < 1 or not 0 < validation_fraction < 1:
        raise ValueError("fractions must be between 0 and 1")
    if train_fraction + validation_fraction >= 1:
        raise ValueError("train + validation fractions must be below 1")
    groups = defaultdict(list)
    for row in records:
        if not row.get(date_key):
            raise ValueError(f"missing {date_key}")
        groups[str(row[date_key])].append(row)
    dates = sorted(groups)
    if len(dates) < 3:
        raise ValueError("at least three distinct dates are required")
    train_end = max(1, min(len(dates) - 2, int(len(dates) * train_fraction)))
    val_end = max(train_end + 1, min(len(dates) - 1,
                                    int(len(dates) * (train_fraction + validation_fraction))))
    def flatten(selected):
        return [row for day in selected for row in groups[day]]
    return {
        "train": flatten(dates[:train_end]),
        "validation": flatten(dates[train_end:val_end]),
        "test": flatten(dates[val_end:]),
        "date_boundaries": {
            "train_end": dates[train_end - 1],
            "validation_end": dates[val_end - 1],
            "test_start": dates[val_end],
        },
    }


def rolling_origin_splits(records, test_start_dates, test_window_days=28,
                          date_key="match_date", min_train_matches=20):
    """Create leakage-safe expanding-window folds from explicit test start dates.

    Training is strictly earlier than each test start. All matches on a calendar
    date stay together; test windows are [start, start + test_window_days).
    """
    from datetime import timedelta
    if test_window_days < 1:
        raise ValueError("test_window_days must be positive")
    dated = []
    for row in records:
        if not row.get(date_key):
            raise ValueError(f"missing {date_key}")
        dated.append((_calendar_date_for_split(row[date_key]), row))
    folds = []
    starts = sorted({_calendar_date_for_split(x) for x in test_start_dates})
    for start in starts:
        end = start + timedelta(days=test_window_days)
        train = [row for day, row in dated if day < start]
        test = [row for day, row in dated if start <= day < end]
        if len(train) < min_train_matches or not test:
            continue
        folds.append({
            "train": train,
            "test": test,
            "boundaries": {
                "train_end": max(_calendar_date_for_split(r[date_key]) for r in train).isoformat(),
                "test_start": start.isoformat(),
                "test_end_exclusive": end.isoformat(),
            },
        })
    return folds


def _calendar_date_for_split(value):
    from datetime import date
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        raise ValueError("match_date must be an ISO calendar date")
