"""
Analysis periods: preset buttons (1 year, YTD...), validation of a date range,
horizons of the performance table, and slicing a price series by period.

The ONLY place of the project where periods and dates are worked out.
Pure functions: dates (and price series) in, dates (and slices) out.
"""
from typing import Any, Optional

import pandas as pd

from src.config import PERIODS

YTD = "YTD"
# order of the period buttons: the presets of config.PERIODS, then year-to-date
PRESETS = list(PERIODS) + [YTD]

# horizons of the performance table: label -> calendar days back from the last date
# (the short horizons first, then the presets of config.PERIODS), then year-to-date
HORIZONS = {"1 day": 1, "1 week": 7, "1 month": 30, "3 months": 91, **PERIODS}
PERFORMANCE_HORIZONS = list(HORIZONS) + [YTD]

DateRange = tuple[Optional[pd.Timestamp], Optional[pd.Timestamp]]


# ------------------------------------------------------------------ date helpers
def _to_date(value: Any) -> Optional[pd.Timestamp]:
    """Parse a date (string, datetime, Timestamp); None if missing or invalid."""
    if value is None or value == "":
        return None
    try:
        date = pd.Timestamp(str(value)[:10])
    except (ValueError, TypeError):
        return None
    return None if pd.isna(date) else date.normalize()


def clamp_range(start: Any, end: Any, first: Any, last: Any) -> DateRange:
    """Make a date range valid for data available between `first` and `last`.

    - missing start/end -> first/last
    - start after end   -> the two dates are swapped
    - dates outside [first, last] -> moved to the nearest limit
    Returns (None, None) if first/last are not known (no data).
    """
    first, last = _to_date(first), _to_date(last)
    if first is None or last is None:
        return None, None
    start, end = _to_date(start) or first, _to_date(end) or last
    if start > end:
        start, end = end, start
    start = min(max(start, first), last)
    end = min(max(end, first), last)
    return start, end


def horizon_start(last_date: Any, horizon: str) -> pd.Timestamp:
    """Date where a horizon starts, counting back from the last available date.

    horizon: a label of HORIZONS (e.g. "1 year" = 365 calendar days back) or "YTD"
    (1 January of the year of `last_date`, NOT of today).
    """
    last = _to_date(last_date)
    if horizon == YTD:
        return pd.Timestamp(year=last.year, month=1, day=1)
    if horizon not in HORIZONS:
        raise ValueError(f"horizon must be one of {PERFORMANCE_HORIZONS}, not {horizon!r}")
    return last - pd.Timedelta(days=HORIZONS[horizon])


def period_bounds(preset: str, last_date: Any, first_date: Any = None) -> DateRange:
    """(start, end) of a preset period ending on the last available date.

    preset: a label of config.PERIODS or "YTD". The start is never before
    `first_date` (short history). Unknown preset or no data: (None, None).
    """
    last = _to_date(last_date)
    if last is None or preset not in PRESETS:
        return None, None
    start = horizon_start(last, preset)
    return clamp_range(start, last, first_date if first_date is not None else start, last)


# ---------------------------------------------------------- slicing price series
def slice_dates(prices, start: Any = None, end: Any = None):
    """Prices of a period, ready to measure its performance.

    The slice starts from the last date ON OR BEFORE `start`: that price is the base
    of the period. Example: YTD starts on 1 January, a holiday, so the base is the
    close of 31 December, which is the market convention.
    Works with a Series or a DataFrame (index = dates). Missing start/end: no limit.
    """
    data = prices
    end, start = _to_date(end), _to_date(start)
    if end is not None:
        data = data[data.index <= end]
    if start is not None and len(data):
        first = data.index.searchsorted(start, side="right") - 1   # last date <= start
        data = data.iloc[max(first, 0):]
    return data


def has_full_history(prices, horizon: str) -> bool:
    """True if the series starts on or before the start of the horizon."""
    if len(prices) == 0:
        return False
    return horizon_start(prices.index[-1], horizon) >= prices.index[0]


def slice_period(prices, horizon: str):
    """Last part of a series for a horizon ("1 year", "YTD", ...): see slice_dates()."""
    if len(prices) == 0:
        return prices
    return slice_dates(prices, horizon_start(prices.index[-1], horizon))
