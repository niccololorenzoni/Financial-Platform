"""
Tests for src/analytics/stats.py, using the fake data of tests/fake_data.py.
Run it with F5 in Spyder.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.analytics.returns import simple_returns
from src.analytics.stats import (
    correlation, rolling_correlation, correlation_matrix,
    summary_stats, market_stats, distribution_summary,
)
from tests.fake_data import fake_prices

PRICES = fake_prices()
RETURNS = simple_returns(PRICES)
BENCH = RETURNS["BENCH"]


def test_correlation_with_itself_is_one():
    assert np.isclose(correlation(BENCH, BENCH), 1.0)


def test_correlation_grows_with_beta():
    # in the fake data, a higher beta means a stronger link with the market
    c = correlation(RETURNS, BENCH)
    assert c["CCC"] > c["AAA"]


def test_correlation_matrix_shape():
    m = correlation_matrix(RETURNS)
    assert np.allclose(np.diag(m), 1.0)          # 1 on the diagonal
    assert np.allclose(m, m.T)                   # symmetric


def test_rolling_correlation_last_window():
    roll = rolling_correlation(RETURNS["AAA"], BENCH, window=63)
    expected = RETURNS["AAA"].iloc[-63:].corr(BENCH.iloc[-63:])
    assert np.isclose(roll.iloc[-1], expected)
    assert len(roll) == len(RETURNS) - 62


def test_rolling_correlation_dataframe():
    roll = rolling_correlation(RETURNS, BENCH, window=63)
    assert list(roll.columns) == list(RETURNS.columns)
    assert np.allclose(roll["BENCH"], 1.0)       # benchmark vs itself, every day



def series(values, start="2025-01-01"):
    return pd.Series(values, index=pd.bdate_range(start, periods=len(values)), dtype=float)


def test_summary_stats():
    stats = summary_stats(series([100, 120, 90, 110]))
    assert np.isclose(stats["total_return"], 0.10)            # decimal, not 10
    assert (stats["high"], stats["low"]) == (120.0, 90.0)
    assert stats["volatility"] > 0 and stats["observations"] == 4
    empty = summary_stats(series([]))
    assert empty["total_return"] is None and empty["volatility"] is None
    assert summary_stats(series([5]))["total_return"] is None


def test_market_stats():
    wide = pd.DataFrame({"A": [100, 110, 120], "B": [100, 90, 80], "C": [np.nan, np.nan, 50]},
                        index=pd.bdate_range("2025-01-01", periods=3))
    table, summary = market_stats(wide)
    assert table["symbol"].tolist() == ["A", "B", "C"]          # sorted by return, NaN last
    assert table["last_price"].tolist() == [120.0, 80.0, 50.0]
    assert table["observations"].tolist() == [3, 3, 1]
    assert summary["count"] == 2 and summary["best"] == "A" and summary["worst"] == "B"
    assert np.isclose(summary["mean_return"], 0.0) and np.isclose(summary["median_return"], 0.0)
    assert np.isclose(summary["positive_share"], 0.5)
    empty_table, empty_summary = market_stats(pd.DataFrame())
    assert empty_table.empty and empty_summary["count"] == 0 and empty_summary["mean_return"] is None


def test_distribution_summary():
    q = distribution_summary(range(101))                        # 0, 1, ..., 100
    assert np.allclose(q.values, [5, 25, 50, 75, 95])


if __name__ == "__main__":
    tests = [f for name, f in list(globals().items()) if name.startswith("test_")]
    for test in tests:
        test()
        print(f"OK  {test.__name__}")
    print(f"\nAll {len(tests)} tests passed.\n")
    print("Correlation matrix (fake data):")
    print(correlation_matrix(RETURNS).round(2))
