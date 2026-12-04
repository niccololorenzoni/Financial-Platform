"""
Seasonality: does a price tend to rise or fall in some months of the year?
Typical for commodities (e.g. natural gas in winter, crops around harvests).

PURE functions: prices in, numbers out (no database, no charts).
"""

import pandas as pd

from src.analytics import returns

MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
               "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def monthly_returns(prices):
    """
    Return of each calendar month: last price of the month / last price of
    the previous month - 1. The first month has no previous price and is dropped.
    Empty input (no prices, or no dates) gives an empty Series instead of an error.
    """
    if len(prices) == 0 or not isinstance(prices.index, pd.DatetimeIndex):
        # empty but with a date index, so seasonality() still gives 12 NaN months
        return pd.Series(dtype=float, index=pd.DatetimeIndex([]))
    month_end = returns.resample_prices(prices.dropna(), "M")
    return returns.simple_returns(month_end).dropna()


def seasonality(prices):
    """
    Average return for each calendar month, as a DECIMAL (0.02 = 2%).

    Example: the value for "Jan" is the mean of the January returns of every
    year in the data. Returns a Series with the 12 month names as index;
    a month without any observation is NaN.
    """
    monthly = monthly_returns(prices)
    average = monthly.groupby(monthly.index.month).mean()
    # always 12 rows, in calendar order, even if some months are missing
    average = average.reindex(range(1, 13))
    average.index = MONTH_NAMES
    return average


def years_per_month(prices):
    """
    How many observations (years) each calendar month has in seasonality().
    Useful to warn the user when the averages rest on very few years.
    """
    monthly = monthly_returns(prices)
    counts = monthly.groupby(monthly.index.month).count().reindex(range(1, 13), fill_value=0)
    counts.index = MONTH_NAMES
    return counts
