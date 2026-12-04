"""
Statistics: key numbers of a security and of a whole market (section 2.4 of the
assignment), and how securities relate to each other (correlations).

Correlations measure DEPENDENCE between series, not risk, so they live here
and not in risk.py.

All functions are PURE and work with a Series (one security) or a DataFrame
(one column per security). The benchmark / second series is always a Series.

Mixed frequencies (e.g. daily prices vs monthly inflation): bring both to the
same frequency with returns.resample_prices() BEFORE computing correlations.
"""

import pandas as pd

from src.analytics._helpers import per_security
from src.analytics.returns import simple_returns, total_return
from src.analytics.risk import volatility


# ----------------------------------------------------------------------
# One security, one market
# ----------------------------------------------------------------------

def summary_stats(prices):
    """
    Key numbers of ONE price series (a Series) over the period, as a dict.
    Values that cannot be computed are None.

        first, last      first and last valid price
        total_return     last / first - 1 (decimal)
        volatility       annualized volatility of daily returns (decimal)
        high, high_date  highest price of the period and its date
        low, low_date    lowest price of the period and its date
        observations     number of valid prices
    """
    clean = prices.where(prices > 0).dropna()
    result = {"first": None, "last": None, "total_return": None, "volatility": None,
              "high": None, "high_date": None, "low": None, "low_date": None,
              "observations": int(len(clean))}
    if clean.empty:
        return result
    result.update(first=float(clean.iloc[0]), last=float(clean.iloc[-1]),
                  high=float(clean.max()), high_date=clean.idxmax(),
                  low=float(clean.min()), low_date=clean.idxmin())
    if len(clean) >= 2:
        result["total_return"] = float(total_return(clean))
    if len(clean) >= 3:                       # at least 2 returns for a standard deviation
        result["volatility"] = float(volatility(simple_returns(clean)))
    return result


def market_stats(prices):
    """
    Statistics of all the securities of a market over the period.

    prices: wide table (index = date, one column per symbol).
    Returns (table, summary):
      table    one row per symbol: symbol, total_return, volatility, last_price,
               observations; sorted by return (best first, missing values last)
      summary  across securities (dict): count, mean_return, median_return,
               std_return (dispersion), best / best_return, worst / worst_return,
               positive_share (share of securities with a positive return),
               mean_volatility. None when not computable.
    All returns and volatilities are decimals.
    """
    rows = []
    for symbol in prices.columns:
        stats = summary_stats(prices[symbol])
        rows.append({"symbol": symbol, "total_return": stats["total_return"],
                     "volatility": stats["volatility"], "last_price": stats["last"],
                     "observations": stats["observations"]})
    columns = ["symbol", "total_return", "volatility", "last_price", "observations"]
    table = pd.DataFrame(rows, columns=columns)
    numbers = ["total_return", "volatility", "last_price"]
    table[numbers] = table[numbers].astype(float)
    table = table.sort_values("total_return", ascending=False, na_position="last") \
                 .reset_index(drop=True)

    valid = table.dropna(subset=["total_return"])
    summary = {"count": int(len(valid)), "mean_return": None, "median_return": None,
               "std_return": None, "best": None, "best_return": None, "worst": None,
               "worst_return": None, "positive_share": None, "mean_volatility": None}
    if not valid.empty:
        r = valid["total_return"]
        summary.update(
            mean_return=float(r.mean()), median_return=float(r.median()),
            std_return=float(r.std()) if len(r) >= 2 else None,
            best=valid.iloc[0]["symbol"], best_return=float(r.iloc[0]),
            worst=valid.iloc[-1]["symbol"], worst_return=float(r.iloc[-1]),
            positive_share=float((r > 0).mean()),
            mean_volatility=float(valid["volatility"].mean())
            if valid["volatility"].notna().any() else None)
    return table, summary


def distribution_summary(values, percentiles=(0.05, 0.25, 0.5, 0.75, 0.95)):
    """
    Percentiles of a set of values (e.g. the returns of all the securities of a
    market): the numeric summary of a histogram. The histogram itself is drawn
    by Plotly in the interface.
    """
    return pd.Series(values).dropna().quantile(list(percentiles))


# ----------------------------------------------------------------------
# Correlations
# ----------------------------------------------------------------------

def correlation(returns, benchmark):
    """Correlation with a second series, e.g. the benchmark (between -1 and 1).
    Only dates present in both series are used."""
    return per_security(returns, benchmark, lambda r, b: r.corr(b))


def rolling_correlation(returns, benchmark, window=63):
    """
    Correlation computed on a moving window of `window` observations
    (for daily data: 63 ~ 3 months, 252 ~ 1 year).

    Shows how the relationship CHANGES over time: e.g. oil and equities can be
    correlated in some periods and uncorrelated in others.
    The first window-1 dates have no value (not enough data) and are dropped.
    """
    rolling = returns.rolling(window).corr(benchmark)
    return rolling.iloc[window - 1:]


def correlation_matrix(returns):
    """Correlations between all securities (a square table, 1 on the diagonal)."""
    return returns.corr()
