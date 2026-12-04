"""
Market overview: one row of key numbers for EVERY security of a market, so the
pages can show the whole market before a single security is chosen, plus the
market statistics of section 2.4 of the brief that equity gets from stats.py:
performance over several horizons across the securities and the comparison
between the markets of the same asset class.

PURE functions: prices in, a table out (no database, no charts).
The existing functions of returns.py and risk.py are reused: nothing is computed twice.
"""

import numpy as np
import pandas as pd

from src.analytics import returns, risk
from src.analytics.periods import YTD
from src.analytics.stats import market_stats

# horizons of periods.HORIZONS shown by the pages -> column of market_overview()
HORIZON_COLUMNS = {"1 month": "return_1m", "3 months": "return_3m",
                   "6 months": "return_6m", "1 year": "return_1y", YTD: "return_ytd"}


def market_overview(prices, period_start, period_end=None):
    """
    Key numbers of every security of a market.

    prices:       wide DataFrame (date x symbol) with the WHOLE price history, so that
                  1 month and YTD can be measured even when the period is short.
    period_start: first date of the selected period (None = from the first price).
    period_end:   last date of the selected period (None = up to the last price).
                  Last price, 1 month and YTD are measured up to this date.
    Returns a DataFrame with one row per symbol and the columns
        last_price, return_1m, return_3m, return_6m, return_1y, return_ytd,
        return_period, volatility
    (returns and volatility as DECIMALS). A number that cannot be computed
    (no prices, too short history) is NaN, so the page shows 'n/a'.
    """
    if period_end is not None:          # nothing after the end of the period
        prices = prices[prices.index <= pd.Timestamp(period_end)]
    rows = {}
    for symbol in prices.columns:
        series = prices[symbol].dropna()
        row = {"last_price": np.nan, "return_period": np.nan, "volatility": np.nan}
        row.update({column: np.nan for column in HORIZON_COLUMNS.values()})
        if not series.empty:
            # horizons (1 month ... 1 year, YTD): up to the last price of the period
            horizons = returns.period_performance(series, list(HORIZON_COLUMNS))
            in_period = series if period_start is None else \
                series[series.index >= pd.Timestamp(period_start)]
            row["last_price"] = float(series.iloc[-1])
            for horizon, column in HORIZON_COLUMNS.items():
                row[column] = horizons[horizon]
            if len(in_period) >= 2:
                row["return_period"] = returns.total_return(in_period)
                row["volatility"] = risk.volatility(returns.simple_returns(in_period))
        rows[symbol] = row
    columns = ["last_price", *HORIZON_COLUMNS.values(), "return_period", "volatility"]
    return pd.DataFrame.from_dict(rows, orient="index", columns=columns)


def horizon_summary(table, columns):
    """
    Performance over several horizons ACROSS the securities of a market.

    table:   one row per security (e.g. market_overview() or rates.yield_table()).
    columns: {label shown: column of `table`}, e.g. {"1 month": "return_1m", ...}.
    Returns one row per label with: count (securities with a value), mean, median,
    max, min. Works with % returns (decimals) and with basis points alike.
    """
    rows = {}
    for label, column in columns.items():
        values = pd.to_numeric(table[column], errors="coerce").dropna()
        rows[label] = {"count": int(len(values)),
                       "mean": values.mean() if len(values) else np.nan,
                       "median": values.median() if len(values) else np.nan,
                       "max": values.max() if len(values) else np.nan,
                       "min": values.min() if len(values) else np.nan}
    return pd.DataFrame.from_dict(rows, orient="index",
                                  columns=["count", "mean", "median", "max", "min"])


def markets_summary(prices_by_market):
    """
    Comparison between markets: the summary of stats.market_stats() for each market.

    prices_by_market: {market code: wide price table (date x symbol) of the period}.
    Returns one row per market with: count, mean_return, median_return, std_return,
    best_return, worst_return, mean_volatility (decimals; NaN when not computable).
    """
    columns = ["count", "mean_return", "median_return", "std_return",
               "best_return", "worst_return", "mean_volatility"]
    rows = {}
    for market, prices in prices_by_market.items():
        _table, summary = market_stats(prices)
        rows[market] = {c: (np.nan if summary[c] is None else summary[c]) for c in columns}
    return pd.DataFrame.from_dict(rows, orient="index", columns=columns)
