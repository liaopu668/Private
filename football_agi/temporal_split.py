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
