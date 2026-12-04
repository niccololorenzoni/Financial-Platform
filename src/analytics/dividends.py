"""
Dividends: dividends of the last 12 months, payment frequency, dividend yield,
yearly totals and their growth (section 2.3 C of the assignment).

Input: `dividends` = a Series of amounts per share, index = payment (ex) dates,
as in the "amount" column returned by data/service.py.
`as_of` = the date the measures refer to: pass the LAST DATE OF THE PRICES in the
database (not today), so that the numbers match the rest of the page.
Pure functions; results are decimals (0.04 = 4%).
"""

import numpy as np
import pandas as pd

# number of payments in 12 months -> name of the frequency
FREQUENCY_LABELS = {1: "annual", 2: "semi-annual", 4: "quarterly", 12: "monthly"}


def _last_12_months(dividends, as_of=None):
    """Internal: dividends paid in the 12 months up to `as_of` (default: last dividend)."""
    if dividends.empty:
        return dividends
    as_of = pd.Timestamp(as_of) if as_of is not None else dividends.index[-1]
    window = (dividends.index > as_of - pd.Timedelta(days=365)) & (dividends.index <= as_of)
    return dividends[window]


def trailing_dividends(dividends, as_of=None):
    """Total dividend per share paid in the last 12 months."""
    return float(_last_12_months(dividends, as_of).sum())


def payment_frequency(dividends, as_of=None):
    """
    (number of payments in the last 12 months, name of the frequency or None).
    Example: (4, "quarterly").
    """
    count = int(len(_last_12_months(dividends, as_of)))
    return count, FREQUENCY_LABELS.get(count)


def trailing_yield(dividends, price, as_of=None):
    """Dividend yield: dividends of the last 12 months / price. NaN without data."""
    total = trailing_dividends(dividends, as_of)
    if not price or price != price or total == 0:          # no price, NaN, or no dividends
        return np.nan
    return total / price


def annual_dividends(dividends):
    """Total dividend per share for every calendar year (the dividend trend).
    Careful: the current year is usually incomplete (not all payments made yet)."""
    if dividends.empty:
        return dividends
    totals = dividends.groupby(dividends.index.year).sum()
    totals.index.name = "year"
    return totals


def dividend_growth(dividends):
    """Growth of the yearly total vs the previous year (decimal), from annual_dividends().
    The last value compares an incomplete year if the current year is not finished."""
    return annual_dividends(dividends).pct_change().iloc[1:]


def dividend_summary(dividends, price=None, as_of=None):
    """
    All the key numbers of the dividends of a security, as a dict (None when missing):
        last_amount, last_date       last dividend per share and its date
        trailing_total               dividends of the last 12 months
        payments, frequency          number of payments in 12 months and its name
        trailing_yield               trailing_total / price (decimal)
    """
    if dividends.empty:
        return {"last_amount": None, "last_date": None, "trailing_total": None,
                "payments": 0, "frequency": None, "trailing_yield": None}
    payments, frequency = payment_frequency(dividends, as_of)
    dividend_yield = trailing_yield(dividends, price, as_of)
    return {
        "last_amount": float(dividends.iloc[-1]),
        "last_date": dividends.index[-1],
        "trailing_total": trailing_dividends(dividends, as_of),
        "payments": payments,
        "frequency": frequency,
        "trailing_yield": None if dividend_yield != dividend_yield else float(dividend_yield),
    }
