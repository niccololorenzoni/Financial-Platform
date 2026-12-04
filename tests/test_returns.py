"""
Tests for src/analytics/returns.py.

Run with F5 in Spyder (prints OK for each test), or all tests at once with:
    py -m pytest
"""

import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.analytics.periods import PERFORMANCE_HORIZONS
from src.analytics.returns import (
    simple_returns, log_returns, total_return, absolute_change, rebased_return, cumulative_returns,
    annualized_return, annual_to_period_rate, mean_return, median_return,
    resample_prices, resample_ohlcv, period_performance, pick_price, prefer_adjusted,
)
from tests.fake_data import fake_prices

PRICES = fake_prices()


def series(values, start="2025-01-01"):
    return pd.Series(values, index=pd.bdate_range(start, periods=len(values)), dtype=float)


# ------------------------------------------------------------ choice of the price
def test_pick_price_prefers_adj_close_when_present():
    data = pd.DataFrame({"close": [1.0, 2.0], "adj_close": [None, None]})
    assert pick_price(data).tolist() == [1.0, 2.0]          # adj_close empty -> close
    data["adj_close"] = [0.9, 1.9]
    assert pick_price(data).tolist() == [0.9, 1.9]
    assert pick_price(pd.DataFrame()).empty


def test_prefer_adjusted_per_symbol():
    close = pd.DataFrame({"A": [1.0, 2.0], "B": [3.0, 4.0]})
    adj = pd.DataFrame({"A": [np.nan, np.nan], "B": [2.5, 3.5]})
    out = prefer_adjusted(adj, close)
    assert out["A"].tolist() == [1.0, 2.0] and out["B"].tolist() == [2.5, 3.5]


# ----------------------------------------------------------------------- returns
def test_simple_returns_first_value():
    r = simple_returns(PRICES)
    assert np.allclose(r.iloc[0], PRICES.iloc[1] / PRICES.iloc[0] - 1)
    assert len(r) == len(PRICES) - 1          # first day dropped


def test_log_vs_simple():
    assert np.allclose(np.log(1 + simple_returns(PRICES)), log_returns(PRICES))


def test_log_returns_invalid_prices_and_sum():
    out = log_returns(series([100, 110, 0, 120, np.nan, 130, -5]))
    assert out.iloc[0] == math.log(1.1)
    assert out.iloc[1:].isna().all()          # every return touching 0, NaN or -5
    assert not np.isinf(out).any()            # never infinite
    prices = series([100, 105, 98, 120])
    assert np.isclose(log_returns(prices).sum(), math.log(120 / 100))   # log returns add up


def test_works_with_one_security():
    r = simple_returns(PRICES["AAA"])
    assert r.name == "AAA" and len(r) == len(PRICES) - 1


def test_total_return():
    assert np.isclose(total_return(series([100, 120, 90, 110])), 0.10)
    assert np.isclose(total_return(series([0, 50, 100])), 1.0)     # first valid price = 50
    assert math.isnan(total_return(series([5])))                    # fewer than 2 prices
    assert np.allclose(total_return(PRICES), PRICES.iloc[-1] / PRICES.iloc[0] - 1)


def test_absolute_change():
    assert np.isclose(absolute_change(series([4.10, 4.30, 4.25])), 0.15)   # +15 bp
    assert math.isnan(absolute_change(series([4.0])))


def test_rebased_return_starts_at_zero():
    assert np.allclose(rebased_return(series([100, 110, 99])), [0.0, 0.10, -0.01])
    assert rebased_return(series([])).empty
    out = rebased_return(series([0, 50, 75]))                       # base = first valid price
    assert math.isnan(out.iloc[0]) and np.allclose(out.iloc[1:], [0.0, 0.5])


def test_cumulative_equals_rebased():
    # same quantity, from returns or from prices
    cum = cumulative_returns(simple_returns(PRICES))
    assert np.allclose(cum, rebased_return(PRICES).iloc[1:])


def test_annualized_return_formula():
    r = simple_returns(PRICES)
    expected = (PRICES.iloc[-1] / PRICES.iloc[0]) ** (252 / len(r)) - 1
    assert np.allclose(annualized_return(r, "D"), expected)


def test_annual_to_period_rate_compounds_back():
    assert np.isclose((1 + annual_to_period_rate(0.05, "D")) ** 252 - 1, 0.05)
    assert np.isclose(annual_to_period_rate(0.05, "Y"), 0.05)


def test_mean_and_median():
    r = simple_returns(PRICES)
    assert np.allclose(mean_return(r), r.mean())
    assert np.allclose(mean_return(r, "D", annualize=True), r.mean() * 252)
    assert np.allclose(median_return(r), r.median())


# ------------------------------------------------------------- change of frequency
def test_monthly_resample_takes_last_price():
    assert np.allclose(resample_prices(PRICES, "M").iloc[0], PRICES.loc["2021-01"].iloc[-1])


def test_resample_ohlcv_bars():
    daily = pd.DataFrame({"open": [1, 2, 3, 4, 5], "high": [2, 3, 9, 5, 6],
                          "low": [0.5, 1, 2, 3, 4], "close": [1.5, 2.5, 3.5, 4.5, 5.5],
                          "volume": [10, 10, 10, 10, 10]},
                         index=pd.bdate_range("2025-01-06", periods=5))   # Monday-Friday
    week = resample_ohlcv(daily, "W").iloc[0]
    assert (week["open"], week["high"], week["low"], week["close"], week["volume"]) == \
        (1, 9, 0.5, 5.5, 50)
    assert resample_ohlcv(daily, "D") is daily


# ---------------------------------------------------------------- performance
def test_period_performance_horizons_and_short_history():
    perf = period_performance(PRICES)
    assert list(perf.columns) == PERFORMANCE_HORIZONS
    assert perf["5 years"].isna().all()       # about 4.8 years of fake data
    one_year_ago = PRICES.index[-1] - pd.Timedelta(days=365)
    base = PRICES.loc[:one_year_ago].iloc[-1]
    assert np.allclose(perf["1 year"], PRICES.iloc[-1] / base - 1)


def test_period_performance_uses_last_date_in_data():
    # prices that end in 2024: horizons are measured from 2024-12-31, not from today
    prices = pd.Series(range(1, 366), index=pd.date_range("2024-01-02", "2024-12-31"),
                       dtype=float)
    out = period_performance(prices)
    assert np.isclose(out["1 day"], 365 / 364 - 1)
    assert np.isclose(out["1 week"], 365 / 358 - 1)
    assert math.isnan(out["1 year"])          # no price 365 days before 2024-12-31


if __name__ == "__main__":
    tests = [f for name, f in list(globals().items()) if name.startswith("test_")]
    for test in tests:
        test()
        print(f"OK  {test.__name__}")
    print(f"\nAll {len(tests)} tests passed.")
