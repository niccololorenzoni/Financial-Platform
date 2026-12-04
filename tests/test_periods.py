"""
Tests for src/analytics/periods.py.

Run with F5 in Spyder, or all tests at once with:  py -m pytest
"""

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.analytics.periods import (
    YTD, PERFORMANCE_HORIZONS, clamp_range, period_bounds, horizon_start,
    slice_dates, slice_period, has_full_history,
)
from tests.fake_data import fake_prices

PRICES = fake_prices()


def test_period_bounds_presets_and_ytd():
    last = "2026-11-20"
    assert period_bounds("1 year", last, "2016-01-04") == (pd.Timestamp("2025-11-20"),
                                                          pd.Timestamp(last))
    # YTD from 1 January of the year of the LAST DATAPOINT, not of today
    assert period_bounds(YTD, "2025-06-30", "2010-01-01")[0] == pd.Timestamp("2025-01-01")
    # short history: never before the first available date
    assert period_bounds("5 years", last, "2024-03-01")[0] == pd.Timestamp("2024-03-01")
    assert period_bounds(YTD, last, "2026-05-15")[0] == pd.Timestamp("2026-05-15")
    assert period_bounds("1 year", None) == (None, None)
    assert period_bounds("unknown", last) == (None, None)


def test_clamp_range_fixes_bad_input():
    first, last = "2020-01-01", "2026-11-20"
    assert clamp_range("2025-05-01", "2024-01-01", first, last) == \
        (pd.Timestamp("2024-01-01"), pd.Timestamp("2025-05-01"))          # swapped
    assert clamp_range("1990-01-01", "2030-01-01", first, last) == \
        (pd.Timestamp(first), pd.Timestamp(last))                        # out of range
    assert clamp_range(None, "garbage", first, last) == (pd.Timestamp(first), pd.Timestamp(last))
    assert clamp_range("2025-01-01", "2025-02-01", None, None) == (None, None)


def test_horizon_start_and_unknown_horizon():
    assert horizon_start("2025-06-30", "1 week") == pd.Timestamp("2025-06-23")
    assert horizon_start("2025-06-30", YTD) == pd.Timestamp("2025-01-01")
    try:
        horizon_start("2025-06-30", "2 weeks")
        raise AssertionError("an unknown horizon should raise ValueError")
    except ValueError:
        pass


def test_slice_dates_starts_from_the_base_price():
    s = slice_dates(PRICES, "2023-01-01", "2023-06-30")
    assert s.index[0] == pd.Timestamp("2022-12-30")    # last trading day before 1 January
    assert s.index[-1] <= pd.Timestamp("2023-06-30")
    assert len(slice_dates(PRICES)) == len(PRICES)     # no limits: everything


def test_slice_period_1y_and_ytd():
    s = slice_period(PRICES, "1 year")
    one_year_ago = PRICES.index[-1] - pd.Timedelta(days=365)
    assert s.index[0] <= one_year_ago < s.index[1] and s.index[-1] == PRICES.index[-1]
    ytd = slice_period(PRICES, YTD)
    new_year = pd.Timestamp(year=PRICES.index[-1].year, month=1, day=1)
    # base: last date on or before 1 January (with real data: the previous year-end close)
    assert ytd.index[0] <= new_year < ytd.index[1]


def test_has_full_history():
    assert has_full_history(PRICES, "1 year")
    assert not has_full_history(PRICES, "5 years")           # about 4.8 years of data
    assert set(PERFORMANCE_HORIZONS) >= {"1 day", "1 year", YTD}


if __name__ == "__main__":
    tests = [f for name, f in list(globals().items()) if name.startswith("test_")]
    for test in tests:
        test()
        print(f"OK  {test.__name__}")
    print(f"\nAll {len(tests)} tests passed.")
