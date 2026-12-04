"""CSV export of the data shown on screen. Pure functions, reused by web and desktop.

The CSV format is set for Excel with Italian settings; change the constants below
to get, for example, a standard international CSV (',' separator and '.' decimal).
Analytics returns decimals (0.05 = 5%); the CSV shows percentages in the columns
ending in "_pct": the conversion (* 100) is done HERE, at the moment of exporting.
"""
import re
from typing import Any, Optional

import pandas as pd

from src.analytics.rates import change_from_start_bp, daily_change_bp
from src.analytics.returns import log_returns, rebased_return

CSV_SEPARATOR = ";"
CSV_DECIMAL = ","
CSV_ENCODING = "utf-8-sig"   # the BOM makes Excel read accents and symbols correctly
CSV_DATE_FORMAT = "%Y-%m-%d"


def _day(value: Any) -> str:
    """Date as YYYY-MM-DD text ('' if missing)."""
    return "" if value is None else pd.Timestamp(value).strftime(CSV_DATE_FORMAT)


def security_frame(symbol: str, prices: pd.Series, start: Any, end: Any,
                   currency: Optional[str] = None,
                   benchmark: Optional[pd.Series] = None,
                   benchmark_symbol: Optional[str] = None) -> pd.DataFrame:
    """Table of one security over the selected period (one row per day).

    Columns: date, symbol, period_start, period_end, currency, price,
    cumulative_return_pct, log_return and, if a benchmark is given, benchmark,
    benchmark_price, benchmark_cumulative_return_pct (rebased on the same first day).
    `prices` / `benchmark` must already be limited to the period.
    """
    frame = pd.DataFrame({
        "date": prices.index,
        "symbol": symbol,
        "period_start": _day(start),
        "period_end": _day(end),
        "currency": currency or "",
        "price": prices.to_numpy(dtype=float),
        "cumulative_return_pct": (rebased_return(prices) * 100).to_numpy(dtype=float),
        # log returns have no value on the first day: realigned on all the dates (NaN)
        "log_return": log_returns(prices).reindex(prices.index).to_numpy(dtype=float),
    })
    if benchmark is not None and not prices.empty:
        bench = benchmark[benchmark.index >= prices.index[0]]
        aligned = bench.reindex(prices.index)
        frame["benchmark"] = benchmark_symbol or ""
        frame["benchmark_price"] = aligned.to_numpy(dtype=float)
        frame["benchmark_cumulative_return_pct"] = \
            (rebased_return(bench) * 100).reindex(prices.index).to_numpy(dtype=float)
    frame["date"] = pd.to_datetime(frame["date"]).dt.strftime(CSV_DATE_FORMAT)
    return frame


def market_frame(table: pd.DataFrame, market: str, start: Any, end: Any,
                 names: Optional[dict[str, str]] = None,
                 currencies: Optional[dict[str, str]] = None) -> pd.DataFrame:
    """Statistics table of a whole market (from analytics.stats.market_stats), with the
    market code, the period and, if given, the security names ({symbol: name}) and the
    currency of last_price ({symbol: currency}, e.g. 'GBp' = pence) added."""
    frame = table.copy()
    frame["total_return"] = frame["total_return"] * 100      # decimals -> %
    frame["volatility"] = frame["volatility"] * 100
    frame.insert(0, "market", market)
    frame.insert(1, "period_start", _day(start))
    frame.insert(2, "period_end", _day(end))
    if names is not None:
        frame.insert(4, "name", frame["symbol"].map(names).fillna(""))
    if currencies is not None and "last_price" in frame:
        frame.insert(frame.columns.get_loc("last_price") + 1, "currency",
                     frame["symbol"].map(currencies).fillna(""))
    return frame.rename(columns={"total_return": "total_return_pct",
                                 "volatility": "volatility_ann_pct"})


# overview columns given as decimals by analytics -> their name in the CSV (in %)
_OVERVIEW_PCT = {"return_1m": "return_1m_pct", "return_3m": "return_3m_pct",
                 "return_6m": "return_6m_pct", "return_1y": "return_1y_pct",
                 "return_ytd": "return_ytd_pct", "return_period": "return_period_pct",
                 "volatility": "volatility_ann_pct"}


def _with_period(frame: pd.DataFrame, market: str, start: Any, end: Any,
                 names: Optional[dict[str, str]]) -> pd.DataFrame:
    """Table indexed by symbol -> market, period_start, period_end, symbol, name, ..."""
    frame = frame.copy()
    frame.insert(0, "market", market)
    frame.insert(1, "period_start", _day(start))
    frame.insert(2, "period_end", _day(end))
    frame.insert(3, "symbol", list(frame.index))
    if names is not None:
        frame.insert(4, "name", frame["symbol"].map(names).fillna(""))
    return frame.reset_index(drop=True)


def overview_frame(table: pd.DataFrame, market: str, start: Any, end: Any,
                   names: Optional[dict[str, str]] = None,
                   currencies: Optional[dict[str, str]] = None) -> pd.DataFrame:
    """Overview table of a market (from analytics.overview.market_overview, one row per
    symbol), with the market code, the period, the names and the currency of last_price.
    Returns and volatility become % ("_pct" columns). Other columns (e.g. a
    dividend_yield_pct added by the page) are kept as they are."""
    frame = table.copy()
    for column in _OVERVIEW_PCT:
        if column in frame:
            frame[column] = frame[column] * 100              # decimals -> %
    frame = _with_period(frame.rename(columns=_OVERVIEW_PCT), market, start, end, names)
    if currencies is not None and "last_price" in frame:
        frame.insert(frame.columns.get_loc("last_price") + 1, "currency",
                     frame["symbol"].map(currencies).fillna(""))
    return frame


def yields_frame(table: pd.DataFrame, market: str, start: Any, end: Any,
                 names: Optional[dict[str, str]] = None,
                 maturities: Optional[dict[str, str]] = None) -> pd.DataFrame:
    """Yields table of a market (from analytics.rates.yield_table, one row per symbol).

    Columns: market, period_start, period_end, symbol, name, maturity, yield_pct
    (level in %), yield_date, change_1m_bp, change_3m_bp, change_6m_bp, change_1y_bp,
    change_period_bp, volatility_bp (annualised, in basis points): never % returns.
    """
    frame = table.rename(columns={"current": "yield_pct", "date": "yield_date"})
    frame["yield_date"] = [_day(d) if pd.notna(d) else "" for d in frame["yield_date"]]
    frame = _with_period(frame, market, start, end, names)
    if maturities is not None:
        frame.insert(frame.columns.get_loc("yield_pct"), "maturity",
                     frame["symbol"].map(maturities).fillna(""))
    return frame


def yield_frame(symbol: str, levels: pd.Series, start: Any, end: Any) -> pd.DataFrame:
    """Table of one yield over the selected period (one row per day).

    Columns: date, symbol, period_start, period_end, yield_pct (level in %),
    change_from_start_bp, daily_change_bp. A yield is a level: its changes are in
    basis points, so there are no % returns here. `levels` must be limited to the period.
    """
    levels = levels.dropna()
    frame = pd.DataFrame({
        "date": levels.index,
        "symbol": symbol,
        "period_start": _day(start),
        "period_end": _day(end),
        "yield_pct": levels.to_numpy(dtype=float),
        "change_from_start_bp": change_from_start_bp(levels).to_numpy(dtype=float),
        "daily_change_bp": daily_change_bp(levels).to_numpy(dtype=float),
    })
    frame["date"] = pd.to_datetime(frame["date"]).dt.strftime(CSV_DATE_FORMAT)
    return frame


def to_csv_bytes(frame: pd.DataFrame) -> bytes:
    """CSV content with the separator, decimal mark and encoding set above."""
    text = frame.to_csv(index=False, sep=CSV_SEPARATOR, decimal=CSV_DECIMAL)
    return text.encode(CSV_ENCODING)


def export_filename(name: str, start: Any, end: Any) -> str:
    """File name like ENI.MI_2025-01-01_2025-11-20.csv (unsafe characters become '_')."""
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", name or "export")
    return f"{safe}_{_day(start)}_{_day(end)}.csv"
