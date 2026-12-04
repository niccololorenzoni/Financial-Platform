"""
Returns: daily/weekly/monthly/annual, simple and log returns, cumulative returns.
Also: choice of the price series (adjusted or not) and change of frequency.

All functions are PURE: they receive prices or returns and give back results.
They work both with:
    - a Series    -> one security   (index = dates)
    - a DataFrame -> many securities (index = dates, one column per security)
All results are DECIMALS (0.05 = 5%): converting to % is a job of the interface.
Prices <= 0 or missing are treated as missing: no errors, no infinite values.
"""

import numpy as np
import pandas as pd

from src.config import TRADING_DAYS
from src.analytics._helpers import by_column
from src.analytics.periods import (
    PERFORMANCE_HORIZONS, has_full_history, slice_period,
)

# How many periods there are in one year, for each data frequency
PERIODS_PER_YEAR = {"D": TRADING_DAYS, "W": 52, "M": 12, "Q": 4, "Y": 1}

# Our short frequency codes -> the codes pandas uses to group dates
_PANDAS_FREQ = {"W": "W-FRI", "M": "ME", "Q": "QE", "Y": "YE"}


# ----------------------------------------------------------------------
# Choice of the price series
# ----------------------------------------------------------------------

def pick_price(data):
    """
    Price series used by the analytics, from a table of daily prices
    (columns open/high/low/close/adj_close/volume): adj_close when it has values,
    else close. adj_close is adjusted for dividends and splits.
    Missing values are dropped. Empty Series if there is no usable column.
    """
    if data is None or data.empty:
        return pd.Series(dtype=float)
    if "adj_close" in data and data["adj_close"].notna().any():
        return data["adj_close"].dropna().astype(float)
    if "close" in data:
        return data["close"].dropna().astype(float)
    return pd.Series(dtype=float)


def prefer_adjusted(adj_close, close):
    """Wide tables (date x symbol): for every symbol use adj_close if it has values, else close."""
    result = close.copy()
    for column in adj_close.columns:
        if adj_close[column].notna().any():
            result[column] = adj_close[column]
    return result


def _valid(prices):
    """Internal: prices <= 0 become missing (NaN)."""
    return prices.where(prices > 0).astype(float)


# ----------------------------------------------------------------------
# Returns
# ----------------------------------------------------------------------

def simple_returns(prices):
    """
    Simple returns:  r_t = P_t / P_(t-1) - 1

    The first date is dropped, because it has no previous price.
    """
    clean = _valid(prices)
    return (clean / clean.shift(1) - 1).iloc[1:]


def log_returns(prices):
    """
    Log returns:  r_t = ln(P_t / P_(t-1))

    Useful for statistics: log returns add up over time
    (their sum over a period equals ln(P_end / P_start)). First date dropped.
    """
    clean = _valid(prices)
    return np.log(clean / clean.shift(1)).iloc[1:]


def total_return(prices):
    """
    Total return over the whole series:  last valid price / first valid price - 1.
    NaN if there are fewer than 2 valid prices.
    """
    def one(p):
        return p.iloc[-1] / p.iloc[0] - 1 if len(p) >= 2 else np.nan

    return by_column(_valid(prices), one)


def absolute_change(prices):
    """
    Change in LEVEL over the whole series:  last valid price - first valid price.
    Useful for interest rates, whose changes are read in points, not in %
    (e.g. a yield from 4.10 to 4.25 = +0.15 points = +15 basis points).
    NaN if there are fewer than 2 valid prices.
    """
    def one(p):
        return p.iloc[-1] - p.iloc[0] if len(p) >= 2 else np.nan

    return by_column(_valid(prices), one)


def rebased_return(prices):
    """
    Return since the first day, at every date:  P_t / P_0 - 1  (first value = 0).

    P_0 = first valid price. Used for the cumulative-return charts, where several
    securities start from the same point (0%).
    """
    clean = _valid(prices)
    if len(clean) == 0:
        return clean
    return clean / clean.bfill().iloc[0] - 1


def cumulative_returns(returns):
    """
    Cumulative return from the start up to each date:  (1+r1)(1+r2)...(1+rt) - 1

    Same idea as rebased_return(), but starting from RETURNS instead of prices.
    Expects SIMPLE returns.
    """
    return (1 + returns).cumprod() - 1


def annualized_return(returns, freq="D"):
    """
    Average yearly (compounded) return:  (total growth) ^ (1 / years) - 1

    freq tells how often the returns are observed ("D", "W", "M", ...).
    Expects SIMPLE returns.
    """
    periods_per_year = PERIODS_PER_YEAR[freq]
    total_growth = (1 + returns).prod()
    years = returns.count() / periods_per_year     # count() ignores missing values
    return total_growth ** (1 / years) - 1


def annual_to_period_rate(annual_rate, freq="D"):
    """
    Convert an ANNUAL rate into the equivalent rate per period (compounded):
        (1 + annual_rate) ** (1 / periods per year) - 1
    The only place in the code where this conversion is written.
    """
    return (1 + annual_rate) ** (1 / PERIODS_PER_YEAR[freq]) - 1


def mean_return(returns, freq="D", annualize=False):
    """
    Arithmetic average return: per period, or (annualize=True) * periods per year.
    Note: this is the simple average; annualized_return() is the compounded one.
    """
    average = returns.mean()
    return average * PERIODS_PER_YEAR[freq] if annualize else average


def median_return(returns):
    """Median return: less sensitive than the mean to a few extreme days."""
    return returns.median()


# ----------------------------------------------------------------------
# Change of frequency
# ----------------------------------------------------------------------

def resample_prices(prices, freq):
    """
    Daily prices -> "W" weekly, "M" monthly, "Q" quarterly, "Y" yearly: the LAST
    price of each period. Apply simple_returns() after it for weekly/monthly returns.
    """
    if freq == "D":
        return prices
    if freq not in _PANDAS_FREQ:
        raise ValueError(f"freq must be one of D, W, M, Q, Y, not {freq!r}")
    return prices.resample(_PANDAS_FREQ[freq]).last()


def moving_average(prices, window):
    """
    Simple moving average: mean of the last `window` prices at each date.

    Used on price charts to show the trend without the daily noise. The first
    window-1 dates have no value (not enough prices yet): they stay NaN, so the
    line simply starts later.
    """
    return prices.rolling(window).mean()


def resample_ohlcv(data, freq):
    """
    Daily bars (columns open/high/low/close/volume) -> weekly/monthly/... bars:
    open = first, high = max, low = min, close = last, volume = sum.
    Used for the price charts. "D" returns the data as is.
    """
    if freq == "D":
        return data
    if freq not in _PANDAS_FREQ:
        raise ValueError(f"freq must be one of D, W, M, Q, Y, not {freq!r}")
    rules = {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
    grouped = data.resample(_PANDAS_FREQ[freq])
    return grouped.agg({c: r for c, r in rules.items() if c in data.columns}) \
                  .dropna(subset=["close"])


# ----------------------------------------------------------------------
# Performance over standard horizons
# ----------------------------------------------------------------------

def period_performance(prices, horizons=PERFORMANCE_HORIZONS):
    """
    Return over standard horizons up to the LAST date of the series (not today):
    by default 1 day, 1 week, 1 month, 3 months, 6 months, 1 year, 3 years, 5 years, YTD
    (see analytics/periods.py). NaN when the history is too short for a horizon.

    Returns a Series (one security: one value per horizon) or a DataFrame
    (many securities: one row per security, one column per horizon).
    """
    is_series = isinstance(prices, pd.Series)
    data = prices.to_frame() if is_series else prices

    results = {}
    for horizon in horizons:
        if has_full_history(data, horizon):
            results[horizon] = total_return(slice_period(data, horizon))
        else:
            results[horizon] = pd.Series(np.nan, index=data.columns)

    table = pd.DataFrame(results)       # rows = securities, columns = horizons
    return table.iloc[0] if is_series else table
