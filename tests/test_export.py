"""
Tests for src/export.py (CSV export). The CSV shows percentages in the "_pct" columns:
analytics gives decimals and export.py converts them.

Run with F5 in Spyder, or all tests at once with:  py -m pytest
"""

import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.analytics.stats import market_stats
from src.export import (CSV_ENCODING, CSV_SEPARATOR, export_filename, market_frame,
                        security_frame, to_csv_bytes)


def series(values, start="2025-01-01"):
    return pd.Series(values, index=pd.bdate_range(start, periods=len(values)), dtype=float)


# ------------------------------------------------------------------- export
def test_security_frame_and_csv():
    prices = series([100.0, 110.0, 121.0])
    bench = series([50.0, 50.0, 55.0, 60.0], start="2024-12-31")   # starts one day earlier
    frame = security_frame("ENI.MI", prices, "2025-01-01", "2025-01-03", "EUR", bench, "FTSEMIB.MI")
    assert list(frame.columns) == ["date", "symbol", "period_start", "period_end", "currency",
                                   "price", "cumulative_return_pct", "log_return", "benchmark",
                                   "benchmark_price", "benchmark_cumulative_return_pct"]
    assert frame["cumulative_return_pct"].tolist() == pytest.approx([0.0, 10.0, 21.0])
    # benchmark rebased on the first day of the security: 0% on the same date
    assert frame["benchmark_cumulative_return_pct"].tolist() == pytest.approx([0.0, 10.0, 20.0])

    content = to_csv_bytes(frame)
    assert content.startswith("﻿".encode(CSV_ENCODING)[:3])      # BOM for Excel
    text = content.decode(CSV_ENCODING)
    assert text.splitlines()[0].startswith(f"date{CSV_SEPARATOR}symbol")
    assert "110,0" in text and "21,0" in text                         # decimal comma

    plain = security_frame("AAPL", prices, "2025-01-01", "2025-01-03")
    assert "benchmark" not in plain.columns
    assert security_frame("X", series([]), None, None).empty


def test_market_frame_and_filename():
    table, _ = market_stats(pd.DataFrame({"A": [1.0, 2.0]}, index=pd.bdate_range("2025-01-01", periods=2)))
    frame = market_frame(table, "BIT", "2025-01-01", "2025-01-02", {"A": "Alpha"}, {"A": "GBp"})
    assert frame.loc[0, ["market", "symbol", "name"]].tolist() == ["BIT", "A", "Alpha"]
    assert frame.loc[0, ["last_price", "currency"]].tolist() == [2.0, "GBp"]   # not converted
    assert "total_return_pct" in frame.columns
    assert export_filename("^GSPC", "2025-01-01", pd.Timestamp("2025-11-20")) == \
        "_GSPC_2025-01-01_2025-11-20.csv"


def test_market_frame_converts_decimals_to_pct():
    wide = pd.DataFrame({"A": [100.0, 110.0, 121.0]}, index=pd.bdate_range("2025-01-01", periods=3))
    table, _ = market_stats(wide)
    frame = market_frame(table, "BIT", "2025-01-01", "2025-01-03")
    assert frame.loc[0, "total_return_pct"] == pytest.approx(21.0)   # 0.21 in analytics


def test_log_return_column_aligned_on_dates():
    frame = security_frame("X", series([100.0, 110.0, 121.0]), "2025-01-01", "2025-01-03")
    assert pd.isna(frame.loc[0, "log_return"])                       # no return on day 1
    assert frame.loc[1, "log_return"] == pytest.approx(0.0953101798)  # ln(1.1)


if __name__ == "__main__":
    tests = [f for name, f in list(globals().items()) if name.startswith("test_")]
    for test in tests:
        test()
        print(f"OK  {test.__name__}")
    print(f"\nAll {len(tests)} tests passed.")
