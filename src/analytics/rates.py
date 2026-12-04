"""
Interest rates (fixed income): yield changes in basis points and the yield curve.

A YIELD is a LEVEL in percent (e.g. 4.25 means 4.25%), not a price. So its
changes are differences measured in basis points (1 bp = 0.01 percentage point),
NEVER percentage returns: going from 4.00% to 4.50% is +50 bp, not "+12.5%".

PURE functions: series in, numbers / tables out (no database, no charts).
"""

import numpy as np
import pandas as pd

from src.analytics import risk

BP_PER_POINT = 100   # 1 percentage point = 100 basis points
# horizons of the yield changes (same days as periods.HORIZONS) -> column of yield_table()
CHANGE_COLUMNS = {"1 month": ("change_1m_bp", 30), "3 months": ("change_3m_bp", 91),
                  "6 months": ("change_6m_bp", 180), "1 year": ("change_1y_bp", 365)}


def is_yield(symbol):
    """
    Simple rule of the platform: a symbol starting with "^" is a yield
    (e.g. ^TNX = US 10-year yield, level in %); any other symbol is a bond ETF
    (a price, analysed like any other price).
    """
    return str(symbol or "").startswith("^")


def yield_change_bp(series, days=None):
    """
    Change of a yield in basis points:  (last level - earlier level) * 100.

    days=None: change from the first to the last value of the series
               (e.g. over the selected period).
    days=30:   change from the last value on or before (last date - 30 days)
               up to the last value (e.g. "1 month").
    Returns None when there are not enough values (or not enough history).
    """
    values = series.dropna()
    if len(values) < 2:
        return None
    if days is None:
        earlier = values.iloc[0]
    else:
        target = values.index[-1] - pd.Timedelta(days=days)
        before = values[values.index <= target]
        if before.empty:              # history shorter than `days`
            return None
        earlier = before.iloc[-1]
    return float((values.iloc[-1] - earlier) * BP_PER_POINT)


def curve_snapshot(yields_by_maturity):
    """
    Latest point of the yield curve: the last available yield of each maturity.

    yields_by_maturity: list of (label, years, yield Series), e.g.
        [("3M", 0.25, s_irx), ("10Y", 10, s_tnx), ...]
    Returns a DataFrame with columns maturity, years, yield, date, sorted from the
    shortest to the longest maturity. Maturities without values are left out.
    """
    rows = []
    for label, years, series in yields_by_maturity:
        values = series.dropna()
        if values.empty:
            continue
        rows.append({"maturity": label, "years": years,
                     "yield": float(values.iloc[-1]), "date": values.index[-1]})
    if not rows:
        return pd.DataFrame(columns=["maturity", "years", "yield", "date"])
    return pd.DataFrame(rows).sort_values("years").reset_index(drop=True)


def yield_table(levels, period_start, period_end=None):
    """
    Key numbers of every yield of a market, ALWAYS in basis points (never % returns).

    levels:       wide DataFrame (date x symbol) of yield levels in %, whole history
                  (so the 1-month change works even when the period is short).
    period_start: first date of the selected period (None = from the first value).
    period_end:   last date of the selected period (None = up to the last value);
                  the current level and the 1-month change are measured up to it.
    Returns a DataFrame with one row per symbol and the columns
        current (level in %), date (of the current level),
        change_1m_bp, change_3m_bp, change_6m_bp, change_1y_bp, change_period_bp,
        volatility_bp (annualised standard deviation of the DAILY changes in bp in
        the period: the "volatility" of a yield, measured in bp, not in %)
    A missing value is None (no data, or not enough history).
    """
    if period_end is not None:          # nothing after the end of the period
        levels = levels[levels.index <= pd.Timestamp(period_end)]
    rows = []
    for symbol in levels.columns:
        values = levels[symbol].dropna()
        in_period = values if period_start is None else \
            values[values.index >= pd.Timestamp(period_start)]
        daily = daily_change_bp(in_period).dropna()
        row = {
            "symbol": symbol,
            "current": float(values.iloc[-1]) if not values.empty else None,
            "date": values.index[-1] if not values.empty else None,
            "change_period_bp": yield_change_bp(in_period),
            # risk.volatility = std * sqrt(252): here applied to daily changes in bp
            "volatility_bp": float(risk.volatility(daily)) if len(daily) >= 2 else None,
        }
        for column, days in CHANGE_COLUMNS.values():
            row[column] = yield_change_bp(values, days=days)
        rows.append(row)
    columns = ["current", "date", *[c for c, _days in CHANGE_COLUMNS.values()],
               "change_period_bp", "volatility_bp"]
    if not rows:
        return pd.DataFrame(columns=columns)
    return pd.DataFrame(rows).set_index("symbol")[columns]


def yield_stats(table):
    """
    Statistics of the yields of a market over the period, in BASIS POINTS
    (the bp version of stats.market_stats, which works with % returns).

    table: rates.yield_table(). Returns a dict (None when not computable):
        count, mean_change_bp, median_change_bp, std_change_bp (dispersion),
        largest_rise / largest_rise_bp, largest_fall / largest_fall_bp,
        mean_volatility_bp, mean_level (average current level in %).
    """
    changes = pd.to_numeric(table["change_period_bp"], errors="coerce").dropna()
    result = {"count": int(len(changes)), "mean_change_bp": None, "median_change_bp": None,
              "std_change_bp": None, "largest_rise": None, "largest_rise_bp": None,
              "largest_fall": None, "largest_fall_bp": None, "mean_volatility_bp": None,
              "mean_level": None}
    if changes.empty:
        return result
    volatility = pd.to_numeric(table["volatility_bp"], errors="coerce").dropna()
    levels = pd.to_numeric(table["current"], errors="coerce").dropna()
    result.update(
        mean_change_bp=float(changes.mean()), median_change_bp=float(changes.median()),
        std_change_bp=float(changes.std()) if len(changes) >= 2 else None,
        largest_rise=changes.idxmax(), largest_rise_bp=float(changes.max()),
        largest_fall=changes.idxmin(), largest_fall_bp=float(changes.min()),
        mean_volatility_bp=float(volatility.mean()) if not volatility.empty else None,
        mean_level=float(levels.mean()) if not levels.empty else None)
    return result


def yield_markets_summary(levels_by_market, period_start, period_end=None):
    """
    Comparison between markets for their yields, in BASIS POINTS.

    levels_by_market: {market code: wide table (date x symbol) of yield levels,
    whole history}. Returns one row per market with: count, mean_level (%),
    mean_change_bp, median_change_bp, mean_volatility_bp (NaN when not computable).
    """
    columns = ["count", "mean_level", "mean_change_bp", "median_change_bp",
               "mean_volatility_bp"]
    rows = {}
    for market, levels in levels_by_market.items():
        stats = yield_stats(yield_table(levels, period_start, period_end))
        rows[market] = {c: (np.nan if stats[c] is None else stats[c]) for c in columns}
    return pd.DataFrame.from_dict(rows, orient="index", columns=columns)


def change_from_start_bp(levels):
    """
    Change of a yield from the FIRST value of the series, day by day, in basis points
    (e.g. the first day is 0, then +12.5 if the yield is 0.125 points higher).
    """
    values = levels.dropna()
    if values.empty:
        return values
    return (values - values.iloc[0]) * BP_PER_POINT


def daily_change_bp(levels):
    """Change of a yield from the previous day, in basis points (first day: NaN)."""
    return levels.dropna().diff() * BP_PER_POINT


def spread_bp(long_yield, short_yield):
    """
    Spread between two yields in basis points, e.g. 10Y - 3M.
    Negative = inverted curve (short rates above long rates), often read as a
    warning sign for the economy. None if one of the two yields is missing.
    """
    if long_yield is None or short_yield is None:
        return None
    return float((long_yield - short_yield) * BP_PER_POINT)
