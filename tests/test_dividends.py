"""
Tests for src/analytics/dividends.py.

Run with F5 in Spyder, or all tests at once with:  py -m pytest
"""

import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.analytics.dividends import (
    trailing_dividends, payment_frequency, trailing_yield, annual_dividends,
    dividend_growth, dividend_summary,
)

# quarterly payments of 0.5 from March 2024 to September 2025
DIVIDENDS = pd.Series(0.5, index=pd.to_datetime([
    "2024-03-15", "2024-06-14", "2024-09-13", "2024-12-13",
    "2025-03-14", "2025-06-13", "2025-09-12"]))
AS_OF = pd.Timestamp("2025-10-31")          # last date of the prices in the database


def test_trailing_dividends_and_frequency():
    assert trailing_dividends(DIVIDENDS, AS_OF) == 2.0         # Dec 2024 .. Sep 2025
    assert payment_frequency(DIVIDENDS, AS_OF) == (4, "quarterly")


def test_as_of_matters():
    # measured at the end of 2026 (no payments in the previous 12 months)
    assert trailing_dividends(DIVIDENDS, "2026-12-31") == 0.0
    assert payment_frequency(DIVIDENDS, "2026-12-31") == (0, None)


def test_trailing_yield():
    assert np.isclose(trailing_yield(DIVIDENDS, 40.0, AS_OF), 0.05)   # 2.0 / 40 = 5%
    assert math.isnan(trailing_yield(DIVIDENDS, None, AS_OF))         # no price


def test_annual_totals_and_growth():
    assert annual_dividends(DIVIDENDS).to_dict() == {2024: 2.0, 2025: 1.5}
    assert np.isclose(dividend_growth(DIVIDENDS).loc[2025], -0.25)    # 2025 not finished


def test_summary():
    s = dividend_summary(DIVIDENDS, price=40.0, as_of=AS_OF)
    assert s["last_amount"] == 0.5 and s["last_date"] == pd.Timestamp("2025-09-12")
    assert (s["payments"], s["frequency"]) == (4, "quarterly")
    assert np.isclose(s["trailing_yield"], 0.05)
    empty = dividend_summary(pd.Series(dtype=float))
    assert empty["payments"] == 0 and empty["trailing_yield"] is None


if __name__ == "__main__":
    tests = [f for name, f in list(globals().items()) if name.startswith("test_")]
    for test in tests:
        test()
        print(f"OK  {test.__name__}")
    print(f"\nAll {len(tests)} tests passed.")
