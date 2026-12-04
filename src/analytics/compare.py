"""
Comparison between securities: same dates, base 100, correlation, beta,
tracking error and a summary table with one row per security.

All functions are PURE: they receive prices (or returns) and give back numbers
or tables. They never read the database and never draw charts.
The existing functions of returns.py, risk.py, performance.py and stats.py are
reused: nothing is computed twice.
"""

import pandas as pd

from src.analytics import performance, returns, risk, stats


def align_prices(prices_by_name):
    """
    Put several price series on the SAME dates, so they can be compared.

    prices_by_name: {name: Series of prices indexed by date}.
    Steps: concat (one column per name) -> ffill (a missing day, e.g. a holiday
    on one exchange, keeps the last known price) -> dropna (drop the first days
    where at least one series has not started yet).
    Returns a DataFrame (empty if there are no common dates).
    """
    if not prices_by_name:
        return pd.DataFrame()
    table = pd.concat(prices_by_name, axis=1).sort_index()
    return table.ffill().dropna()


def rebase(prices):
    """
    Rebase prices to 100 on the first date:  100 * P_t / P_0.

    Every line starts from 100, so securities with very different prices
    (e.g. gold at 3000 and copper at 5) can be drawn on the same chart.
    """
    if len(prices) == 0:
        return prices
    return prices / prices.iloc[0] * 100


def correlation(prices):
    """
    Correlation matrix of the DAILY RETURNS of the columns (between -1 and 1).

    Returns, not prices, are used: two prices that both go up over time always
    look correlated, even when their daily moves are unrelated.
    """
    return stats.correlation_matrix(returns.simple_returns(prices))


def beta(prices, benchmark_prices):
    """Beta of a security vs a benchmark, from their prices (see risk.beta)."""
    return risk.beta(returns.simple_returns(prices), returns.simple_returns(benchmark_prices))


def tracking_error(prices, benchmark_prices):
    """
    Annualised tracking error, IN PERCENT (e.g. 4.2 means 4.2%).

    It is the volatility of the daily difference between the returns of the
    security and of the benchmark (see risk.tracking_error, which gives a decimal).
    """
    decimal = risk.tracking_error(returns.simple_returns(prices),
                                  returns.simple_returns(benchmark_prices))
    return decimal * 100


def summary_table(prices, rf=0.0):
    """
    One row per security (column of `prices`) with: return over the period,
    annualised volatility, max drawdown and Sharpe ratio. All DECIMALS
    (Sharpe is a plain number). rf = annual risk-free rate for the Sharpe ratio.
    """
    daily = returns.simple_returns(prices)
    return pd.DataFrame({
        "return": returns.total_return(prices),
        "volatility": risk.volatility(daily),
        "max_drawdown": risk.max_drawdown(prices),
        "sharpe": performance.sharpe_ratio(daily, rf),
    })
