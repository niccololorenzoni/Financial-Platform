"""
Risk measures: HOW MUCH risk there is.
    - total risk:      volatility, rolling volatility
    - downside risk:   downside deviation, drawdown
    - tail risk:       Value at Risk (VaR), Expected Shortfall (ES)
    - relative risk:   beta, tracking error vs a benchmark

Risk-ADJUSTED performance (Sharpe, Sortino, ...) is in performance.py.
Correlations (dependence, not risk) are in stats.py.

All functions are PURE and work both with:
    - a Series    -> one security
    - a DataFrame -> many securities (one column per security)
The benchmark is always a Series (one security, e.g. the market index).
Returns are expected to be SIMPLE returns (see returns.simple_returns).
"""

import numpy as np
import pandas as pd
from scipy import stats as scipy_stats    # named like this to avoid confusion with our stats.py

from src.analytics.returns import PERIODS_PER_YEAR, annual_to_period_rate
from src.analytics._helpers import by_column, per_security


# ----------------------------------------------------------------------
# Volatility
# ----------------------------------------------------------------------

def volatility(returns, freq="D"):
    """
    Annualized volatility:  standard deviation of returns * sqrt(periods per year).

    Example: daily std of 1% -> about 1% * sqrt(252) = 15.9% per year.
    """
    return returns.std() * np.sqrt(PERIODS_PER_YEAR[freq])


def rolling_volatility(returns, window=21, freq="D"):
    """
    Annualized volatility computed on a moving window of `window` observations.

    Typical daily windows: 21 (~1 month), 63 (~3 months), 252 (~1 year).
    The first window-1 dates have no value (not enough data yet) and are dropped.
    """
    rolling = returns.rolling(window).std() * np.sqrt(PERIODS_PER_YEAR[freq])
    return rolling.iloc[window - 1:]


# ----------------------------------------------------------------------
# Downside risk
# ----------------------------------------------------------------------

def downside_deviation(returns, mar=0.0, freq="D"):
    """
    Annualized volatility of the BAD returns only: returns below a minimum
    acceptable return (mar, ANNUAL, e.g. 0.03 for 3%). Good returns count as 0.
    Used by the Sortino ratio (performance.py).
    """
    mar_per_period = annual_to_period_rate(mar, freq)        # annual -> per period
    shortfall = (returns - mar_per_period).clip(upper=0)     # keep only the bad part
    return np.sqrt((shortfall ** 2).mean()) * np.sqrt(PERIODS_PER_YEAR[freq])


# ----------------------------------------------------------------------
# Drawdown (works on PRICES, not returns)
# ----------------------------------------------------------------------

def drawdown(prices):
    """
    Drawdown at each date: loss from the highest price reached so far.

    0 = at a new high; -0.20 = 20% below the previous peak.
    """
    running_peak = prices.cummax()           # highest price up to each date
    return prices / running_peak - 1


def max_drawdown(prices):
    """Worst drawdown over the whole period (a negative number, e.g. -0.35)."""
    return drawdown(prices).min()


# ----------------------------------------------------------------------
# Tail risk: Value at Risk and Expected Shortfall
# ----------------------------------------------------------------------
# Both are reported as POSITIVE numbers = size of the loss over ONE period
# (one day for daily returns). Example: VaR 95% = 0.025 means
# "on 95% of days we lose less than 2.5%".
#
# Three methods:
#   "historical" -> uses the real past returns, no assumption on the distribution
#   "normal"     -> assumes returns are normally distributed
#   "t"          -> assumes a Student's t distribution: fatter tails than the
#                   normal, closer to real market returns

METHODS = ("historical", "normal", "t")


def value_at_risk(returns, confidence=0.95, method="historical"):
    """
    Value at Risk: the loss that is NOT exceeded with the given confidence.
    """
    alpha = 1 - confidence                                   # e.g. 5% worst cases

    def one_var(r):
        if method == "historical":
            return -r.quantile(alpha)
        if method == "normal":
            return -scipy_stats.norm.ppf(alpha, loc=r.mean(), scale=r.std())
        if method == "t":
            df, loc, scale = scipy_stats.t.fit(r)                  # estimate the t distribution
            return -scipy_stats.t.ppf(alpha, df, loc=loc, scale=scale)
        raise ValueError(f"method must be one of {METHODS}, not {method!r}")

    return by_column(returns, one_var)


def expected_shortfall(returns, confidence=0.95, method="historical"):
    """
    Expected Shortfall (also called CVaR): the AVERAGE loss in the worst cases,
    i.e. beyond the VaR. Always >= VaR: it tells how bad the bad days are.
    """
    alpha = 1 - confidence

    def one_es(r):
        if method == "historical":
            worst = r[r <= r.quantile(alpha)]
            return -worst.mean()
        if method == "normal":
            z = scipy_stats.norm.ppf(alpha)
            return -(r.mean() - r.std() * scipy_stats.norm.pdf(z) / alpha)
        if method == "t":
            df, loc, scale = scipy_stats.t.fit(r)
            q = scipy_stats.t.ppf(alpha, df)                       # quantile of the standard t
            tail_mean = -(df + q ** 2) / (df - 1) * scipy_stats.t.pdf(q, df) / alpha
            return -(loc + scale * tail_mean)
        raise ValueError(f"method must be one of {METHODS}, not {method!r}")

    return by_column(returns, one_es)


# ----------------------------------------------------------------------
# Relative risk vs a benchmark
# ----------------------------------------------------------------------

def beta(returns, benchmark):
    """
    Beta vs the benchmark:  cov(security, benchmark) / var(benchmark)

    1 = moves like the market; 0.6 = defensive; 1.4 = aggressive.
    """
    def one_beta(r, b):
        both = pd.concat([r, b], axis=1).dropna()    # keep only dates where both exist
        sec, bench = both.iloc[:, 0], both.iloc[:, 1]
        return sec.cov(bench) / bench.var()

    return per_security(returns, benchmark, one_beta)


def tracking_error(returns, benchmark, freq="D"):
    """
    Tracking error: annualized volatility of the difference between the
    security's returns and the benchmark's returns. 0 = identical to the benchmark.
    """
    if isinstance(returns, pd.Series):
        active = returns - benchmark
    else:
        active = returns.sub(benchmark, axis=0)       # subtract benchmark from every column
    return volatility(active.dropna(), freq)
